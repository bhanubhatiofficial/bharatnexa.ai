from pathlib import Path
import asyncio
import io
import re

import edge_tts
from flask import Flask, jsonify, request, send_file, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)

VOICE_PROFILES = {
    "hi-IN-SwaraNeural": {"voice": "hi-IN-SwaraNeural", "rate": "+4%", "pitch": "+3Hz"},
    "hi-IN-MadhurNeural": {"voice": "hi-IN-MadhurNeural", "rate": "+0%", "pitch": "-2Hz"},
}

def clean_text_for_tts(text: str) -> str:
    text = re.sub(r"```[\s\S]*?```", " code block ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[*_`#~>|]", " ", text)
    text = re.sub(r"[\U00010000-\U0010ffff]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text

async def generate_edge_audio(text: str, voice: str, rate: str, pitch: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)

@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response

@app.get("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")

@app.get("/<path:filename>")
def local_assets(filename):
    return send_from_directory(BASE_DIR, filename)

@app.route("/tts", methods=["POST", "OPTIONS"])
def text_to_speech():
    if request.method == "OPTIONS":
        return "", 204

    data = request.get_json(silent=True) or {}
    text = clean_text_for_tts(str(data.get("text", "")))
    requested_voice = str(data.get("voice", "hi-IN-SwaraNeural")).strip()

    if not text:
        return jsonify({"error": "Text is required"}), 400

    profile = VOICE_PROFILES.get(requested_voice, VOICE_PROFILES["hi-IN-SwaraNeural"])

    try:
        audio_bytes = asyncio.run(
            generate_edge_audio(text, profile["voice"], profile["rate"], profile["pitch"])
        )
        if not audio_bytes:
            return jsonify({"error": "No audio generated"}), 502
        return send_file(io.BytesIO(audio_bytes), mimetype="audio/mpeg", download_name="speech.mp3")
    except Exception as e:
        app.logger.exception("Microsoft Edge TTS generation failed")
        return jsonify({"error": f"Voice generation failed: {str(e)}"}), 502

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
