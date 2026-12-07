import json
import os
import tempfile
import time
from typing import Callable

from moviepy import (
    AudioFileClip,
    ColorClip,
    CompositeVideoClip,
    TextClip,
    VideoFileClip,
)
from moviepy.video.tools.subtitles import SubtitlesClip
from PIL import ImageFont
from proglog import TqdmProgressBarLogger
from googletrans import Translator

from .background import create_emotion_background_clip, select_emotion_background_video
from .config import output_folder, public_folder, tmp_folder
from .japanese import (
    convert_japanese_segments_to_romaji,
    get_furigana_mapping,
    remove_spaces_ja,
    split_romaji_segments,
    split_text_ja,
    split_text_spaces_1_ja,
)
from .text import (
    build_line_progression,
    create_progressive_text_clips,
    extend_line_progression,
    fit_furigana_text,
    line_promotion_time,
    split_text,
)


class EmptyTranscriptionError(ValueError):
    pass

class _RenderProgressLogger(TqdmProgressBarLogger):
    def __init__(self, progress_callback):
        self.progress_callback = progress_callback
        self.last_reported_progress = None
        super().__init__()

    def bars_callback(self, bar, attr, value, old_value):
        if bar == "frame_index" and attr == "index" and value > 0:
            total = self.bars[bar]["total"]
            if total:
                progress = round(value * 100 / total)
                progress = max(1, min(99, progress))
                if progress != self.last_reported_progress:
                    self.last_reported_progress = progress
                    self.progress_callback(progress)
        super().bars_callback(bar, attr, value, old_value)

