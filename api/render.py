import json
import os
import time
from flask import request, jsonify, Blueprint
from flask_cors import CORS

import numpy as np
import pykakasi
from moviepy.editor import TextClip, CompositeVideoClip, AudioFileClip, ColorClip, ImageSequenceClip
from moviepy.video.tools.subtitles import SubtitlesClip
from sudachipy import Dictionary

from googletrans import Translator

import unicodedata

render = Blueprint("render", __name__)
CORS(render)  # Enable CORS for cross-origin requests from the Next.js front end
output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
public_folder = 'public/'

JAPANESE_PAUSE_GAP_SECONDS = 0.6
DEFAULT_JAPANESE_LINE_CHARACTERS = 12
_sudachi_tokenizer = None

# Function to split big sentences in latin languages
def split_text(segments, lang):
    new_segments = []
    i = 0
    for segment in segments:
        curr_words = [segment["words"][0]]
        word_count = 0
        j = 0
        for word in segment["words"][1:]:
            first_char = word["text"][0]
            word_count += 1
            j += 1
            if (lang != "en" and first_char.isupper() or lang == "en" and first_char.isupper() and first_char != "I") or (word_count > 4 and len(segment["words"][j:]) > 2):
                new_segments.append({
                    "id": i,
                    "seek": segment["seek"],
                    "start": curr_words[0]["start"],
                    "end": curr_words[-1]["end"],
                    "text": " ".join([w["text"] for w in curr_words]),
                    "temperature": segment["temperature"],
                    "avg_logprob": segment["avg_logprob"],
                    "compression_ratio": segment["compression_ratio"],
                    "no_speech_prob": segment["no_speech_prob"],
                    "confidence": segment["confidence"],
                    "words": curr_words
                })
                curr_words = [word]
                word_count = 1
                i += 1
            else:
                curr_words.append(word)
        new_segments.append({
            "id": i,
            "seek": segment["seek"],
            "start": curr_words[0]["start"],
            "end": curr_words[-1]["end"],
            "text": " ".join([w["text"] for w in curr_words]),
            "temperature": segment["temperature"],
            "avg_logprob": segment["avg_logprob"],
            "compression_ratio": segment["compression_ratio"],
            "no_speech_prob": segment["no_speech_prob"],
            "confidence": segment["confidence"],
            "words": curr_words
        })

    return new_segments

def split_text_ja(segments, font_metrics=None, max_line_width=None):
    line_limit = (
        max_line_width
        if font_metrics and max_line_width
        else DEFAULT_JAPANESE_LINE_CHARACTERS
    )

    def text_width(text):
        return font_metrics.getlength(text) if font_metrics else len(text)

    def split_word_parts(word, parts):
        if len(parts) == 1:
            return [word]
        duration = word["end"] - word["start"]
        text_length = len(word["text"])
        offset = 0
        split_words = []
        for part in parts:
            part_end = offset + len(part)
            split_words.append({
                **word,
                "text": part,
                "start": word["start"] + duration * offset / text_length,
                "end": word["start"] + duration * part_end / text_length,
            })
            offset = part_end
        return split_words

    def split_word(word):
        parts = []
        part = ""
        for char in word["text"]:
            if part and text_width(part + char) > line_limit:
                parts.append(part)
                part = ""
            part += char
        if part:
            parts.append(part)
        return split_word_parts(word, parts)

    new_segments = []
    segment_id = 0
    for segment in segments:
        lines = []
        current_words = []
        current_text = ""

        for original_word in segment["words"]:
            for word in split_word(original_word):
                word_text = word["text"]
                if not current_words:
                    current_words = [word]
                    current_text = word_text
                    continue

                candidate_text = current_text + word_text
                if text_width(candidate_text) <= line_limit:
                    current_words.append(word)
                    current_text = candidate_text
                    continue

                if word_text.startswith(("っ", "ッ")):
                    split_at = len(current_words)
                    for candidate_start in range(len(current_words) - 1, -1, -1):
                        suffix_text = "".join(
                            item["text"] for item in current_words[candidate_start:]
                        )
                        if text_width(suffix_text + word_text) <= line_limit:
                            split_at = candidate_start
                        else:
                            break

                    if split_at < len(current_words):
                        lines.append(current_words[:split_at])
                        current_words = current_words[split_at:] + [word]
                        current_text = "".join(item["text"] for item in current_words)
                        continue

                    last_word = current_words[-1]
                    last_text = last_word["text"]
                    for split_index in range(len(last_text) - 1, 0, -1):
                        head, tail = last_text[:split_index], last_text[split_index:]
                        if text_width(tail + word_text) <= line_limit:
                            head_word, tail_word = split_word_parts(last_word, [head, tail])
                            lines.append(current_words[:-1] + [head_word])
                            current_words = [tail_word, word]
                            current_text = tail + word_text
                            break
                    else:
                        lines.append(current_words)
                        current_words = [word]
                        current_text = word_text
                    continue

                lines.append(current_words)
                current_words = [word]
                current_text = word_text

        if current_words:
            lines.append(current_words)

        for words in lines:
            new_segments.append({
                **segment,
                "id": segment_id,
                "start": words[0]["start"],
                "end": words[-1]["end"],
                "text": "".join(word["text"] for word in words),
                "words": words,
            })
            segment_id += 1

    return new_segments

