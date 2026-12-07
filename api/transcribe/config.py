import os

output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
QWEN_ASR_MODEL = 'Qwen/Qwen3-ASR-1.7B'
QWEN_ALIGNER_MODEL = 'Qwen/Qwen3-ForcedAligner-0.6B'
KOTOBA_ASR_MODEL = 'kotoba-tech/kotoba-whisper-v2.0'
TRANSCRIPTION_MODE_PROVIDERS = {
    'qwen': ('qwen',),
    'whisper': ('whisper',),
    'kotoba': ('kotoba',),
    'qwen_whisper': ('qwen', 'whisper'),
    'qwen_whisper_kotoba': ('qwen', 'whisper', 'kotoba'),
}
_LEGACY_PASS_MODES = {
    1: 'qwen',
    2: 'qwen_whisper',
    3: 'qwen_whisper_kotoba',
}
ALIGNER_LANGUAGES = {
    'zh': 'Chinese',
    'en': 'English',
    'yue': 'Cantonese',
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'ja': 'Japanese',
    'ko': 'Korean',
    'pt': 'Portuguese',
    'ru': 'Russian',
    'es': 'Spanish',
}
LANGUAGE_CODES = {
    language.casefold(): code for code, language in ALIGNER_LANGUAGES.items()
}


def resolve_transcription_mode(mode=None, passes: int | str = '1'):
    if mode:
        if mode not in TRANSCRIPTION_MODE_PROVIDERS:
            raise ValueError('Select a supported transcription mode.')
        return mode

    try:
        pass_count = int(passes)
    except (TypeError, ValueError) as error:
        raise ValueError(
            'Transcription passes must be 1, 2, or 3.'
        ) from error
    try:
        return _LEGACY_PASS_MODES[pass_count]
    except KeyError as error:
        raise ValueError(
            'Transcription passes must be 1, 2, or 3.'
        ) from error


def _normalise_language(language):
    normalized = str(language or '').strip().casefold()
    if normalized in ALIGNER_LANGUAGES:
        return normalized
    return LANGUAGE_CODES.get(normalized)


def _language_from_transcript(language, text):
    normalized = _normalise_language(language)
    if normalized == 'ja':
        return normalized

    japanese_kana_count = sum(
        '\u3040' <= character <= '\u309f'
        or '\u30a0' <= character <= '\u30ff'
        or '\u31f0' <= character <= '\u31ff'
        or '\uff66' <= character <= '\uff9d'
        for character in text
    )
    letter_count = sum(character.isalpha() for character in text)
    if (
        japanese_kana_count >= 2
        and japanese_kana_count / max(letter_count, 1) >= 0.2
    ):
        return 'ja'
    return normalized
