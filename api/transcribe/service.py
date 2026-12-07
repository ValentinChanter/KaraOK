import json
import os
import time
from typing import Callable

from moviepy import AudioFileClip
from api.model_runtime import MODEL_INFERENCE_LOCK

from .alignment import _align_transcription
from .config import tmp_folder
from .providers import (
    _transcribe_with_kotoba,
    _transcribe_with_qwen,
    _transcribe_with_whisper,
)
from .selection import _choose_transcription


def transcribe_file(
    base_filename,
    vocals_filename,
    progress_callback: Callable[[int], None] | None = None,
    *,
    passes=1,
    stage_callback: Callable[[str], None] | None = None,
):
    if passes not in (1, 2, 3):
        raise ValueError('Transcription passes must be 1, 2, or 3.')

    vocals_filepath = os.path.join(tmp_folder, vocals_filename)
    transc_start = time.time()
    candidates = []
    providers = [('qwen', _transcribe_with_qwen)]
    if passes >= 2:
        providers.append(('whisper', _transcribe_with_whisper))
    if passes >= 3:
        providers.append(('kotoba', _transcribe_with_kotoba))

    with MODEL_INFERENCE_LOCK:
        for index, (provider_name, provider) in enumerate(
            providers,
            start=1,
        ):
            progress_start = round((index - 1) * 70 / len(providers))
            progress_width = round(70 / len(providers))

            def provider_progress(value):
                if progress_callback is not None:
                    progress_callback(
                        min(
                            70,
                            progress_start
                            + round(progress_width * value / 100),
                        )
                    )

            if stage_callback is not None:
                stage_callback(
                    f'Transcribing vocals ({provider_name}, '
                    f'pass {index}/{passes})'
                )
            candidate = provider(vocals_filepath, provider_progress)
            if (
                provider_name == 'qwen'
                and passes == 3
                and candidate.get('language') != 'ja'
            ):
                raise ValueError(
                    'The Kotoba third pass supports Japanese audio only.'
                )
            candidates.append(candidate)
            provider_progress(100)

        selected = _choose_transcription(candidates)
        if stage_callback is not None:
            stage_callback('Aligning selected transcription')
        if progress_callback is not None:
            progress_callback(80)

        with AudioFileClip(vocals_filepath) as audio:
            transcription_result = _align_transcription(
                vocals_filepath,
                selected,
                audio.duration,
            )

    transcription_result['transcription_passes'] = passes
    transcription_filename = f"{base_filename}.json"
    transcription_path = os.path.join(tmp_folder, transcription_filename)
    with open(transcription_path, "w", encoding='utf-8') as f:
        json.dump(transcription_result, f, ensure_ascii=False)

    if progress_callback is not None:
        progress_callback(100)
    transc_time = time.time() - transc_start

    return {
        'transcription': transcription_filename,
        'transc_time': transc_time,
    }
