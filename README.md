# VaniCare OPD — Voice-First Regional Clinical Interpreter

**VaniCare OPD** bridges language barriers in Indian outpatient departments (OPDs) by translating unscripted regional patient speech into the doctor's language in real time with spoken audio output.

---

## Initial Prototype Scope (2 Milestones)

- **Milestone 1 — Browser Voice Capture & Environment Setup:** WebRTC echo-cancelled microphone capture with live waveform feedback, FastAPI backend, and Sarvam AI health verification.
- **Milestone 2 — Patient Regional Speech-to-Translation & Doctor Audio Pipeline:** End-to-end regional speech transcription (`saaras:v3` in `codemix` mode), colloquial translation (`mayura:v1` in `modern-colloquial` mode), and spoken doctor audio synthesis (`bulbul:v3`) across Hindi, Bhojpuri, Marwari, Tamil, Bengali, Marathi, Gujarati, Kannada, and Telugu.

*(Future Roadmap: Structured English clinical note extraction via `sarvam-105b`, two-way doctor follow-up speech, and noisy-OPD cached retry prompts.)*

---

## Quick Start with Docker Compose (One Command)

1. **Clone the repository**
   ```bash
   git clone <your-github-repo-url>
   cd vanicare-opd