def split_text_spaces_1_ja(segments):
    new_segments = []
    segment_id = 0
    for segment in segments:
        current_words = []
        previous_end = None

        def append_segment():
            nonlocal segment_id, current_words
            if not current_words:
                return
            new_segments.append({
                **segment,
                "id": segment_id,
                "start": current_words[0]["start"],
                "end": current_words[-1]["end"],
                "text": "".join(word["text"] for word in current_words),
                "words": current_words,
            })
            segment_id += 1
            current_words = []

        for word in segment["words"]:
            raw_text = word["text"]
            parts = raw_text.split()
            has_space = raw_text != raw_text.strip() or len(parts) > 1
            has_pause = (
                current_words
                and previous_end is not None
                and word["start"] - previous_end >= JAPANESE_PAUSE_GAP_SECONDS
            )
            if has_space or has_pause:
                append_segment()

            if not parts:
                previous_end = word["end"]
                continue

            duration = word["end"] - word["start"]
            text_length = sum(len(part) for part in parts)
            offset = 0
            for part in parts:
                if current_words and len(parts) > 1:
                    append_segment()
                part_end = offset + len(part)
                current_words.append({
                    **word,
                    "text": part,
                    "start": word["start"] + duration * offset / text_length,
                    "end": word["start"] + duration * part_end / text_length,
                })
                offset = part_end
                if part.endswith(("。", "！", "？", "!", "?")):
                    append_segment()
            previous_end = word["end"]

        append_segment()
    return new_segments

def remove_spaces_ja(segments):
    new_segments = []
    
    for segment in segments:
        words = [
            {**word, "text": "".join(word["text"].split())}
            for word in segment["words"]
        ]
        words = [word for word in words if word["text"]]
        if not words:
            continue
        new_segments.append({
            **segment,
            "start": words[0]["start"],
            "end": words[-1]["end"],
            "text": "".join(word["text"] for word in words),
            "words": words,
        })
    
    return new_segments

def get_sudachi_tokenizer():
    global _sudachi_tokenizer
    if _sudachi_tokenizer is None:
        _sudachi_tokenizer = Dictionary(dict='core').create()
    return _sudachi_tokenizer


# Function to create 2 lists, one with the kanji and one with the furigana. They're matched by index.
def get_furigana_mapping(text):
    tokenizer = get_sudachi_tokenizer()

    kanji_list = []
    furigana_list = []
    for token in tokenizer.tokenize(text):
        orig = token.surface()
        reading = ''.join(
            chr(ord(char) - 0x60)
            if '\u30a1' <= char <= '\u30f6'
            else char
            for char in token.reading_form()
        )
        if not reading or reading == '*' or not any(
            '\u4e00' <= char <= '\u9fff' for char in orig
        ):
            continue

        prefix = 0
        while (
            prefix < len(orig)
            and prefix < len(reading)
            and orig[prefix] == reading[prefix]
            and '\u3040' <= orig[prefix] <= '\u309f'
        ):
            prefix += 1

        suffix = 0
        while (
            suffix < len(orig) - prefix
            and suffix < len(reading) - prefix
            and orig[-suffix - 1] == reading[-suffix - 1]
            and '\u3040' <= orig[-suffix - 1] <= '\u309f'
        ):
            suffix += 1

        kanji_text = orig[prefix:len(orig) - suffix if suffix else len(orig)]
        furigana = reading[prefix:len(reading) - suffix if suffix else len(reading)]
        if kanji_text and furigana:
            kanji_list.append(kanji_text)
            furigana_list.append(furigana)

    return [kanji_list, furigana_list]


