from .config import ALIGNER_LANGUAGES, QWEN_ALIGNER_MODEL
from .providers import _release_cuda_memory, _torch_model_options

__all__ = [
    '_align_transcription',
    '_language_name',
    '_tokenize_for_alignment',
]


def _language_name(language_code):
    try:
        return ALIGNER_LANGUAGES[language_code]
    except KeyError as error:
        raise ValueError(
            f'Qwen forced alignment does not support language '
            f'{language_code or "unknown"}.'
        ) from error

def _tokenize_for_alignment(text, language):
    if language == 'ja':
        try:
            import nagisa
        except ImportError as error:
            raise RuntimeError(
                'Japanese forced alignment requires nagisa. Install the '
                'project requirements before processing.'
            ) from error
        tokens = nagisa.tagging(text).words
    else:
        tokens = text.split()
    return [token for token in tokens if token.strip()]

def _align_transcription(vocals_filepath, candidate, audio_duration):
    language_code = candidate.get('language')
    language = _language_name(language_code)
    tokens = _tokenize_for_alignment(candidate['text'], language_code)
    if not tokens:
        raise ValueError('The selected transcription has no alignable words.')

    try:
        from qwen_asr import Qwen3ForcedAligner
    except ImportError as error:
        raise RuntimeError(
            'Qwen forced alignment requires qwen-asr. Install the project '
            'requirements before processing.'
        ) from error

    aligner = Qwen3ForcedAligner.from_pretrained(
        QWEN_ALIGNER_MODEL,
        **_torch_model_options(),
    )
    try:
        aligned = aligner.align(
            audio=vocals_filepath,
            text=' '.join(tokens),
            language=language,
        )[0]
    finally:
        del aligner
        _release_cuda_memory()

    words = []
    for item in aligned:
        text = item.text.strip()
        start = max(0.0, float(item.start_time))
        end = min(audio_duration, float(item.end_time))
        if text and start < audio_duration and end > start:
            words.append({
                'text': text,
                'start': start,
                'end': end,
            })
    if not words:
        raise ValueError(
            'Qwen forced alignment did not return usable timestamps.'
        )

    return {
        'text': ''.join(word['text'] for word in words),
        'segments': [{
            'seek': 0,
            'start': words[0]['start'],
            'end': words[-1]['end'],
            'text': ''.join(word['text'] for word in words),
            'temperature': 0,
            'avg_logprob': 0,
            'compression_ratio': 0,
            'no_speech_prob': 0,
            'confidence': None,
            'words': words,
        }],
        'language': language_code,
        'transcription_source': candidate['provider'],
    }
