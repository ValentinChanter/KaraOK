import numpy as np
from PIL import ImageFont
from moviepy import TextClip, VideoClip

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

def build_line_progression(segment, font_metrics, is_latin):
    word_progressions = []
    current_x = 0
    words = segment["words"]
    for index, word in enumerate(words):
        word_width = font_metrics.getlength(word["text"])
        if (
            index < len(words) - 1
            and word.get("space_after", is_latin)
        ):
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
