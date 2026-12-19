# VaniCare OPD — Voice-First Regional Clinical Interpreter

**VaniCare OPD** bridges language barriers in Indian outpatient departments (OPDs) by translating unscripted regional patient speech into the doctor's language in real time with spoken audio output.

---

## Initial Prototype Scope (2 Milestones)

Milestone 1 — Browser Voice Capture & Environment Setup: WebRTC echo-cancelled microphone capture with live waveform feedback, FastAPI backend, and Sarvam AI health verification.

Milestone 2 — Patient Regional Speech-to-Translation & Doctor Audio Pipeline: End-to-end regional speech transcription (saaras:v3 in codemix mode), colloquial translation (mayura:v1 in modern-colloquial mode), and spoken doctor audio synthesis (bulbul:v3) across Hindi, Bhojpuri, Marwari, Tamil, Bengali, Marathi, Gujarati, Kannada, and Telugu.

Milestone 3 — Structured Clinical Note Extraction: Real-time extraction via sarvam-105b (with deterministic fallback handling) into a 5-field clinical intake summary (Chief Complaint, Onset & Duration, Character & Severity, Associated Symptoms, History & Triggers) with amber verification highlights and clipboard export.

Milestone 4 — Two-Way Doctor Follow-Up & Noisy-OPD Resilience: Bidirectional doctor-to-patient speech translation and cached regional retry prompts for noisy OPD rooms.

*(Future Roadmap: Structured English clinical note extraction via `sarvam-105b`, two-way doctor follow-up speech, and noisy-OPD cached retry prompts.)*

---

## Quick Start with Docker Compose (One Command)

1. **Clone the repository**
   ```bash
   git clone https://github.com/Saumya-Sharma007/vanicare-opd.git
   cd vanicare-opd

2. Configure your Sarvam AI API key
    ```bash
    cp .env.example .env

Open .env and set SARVAM_API_KEY=<your_sarvam_api_subscription_key>.

3. Build and launch
    ```bash
    docker compose up --build

4. Open the application
Visit [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser, allow microphone access, select patient and doctor languages, and tap Patient Speak.


Tech Stack
```bash
=> Backend: Python 3.11, FastAPI, Uvicorn, HTTPX

=> Frontend: HTML5, Tailwind CSS, Vanilla JavaScript (Web Audio API & MediaRecorder)

=> Speech & Translation AI: Sarvam AI (saaras:v3, mayura:v1, bulbul:v3)

=> Containerization: Docker & Docker Compose