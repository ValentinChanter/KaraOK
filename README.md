<p align="center">
  <a href="https://github.com/ValentinChanter/KaraOK">
    <img src="https://i.imgur.com/put6YuI.png" height="96">
    <h3 align="center">KaraOK</h3>
  </a>
</p>

<p align="center">Make your own karaoke for any song</p>

<br/>

## Introduction

This app allows you to transform any song, even those not available in standard karaoke libraries, into a karaoke-style video featuring instrumental music and synchronized, real-time lyrics.

Even if all songs are supported, it is specifically tailored for Japanese songs.

## How It Works

The website is made with [Next.js](https://nextjs.org/) for the frontend, [Flask](https://flask.palletsprojects.com/en/3.0.x/) for the backend, and [Tailwind CSS](https://tailwindcss.com/) for styling.

Audio separation uses deep neural networks with [audio-separator](https://pypi.org/project/audio-separator/). Transcription can use [Qwen3-ASR](https://github.com/QwenLM/Qwen3-ASR), [whisper-timestamped](https://github.com/linto-ai/whisper-timestamped), or Japanese-only [Kotoba-Whisper v2.0](https://huggingface.co/kotoba-tech/kotoba-whisper-v2.0). Japanese output uses [nagisa](https://github.com/taishi-i/nagisa) for word segmentation.

The Qwen, Nagisa, and Transformers dependencies are included in `requirements.txt`. The ASR models are downloaded on first use and require substantial disk space and memory; all processing remains local.

Japanese furigana and romaji use SudachiPy's core dictionary for context-aware readings. Pykakasi converts Sudachi's kana readings to Hepburn romaji and supplies a fallback only when Sudachi has no reading. This improves common word and compound readings, but cannot guarantee the intended reading of every sung or poetic lyric.

Processing runs as a background job; the frontend polls the API for the current stage and library-reported progress. Job state is in memory, completed jobs expire after one hour, and records are capped at 100, so multi-worker deployments need shared job storage for reliable polling.

Optional local background footage can be placed in the category folders under [`emotions/`](./emotions/README.md). Lyrics are matched against a lightweight local keyword list to choose the closest category. If no supported videos are available, the renderer uses its white background.

## Requirements

Requires Node.js 20.9 or later, pnpm 9.3.0, and Python 3.10 or later. The current frontend and renderer checks were run with Node v22.14.0 and Python 3.12.0.

## Installation

1. Clone this repo and access it

	```bash
	git clone https://github.com/ValentinChanter/KaraOK
	cd KaraOK
	```
2. If you don't have it already, install FFmpeg on your OS:

- [Windows](https://www.gyan.dev/ffmpeg/builds/)
- Ubuntu/Debian

	```bash
	apt-get update
	apt-get install -y ffmpeg
	```
- MacOS

	```bash
	brew update
	brew install ffmpeg
	```
3. Install node dependencies

	```bash
	pnpm install
	```
4. (Optional) Create and switch to your virtual environment if needed

	```bash
	python -m venv /path/to/new/virtual/environment
	source /path/to/new/virtual/environment/bin/activate
	# or
	conda create --name <my-env>
	conda activate <my-env>
	```
5. Install python dependencies

	```bash
	pip install torch torchvision --index-url https://download.pytorch.org/whl/cu132
	pip install audioread
	pip install -r requirements.txt
	```

## Usage

1. Run the development server. If you created a venv don't forget to activate it

	```bash
	pnpm dev
	```

2. Open [http://localhost:3000](http://localhost:3000) with your browser to see the app. The Flask server will be running on [http://127.0.0.1:5328](http://127.0.0.1:5328).

## Troubleshooting

### Audio separation/lyrics generation takes too much time

Unfortunately, if the computer hosting the api part of the app doesn't have hardware acceleration, the audio separation and vocals to lyrics part will take way more time.

Besides, the first time a model is used both for audio separation and lyrics generation, it will take a long time because it will need to download the model(s) before processing.

After loading, each API worker keeps Whisper and the currently selected separator model in memory. Separation and transcription model work is serialized within that worker; multiple API worker processes have separate model copies and locks.

### Hardware acceleration is available but unused

Please check out the Installation section of [audio-separator](https://pypi.org/project/audio-separator/) to properly configure python dependencies. If you're using `conda`, make sure you're using the command for the virtual environment instead of a command or alias executing for your base.

### `sh: 1: python: not found` error on Ubuntu

I solved this by installing `python-is-python3`.