import json
import re
from backend.sarvam_service import sarvam_chat_completion

DEFAULT_SUMMARY = {
    "chief_complaint": "Not captured yet",
    "onset_duration": "Not specified",
    "character_severity": "Not specified",
    "associated_symptoms": [],
    "history_and_triggers": [],
}

SYSTEM_PROMPT = """You are a clinical intake assistant in an Indian outpatient department (OPD).
Extract and update a structured clinical summary from a patient's spoken statement, preserving Indian medical idioms ("sugar" = diabetes, "BP" = hypertension, "jalan" = burning sensation, "ainth" = cramping, "chakkar" = dizziness).

Return ONLY valid JSON matching this exact schema:
{
  "normalized_english": "Clear, clinically accurate English version of what the patient just said",
  "low_confidence_spans": ["exact vague phrases from normalized_english that need doctor verification"],
  "clinical_summary": {
    "chief_complaint": "Primary symptom or reason for visit",
    "onset_duration": "When symptoms started and duration",
    "character_severity": "Type of pain/discomfort and severity",
    "associated_symptoms": ["Secondary symptoms mentioned across turns"],
    "history_and_triggers": ["Food/activity triggers, chronic conditions (diabetes, BP), or medications"]
  }
}

Merge new details with Existing Clinical Summary without deleting previously confirmed facts. Keep fields concise (3-10 words)."""


def _extract_json_block(raw_text: str) -> dict:
    # Remove <think>...</think> blocks emitted by reasoning models like sarvam-m
    no_think = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", no_think, flags=re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def _rule_based_fallback(text: str, current: dict) -> dict:
    """Guarantees clinical card extraction even if the LLM endpoint fails or times out."""
    lower = text.lower()
    summary = {
        "chief_complaint": current.get("chief_complaint", "Not captured yet"),
        "onset_duration": current.get("onset_duration", "Not specified"),
        "character_severity": current.get("character_severity", "Not specified"),
        "associated_symptoms": list(current.get("associated_symptoms", [])),
        "history_and_triggers": list(current.get("history_and_triggers", [])),
    }

    # 1. Chief complaint
    complaint_map = [
        (["stomach", "abdom", "pet", "gastric", "acidity"], "Abdominal / Stomach Pain"),
        (["chest", "chaati", "heart"], "Chest Pain / Heaviness"),
        (["headache", "sir dard", "migraine"], "Headache"),
        (["fever", "bukhar", "temperature"], "Fever"),
        (["cough", "khansi", "cold", "breathing"], "Cough / Respiratory Symptoms"),
    ]
    if summary["chief_complaint"] == "Not captured yet":
        for keywords, label in complaint_map:
            if any(k in lower for k in keywords):
                summary["chief_complaint"] = label
                break
        if summary["chief_complaint"] == "Not captured yet" and text.strip():
            summary["chief_complaint"] = text.strip()[:60]

    # 2. Onset & Duration
    onset_patterns = [
        (r"last night|kal raat", "Since last night"),
        (r"yesterday|kal se", "Since yesterday"),
        (r"since morning|subah se", "Since morning"),
        (r"(\d+)\s*(days?|din)", None),
        (r"(\d+)\s*(hours?|ghante)", None),
    ]
    for pat, fixed_label in onset_patterns:
        m = re.search(pat, lower)
        if m:
            summary["onset_duration"] = fixed_label or f"For {m.group(0)}"
            break

    # 3. Character & Severity
    chars = []
    if any(w in lower for w in ["severe", "intense", "teez", "bahut"]):
        chars.append("Severe")
    if any(w in lower for w in ["burning", "jalan", "acidity"]):
        chars.append("Burning sensation")
    elif any(w in lower for w in ["sharp", "stabbing", "chubhan"]):
        chars.append("Sharp pain")
    elif any(w in lower for w in ["cramp", "ainth", "marod"]):
        chars.append("Cramping")
    elif any(w in lower for w in ["dull", "heavy", "bhaari"]):
        chars.append("Dull / Heavy")
    if chars:
        summary["character_severity"] = ", ".join(chars)

    # 4. Associated Symptoms
    assoc_map = [
        (["dizz", "chakkar", "vertigo"], "Dizziness"),
        (["vomit", "ulti", "nausea"], "Vomiting / Nausea"),
        (["fever", "bukhar"], "Fever"),
        (["weakness", "kamzori", "fatigue"], "Weakness"),
        (["loose motion", "diarrhea", "dast"], "Diarrhea"),
    ]
    for keywords, label in assoc_map:
        if any(k in lower for k in keywords) and label not in summary["associated_symptoms"]:
            summary["associated_symptoms"].append(label)

    # 5. History & Triggers
    hist_map = [
        (["sugar", "diabetes", "diabetic"], "History of Diabetes (on medication)"),
        (["bp", "blood pressure", "hypertension"], "History of Hypertension (BP)"),
        (["samosa", "outside food", "bahar ka", "fried", "oily", "spicy"], "Trigger: Outside / Fried food"),
        (["medicine", "tablet", "dawai"], "Taking regular medication"),
    ]
    for keywords, label in hist_map:
        if any(k in lower for k in keywords) and label not in summary["history_and_triggers"]:
            summary["history_and_triggers"].append(label)

    return summary


async def extract_clinical_info(
    raw_transcript: str,
    translated_text: str,
    dialect_hint: str = None,
    existing_summary: dict = None,
) -> dict:
    current = existing_summary or DEFAULT_SUMMARY.copy()
    dialect_note = f" (Patient dialect: {dialect_hint})" if dialect_hint else ""

    user_prompt = (
        f"Existing Clinical Summary:\n{json.dumps(current, ensure_ascii=False)}\n\n"
        f"Latest Patient Raw Transcript{dialect_note}: {raw_transcript}\n"
        f"Literal Translation: {translated_text}\n\n"
        "Update the JSON clinical summary now."
    )

    parsed = {}
    try:
        raw_reply = await sarvam_chat_completion(SYSTEM_PROMPT, user_prompt)
        parsed = _extract_json_block(raw_reply)
        if not parsed:
            print("[VaniCare] Sarvam-M non-JSON reply:", raw_reply[:300])
    except Exception as exc:
        print(f"[VaniCare] Clinical LLM fallback triggered: {exc}")

    llm_summary = parsed.get("clinical_summary") or {}
    if llm_summary.get("chief_complaint") and llm_summary.get("chief_complaint") != "Not captured yet":
        merged_summary = {
            "chief_complaint": llm_summary.get("chief_complaint") or current.get("chief_complaint", "Not captured yet"),
            "onset_duration": llm_summary.get("onset_duration") or current.get("onset_duration", "Not specified"),
            "character_severity": llm_summary.get("character_severity") or current.get("character_severity", "Not specified"),
            "associated_symptoms": llm_summary.get("associated_symptoms") or current.get("associated_symptoms", []),
            "history_and_triggers": llm_summary.get("history_and_triggers") or current.get("history_and_triggers", []),
        }
    else:
        merged_summary = _rule_based_fallback(f"{raw_transcript} {translated_text}", current)

    return {
        "normalized_english": parsed.get("normalized_english") or translated_text,
        "low_confidence_spans": parsed.get("low_confidence_spans") or [],
        "clinical_summary": merged_summary,
    }
