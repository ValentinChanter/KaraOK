import os
import threading
import time
import uuid

from flask import Blueprint, jsonify, request
from flask_cors import CORS
from werkzeug.utils import secure_filename

from api.render import render_video
from api.separate import (
    allowed_file,
    download_audio_from_link,
    separate_audio,
    upload_folder,
)
from api.transcribe import transcribe_file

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
            job.update(updates, updated_at=time.time())


def _job_status(job_id):
    with _jobs_lock:
        job = _jobs.get(job_id)
        return job.copy() if job is not None else None


def _run_job(job_id, source, options):
    try:
        if source['type'] == 'youtube':
            _update_job(job_id, stage='Downloading audio')
            filename = download_audio_from_link(
                source['music_link'],
                suffix=f"_{job_id[:8]}",
            )
        else:
            filename = source['filename']

        _update_job(job_id, status='running', stage='Separating audio')
        separation = separate_audio(filename, options['model_filename'])

        _update_job(
            job_id,
            stage='Transcribing vocals',
            completed_steps=1,
        )
        transcription = transcribe_file(
            separation['base_filename'],
            separation['vocals_filename'],
        )

        _update_job(
            job_id,
            stage='Rendering video',
            completed_steps=2,
        )
        rendered = render_video(
            options['alphabet'],
            options['translation'],
            separation['base_filename'],
            separation['inst_filename'],
            transcription['transcription'],
        )

        _update_job(
            job_id,
            status='completed',
            stage='Complete',
            completed_steps=3,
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
    uploaded_file = request.files.get('file')
    music_link = request.form.get('musicLink')

    if not all((model_filename, alphabet, translation)):
        return jsonify({'error': 'Required processing options are missing'}), 400

    job_id = str(uuid.uuid4())
    if uploaded_file and uploaded_file.filename:
        if not allowed_file(uploaded_file.filename):
            return jsonify({'error': 'Only MP3 and WAV uploads are supported'}), 400

        safe_name = secure_filename(uploaded_file.filename)
        stem, extension = os.path.splitext(safe_name)
        filename = f'{stem}_{job_id[:8]}{extension.lower()}'
        uploaded_file.save(os.path.join(upload_folder, filename))
        source = {'type': 'upload', 'filename': filename}
    elif music_link:
        source = {'type': 'youtube', 'music_link': music_link}
    else:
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
            'updated_at': now,
        }

    options = {
        'model_filename': model_filename,
        'alphabet': alphabet,
        'translation': translation,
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
    response = jsonify(status)
    response.headers['Cache-Control'] = 'no-store'
    return response, 200
