import importlib
import os
import time
import json
from typing import Callable
from flask import request, jsonify, Blueprint
from flask_cors import CORS
import torch

import whisper_timestamped as whisper
from api.model_runtime import MODEL_INFERENCE_LOCK
from api.progress import track_tqdm_progress

transcribe = Blueprint("transcribe", __name__)
CORS(transcribe)  # Enable CORS for cross-origin requests from the Next.js front end
output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
_whisper_model = None

@transcribe.route('/api/transcribe', methods=['POST'])
def transcribe_audio():
    base_filename = request.form.get('base_filename')
    vocals_filename = request.form.get('vocals_filename')
    if not base_filename or not vocals_filename:
        return jsonify({'error': 'Base and vocals filenames are required'}), 400

    try:
        return jsonify(transcribe_file(base_filename, vocals_filename)), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


def transcribe_file(
    base_filename,
    vocals_filename,
    progress_callback: Callable[[int], None] | None = None,
):
    global _whisper_model
    vocals_filepath = os.path.join(tmp_folder, vocals_filename)

    transc_start = time.time()
    audio = whisper.load_audio(vocals_filepath)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    with MODEL_INFERENCE_LOCK:
        if _whisper_model is None:
            _whisper_model = whisper.load_model("large-v3", device=device)
        if progress_callback is None:
            transcription_result = whisper.transcribe_timestamped(
                _whisper_model, audio
            )
        else:
            whisper_transcribe = importlib.import_module("whisper.transcribe")
            with track_tqdm_progress(
                whisper_transcribe,
                progress_callback,
                nested=True,
            ):
                transcription_result = whisper.transcribe_timestamped(
                    _whisper_model, audio
                )
    transcription_filename = f"{base_filename}.json"
    transcription_path = os.path.join(tmp_folder, transcription_filename)
    with open(transcription_path, "w") as f:
        json.dump(transcription_result, f)

    transc_time = time.time() - transc_start

    return {
        'transcription': transcription_filename,
        'transc_time': transc_time
    }