import importlib

import torch
import whisper_timestamped as whisper
from api.progress import track_tqdm_progress

from .config import KOTOBA_ASR_MODEL, QWEN_ASR_MODEL, _normalise_language

__all__ = [
    '_release_cuda_memory',
    '_torch_model_options',
    '_transcribe_with_kotoba',
    '_transcribe_with_qwen',
    '_transcribe_with_whisper',
]


def _torch_model_options():
    if not torch.cuda.is_available():
        return {'dtype': torch.float32, 'device_map': 'cpu'}
    dtype = (
        torch.bfloat16
        if torch.cuda.is_bf16_supported()
        else torch.float16
    )
    return {'dtype': dtype, 'device_map': 'cuda:0'}

def _release_cuda_memory():
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

def _transcribe_with_qwen(vocals_filepath, progress_callback=None):
    try:
        from qwen_asr import Qwen3ASRModel
    except ImportError as error:
        raise RuntimeError(
            'Qwen transcription requires qwen-asr. Install the project '
            'requirements before processing.'
        ) from error

    model = Qwen3ASRModel.from_pretrained(
        QWEN_ASR_MODEL,
        **_torch_model_options(),
        max_new_tokens=4096,
    )
    try:
        generation_config = getattr(
            getattr(getattr(model, 'model', None), 'thinker', None),
            'generation_config',
            None,
        )
        if (
            generation_config is not None
            and generation_config.do_sample is False
        ):
            generation_config.temperature = 1.0

        result = model.transcribe(
            audio=vocals_filepath,
            language=None,
            return_time_stamps=False,
        )[0]
        candidate = {
            'provider': 'qwen',
            'text': (result.text or '').strip(),
            'language': _normalise_language(result.language),
        }
        if progress_callback is not None:
            progress_callback(100)
        return candidate
    finally:
        del model
        _release_cuda_memory()

def _transcribe_with_whisper(vocals_filepath, progress_callback=None):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = whisper.load_model("large-v3", device=device)
    try:
        audio = whisper.load_audio(vocals_filepath)
        whisper_transcribe = importlib.import_module("whisper.transcribe")
        with track_tqdm_progress(
            whisper_transcribe,
            progress_callback or (lambda _: None),
            nested=True,
        ):
            result = whisper.transcribe_timestamped(model, audio)
        return {
            'provider': 'whisper',
            'text': (result.get('text') or '').strip(),
            'language': _normalise_language(result.get('language')),
        }
    finally:
        del model
        _release_cuda_memory()

def _transcribe_with_kotoba(vocals_filepath, progress_callback=None):
    try:
        from transformers import pipeline
    except ImportError as error:
        raise RuntimeError(
            'Kotoba-Whisper requires transformers. Install the project '
            'requirements before processing.'
        ) from error

    has_cuda = torch.cuda.is_available()
    model = pipeline(
        'automatic-speech-recognition',
        model=KOTOBA_ASR_MODEL,
        torch_dtype=(
            torch.bfloat16
            if has_cuda and torch.cuda.is_bf16_supported()
            else torch.float16
            if has_cuda
            else torch.float32
        ),
        device='cuda:0' if has_cuda else 'cpu',
        model_kwargs={'attn_implementation': 'sdpa'} if has_cuda else {},
    )
    try:
        result = model(
            {
                'array': whisper.load_audio(vocals_filepath),
                'sampling_rate': 16000,
            },
            generate_kwargs={
                'language': 'japanese',
                'task': 'transcribe',
            },
        )
        if isinstance(result, list):
            if len(result) != 1:
                raise ValueError(
                    'Kotoba transcription returned an unexpected number '
                    'of results.'
                )
            result = result[0]
        candidate = {
            'provider': 'kotoba',
            'text': (result.get('text') or '').strip(),
            'language': 'ja',
        }
        if progress_callback is not None:
            progress_callback(100)
        return candidate
    finally:
        del model
        _release_cuda_memory()
