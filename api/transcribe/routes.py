from flask import Blueprint, jsonify, request
from flask_cors import CORS

from .service import transcribe_file

transcribe = Blueprint('transcribe', __name__)
CORS(transcribe)


@transcribe.route('/api/transcribe', methods=['POST'])
def transcribe_audio():
    base_filename = request.form.get('base_filename')
    vocals_filename = request.form.get('vocals_filename')
    raw_passes = request.form.get('passes', '1')
    if not base_filename or not vocals_filename:
        return jsonify({'error': 'Base and vocals filenames are required'}), 400
    try:
        passes = int(raw_passes)
    except (TypeError, ValueError):
        return jsonify({'error': 'Transcription passes must be 1, 2, or 3'}), 400
    if passes not in (1, 2, 3):
        return jsonify({'error': 'Transcription passes must be 1, 2, or 3'}), 400

    try:
        return jsonify(
            transcribe_file(base_filename, vocals_filename, passes=passes)
        ), 200
    except Exception as error:
        return jsonify({'error': str(error)}), 500