def render_video(
    alphabet,
    translation_lang,
    base_filename,
    inst_filename,
    transcription_filename,
    progress_callback: Callable[[int], None] | None = None,
):
    inst_filepath = os.path.join(tmp_folder, inst_filename)
    transcription_filepath = os.path.join(tmp_folder, transcription_filename)

    audio = None
    final_video = None
    background_video_source = None
    temp_audio_filepath = None
    try:
        video_start = time.time()
        with open(transcription_filepath, 'r', encoding="utf-8") as f:
            transcription_result = json.load(f)

        segments = [
            segment
            for segment in (transcription_result.get('segments') or [])
            if segment.get('text') and segment['text'].strip() and segment.get('words')
        ]
        if not segments:
            raise EmptyTranscriptionError(
                'The transcription contains no speech segments to render.'
            )
        lyrics_for_emotion = transcription_result.get('text') or ' '.join(
            segment['text'] for segment in segments
        )

        audio = AudioFileClip(inst_filepath)
        audio_duration = audio.duration

        fps = 24
        video_size = (1280, 720)

        lang = transcription_result["language"]
        is_latin = lang == "en" or lang == "es" or lang == "fr" or lang == "de" or lang == "it" or lang == "pt"

        # Font name (monospace)
        fonts_folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        font = os.path.join(fonts_folder, "consola.ttf")
        font_translated = os.path.join(fonts_folder, "meiryo.ttc")
        if lang == "ja" and alphabet == "kanjitokana":
            font = font_translated
        font_size = 60 if lang == "ja" and alphabet == "kanjitokana" else 50
        font_size_translated = 40
        font_height = font_size + 30
        font_metrics = ImageFont.truetype(font, font_size)
        spaces_between_kana = 3

        left_margin = 100
        has_furigana = lang == "ja" and alphabet == "kanjitokana"
        furigana_height = font_height // 2 if has_furigana else 0
        line_gap = 10
        total_line_height = 2 * (font_height + furigana_height) + line_gap
        top_row_y = (video_size[1] - total_line_height) // 2
        base_position = (left_margin, top_row_y + furigana_height)
        bottom_position = (
            left_margin + font_height,
            base_position[1] + font_height + furigana_height + line_gap,
        )
        kanji_list = []
        furigana_list = []

        if lang == "ja":
            segments = split_text_spaces_1_ja(segments)
            segments = remove_spaces_ja(segments)
            if alphabet == "romaji":
                convert_japanese_segments_to_romaji(segments)
                segments = split_romaji_segments(
                    segments,
                    font_metrics,
                    video_size[0] - bottom_position[0] - 4,
                )
            else:
                line_font_metrics = font_metrics if alphabet == "kanjitokana" else None
                line_width = video_size[0] - bottom_position[0] - 4 if line_font_metrics else None
                segments = split_text_ja(segments, line_font_metrics, line_width)

            if alphabet == "kanjitokana":
                kanji_list, furigana_list = get_furigana_mapping(transcription_result["text"])

        # Split big sentences in latin languages
        if is_latin:
            segments = split_text(segments, lang)

        if not segments:
            raise EmptyTranscriptionError(
                'The transcription contains no speech segments to render.'
            )

        doTranslation = translation_lang != "null" and translation_lang != lang
        translatedSubs = []
        if(doTranslation):
            translatedSubs.append(((0, segments[0]['start']), "[pause]"))
        translator = Translator()

        for i, segment in enumerate(segments):
            start = segment['start']
            end = segment['end']
            text = segment['text']
            next_start = segments[i + 1]['start'] if i + 1 < len(segments) else audio_duration
            corrected_end = end + 3 if next_start - end >= 3 else next_start

            if doTranslation:
                translatedSubs.append(((start, corrected_end), translator.translate(text, dest=translation_lang).text))

        line_progressions = [
            build_line_progression(segment, font_metrics, is_latin)
            for segment in segments
        ]

        mapping_index = 0
        line_furigana_texts = []
        furigana_font_sizes = {}
        if has_furigana:
            for segment in segments:
                line_furiganas = ""
                spaces_to_remove = 0
                chars_to_skip = 0
                for char in segment["text"]:
                    if mapping_index >= len(kanji_list) or mapping_index >= len(furigana_list):
                        break
                    if chars_to_skip == 0 and 0x4E00 <= ord(char) <= 0x9FBF and char in kanji_list[mapping_index]:
                        line_furiganas += furigana_list[mapping_index]
                        chars_to_skip = len(kanji_list[mapping_index]) - 1
                        spaces_to_remove += len(furigana_list[mapping_index]) - 2

                        if spaces_to_remove < 0:
                            line_furiganas += " " * (spaces_between_kana * abs(spaces_to_remove))
                            spaces_to_remove = 0

                        mapping_index += 1
                    else:
                        if chars_to_skip > 0:
                            chars_to_skip -= 1

                        spaces_to_add = 2 - spaces_to_remove
                        if spaces_to_add > 0:
                            line_furiganas += " " * (spaces_between_kana * spaces_to_add)
                            if spaces_to_remove > 0:
                                spaces_to_remove = 0
                        elif spaces_to_remove >= 2:
                            spaces_to_remove -= 2

                line_furigana_texts.append(line_furiganas)

            for index, line_furigana in enumerate(line_furigana_texts):
                position = base_position if index % 2 == 0 else bottom_position
                available_width = video_size[0] - position[0] - 4
                fitted_size, _ = fit_furigana_text(
                    line_furigana,
                    font,
                    font_size // 2,
                    available_width,
                )
                current_size = furigana_font_sizes.get(line_furigana)
                furigana_font_sizes[line_furigana] = (
                    fitted_size
                    if current_size is None
                    else min(current_size, fitted_size)
                )

            for index, line_furigana in enumerate(line_furigana_texts):
                fitted_font = ImageFont.truetype(
                    font, furigana_font_sizes[line_furigana]
                )
                furigana_width = fitted_font.getlength(line_furigana)
                extend_line_progression(
                    line_progressions[index], furigana_width
                )

        promotion_times = [line_progressions[0]["start"]]
        promotion_times.extend(
            line_promotion_time(line) for line in line_progressions[1:]
        )

        line_display_intervals = []
        for index in range(len(segments)):
            display_start = (
                promotion_times[0]
                if index < 2
                else promotion_times[index - 1]
            )
            display_end = (
                promotion_times[index + 1]
                if index + 1 < len(segments)
                else audio_duration
            )
            line_display_intervals.append((display_start, display_end))

        # Create translated subtitles
        translated_subtitles = None
        if doTranslation:
            translated_subs_generator = lambda txt: TextClip(text=txt, font=font_translated, font_size=font_size_translated, color=("white" if txt == "[pause]" else "#263244"), stroke_width=0, text_align='left', method='label')
            translated_subtitles = SubtitlesClip(translatedSubs, make_textclip=translated_subs_generator).with_position(("center", "top"))

        clips = []
        for index, segment in enumerate(segments):
            position = base_position if index % 2 == 0 else bottom_position
            clips.extend(create_progressive_text_clips(
                segment["text"],
                font,
                font_size,
                font_height,
                video_size[0],
                position,
                line_progressions[index],
                line_display_intervals[index],
                stroke_width=2,
            ))
            if has_furigana and line_furigana_texts[index]:
                furigana_font_size = furigana_font_sizes[line_furigana_texts[index]]
                clips.extend(create_progressive_text_clips(
                    line_furigana_texts[index],
                    font,
                    furigana_font_size,
                    furigana_height,
                    video_size[0],
                    (position[0], position[1] - furigana_height),
                    line_progressions[index],
                    line_display_intervals[index],
                    stroke_width=1,
                ))

        if translated_subtitles is not None:
            clips.append(translated_subtitles)

        background_path = select_emotion_background_video(lyrics_for_emotion)
        if background_path is None:
            clips.insert(
                0,
                ColorClip(video_size, color=(255, 255, 255)).with_duration(
                    audio_duration
                ),
            )
        else:
            background_video_source = VideoFileClip(
                str(background_path),
                audio=False,
            )
            background_clip = create_emotion_background_clip(
                background_video_source,
                audio_duration,
                video_size,
            )
            clips.insert(
                0,
                ColorClip(video_size, color=(255, 255, 255))
                .with_duration(audio_duration)
                .with_opacity(0.35),
            )
            clips.insert(0, background_clip)

        final_video = (
            CompositeVideoClip(clips, size=video_size)
            .with_duration(audio_duration)
            .with_audio(audio)
        )

        # Save the final video
        video_filename = f"{base_filename}.mp4"
        video_filepath = os.path.join(output_folder, video_filename)
        public_video_filepath = os.path.join(public_folder, video_filepath)
        with tempfile.NamedTemporaryFile(suffix=".m4a", delete=False) as temp_audio:
            temp_audio_filepath = temp_audio.name
        progress_logger = (
            _RenderProgressLogger(progress_callback)
            if progress_callback is not None
            else "bar"
        )
        final_video.write_videofile(
            public_video_filepath,
            fps=fps,
            codec='libx264',
            audio_codec='aac',
            preset='veryfast',
            temp_audiofile=temp_audio_filepath,
            remove_temp=False,
            logger=progress_logger,
        )

        video_end = time.time()

        return {
            'video': video_filepath,
            'render_time': video_end - video_start
        }
    finally:
        try:
            if final_video is not None:
                final_video.close()
        finally:
            try:
                if audio is not None:
                    audio.close()
            finally:
                try:
                    if background_video_source is not None:
                        background_video_source.close()
                finally:
                    if temp_audio_filepath and os.path.exists(temp_audio_filepath):
                        os.remove(temp_audio_filepath)
