from flask import Blueprint, jsonify, request
from flask_cors import CORS

from .config import resolve_transcription_mode
from .service import transcribe_file

transcribe = Blueprint('transcribe', __name__)
CORS(transcribe)


@transcribe.route('/api/transcribe', methods=['POST'])
def transcribe_audio():
    base_filename = request.form.get('base_filename')
    vocals_filename = request.form.get('vocals_filename')
    raw_passes = request.form.get('passes', '1')
    raw_mode = request.form.get('transcription_mode') or request.form.get('mode')
    if not base_filename or not vocals_filename:
        return jsonify({'error': 'Base and vocals filenames are required'}), 400
    try:
        mode = resolve_transcription_mode(raw_mode, raw_passes)
    except ValueError as error:
        return jsonify({'error': str(error)}), 400

    try:
        return jsonify(
            transcribe_file(base_filename, vocals_filename, mode=mode)
        ), 200
    except Exception as error:
        return jsonify({'error': str(error)}), 500
