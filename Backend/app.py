import base64
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
from google import genai
from google.genai.errors import APIError

load_dotenv()

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "Frontend"
app = Flask(
    __name__,
    static_folder=str(FRONTEND_DIR),
    static_url_path="",
)
CORS(app)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MURF_API_KEY = os.getenv("MURF_API_KEY")

PROMPTS = {
    "Summary": """
You are a professional tourist guide.
Provide a high-level overview of "{place}" in {language}.

Focus on:
- The historical significance
- Why the place is famous
- Key architectural or cultural highlights

Keep the explanation concise, engaging, and easy to follow.
Avoid excessive details and dates.
Limit the response to around 200 words.

Respond ONLY in {language}.
""",

    "Detailed": """
You are a professional tourist guide.
Provide a detailed and immersive explanation of "{place}" in {language}.

Cover:
- Historical background and timeline
- Architectural design and unique features
- Cultural importance and notable events
- Interesting facts and visitor insights

Explain concepts clearly and in a storytelling manner.
Include relevant details and examples to create a rich experience.
Limit the response to around 400 words.

Respond ONLY in {language}.
"""
}


@app.route("/")
def home():
    return app.send_static_file("index.html")


def generate_speech(text, voice_id, locale):
    url = "https://global.api.murf.ai/v1/speech/stream"

    if not MURF_API_KEY:
        raise RuntimeError("MURF_API_KEY is not configured.")

    headers = {
        "api-key": MURF_API_KEY,
        "Content-Type": "application/json"
    }

    data = {
        "voice_id": voice_id,
        "text": text,
        "locale": locale,
        "model": "FALCON",
        "format": "MP3",
        "sampleRate": 24000,
        "channelType": "MONO"
    }

    response = requests.post(
        url,
        headers=headers,
        json=data,
        timeout=120
    )

    response.raise_for_status()

    if not response.content:
        raise RuntimeError("Murf returned empty audio.")

    return response.content


def generate_description(place, answer_type, language):
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = PROMPTS[answer_type].format(place=place, language=language)
    response = client.models.generate_content(
        model="gemini-3.6-flash",
        contents=prompt
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty description.")

    return response.text


@app.route("/generate-audio-guide", methods=["POST"])
def generate_audio_guide():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Request body must be a JSON object."), 400

    required_fields = ("place", "answerType", "language", "voiceId", "locale")
    invalid_fields = [
        field for field in required_fields
        if not isinstance(data.get(field), str) or not data[field].strip()
    ]
    if invalid_fields:
        return jsonify(
            error=f"Missing or invalid fields: {', '.join(invalid_fields)}."
        ), 400

    place = data["place"].strip()
    answer_type = data["answerType"]
    language = data["language"].strip()
    voice_id = data["voiceId"].strip()
    locale = data["locale"].strip()

    if answer_type not in PROMPTS:
        return jsonify(error="answerType must be Summary or Detailed."), 400

    if not GEMINI_API_KEY or not MURF_API_KEY:
        return jsonify(
            error="Set GEMINI_API_KEY and MURF_API_KEY in the backend environment."
        ), 503

    try:
        text_description = generate_description(place, answer_type, language)
        audio_bytes = generate_speech(text_description, voice_id, locale)
    except APIError:
        app.logger.exception("Gemini request failed.")
        return jsonify(error="Text generation service failed."), 502
    except requests.RequestException:
        app.logger.exception("Murf request failed.")
        return jsonify(error="Speech generation service failed."), 502
    except RuntimeError:
        app.logger.exception("A generation service returned an invalid response.")
        return jsonify(error="A generation service returned an invalid response."), 502

    return jsonify(
        description=text_description,
        audioBase64=base64.b64encode(audio_bytes).decode("utf-8")
    )


if __name__ == "__main__":
    app.run(debug=True, port=int(os.getenv("PORT", "5001")))