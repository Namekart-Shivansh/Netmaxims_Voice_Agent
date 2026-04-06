# Netmaxims Lead Qualification Voice Agent

An AI voice agent that calls leads from CRM, qualifies them through natural Hinglish conversation, filters qualified vs junk, and books meetings with the sales team. Built with **LiveKit Agents v1.4.5** (Python).

**Client:** Netmaxims Technologies — software services company (web/mobile dev, e-commerce, digital marketing, staff augmentation). Est. 2003, 250+ employees, 3100+ projects, 40+ countries.

## How It Works

```
Lead from CRM
    ↓
Step 1: Verify Identity — "Kya main [Name] ji se baat kar raha hoon?"
    ↓
Step 2: Recording Consent — "Call record kar sakta hoon?"
    ↓
Step 3: Permission to Talk — Inbound/outbound opener + "Kya 2 minute baat kar sakte hain?"
    ↓
Step 4: Discovery — Adaptive questions (3-10 based on lead readiness)
    ↓
Step 5: Solution Presentation — Connect Netmaxims capabilities to their need
    ↓
Step 6: Close — Book meeting / Schedule follow-up / Politely close
    ↓
After Call: CHAMP score (0-100) + all data pushed to CRM
```

### Outcomes
- **MEETING_BOOKED** (~20-30%) — Genuine need + requirements + timeline + decision maker
- **CALLBACK_SCHEDULED** (~30-40%) — Interested but not ready (needs boss approval, budget unclear)
- **DISQUALIFIED** (~30-40%) — No real need, wrong number, unrealistic expectations

## Prerequisites

- **Python 3.10+**
- **LiveKit Cloud** project
- **OpenAI API key** — primary LLM (gpt-4.1-mini)
- **Anthropic API key** — fallback LLM (Claude Haiku)
- **Deepgram API key** — primary STT (nova-3, Hindi)
- **Cartesia API key** — primary TTS (sonic-3, Hindi voice)
- **Sarvam API key** — fallback TTS + fallback STT
- **TwentyCRM** (optional) — self-hosted via Docker for CRM integration

## Setup

1. **Clone and install**
   ```bash
   git clone https://github.com/Namekart-Shivansh/Netmaxims_Voice_Agent.git
   cd Netmaxims_Voice_Agent
   python -m venv voiceenv
   voiceenv\Scripts\activate        # Windows
   # source voiceenv/bin/activate   # Linux/macOS
   pip install -r requirements.txt
   ```

2. **Configure environment**

   Create a `.env` file:
   ```env
   # LiveKit
   LIVEKIT_URL=wss://your-project.livekit.cloud
   LIVEKIT_API_KEY=your_api_key
   LIVEKIT_API_SECRET=your_api_secret

   # LLM
   OPENAI_API_KEY=sk-...
   ANTHROPIC_API_KEY=sk-ant-...

   # STT
   DEEPGRAM_API_KEY=...

   # TTS
   CARTESIA_API_KEY=...
   SARVAM_API_KEY=...

   # CRM (optional)
   TWENTY_CRM_URL=http://localhost:3000
   TWENTY_CRM_API_KEY=...
   ```

3. **Set up lead context**

   Edit `data/call_context.json` with lead details:
   ```json
   {
     "lead_name": "Mr. Rohan Mehta",
     "person_id": "demo-lead-001",
     "lead_company": "TechStart Solutions",
     "phone_number": "+919876543210",
     "inquiry_source": "website",
     "inquiry_details": "require custom e-commerce platform",
     "language_preference": "hi-IN"
   }
   ```

   Or fetch from CRM:
   ```bash
   python demo_runner.py              # fetch next NEW lead
   python demo_runner.py <person_id>  # fetch specific lead
   ```

## Run

```bash
# Development (LiveKit Playground)
python agent.py dev

# Console mode (microphone + speaker)
python agent.py console

# Production
python agent.py start
```

Join via [LiveKit Playground](https://agents-playground.livekit.io) in dev mode.

## Project Structure

```
├── agent.py                 # Main agent — system prompt, pipeline, tools, CRM flush
├── crm.py                   # TwentyCRM async HTTP client
├── demo_runner.py           # Fetch lead from CRM → write to call_context.json
├── requirements.txt         # Python dependencies
├── .env                     # API keys (not committed)
├── data/
│   ├── call_context.json    # Current lead context
│   └── call_results.json    # Call results log (auto-generated)
├── tasks/
│   ├── __init__.py          # Exports: VerifyLeadTask, RecordingConsentTask, HookPermissionTask
│   ├── verify_lead.py       # Verify identity (verified / wrong_number / not_available)
│   ├── recording_consent.py # Get call recording consent
│   └── hook_permission.py   # Inbound/outbound opener + permission to talk
├── PRD.md                   # Product Requirements Document (living doc)
├── TEST_SCRIPTS.md          # 10 test personas + edge cases + scoring checklist
└── tests/
    ├── test_agent_eval.py   # DeepEval automated tests (LLM-as-caller + LLM-as-judge)
    └── eval_results_*.json  # Evaluation run results (scores + full transcripts)
```

## Voice Pipeline

| Component | Primary | Fallback |
|-----------|---------|----------|
| **STT** | Deepgram nova-3 (Mumbai, Hindi) | Sarvam saaras:v3 |
| **LLM** | OpenAI gpt-4.1-mini (temp=0.5, 2s timeout) | Anthropic Claude Haiku |
| **TTS** | Cartesia sonic-3 (Ayush voice, Hindi) | Sarvam bulbul:v3-beta |
| **VAD** | Silero (min_silence=0.35s) | — |
| **Turn Detection** | LiveKit MultilingualModel (threshold=0.35) | — |

## Lead Scoring (CHAMP)

Deterministic scoring computed after each call (not LLM-generated):

| Pillar | Max | What's Measured |
|--------|-----|----------------|
| **C**hallenges | 25 | Pain points with business impact |
| **A**uthority | 25 | Decision maker vs influencer |
| **M**oney | 25 | Budget range disclosed |
| **P**riority | 25 | Timeline to start |

Thresholds: >= 75 Qualified, 50-74 Warm, < 50 Not Qualified

## Architecture

**Single Rich Agent** pattern (not rigid task pipeline). Only 3 quick pre-tasks with hard exits, then the LLM drives the entire conversation dynamically through discovery, pitch, and close — like a real sales consultant.

All data capture tools store in-memory (`session.userdata`). Zero CRM calls during conversation. Everything flushed to CRM in parallel on disconnect via `asyncio.gather()`.

## License

Use according to your organization's policy.
