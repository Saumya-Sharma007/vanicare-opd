import httpx
from fastapi import HTTPException
from backend.config import (
    DEFAULT_TTS_SPEAKER,
    LLM_MODEL,
    SARVAM_API_KEY,
    SARVAM_BASE_URL,
    STT_MODEL,
    SUPPORTED_LANGUAGES,
    TRANSLATE_MODEL,
    TTS_MODEL,
)


def _headers(json_content: bool = True) -> dict:
    if not SARVAM_API_KEY:
        raise HTTPException(status_code=500, detail="SARVAM_API_KEY is missing in .env")
    headers = {"api-subscription-key": SARVAM_API_KEY}
    if json_content:
        headers["Content-Type"] = "application/json"
    return headers


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str,
    content_type: str,
    language_key: str,
) -> dict:
    """Runs Sarvam Saaras v3 Speech-to-Text with code-mix support."""
    lang_meta = SUPPORTED_LANGUAGES.get(language_key, SUPPORTED_LANGUAGES["hi-IN"])
    bcp47 = lang_meta["bcp47"]

    files = {
        "file": (filename or "speech.webm", audio_bytes, content_type or "audio/webm")
    }
    data = {
        "model": STT_MODEL,
        "mode": "codemix",
        "language_code": bcp47,
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{SARVAM_BASE_URL}/speech-to-text",
            headers=_headers(json_content=False),
            data=data,
            files=files,
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=f"STT Error: {resp.text}")

    payload = resp.json()
    return {
        "transcript": payload.get("transcript", "").strip(),
        "bcp47": payload.get("language_code") or bcp47,
        "label": lang_meta["label"],
        "dialect_hint": lang_meta.get("dialect_hint"),
    }


async def translate_text(text: str, source_key: str, target_key: str) -> str:
    """Translates colloquial speech between Indian languages via Sarvam Mayura v1."""
    if not text:
        return ""

    src_bcp47 = SUPPORTED_LANGUAGES.get(source_key, SUPPORTED_LANGUAGES["hi-IN"])["bcp47"]
    tgt_bcp47 = SUPPORTED_LANGUAGES.get(target_key, SUPPORTED_LANGUAGES["en-IN"])["bcp47"]

    if src_bcp47 == tgt_bcp47:
        return text

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{SARVAM_BASE_URL}/translate",
            headers=_headers(json_content=True),
            json={
                "input": text,
                "source_language_code": src_bcp47,
                "target_language_code": tgt_bcp47,
                "model": TRANSLATE_MODEL,
                "mode": "modern-colloquial",
            },
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=f"Translate Error: {resp.text}")

    return resp.json().get("translated_text", "").strip()


async def synthesize_speech(text: str, target_key: str) -> str:
    """Converts translated text into base64 WAV audio via Sarvam Bulbul v3."""
    if not text:
        return ""

    tgt_bcp47 = SUPPORTED_LANGUAGES.get(target_key, SUPPORTED_LANGUAGES["en-IN"])["bcp47"]

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{SARVAM_BASE_URL}/text-to-speech",
            headers=_headers(json_content=True),
            json={
                "inputs": [text[:480]],
                "target_language_code": tgt_bcp47,
                "speaker": DEFAULT_TTS_SPEAKER,
                "model": TTS_MODEL,
            },
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=f"TTS Error: {resp.text}")

    audios = resp.json().get("audios", [])
    return audios[0] if audios else ""


async def sarvam_chat_completion(system_prompt: str, user_prompt: str) -> str:
    """Calls Sarvam-M chat completions for clinical symptom structuring."""
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            f"{SARVAM_BASE_URL}/v1/chat/completions",
            headers=_headers(json_content=True),
            json={
                "model": LLM_MODEL,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=f"Clinical LLM Error: {resp.text}")

    choices = resp.json().get("choices", [])
    if not choices:
        return "{}"
    return choices[0].get("message", {}).get("content", "{}").strip()