def convert_japanese_segments_to_romaji(segments):
    tokenizer = get_sudachi_tokenizer()
    kakasi = pykakasi.kakasi()

    for segment in segments:
        source_characters = []
        for word in segment["words"]:
            word_text = word["text"]
            duration = word["end"] - word["start"]
            for index, character in enumerate(word_text):
                source_characters.append({
                    "text": character,
                    "start": word["start"] + duration * index / len(word_text),
                    "end": word["start"] + duration * (index + 1) / len(word_text),
                    "confidence": word.get("confidence"),
                })

        source_text = "".join(character["text"] for character in source_characters)
        if source_text != segment["text"]:
            raise ValueError("Japanese word timings do not match the segment text.")

        character_index = 0
        token_data = []
        readings = []
        total_romaji_weight = 0
        for token in tokenizer.tokenize(source_text):
            surface = token.surface()
            token_characters = source_characters[
                character_index:character_index + len(surface)
            ]
            if "".join(character["text"] for character in token_characters) != surface:
                raise ValueError("Sudachi token boundaries do not match the segment text.")
            character_index += len(surface)

            reading = token.reading_form()
            if not reading or reading == "*":
                reading = surface
            token_romaji = "".join(
                item["hepburn"] for item in kakasi.convert(reading)
            )
            weight = max(len(token_romaji), 1)
            total_romaji_weight += weight
            readings.append(reading)
            token_data.append({
                "characters": token_characters,
                "weight": weight,
                "source_length": len(surface),
            })

        if character_index != len(source_characters):
            raise ValueError("Sudachi did not consume all segment characters.")

        romaji_text = "".join(
            item["hepburn"]
            for item in kakasi.convert("".join(readings))
        )
        romaji_words = []
        character_index = 0
        cumulative_weight = 0
        for index, token in enumerate(token_data):
            cumulative_weight += token["weight"]
            end_index = (
                len(romaji_text)
                if index == len(token_data) - 1
                else round(
                    len(romaji_text) * cumulative_weight / total_romaji_weight
                )
            )
            token_romaji = romaji_text[character_index:end_index]
            character_index = end_index
            token_characters = token["characters"]
            if not token_romaji or not token_characters:
                continue

            romaji_word = {
                "start": token_characters[0]["start"],
                "end": token_characters[-1]["end"],
                "text": token_romaji,
                "source_length": token["source_length"],
            }
            if token_characters[0]["confidence"] is not None:
                romaji_word["confidence"] = token_characters[0]["confidence"]
            romaji_words.append(romaji_word)

        segment["text"] = romaji_text
        segment["words"] = romaji_words


def split_romaji_segments(segments):
    line_limit = DEFAULT_JAPANESE_LINE_CHARACTERS
    new_segments = []
    segment_id = 0

    for segment in segments:
        current_words = []
        current_source_length = 0

        def append_segment():
            nonlocal segment_id, current_words, current_source_length
            if not current_words:
                return
            new_segments.append({
                **segment,
                "id": segment_id,
                "start": current_words[0]["start"],
                "end": current_words[-1]["end"],
                "text": "".join(word["text"] for word in current_words),
                "words": current_words,
            })
            segment_id += 1
            current_words = []
            current_source_length = 0

        for word in segment["words"]:
            source_length = word["source_length"]
            if (
                current_words
                and current_source_length + source_length > line_limit
            ):
                append_segment()
            current_words.append(word)
            current_source_length += source_length

        append_segment()

    return new_segments


def build_line_progression(segment, font_metrics, is_latin):
    word_progressions = []
    current_x = 0
    words = segment["words"]
    for index, word in enumerate(words):
        word_width = font_metrics.getlength(word["text"])
        if is_latin and index < len(words) - 1:
            word_width += font_metrics.getlength(" ")
        next_x = current_x + word_width
        word_progressions.append({
            "start": word["start"],
            "end": word["end"],
            "old_x": current_x,
            "new_x": next_x,
        })
        current_x = next_x

    return {
        "start": segment["start"],
        "end": segment["end"],
        "width": current_x,
        "words": word_progressions,
    }

