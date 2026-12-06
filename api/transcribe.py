import os
import time
import json
from flask import request, jsonify, Blueprint
from flask_cors import CORS
import torch

import whisper_timestamped as whisper
from api.model_runtime import MODEL_INFERENCE_LOCK

transcribe = Blueprint("transcribe", __name__)
CORS(transcribe)  # Enable CORS for cross-origin requests from the Next.js front end
output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
_whisper_model = None

@transcribe.route('/api/transcribe', methods=['POST'])
def transcribe_audio():
    vocals_filename = request.form.get('vocals_filename')
    vocals_filepath = os.path.join(tmp_folder, vocals_filename)

    transc_start = time.time()
    audio = whisper.load_audio(vocals_filepath)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    with MODEL_INFERENCE_LOCK:
        if _whisper_model is None:
            _whisper_model = whisper.load_model("large-v3", device=device)
        transcription_result = whisper.transcribe_timestamped(
            _whisper_model, audio
        )
    transcription_filename = f"{base_filename}.json"
    transcription_path = os.path.join(tmp_folder, transcription_filename)
    transc_time = time.time() - transc_start

    return {
        'transcription': transcription_filename,
        'transc_time': transc_time
    }