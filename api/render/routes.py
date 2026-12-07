from flask import Blueprint, jsonify, request
from flask_cors import CORS

from .renderer import EmptyTranscriptionError, render_video

render = Blueprint('render', __name__)
CORS(render)


@render.route('/api/render', methods=['POST'])
def render_audio():
    alphabet = request.form.get('alphabet')
    translation_lang = request.form.get('translation')
    base_filename = request.form.get('base_filename')
    inst_filename = request.form.get('inst_filename')
    transcription_filename = request.form.get('transcription')
    if not all((alphabet, translation_lang, base_filename, inst_filename, transcription_filename)):
        return jsonify({'error': 'Required render fields are missing'}), 400

    try:
        return jsonify(render_video(
            alphabet,
            translation_lang,
            base_filename,
            inst_filename,
            transcription_filename,
        )), 200
    except EmptyTranscriptionError as error:
        return jsonify({'error': str(error)}), 422
    except Exception as error:
        return jsonify({'error': str(error)}), 500
