import time
from pathlib import Path
import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import SARVAM_API_KEY, SARVAM_BASE_URL, SUPPORTED_LANGUAGES
from backend.sarvam_service import synthesize_speech, transcribe_audio, translate_text

app = FastAPI(title="VaniCare OPD — Milestone 2", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
async def health_check():
    if not SARVAM_API_KEY or SARVAM_API_KEY == "your_sarvam_api_subscription_key_here":
        return {"status": "missing_key", "message": "SARVAM_API_KEY is missing in .env"}

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{SARVAM_BASE_URL}/translate",
                headers={
                    "api-subscription-key": SARVAM_API_KEY,
                    "Content-Type": "application/json",
                },
                json={
                    "input": "नमस्ते",
                    "source_language_code": "hi-IN",
                    "target_language_code": "en-IN",
                    "model": "mayura:v1",
                },
            )
        if resp.status_code == 200:
            return {"status": "connected", "message": "Sarvam AI connected."}
        return {"status": "auth_error", "message": f"Sarvam returned HTTP {resp.status_code}"}
    except Exception as exc:
        return {"status": "network_error", "message": str(exc)}


@app.post("/api/process-patient-turn")
async def process_patient_turn(
    audio: UploadFile = File(...),
    patient_lang: str = Form("hi-IN"),
    doctor_lang: str = Form("en-IN"),
):
    """End-to-end Patient Speech -> Regional Transcript -> Doctor Translation -> Doctor TTS."""
    audio_bytes = await audio.read()
    if len(audio_bytes) < 1000:
        raise HTTPException(status_code=400, detail="Audio too short. Please speak for at least 1 second.")

    t0 = time.perf_counter()

    # Step 1: Speech-to-Text in patient's regional language
    stt_result = await transcribe_audio(
        audio_bytes=audio_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        language_key=patient_lang,
    )
    t_stt = time.perf_counter()

    raw_transcript = stt_result["transcript"]
    if not raw_transcript:
        return {
            "status": "no_speech",
            "message": "No clear speech detected. Please speak closer to the mic.",
        }

    # Step 2: Translate into doctor's preferred language
    translated_text = await translate_text(
        text=raw_transcript,
        source_key=patient_lang,
        target_key=doctor_lang,
    )
    t_trans = time.perf_counter()

    # Step 3: Synthesize spoken audio for the doctor
    audio_base64 = await synthesize_speech(
        text=translated_text,
        target_key=doctor_lang,
    )
    t_tts = time.perf_counter()

    return {
        "status": "ok",
        "patient_language": stt_result["label"],
        "doctor_language": SUPPORTED_LANGUAGES.get(doctor_lang, SUPPORTED_LANGUAGES["en-IN"])["label"],
        "raw_transcript": raw_transcript,
        "translated_text": translated_text,
        "audio_base64": audio_base64,
        "metrics": {
            "stt_ms": round((t_stt - t0) * 1000),
            "translate_ms": round((t_trans - t_stt) * 1000),
            "tts_ms": round((t_tts - t_trans) * 1000),
            "total_ms": round((t_tts - t0) * 1000),
        },
    }
