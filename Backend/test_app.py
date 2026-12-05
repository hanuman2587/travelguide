import base64
import unittest
from unittest.mock import patch

from app import app


class GenerateAudioGuideTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.payload = {
            "place": "Taj Mahal",
            "answerType": "Summary",
            "language": "English",
            "voiceId": "Matthew",
            "locale": "en-US",
        }

    def test_homepage_serves_frontend(self):
        response = self.client.get("/")

        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"<title>Travel Guide</title>", response.data)
        finally:
            response.close()

    def test_frontend_script_is_served(self):
        response = self.client.get("/index.js")

        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'GENERATE_AUDIO_GUIDE_API_URL = "/generate-audio-guide"', response.data)
        finally:
            response.close()

    def test_rejects_non_object_json(self):
        response = self.client.post(
            "/generate-audio-guide",
            data="[]",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("JSON object", response.get_json()["error"])

    def test_rejects_missing_fields(self):
        response = self.client.post("/generate-audio-guide", json={})

        self.assertEqual(response.status_code, 400)
        self.assertIn("place", response.get_json()["error"])

    def test_rejects_unknown_answer_type(self):
        response = self.client.post(
            "/generate-audio-guide",
            json={**self.payload, "answerType": "Unknown"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("answerType", response.get_json()["error"])

    def test_reports_missing_api_keys_without_calling_providers(self):
        with (
            patch("app.GEMINI_API_KEY", None),
            patch("app.MURF_API_KEY", None),
            patch("app.generate_description") as generate_description,
        ):
            response = self.client.post(
                "/generate-audio-guide",
                json=self.payload,
            )

        self.assertEqual(response.status_code, 503)
        generate_description.assert_not_called()

    def test_returns_description_and_encoded_audio(self):
        audio_bytes = b"audio data"
        with (
            patch("app.GEMINI_API_KEY", "test-key"),
            patch("app.MURF_API_KEY", "test-key"),
            patch("app.generate_description", return_value="A short guide."),
            patch("app.generate_speech", return_value=audio_bytes),
        ):
            response = self.client.post(
                "/generate-audio-guide",
                json=self.payload,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "description": "A short guide.",
            "audioBase64": base64.b64encode(audio_bytes).decode("utf-8"),
        })


if __name__ == "__main__":
    unittest.main()
