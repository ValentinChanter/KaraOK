import os
import threading
import time
import uuid

from flask import Blueprint, jsonify, request
from flask_cors import CORS

from api.render import render_video
from api.separate import (
    allowed_file,
    download_audio_from_link,
    safe_upload_filename,
    separate_audio,
    upload_folder,
)
from api.transcribe import transcribe_file
from api.transcribe.config import (
    TRANSCRIPTION_MODE_PROVIDERS,
    resolve_transcription_mode,
)

jobs = Blueprint('jobs', __name__)
CORS(jobs)

_jobs = {}
_jobs_lock = threading.Lock()
_max_retained_jobs = 100
_retention_seconds = 60 * 60


def _prune_jobs(now):
    expired = [
        job_id
        for job_id, job in _jobs.items()
        if job['status'] in ('completed', 'failed')
        and now - job['updated_at'] > _retention_seconds
    ]
    for job_id in expired:
        del _jobs[job_id]

    completed = sorted(
        (
            (job['updated_at'], job_id)
            for job_id, job in _jobs.items()
            if job['status'] in ('completed', 'failed')
        )
    )
    while len(_jobs) >= _max_retained_jobs and completed:
        _, job_id = completed.pop(0)
        del _jobs[job_id]


def _update_job(job_id, **updates):
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is not None:
            now = time.time()
            step_changed = (
                'completed_steps' in updates
                and updates['completed_steps'] != job['completed_steps']
            )
            separation_started = (
                updates.get('stage') == 'Separating audio'
                and job['completed_steps'] == 0
            )
            if step_changed or separation_started:
                updates['step_started_at'] = now
            job.update(updates, updated_at=now)


def _job_status(job_id):
    with _jobs_lock:
        job = _jobs.get(job_id)
        now = time.time()
        if (
            job is not None
            and job['status'] in ('completed', 'failed')
            and now - job['updated_at'] > _retention_seconds
        ):
            del _jobs[job_id]
            job = None
        if job is None:
            return None

        status = job.copy()
        status['step_elapsed_seconds'] = max(
            0.0,
            now - job.get('step_started_at', job['updated_at']),
        )
        return status


def _run_job(job_id, source, options):
    def report_progress(progress):
        _update_job(job_id, stage_progress=progress)

    def report_transcription_stage(stage):
        _update_job(
            job_id,
            stage=stage,
            stage_progress=None,
        )

    def report_transcription_notice(notice):
        _update_job(job_id, notice=notice)

    try:
        if source['type'] == 'youtube':
            _update_job(
                job_id,
                stage='Downloading audio',
                stage_progress=None,
            )
            filename = download_audio_from_link(
                source['music_link'],
                suffix=f"_{job_id[:8]}",
            )
        else:
            filename = source['filename']

        _update_job(
            job_id,
            status='running',
            stage='Separating audio',
            stage_progress=None,
        )
        separation = separate_audio(
            filename,
            options['model_filename'],
            progress_callback=report_progress,
        )

        _update_job(
            job_id,
            stage='Transcribing vocals',
            completed_steps=1,
            stage_progress=None,
        )
        transcription = transcribe_file(
            separation['base_filename'],
            separation['vocals_filename'],
            progress_callback=report_progress,
            passes=options['transcription_passes'],
            mode=options.get('transcription_mode'),
            stage_callback=report_transcription_stage,
            notice_callback=report_transcription_notice,
        )

        _update_job(
            job_id,
            stage='Rendering video',
            completed_steps=2,
            stage_progress=None,
        )
        rendered = render_video(
            options['alphabet'],
            options['translation'],
            separation['base_filename'],
            separation['inst_filename'],
            transcription['transcription'],
            progress_callback=report_progress,
        )

        _update_job(
            job_id,
            status='completed',
            stage='Complete',
            completed_steps=3,
            stage_progress=100,
            result={
                **separation,
                **transcription,
                **rendered,
            },
        )
    except Exception as error:
        _update_job(
            job_id,
            status='failed',
            stage='Failed',
            error=str(error),
        )


@jobs.route('/api/jobs', methods=['POST'])
def create_job():
    model_filename = request.form.get('model_filename')
    alphabet = request.form.get('alphabet')
    translation = request.form.get('translation')
    raw_transcription_passes = request.form.get('transcription_passes', '1')
    raw_transcription_mode = request.form.get('transcription_mode')
    uploaded_file = request.files.get('file')
    music_link = request.form.get('musicLink')

    if not all((model_filename, alphabet, translation)):
        return jsonify({'error': 'Required processing options are missing'}), 400
    try:
        transcription_mode = resolve_transcription_mode(
            raw_transcription_mode,
            raw_transcription_passes,
        )
    except ValueError as error:
        return jsonify({
            'error': str(error),
        }), 400
    transcription_passes = len(
        TRANSCRIPTION_MODE_PROVIDERS[transcription_mode]
    )

    job_id = str(uuid.uuid4())
    upload_filename = uploaded_file.filename if uploaded_file is not None else ''
    has_upload = bool(upload_filename)
    if has_upload and not allowed_file(upload_filename):
        return jsonify({'error': 'Only MP3 and WAV uploads are supported'}), 400
    if not has_upload and not music_link:
        return jsonify({'error': 'A file or supported music link is required'}), 400

    now = time.time()
    with _jobs_lock:
        _prune_jobs(now)
        if len(_jobs) >= _max_retained_jobs:
            return jsonify({'error': 'Too many active jobs; try again later'}), 503
        _jobs[job_id] = {
            'job_id': job_id,
            'status': 'queued',
            'stage': 'Queued',
            'completed_steps': 0,
            'stage_progress': None,
            'notice': '',
            'step_started_at': now,
            'updated_at': now,
        }

    try:
        if uploaded_file is not None and upload_filename:
            safe_name = safe_upload_filename(upload_filename)
            stem, extension = os.path.splitext(safe_name)
            filename = f'{stem}_{job_id[:8]}{extension}'
            uploaded_file.save(os.path.join(upload_folder, filename))
            source = {'type': 'upload', 'filename': filename}
        else:
            source = {'type': 'youtube', 'music_link': music_link}
    except Exception as error:
        with _jobs_lock:
            _jobs.pop(job_id, None)
        return jsonify({'error': str(error)}), 500

    options = {
        'model_filename': model_filename,
        'alphabet': alphabet,
        'translation': translation,
        'transcription_passes': transcription_passes,
        'transcription_mode': transcription_mode,
    }
    worker = threading.Thread(
        target=_run_job,
        args=(job_id, source, options),
        daemon=True,
    )
    try:
        worker.start()
    except RuntimeError as error:
        _update_job(job_id, status='failed', stage='Failed', error=str(error))
        return jsonify({'error': str(error)}), 500

    return jsonify({'job_id': job_id}), 202


@jobs.route('/api/jobs/<job_id>', methods=['GET'])
def get_job(job_id):
    status = _job_status(job_id)
    if status is None:
        return jsonify({'error': 'Job not found or expired'}), 404

    status.pop('updated_at', None)
    status.pop('step_started_at', None)
    response = jsonify(status)
    response.headers['Cache-Control'] = 'no-store'
    return response, 200
