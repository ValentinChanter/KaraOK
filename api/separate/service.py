import os
import sys
import time
from contextlib import ExitStack
from typing import Callable

from audio_separator.separator import Separator
from moviepy import AudioFileClip
from api.model_runtime import MODEL_INFERENCE_LOCK
from api.progress import track_tqdm_progress

from .config import tmp_folder, upload_folder

_separator = None


def _get_separator(model_filename):
    global _separator
    if _separator is None:
        _separator = Separator(
            output_dir=tmp_folder,
            output_format="wav"
        )
    _separator.load_model(model_filename=model_filename)
    return _separator

def separate_audio(
    filename,
    model_filename,
    progress_callback: Callable[[int], None] | None = None,
):
    base_filename = os.path.splitext(filename)[0]
    filename = os.path.join(upload_folder, filename)
    audio_start = time.time()
    with MODEL_INFERENCE_LOCK:
        active_separator = _get_separator(model_filename)
        if progress_callback is None:
            output_paths = active_separator.separate(filename)
        else:
            architecture_modules = [
                module
                for name, module in tuple(sys.modules.items())
                if name.startswith(
                    "audio_separator.separator.architectures."
                )
                and hasattr(module, "tqdm")
            ]
            with ExitStack() as progress_stack:
                for module in architecture_modules:
                    progress_stack.enter_context(
                        track_tqdm_progress(module, progress_callback)
                    )
                output_paths = active_separator.separate(filename)

    output_filenames = [os.path.basename(path) for path in output_paths]
    stem_filenames = {}
    for stem_name in ('Vocals', 'Instrumental'):
        matching_filenames = [
            output_filename
            for output_filename in output_filenames
            if f'({stem_name})'.casefold() in output_filename.casefold()
        ]
        if len(matching_filenames) != 1:
            raise RuntimeError(
                f'Audio separation did not produce exactly one {stem_name} '
                f'stem. Returned outputs: {output_filenames}'
            )
        stem_filenames[stem_name] = matching_filenames[0]

    vocals_filename = stem_filenames['Vocals']
    vocals_filepath = os.path.join(tmp_folder, vocals_filename)
    inst_filename = stem_filenames['Instrumental']
    inst_filepath = os.path.join(tmp_folder, inst_filename)

    missing_stems = [
        stem_name
        for stem_name, filepath in (
            ('Vocals', vocals_filepath),
            ('Instrumental', inst_filepath),
        )
        if not os.path.isfile(filepath)
    ]
    if missing_stems:
        raise RuntimeError(
            'Audio separation failed; missing output file(s) for: '
            + ', '.join(missing_stems)
        )

    audio_time = time.time() - audio_start
    with AudioFileClip(inst_filepath) as separated_audio:
        audio_duration = separated_audio.duration

    return {
        'base_filename': base_filename,
        'vocals_filename': vocals_filename,
        'inst_filename': inst_filename,
        'separation_time': audio_time,
        'audio_duration': audio_duration
    }
