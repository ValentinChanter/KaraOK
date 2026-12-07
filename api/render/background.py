import random
import re
import unicodedata
from pathlib import Path

from moviepy import vfx

from .config import EMOTIONS_FOLDER, EMOTION_KEYWORDS, EMOTION_VIDEO_EXTENSIONS


def _emotion_keyword_count(text, keyword):
    if keyword.isascii():
        pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"
        return len(re.findall(pattern, text))
    return text.count(keyword)

def score_lyric_emotions(lyrics):
    text = unicodedata.normalize("NFKC", lyrics).casefold()
    return {
        emotion: sum(
            min(_emotion_keyword_count(text, keyword), 2)
            for keyword in keywords
        )
        for emotion, keywords in EMOTION_KEYWORDS.items()
    }

def select_emotion_background_video(lyrics, emotions_folder=EMOTIONS_FOLDER):
    available_videos = {}
    for emotion in EMOTION_KEYWORDS:
        emotion_folder = Path(emotions_folder) / emotion
        if emotion_folder.is_dir():
            videos = sorted(
                path
                for path in emotion_folder.iterdir()
                if path.is_file()
                and path.suffix.lower() in EMOTION_VIDEO_EXTENSIONS
            )
            if videos:
                available_videos[emotion] = videos

    if not available_videos:
        return None

    scores = score_lyric_emotions(lyrics)
    best_score = max(scores[emotion] for emotion in available_videos)
    if best_score:
        candidates = [
            emotion
            for emotion in available_videos
            if scores[emotion] == best_score
        ]
        selected_emotion = random.choice(candidates)
    elif "calm" in available_videos:
        selected_emotion = "calm"
    else:
        selected_emotion = random.choice(list(available_videos))

    return random.choice(available_videos[selected_emotion])

def create_emotion_background_clip(source_clip, duration, video_size):
    source_duration = source_clip.duration
    if source_duration is None or source_duration <= 0:
        raise ValueError("Emotion background videos must have a positive duration.")
    if duration <= 0:
        raise ValueError("The rendered video must have a positive duration.")

    segment_duration = min(source_duration, duration)
    start_time = random.uniform(0, source_duration - segment_duration)
    clip = source_clip.subclipped(start_time, start_time + segment_duration)
    if segment_duration < duration:
        clip = clip.with_effects([vfx.Loop(duration=duration)])

    target_width, target_height = video_size
    resize_scale = max(target_width / clip.w, target_height / clip.h)
    clip = clip.resized(resize_scale)
    clip = clip.cropped(
        width=target_width,
        height=target_height,
        x_center=clip.w / 2,
        y_center=clip.h / 2,
    )
    return clip.with_duration(duration)
