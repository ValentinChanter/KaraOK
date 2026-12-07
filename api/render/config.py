import os
from pathlib import Path

output_folder = 'output/'
tmp_folder = os.path.join(output_folder, 'tmp/')
public_folder = 'public/'

JAPANESE_PAUSE_GAP_SECONDS = 0.6
DEFAULT_JAPANESE_LINE_CHARACTERS = 12
EMOTIONS_FOLDER = Path(__file__).resolve().parents[2] / 'emotions'
EMOTION_KEYWORDS = {
    'joy': (
        'happy', 'happiness', 'joy', 'joyful', 'smile', 'laugh', 'laughter',
        'delight', 'cheerful', 'excited', '嬉しい', '楽し', '幸せ', '笑顔',
        '喜び', '歓喜', 'feliz', 'felicidad', 'alegría', 'alegria', 'joie',
        'heureux', 'heureuse', 'glücklich', 'freude', 'felice', 'gioia',
    ),
    'sadness': (
        'sad', 'sadness', 'cry', 'crying', 'tears', 'lonely', 'loneliness',
        'heartbreak', '悲し', '寂し', '涙', '泣', '孤独', '絶望', 'triste',
        'tristeza', 'llorar', 'lágrima', 'soledad', 'larmes', 'solitude',
        'pleurer', 'traurig', 'weinen', 'tränen', 'einsam',
        'tristezza', 'piangere', 'lacrime', 'solidão', 'chorar',
    ),
    'anger': (
        'anger', 'angry', 'hate', 'hatred', 'rage', 'furious', '怒り', '怒る',
        '憎', '恨', '嫌い', '許せない', 'rabia', 'odio', 'ira', 'colère',
        'haine', 'wut', 'hass', 'zorn', 'rabbia', 'raiva', 'ódio',
    ),
    'fear': (
        'fear', 'fearful', 'afraid', 'scared', 'worry', 'anxiety', 'anxious',
        '怖', '恐', '不安', '怯え', 'miedo', 'temor', 'ansiedad', 'peur',
        'crainte', 'anxiété', 'angst', 'furcht', 'ängstlich', 'paura',
        'timore', 'ansia', 'medo',
    ),
    'calm': (
        'calm', 'peace', 'peaceful', 'quiet', 'gentle', 'breathe', 'serene',
        '平和', '静か', '穏やか', '安らぎ', '落ち着', '安心', 'paz',
        'tranquilo', 'calma', 'silencio', 'paix', 'tranquille', 'calme',
        'frieden', 'ruhig', 'stille', 'pace', 'silenzio',
    ),
    'romance': (
        'love', 'loved', 'loving', 'lover', 'kiss', 'darling', 'romance',
        '恋', '愛', '好き', '恋人', '抱きしめ', 'キス', 'amor', 'amar',
        'beso', 'corazón', 'amour', 'aimer', 'coeur', 'liebe', 'lieben',
        'kuss', 'herz', 'amore', 'bacio', 'beijo', 'coração',
    ),
    'nostalgia': (
        'memory', 'memories', 'remember', 'yesterday', 'past', 'nostalgia',
        '思い出', '懐かし', '記憶', '昔', 'あの日', 'recuerdo', 'recordar',
        'pasado', 'ayer', 'souvenir', 'passé', 'hier', 'erinnerung',
        'vergangenheit', 'gestern', 'ricordo', 'passato', 'lembrança',
        'lembrar', 'ontem',
    ),
}
EMOTION_VIDEO_EXTENSIONS = {
    '.avi', '.m4v', '.mkv', '.mov', '.mp4', '.webm',
}
