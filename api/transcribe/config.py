import os

output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
QWEN_ASR_MODEL = 'Qwen/Qwen3-ASR-1.7B'
QWEN_ALIGNER_MODEL = 'Qwen/Qwen3-ForcedAligner-0.6B'
KOTOBA_ASR_MODEL = 'kotoba-tech/kotoba-whisper-v2.0'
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


def _normalise_language(language):
    normalized = str(language or '').strip().casefold()
    if normalized in ALIGNER_LANGUAGES:
        return normalized
    return LANGUAGE_CODES.get(normalized)
