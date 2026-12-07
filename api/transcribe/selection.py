import re
import unicodedata


def _repetition_tokens(text, language):
    if language == 'ja':
        try:
            import nagisa
        except ImportError as error:
            raise RuntimeError(
                'Japanese transcription checks require nagisa. Install the '
                'project requirements before processing.'
            ) from error
        tokens = nagisa.tagging(text).words
    else:
        tokens = re.findall(r'\w+', text.casefold(), flags=re.UNICODE)

    return [
        ''.join(
            character
            for character in token.casefold()
            if not unicodedata.category(character).startswith('P')
        )
        for token in tokens
        if any(character.isalnum() for character in token)
    ]

def is_plausible_transcription(text, language):
    if not text or not text.strip():
        return False

    tokens = _repetition_tokens(text, language)
    if not tokens:
        return False

    for width in range(1, min(6, len(tokens) // 5) + 1):
        for start in range(len(tokens) - width * 4):
            phrase = tokens[start:start + width]
            if all(
                tokens[start + offset * width:start + (offset + 1) * width]
                == phrase
                for offset in range(1, 5)
            ):
                return False
    return True

def _choose_transcription(candidates):
    for candidate in candidates:
        if is_plausible_transcription(
            candidate['text'],
            candidate.get('language'),
        ):
            return candidate

    raise ValueError(
        'All transcription passes returned empty or excessively repeated '
        'text. Try a different audio-separation model or transcription pass.'
    )
