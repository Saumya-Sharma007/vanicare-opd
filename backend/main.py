from __future__ import annotations

import json
import time
from pathlib import Path
import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.clinical_extractor import DEFAULT_SUMMARY, extract_clinical_info
from backend.config import SARVAM_API_KEY, SARVAM_BASE_URL, SUPPORTED_LANGUAGES
from backend.sarvam_service import synthesize_speech, transcribe_audio, translate_text


app = FastAPI(title="VaniCare OPD — Milestone 4", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# In-memory cache for noisy-OPD retry audio prompts per language
RETRY_AUDIO_CACHE = {}
BASE_RETRY_PROMPT_HI = "आवाज़ साफ़ नहीं आई है, कृपया माइक के पास फिर से बोलें।"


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
                    "mode": "modern-colloquial",
                },
            )
        if resp.status_code == 200:
            return {"status": "connected", "message": "Sarvam AI connected."}
        return {"status": "auth_error", "message": f"Sarvam returned HTTP {resp.status_code}"}
    except Exception as exc:
        return {"status": "network_error", "message": str(exc)}


@app.post("/api/retry-prompt")
async def get_retry_prompt(patient_lang: str = Form("hi-IN")):
    """Returns a cached polite regional audio prompt asking the patient to repeat in a noisy OPD."""
    lang_meta = SUPPORTED_LANGUAGES.get(patient_lang, SUPPORTED_LANGUAGES["hi-IN"])
    bcp47 = lang_meta["bcp47"]

    if bcp47 in RETRY_AUDIO_CACHE:
        return RETRY_AUDIO_CACHE[bcp47]

    localized_text = await translate_text(
        text=BASE_RETRY_PROMPT_HI,
        source_key="hi-IN",
        target_key=patient_lang,
    )
    audio_base64 = await synthesize_speech(
        text=localized_text or BASE_RETRY_PROMPT_HI,
        target_key=patient_lang,
    )

    payload = {
        "status": "ok",
        "prompt_text": localized_text or BASE_RETRY_PROMPT_HI,
        "audio_base64": audio_base64,
        "language_label": lang_meta["label"],
    }
    RETRY_AUDIO_CACHE[bcp47] = payload
    return payload


@app.post("/api/process-patient-turn")
async def process_patient_turn(
    audio: UploadFile = File(...),
    patient_lang: str = Form("hi-IN"),
    doctor_lang: str = Form("en-IN"),
    existing_summary_json: str = Form(""),
):
    """Patient Speech -> Regional STT -> Translation -> Clinical Structuring -> Doctor TTS."""
    audio_bytes = await audio.read()
    if len(audio_bytes) < 1000:
        raise HTTPException(status_code=400, detail="Audio too short. Please speak for at least 1 second.")

    try:
        existing_summary = json.loads(existing_summary_json) if existing_summary_json else DEFAULT_SUMMARY.copy()
    except json.JSONDecodeError:
        existing_summary = DEFAULT_SUMMARY.copy()

    t0 = time.perf_counter()

    stt_result = await transcribe_audio(
        audio_bytes=audio_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        language_key=patient_lang,
    )
    t_stt = time.perf_counter()

    raw_transcript = stt_result["transcript"]
    if not raw_transcript:
        retry_payload = await get_retry_prompt(patient_lang=patient_lang)
        return {
            "status": "no_speech",
            "message": "No clear speech detected due to low audio or OPD noise.",
            "retry_prompt_text": retry_payload["prompt_text"],
            "retry_audio_base64": retry_payload["audio_base64"],
        }

    translated_text = await translate_text(
        text=raw_transcript,
        source_key=patient_lang,
        target_key=doctor_lang,
    )
    t_trans = time.perf_counter()

    clinical_data = await extract_clinical_info(
        raw_transcript=raw_transcript,
        translated_text=translated_text,
        dialect_hint=stt_result.get("dialect_hint"),
        existing_summary=existing_summary,
    )
    t_llm = time.perf_counter()

    doctor_display_text = (
        clinical_data["normalized_english"] if doctor_lang == "en-IN" else translated_text
    )

    audio_base64 = await synthesize_speech(
        text=doctor_display_text,
        target_key=doctor_lang,
    )
    t_tts = time.perf_counter()

    return {
        "status": "ok",
        "speaker": "patient",
        "patient_language": stt_result["label"],
        "doctor_language": SUPPORTED_LANGUAGES.get(doctor_lang, SUPPORTED_LANGUAGES["en-IN"])["label"],
        "raw_transcript": raw_transcript,
        "translated_text": doctor_display_text,
        "low_confidence_spans": clinical_data["low_confidence_spans"],
        "clinical_summary": clinical_data["clinical_summary"],
        "audio_base64": audio_base64,
        "metrics": {
            "stt_ms": round((t_stt - t0) * 1000),
            "translate_ms": round((t_trans - t_stt) * 1000),
            "clinical_ms": round((t_llm - t_trans) * 1000),
            "tts_ms": round((t_tts - t_llm) * 1000),
            "total_ms": round((t_tts - t0) * 1000),
        },
    }


@app.post("/api/process-doctor-turn")
async def process_doctor_turn(
    audio: UploadFile = File(...),
    patient_lang: str = Form("hi-IN"),
    doctor_lang: str = Form("en-IN"),
):
    """Doctor Speech -> Doctor STT -> Patient Language Translation -> Patient Regional TTS."""
    audio_bytes = await audio.read()
    if len(audio_bytes) < 1000:
        raise HTTPException(status_code=400, detail="Audio too short. Please speak for at least 1 second.")

    t0 = time.perf_counter()

    stt_result = await transcribe_audio(
        audio_bytes=audio_bytes,
        filename=audio.filename,
        content_type=audio.content_type,
        language_key=doctor_lang,
    )
    t_stt = time.perf_counter()

    doctor_transcript = stt_result["transcript"]
    if not doctor_transcript:
        return {
            "status": "no_speech",
            "message": "Could not hear doctor question clearly. Please tap Doctor Speak and retry.",
        }

    patient_translated_text = await translate_text(
        text=doctor_transcript,
        source_key=doctor_lang,
        target_key=patient_lang,
    )
    t_trans = time.perf_counter()

    patient_audio_base64 = await synthesize_speech(
        text=patient_translated_text,
        target_key=patient_lang,
    )
    t_tts = time.perf_counter()

    return {
        "status": "ok",
        "speaker": "doctor",
        "doctor_language": SUPPORTED_LANGUAGES.get(doctor_lang, SUPPORTED_LANGUAGES["en-IN"])["label"],
        "patient_language": SUPPORTED_LANGUAGES.get(patient_lang, SUPPORTED_LANGUAGES["hi-IN"])["label"],
        "raw_transcript": doctor_transcript,
        "translated_text": patient_translated_text,
        "audio_base64": patient_audio_base64,
        "metrics": {
            "stt_ms": round((t_stt - t0) * 1000),
            "translate_ms": round((t_trans - t_stt) * 1000),
            "tts_ms": round((t_tts - t_trans) * 1000),
            "total_ms": round((t_tts - t0) * 1000),
        },
    }
