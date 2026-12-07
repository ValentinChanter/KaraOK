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

def _repeated_phrase_width(tokens):
    for width in range(1, min(6, len(tokens) // 5) + 1):
        for start in range(len(tokens) - width * 4):
            phrase = tokens[start:start + width]
            if all(
                tokens[start + offset * width:start + (offset + 1) * width]
                == phrase
                for offset in range(1, 5)
            ):
                return width
    return None


def _transcription_rejection_reason(text, language):
    if not text or not text.strip():
        return 'empty output'

    tokens = _repetition_tokens(text, language)
    if not tokens:
        return 'no speech tokens'

    repeated_width = _repeated_phrase_width(tokens)
    if repeated_width is not None:
        return (
            f'repeats a {repeated_width}-token sequence at least five times'
        )
    return None


def is_plausible_transcription(text, language):
    return _transcription_rejection_reason(text, language) is None

def _choose_transcription(candidates):
    rejections = []
    for candidate in candidates:
        reason = _transcription_rejection_reason(
            candidate['text'],
            candidate.get('language'),
        )
        if reason is None:
            return candidate
        rejections.append(
            f"{candidate.get('provider', 'unknown')}: {reason}"
        )

    details = '; '.join(rejections) or 'no candidates were produced'
    raise ValueError(
        f'No plausible transcription was returned ({details}). '
        'Try a different transcription model or audio-separation model.'
    )
