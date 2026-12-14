# Clip Mobile

An iPhone-installable Progressive Web App (PWA) with a Python API for turning long videos into vertical clips with burned-in captions.

## Features
- Upload a video from iPhone Photos or Files
- Transcribe speech with faster-whisper
- Rank candidate moments using a lightweight transcript heuristic
- Crop selected moments to 9:16 and burn captions with FFmpeg
- Download all clips as a ZIP

## Deploy on Render (free tier)
1. In Render, choose **New + → Blueprint**.
2. Connect this repository.
3. Render reads `render.yaml`; create the web service.
4. Wait for the first deployment. The first run may take several minutes while the speech model is downloaded.
5. Open the service's HTTPS URL in Safari on your iPhone.
6. Tap Share → Add to Home Screen.

## Free-tier limitations
The free web service may sleep when idle, has limited memory and temporary disk, and can be slow on longer videos. The default Whisper model is `tiny` to reduce memory use; transcription accuracy may be lower than larger models. Large uploads or long videos may fail. Uploaded videos and generated files are temporary and may be lost when the service restarts. This is a personal beta, not a private or production-grade service.

Do not upload confidential videos. Add authentication, upload limits, cleanup, and a privacy policy before sharing this app publicly.

## Local development
Requires Python 3.11+ and FFmpeg:
```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```
Open http://localhost:8000.
