import json
import os
import time
from typing import Callable

from moviepy import AudioFileClip
from api.model_runtime import MODEL_INFERENCE_LOCK

from .alignment import _align_transcription
from .config import (
    TRANSCRIPTION_MODE_PROVIDERS,
    _language_from_transcript,
    resolve_transcription_mode,
    tmp_folder,
)
from .providers import (
    _transcribe_with_kotoba,
    _transcribe_with_qwen,
    _transcribe_with_whisper,
)
from .selection import _choose_transcription, _transcription_rejection_reason


def transcribe_file(
    base_filename,
    vocals_filename,
    progress_callback: Callable[[int], None] | None = None,
    *,
    passes=1,
    mode=None,
    stage_callback: Callable[[str], None] | None = None,
    notice_callback: Callable[[str], None] | None = None,
):
    mode = resolve_transcription_mode(mode, passes)
    provider_names = TRANSCRIPTION_MODE_PROVIDERS[mode]
    passes = len(provider_names)

    vocals_filepath = os.path.join(tmp_folder, vocals_filename)
    transc_start = time.time()
    candidates = []
    available_providers = {
        'qwen': _transcribe_with_qwen,
        'whisper': _transcribe_with_whisper,
        'kotoba': _transcribe_with_kotoba,
    }
    providers = [
        (provider_name, available_providers[provider_name])
        for provider_name in provider_names
    ]

    with MODEL_INFERENCE_LOCK:
        for index, (provider_name, provider) in enumerate(
            providers,
            start=1,
        ):
            plausible_candidates = [
                candidate
                for candidate in candidates
                if _transcription_rejection_reason(
                    candidate.get('text', ''),
                    candidate.get('language'),
                ) is None
            ]
            if (
                provider_name == 'kotoba'
                and plausible_candidates
                and not any(
                    candidate.get('language') == 'ja'
                    for candidate in plausible_candidates
                )
            ):
                if notice_callback is not None:
                    notice_callback(
                        'Skipping Japanese-only Kotoba-Whisper because the '
                        'previous usable transcript is not Japanese.'
                    )
                progress_start = round((index - 1) * 70 / len(providers))
                progress_width = round(70 / len(providers))
                if progress_callback is not None:
                    progress_callback(min(70, progress_start + progress_width))
                continue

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
            candidate['language'] = _language_from_transcript(
                candidate.get('language'),
                candidate.get('text', ''),
            )
            candidates.append(candidate)
            provider_progress(100)
            rejection_reason = _transcription_rejection_reason(
                candidate.get('text', ''),
                candidate.get('language'),
            )
            if rejection_reason is not None and notice_callback is not None:
                next_provider = (
                    providers[index][0]
                    if index < len(providers)
                    else None
                )
                if next_provider is None:
                    notice_callback(
                        f'{provider_name.title()} returned {rejection_reason}; '
                        'no selected models remain.'
                    )
                else:
                    notice_callback(
                        f'{provider_name.title()} returned {rejection_reason}; '
                        f'trying {next_provider.title()} next.'
                    )

        selected = _choose_transcription(candidates)
        if notice_callback is not None:
            notice_callback('')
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
    transcription_result['transcription_mode'] = mode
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