def line_progress_at_time(line, current_time):
    progress = 0
    for word in line["words"]:
        if current_time < word["start"]:
            break
        if word["start"] <= current_time < word["end"]:
            word_duration = word["end"] - word["start"]
            if word_duration <= 0:
                return word["old_x"]
            progress = np.interp(
                current_time,
                [word["start"], word["end"]],
                [word["old_x"], word["new_x"]],
            )
            break
        progress = word["new_x"]
    return progress

def line_promotion_time(line, fraction=1 / 3):
    target_x = line["width"] * fraction
    for word in line["words"]:
        if word["new_x"] >= target_x:
            word_width = word["new_x"] - word["old_x"]
            word_duration = word["end"] - word["start"]
            if word_width <= 0 or word_duration <= 0:
                return word["end"]
            word_fraction = (target_x - word["old_x"]) / word_width
            return word["start"] + word_duration * word_fraction
    return line["end"]

def fit_furigana_text(text, font_path, preferred_size, max_width):
    font_size = preferred_size
    while font_size > 1:
        width = ImageFont.truetype(font_path, font_size).getlength(text)
        if width <= max_width:
            return font_size, width
        font_size -= 1
    return font_size, ImageFont.truetype(font_path, font_size).getlength(text)

def extend_line_progression(line, target_width):
    extra_width = target_width - line["width"]
    if extra_width > 0 and line["words"]:
        line["words"][-1]["new_x"] += extra_width
        line["width"] = target_width

def create_progress_mask(glyph_mask, line, display_start, display_duration):
    def make_frame(current_time):
        progress = line_progress_at_time(line, display_start + current_time)
        visible_width = max(0, min(glyph_mask.shape[1], int(progress)))
        mask = np.zeros_like(glyph_mask)
        mask[:, :visible_width] = glyph_mask[:, :visible_width]
        return mask

    return VideoClip(
        frame_function=make_frame,
        is_mask=True,
        duration=display_duration,
    )


def create_progressive_text_clips(
    text,
    font,
    font_size,
    font_height,
    video_width,
    position,
    line,
    display_interval,
    stroke_width,
):
    display_start, display_end = display_interval
    if not text or display_end <= display_start:
        return []

    x, y = position
    clip_size = (video_width - x, font_height)
    duration = display_end - display_start
    text_options = {
        "text": text,
        "font": font,
        "font_size": font_size,
        "size": clip_size,
        "text_align": "left",
        "horizontal_align": "left",
        "method": "caption",
    }

    shadow = TextClip(
        **text_options,
        color="#172033",
        stroke_width=0,
    ).with_opacity(0.12).with_position((x + 1, y + 2))
    shadow = shadow.with_start(display_start).with_end(display_end)

    base = TextClip(
        **text_options,
        color="#263244",
        stroke_color="#263244",
        stroke_width=stroke_width,
    ).with_position(position)
    base = base.with_start(display_start).with_end(display_end)

    active = TextClip(
        **text_options,
        color="#2F66E9",
        stroke_width=0,
    )
    progress_mask = create_progress_mask(
        active.mask.get_frame(0),
        line,
        display_start,
        duration,
    )
    active = active.with_mask(progress_mask).with_position(position)
    active = active.with_start(display_start).with_end(display_end)

    return [shadow, base, active]

class EmptyTranscriptionError(ValueError):
    pass


