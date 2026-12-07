import os

from flask import Blueprint, jsonify, request
from flask_cors import CORS

from .config import upload_folder
from .download import allowed_file, download_audio_from_link, safe_upload_filename
from .service import separate_audio

separate = Blueprint('separate', __name__)
CORS(separate)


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
