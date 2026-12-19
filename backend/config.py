import os
from dotenv import load_dotenv

load_dotenv()

SARVAM_API_KEY = os.getenv("SARVAM_API_KEY", "").strip()
SARVAM_BASE_URL = os.getenv("SARVAM_BASE_URL", "https://api.sarvam.ai").rstrip("/")

# Sarvam AI 2026 Model IDs
STT_MODEL = "saaras:v3"
TRANSLATE_MODEL = "mayura:v1"
TTS_MODEL = "bulbul:v3"
LLM_MODEL = "sarvam-105b"
DEFAULT_TTS_SPEAKER = "priya"

# Supported Patient & Doctor Languages (maps dialects to closest Sarvam BCP-47 code)
SUPPORTED_LANGUAGES = {
    "hi-IN": {"label": "Hindi (हिंदी)", "bcp47": "hi-IN", "dialect_hint": None},
    "bho-IN": {"label": "Bhojpuri (भोजपुरी)", "bcp47": "hi-IN", "dialect_hint": "Bhojpuri"},
    "mwr-IN": {"label": "Marwari (मारवाड़ी)", "bcp47": "hi-IN", "dialect_hint": "Marwari"},
    "ta-IN": {"label": "Tamil (தமிழ்)", "bcp47": "ta-IN", "dialect_hint": None},
    "bn-IN": {"label": "Bengali (বাংলা)", "bcp47": "bn-IN", "dialect_hint": None},
    "mr-IN": {"label": "Marathi (मराठी)", "bcp47": "mr-IN", "dialect_hint": None},
    "gu-IN": {"label": "Gujarati (ગુજરાતી)", "bcp47": "gu-IN", "dialect_hint": None},
    "kn-IN": {"label": "Kannada (ಕನ್ನಡ)", "bcp47": "kn-IN", "dialect_hint": None},
    "te-IN": {"label": "Telugu (తెలుగు)", "bcp47": "te-IN", "dialect_hint": None},
    "en-IN": {"label": "English (Indian)", "bcp47": "en-IN", "dialect_hint": None},
}