def render_video(alphabet, translation_lang, base_filename, inst_filename, transcription_filename):
    inst_filepath = os.path.join(tmp_folder, inst_filename)

    transcription_filename = request.form.get('transcription')
    transcription_filepath = os.path.join(tmp_folder, transcription_filename)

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

        audio = AudioFileClip(inst_filepath)
        audio_duration = audio.duration

        fps = 24
        video_size = (1280, 720)

        lang = transcription_result["language"]
        is_latin = lang == "en" or lang == "es" or lang == "fr" or lang == "de" or lang == "it" or lang == "pt"

        # Font name (monospace)
        font = 'Consolas'
        font_translated = 'Meiryo-&-Meiryo-Italic-&-Meiryo-UI-&-Meiryo-UI-Italic'
        if lang == "ja" and alphabet == "kanjitokana":
            font = 'Meiryo-&-Meiryo-Italic-&-Meiryo-UI-&-Meiryo-UI-Italic'
        font_size = 60 if lang == "ja" and alphabet == "kanjitokana" else 50
        font_size_translated = 40
        char_font_size = font_size if lang == "ja" and alphabet == "kanjitokana" else font_size * 34 / 60
        font_height = 80
        spaces_between_kana = 3

        left_margin = 100
        base_position = (left_margin, video_size[1] // 2)
        kanji_list = []
        furigana_list = []

        segments = transcription_result['segments']

        if lang == "ja":
            segments = split_text_spaces_1_ja(segments)
            segments = remove_spaces_ja(segments)
            if alphabet == "romaji":
                convert_japanese_segments_to_romaji(segments)
                segments = split_romaji_segments(segments)
            else:
                line_font_metrics = font_metrics if alphabet == "kanjitokana" else None
                line_width = video_size[0] - bottom_position[0] - 4 if line_font_metrics else None
                segments = split_text_ja(segments, line_font_metrics, line_width)

            if alphabet == "kanjitokana":
                kanji_list, furigana_list = get_furigana_mapping(transcription_result["text"])
            if alphabet == "romaji":
                kks = pykakasi.kakasi()
                for segment in segments:
                    result = kks.convert(segment["text"])
                    text_list = [item["hepburn"] for item in result]
                    tr_text_without_spaces = "".join(text_list)

                    acc_text = []
                    acc_start = 0
                    words = []
                    for i, w in enumerate(segment["words"]):
                        curr_word = ""
                        for j, c in enumerate(w["text"]):
                            acc_res = kks.convert("".join(acc_text) + c)
                            curr_res = kks.convert(c)
                            acc_romaji = acc_res[0]["hepburn"]
                            curr_romaji = curr_res[0]["hepburn"]

                            already_appended = False

                            if tr_text_without_spaces.startswith(acc_romaji):
                                tr_text_without_spaces = tr_text_without_spaces[len(acc_romaji):]

                                if len(acc_text) > 0:
                                    if 0x4E00 <= ord(c) <= 0x9FBF: # If word with multiple kanjis
                                        words.append({
                                            "start": acc_start,
                                            "end": w["end"],
                                            "text": acc_romaji,
                                            "confidence": w["confidence"],
                                        })

                                        already_appended = True
                                    else:
                                        words.append({
                                            "start": acc_start,
                                            "end": w["start"],
                                            "text": acc_romaji.split(curr_romaji)[0],
                                            "confidence": w["confidence"],
                                        })

                                    acc_text = []
                                
                                if j == len(w["text"]) - 1 and not already_appended: # If last character of word and not already appended
                                    words.append({
                                        "start": w["start"],
                                        "end": w["end"],
                                        "text": curr_word + curr_romaji,
                                        "confidence": w["confidence"],
                                    })

                                else:
                                    curr_word += curr_romaji

                                acc_text = []
                            else:
                                if len(acc_text) == 0:
                                    acc_start = w["start"]
                                acc_text.append(c)

                    segment["text"] = "".join(text_list)
                    segment["words"] = words

                    # Using this method, single kanji read differently when paired with another kanji will be read differently.
                    # Fix this by creat""ing a romaji mapping through furigana mapping and converting furigana to romaji (can limit it to words that are more than 2 kanji long)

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

            subs.append(((start, corrected_end), text))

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
            translated_subs_generator = lambda txt: TextClip(txt, font=font_translated, fontsize=font_size_translated, color='white', stroke_color=('white' if txt == "[pause]" else 'black'), stroke_width=1.5, align='West', method='label', bg_color='white')
            translated_subtitles = SubtitlesClip(translatedSubs, translated_subs_generator).set_position(("center", "top"))

        white_background = ColorClip(video_size, color=(255, 255, 255)).with_duration(audio_duration)
        clips = [white_background]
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

        if translated_subtitles != None:
            clips.append(translated_subtitles)
            
        final_video = CompositeVideoClip(clips, size=video_size).set_duration(audio_duration).set_audio(audio)

        # Save the final video
        video_filename = f"{base_filename}.mp4"
        video_filepath = os.path.join(output_folder, video_filename)
        public_video_filepath = os.path.join(public_folder, video_filepath)
        final_video.write_videofile(public_video_filepath, fps=fps, codec='libx264', audio_codec='aac', preset='veryfast')

        video_end = time.time()

        return jsonify({
            'video': video_filepath,
            'render_time': video_end - video_start
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500