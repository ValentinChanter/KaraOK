import sys
import os
import time
import re
from contextlib import ExitStack
from typing import Callable
from flask import request, jsonify, Blueprint
from flask_cors import CORS
from werkzeug.utils import secure_filename

from audio_separator.separator import Separator
from moviepy import AudioFileClip
from api.model_runtime import MODEL_INFERENCE_LOCK
from api.progress import track_tqdm_progress

import yt_dlp

separate = Blueprint('separate', __name__)
CORS(separate)
upload_folder = 'uploads/'
output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
allowed_extensions = {'mp3', 'wav'}
_separator = None


def _get_separator(model_filename):
    global _separator
    if _separator is None:
        _separator = Separator(
            output_dir=tmp_folder,
            output_format="wav"
        )
    _separator.load_model(model_filename=model_filename)
    return _separator

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in allowed_extensions

def safe_upload_filename(filename):
    extension = os.path.splitext(filename)[1].lower()
    stem = secure_filename(os.path.splitext(filename)[0]) or 'audio'
    return f'{stem}{extension}'

def is_youtube_link(link):
    youtube_regex = (
        r'(https?://)?(www\.)?'
        r'(youtube\.com/watch\?v=|youtu\.be/)'
        r'[^\s]{11}'
    )
    return re.match(youtube_regex, link) is not None

def get_youtube_video_title(url):
    
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'forcetitle': True,
        'skip_download': True,  # Ne télécharge pas la vidéo
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info_dict = ydl.extract_info(url, download=False)
        video_title = info_dict.get('title', None)

    return video_title

def download_audio_from_link(music_link, suffix=""):
    if not is_youtube_link(music_link):
        raise ValueError('Error in music link or file in the request')

    title = get_youtube_video_title(music_link)
    safe_title = secure_filename(title or '')
    if not safe_title:
        video_id = re.search(
            r'(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})',
            music_link,
        )
        safe_title = (
            f'youtube-{video_id.group(1)}'
            if video_id
            else 'youtube-audio'
        )
    filename = f"{safe_title}{suffix}.mp3"
    filepathname = os.path.join(upload_folder, os.path.splitext(filename)[0])

    ydl_opts = {
        'format': 'mp3/bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
        }],
        'outtmpl': filepathname,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([music_link])

    return filename


def separate_audio(
    filename,
    model_filename,
    progress_callback: Callable[[int], None] | None = None,
):
    base_filename = os.path.splitext(filename)[0]
    filename = os.path.join(upload_folder, filename)
    audio_start = time.time()
    with MODEL_INFERENCE_LOCK:
        active_separator = _get_separator(model_filename)
        if progress_callback is None:
            output_paths = active_separator.separate(filename)
        else:
            architecture_modules = [
                module
                for name, module in tuple(sys.modules.items())
                if name.startswith(
                    "audio_separator.separator.architectures."
                )
                and hasattr(module, "tqdm")
            ]
            with ExitStack() as progress_stack:
                for module in architecture_modules:
                    progress_stack.enter_context(
                        track_tqdm_progress(module, progress_callback)
                    )
                output_paths = active_separator.separate(filename)

    output_filenames = [os.path.basename(path) for path in output_paths]
    stem_filenames = {}
    for stem_name in ('Vocals', 'Instrumental'):
        matching_filenames = [
            output_filename
            for output_filename in output_filenames
            if f'({stem_name})'.casefold() in output_filename.casefold()
        ]
        if len(matching_filenames) != 1:
            raise RuntimeError(
                f'Audio separation did not produce exactly one {stem_name} '
                f'stem. Returned outputs: {output_filenames}'
            )
        stem_filenames[stem_name] = matching_filenames[0]

    vocals_filename = stem_filenames['Vocals']
    vocals_filepath = os.path.join(tmp_folder, vocals_filename)
    inst_filename = stem_filenames['Instrumental']
    inst_filepath = os.path.join(tmp_folder, inst_filename)

    missing_stems = [
        stem_name
        for stem_name, filepath in (
            ('Vocals', vocals_filepath),
            ('Instrumental', inst_filepath),
        )
        if not os.path.isfile(filepath)
    ]
    if missing_stems:
        raise RuntimeError(
            'Audio separation failed; missing output file(s) for: '
            + ', '.join(missing_stems)
        )

    audio_time = time.time() - audio_start
    with AudioFileClip(inst_filepath) as separated_audio:
        audio_duration = separated_audio.duration

    return {
        'base_filename': base_filename,
        'vocals_filename': vocals_filename,
        'inst_filename': inst_filename,
        'separation_time': audio_time,
        'audio_duration': audio_duration
    }

@separate.route('/api/separate', methods=['POST'])
def upload_file():
    model_filename = request.form.get('model_filename')
    if not model_filename:
        return jsonify({'error': 'A separation model is required'}), 400

    uploaded_file = request.files.get('file')
    music_link = request.form.get('musicLink')
    if uploaded_file and uploaded_file.filename and allowed_file(uploaded_file.filename):
        safe_name = safe_upload_filename(uploaded_file.filename)
        filepathname = os.path.join(upload_folder, safe_name)
        uploaded_file.save(filepathname)
        filename = safe_name
    elif music_link:
        try:
            filename = download_audio_from_link(music_link)
        except ValueError as error:
            return jsonify({'error': str(error)}), 400
        except Exception as error:
            return jsonify({'error': str(error)}), 500
    else:
        return jsonify({'error': 'Error in music link or file in the request'}), 400

    try:
        return jsonify(separate_audio(filename, model_filename)), 200
    except Exception as error:
        return jsonify({'error': str(error)}), 500