import os
import re

from werkzeug.utils import secure_filename
import yt_dlp

from .config import allowed_extensions, upload_folder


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
