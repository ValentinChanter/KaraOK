# Emotion background videos

Put local video clips directly in one of these folders. Supported formats are
MP4, MOV, MKV, AVI, M4V, and WebM. Background files are ignored by Git.

| Folder | Look for footage that feels... |
| --- | --- |
| `joy` | cheerful, playful, celebratory, or uplifting |
| `sadness` | lonely, sorrowful, rainy, or reflective |
| `anger` | tense, intense, rebellious, or confrontational |
| `fear` | eerie, anxious, suspenseful, or unsettling |
| `calm` | peaceful, gentle, quiet, or meditative |
| `romance` | loving, intimate, affectionate, or longing |
| `nostalgia` | wistful, memory-filled, vintage, or bittersweet |

The renderer uses a fast local keyword heuristic over the original
transcription; it does not send lyrics to an external service. It selects among
categories that contain supported videos. If no emotion keyword matches, it
prefers `calm`, then chooses a populated category at random. One video is
selected at random, and a random section is used when it is long enough. Short
clips are looped to cover the song. If no supported videos are present, the
video keeps its white background. A light white overlay keeps the lyrics
readable over moving footage.
