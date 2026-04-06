# PRD: Netmaxims Lead Qualification Voice Agent

> **Living Document** — Updated with every code change so any team member can understand the full project state.
>
> **Last Updated:** 2026-04-04

---

## 1. Project Overview

### What
An AI voice agent that fetches leads from a CRM, calls them, qualifies them through natural Hindi/English conversation, filters qualified vs junk leads, and logs results back to the CRM. For qualified leads, it books meetings with the human sales team.

### Why
Netmaxims Technologies (Faridabad) manually calls leads to qualify them for their software services. This is time-consuming (~15-20 min per lead), inconsistent, and most leads are junk. The AI agent automates this, saving hours daily and ensuring every lead gets a professional, consistent qualification call.

### For Whom
**Client:** Netmaxims Technologies — a software services company (web/mobile app dev, e-commerce, digital marketing, staff augmentation). Est. 2003, 250+ employees, 3100+ projects, 40+ countries.

**End Users:** Netmaxims' sales team — the agent qualifies leads so human sales reps only spend time on high-potential opportunities.

### Timeline
- **Demo deadline:** 3-4 days from 2026-03-28
- **Status:** Core implementation complete, testing + CRM deployment pending

---

## 2. Architecture

### High-Level Flow
```
TwentyCRM (leads) → demo_runner.py (fetch lead) → call_context.json → agent.py (voice call via LiveKit) → CRM (results)
```

### Design Pattern: Single Rich Agent (not rigid task pipeline)
Based on research of SalesGPT, Bland AI, Vapi, Retell AI — the agent uses a **single rich system prompt with embedded stage awareness**. The LLM dynamically manages conversation flow (discovery → pitch → close) based on conversation history. This produces natural, human-like conversations where every question adapts to the user's last answer.

Only 3 quick pre-tasks with hard exit points, then the main agent takes over:
```
VerifyLeadTask (15s) → RecordingConsentTask (10s) → HookPermissionTask (20s) → MAIN AGENT (dynamic conversation)
```

### Why Not Rigid Task Pipeline?
- Fixed tasks = fixed questions = robotic conversation
- Can't ask follow-up questions based on answers across task boundaries
- Real sales agents tested online have fully dynamic flows
- SalesGPT and industry leaders use single-prompt stage awareness

---

## 3. Tech Stack

| Component | Technology | Details |
|---|---|---|
| **Framework** | LiveKit Agents v1.4.5 (Python) | Voice agent orchestration |
| **STT (Primary)** | Deepgram nova-3 | Mumbai colocated, Hinglish, smart_format, 25ms endpointing |
| **STT (Fallback)** | Sarvam saaras:v3 | Auto language detection |
| **LLM (Primary)** | OpenAI gpt-4.1-mini | temperature=0.5, 2s timeout |
| **LLM (Fallback)** | Anthropic Claude Haiku | claude-haiku-4-5-20251001 |
| **TTS (Primary)** | Cartesia sonic-3 | Ayush voice, Hindi, speed=1.1x |
| **TTS (Fallback)** | Sarvam bulbul:v3-beta | Rahul voice, Hindi |
| **VAD** | Silero | min_silence=0.35s |
| **Turn Detection** | LiveKit MultilingualModel | threshold=0.35 |
| **CRM** | TwentyCRM (open-source) | Self-hosted via Docker, REST API |
| **CRM Client** | httpx (async) | Non-blocking HTTP, deferred writes |
| **Language** | Hindi + English (Hinglish) | Both fully supported |

---

## 4. File Structure

```
Netmaxims_Demo/
├── agent.py                    # Main agent — system prompt, pipeline, tools, flush logic
├── crm.py                      # TwentyCRM async HTTP client (replaces db.py)
├── demo_runner.py              # Fetch next CRM lead → write to call_context.json
├── requirements.txt            # Python dependencies
├── PRD.md                      # This file — living project documentation
├── .env                        # API keys and CRM credentials (not committed)
├── data/
│   ├── call_context.json       # Current lead context for the call (populated by demo_runner.py)
│   └── call_results.json       # All call results (appended after each call — works without CRM)
├── tasks/
│   ├── __init__.py             # Exports: VerifyLeadTask, RecordingConsentTask, HookPermissionTask
│   ├── verify_lead.py          # Task 1: Confirm identity (verified / wrong_number / not_available)
│   ├── recording_consent.py    # Task 2: Get call recording consent (yes / no)
│   └── hook_permission.py      # Task 3: Inbound warm opener / outbound intro + "2 min hai?"
├── db.py.bak                   # Old PostgreSQL client (automobile agent, kept for reference)
└── tasks/*.bak                 # Old automobile task files (kept for reference)
```

---

## 5. Lead Types

| Type | Source | % of Leads | Opener Style |
|---|---|---|---|
| **Inbound** | Website forms, social media, referrals, LinkedIn, events | ~70% | Warm: "Aapne hamare website se inquiry ki thi..." (they know the brand) |
| **Outbound** | Calling campaigns | ~30% | Brief intro: "Hum Netmaxims Technologies se hain, software solutions provide karte hain..." |

The `inquiry_source` field in `call_context.json` determines which opener is used. The system prompt dynamically injects only the relevant context block (inbound or outbound).

---

## 6. Qualification Criteria

### QUALIFIED → Book meeting (~20-30% of leads) (CRM: MEETING_BOOKED)
ALL must be true: genuine specific need + concrete requirements + some timeline + decision maker access.
Not just "one positive line" -- agent must confirm specifics before booking. Qualified leads close at 40% vs 11% for unqualified.
- **Action:** Book meeting, create Opportunity in CRM, create follow-up Task

### WARM → Follow up later (~30-40% of leads) (CRM: CALLBACK_SCHEDULED)
Genuine interest but NOT meeting-ready: budget unclear, needs boss check, early research stage, was busy.
- **Action:** Schedule specific follow-up date, log reason and requirements gathered so far

### DISQUALIFIED → Filter out (~30-40% of leads) (CRM: DISQUALIFIED)
Wrong number, spam, no real need ("bas aise hi"), outside scope, unrealistic expectations.
- **Action:** Politely close, log disqualification reason

---

## 7. Conversation Flow

### Pre-Tasks (Quick, with hard exits)
1. **VerifyLeadTask** — "Kya main {name} ji se baat kar raha hoon?"
   - Wrong number → apologize, CRM: WRONG_NUMBER, hang up
   - Not available → CRM: CALLBACK_SCHEDULED, hang up
   - Verified → continue

2. **RecordingConsentTask** — "Call record kar sakta hoon?"
   - Yes/No → store in session, continue

3. **HookPermissionTask** — Opener + "Kya 2 minute baat kar sakte hain?"
   - Not convenient → schedule callback, hang up
   - Yes → continue to main conversation

### Main Conversation (LLM-driven, dynamic)
The system prompt guides the LLM through 3 stages:

**DISCOVERY** — Understand their needs deeply
- What they want to build, what problem they're solving
- Scale, features, team size, timeline, budget, decision maker
- Dynamic questions based on answers (not a checklist)
- Tools: `record_requirement()`, `record_pain_point()`

**SOLUTION PRESENTATION** — Position Netmaxims
- Reflect their needs back
- Share relevant industry insight
- Connect Netmaxims capabilities to their pain
- Social proof (3100+ projects)

**CLOSE** — Book meeting or handle objections
- Assumptive close: "Tuesday 2 PM ya Thursday 10 AM?"
- Objection handling for: too expensive, already have vendor, not now, send info, boss check
- Tools: `book_meeting()`, `schedule_followup()`, `mark_not_interested()`

---

## 8. Data Capture & CRM Integration

### Zero-Latency Pattern
All data capture tools store in `session.userdata` (in-memory lists). **Zero CRM calls during conversation.** All data is flushed to CRM on disconnect via `flush_call_data()` using `asyncio.gather()` for parallel writes.

### Tools Available to LLM
| Tool | Purpose | Storage |
|---|---|---|
| `record_requirement(category, detail, raw_response)` | Capture requirements as they surface | `session.userdata["requirements"]` list |
| `record_pain_point(pain, business_impact)` | Capture pain points | `session.userdata["pain_points"]` list |
| `book_meeting(preferred_date, preferred_time, notes)` | Book meeting with sales team | `session.userdata["meeting_booked"]` |
| `schedule_followup(callback_date, reason, notes)` | Schedule callback | `session.userdata["pending_callback"]` |
| `mark_not_interested(reason)` | Mark lead as not interested | `session.userdata["not_interested"]` |
| `EndCallTool` | Graceful call termination | Triggers disconnect → CRM flush |

### CRM Operations on Disconnect (`flush_call_data`)
1. Compute qualification score (CHAMP algorithm)
2. Determine lead stage (MEETING_BOOKED / QUALIFIED / CALLBACK_SCHEDULED / DISQUALIFIED)
3. Parallel CRM writes via `asyncio.gather()`:
   - `update_lead_status()` — update Person record with score, stage, outcome
   - `create_lead_note()` — attach call summary with all requirements/pain points
   - `create_opportunity()` — for qualified leads with meetings
   - `create_followup_task()` — for meetings and callbacks
   - `mark_lead_disqualified()` — for rejected leads with reason

### CRM: TwentyCRM
- **Deployment:** Self-hosted via Docker Compose (2GB+ RAM)
- **API:** REST API with Bearer token auth
- **Custom Fields on People:** leadStage, qualificationScore, interestedService, budgetRange, timeline, callOutcome, lastCalledAt

---

## 9. Lead Scoring: CHAMP Algorithm

Deterministic Python function (NOT LLM-computed) for auditability. Each pillar max 25 points = 100 total.

| Pillar | Factor | Points | Source |
|---|---|---|---|
| **C**hallenges (25) | Pain with business impact stated | 25 | `record_pain_point()` |
| | Pain identified, no impact | 15 | |
| | No pain captured | 0 | |
| **A**uthority (25) | CEO/founder/owner/director | 25 | `record_requirement("decision_maker")` |
| | Influencer, not final DM | 15 | |
| | Unknown | 5 | |
| **M**oney (25) | Budget >= 5L | 25 | `record_requirement("budget")` |
| | Budget disclosed, lower | 15 | |
| | Not discussed | 0 | |
| **P**riority (25) | Immediate / this month | 25 | `record_requirement("timeline")` |
| | 1-3 months | 20 | |
| | 3-6 months | 10 | |
| | Beyond 6 months | 5 | |

**Thresholds:** >= 75 QUALIFIED, 50-74 WARM, < 50 NOT QUALIFIED

---

## 10. Agent Persona

- **Name:** Arjun (male, matches Cartesia "Ayush" voice)
- **Role:** Senior Business Consultant at Netmaxims Technologies
- **Personality:** Consultative, curious, confident, not pushy
- **Language:** Hinglish (Hindi in Devanagari + English in Latin)
- **Response format:** Max 2-3 sentences, one question per turn, under 40 words

---

## 11. Environment Variables (.env)

```
# LiveKit
LIVEKIT_URL=wss://...
LIVEKIT_API_KEY=...
LIVEKIT_API_SECRET=...

# LLM
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...

# STT
DEEPGRAM_API_KEY=...
SARVAM_API_KEY=...

# TTS
CARTESIA_API_KEY=...

# CRM (TwentyCRM)
TWENTY_CRM_URL=http://localhost:3000
TWENTY_CRM_API_KEY=<from Settings > API & Webhooks>
```

---

## 12. How to Run

### Development (LiveKit Playground)
```bash
pip install -r requirements.txt
python agent.py dev
# Join via https://agents-playground.livekit.io
```

### Console Mode (Microphone + Speaker)
```bash
python agent.py console
```

### With CRM Lead
```bash
python demo_runner.py              # fetch next NEW lead from CRM
python demo_runner.py <person_id>  # fetch specific lead
python agent.py dev                # start agent with loaded lead
```

---

## 13. Demo Flow (for Netmaxims presentation)

1. **Show CRM** — 6-8 leads in NEW status
2. **Hot lead** (5-7 min) — Full conversation: verify → discover needs dynamically → pitch → book meeting → show CRM: MEETING_BOOKED, score 90, opportunity created
3. **Cold lead** (2 min) — Wrong number → quick exit → CRM: DISQUALIFIED
4. **Warm lead** (3 min) — "Not now" → probe objection → schedule follow-up → CRM: CALLBACK_SCHEDULED
5. **Impact** — Show CRM board sorted by stage. "10 minutes, 3 leads processed, 1 meeting booked."

---

## 14. Future Roadmap

- [ ] Twilio integration for real PSTN phone calls (currently LiveKit WebRTC only)
- [ ] Batch calling — process multiple leads automatically from CRM queue
- [ ] Analytics dashboard — call metrics, conversion rates, objection patterns
- [ ] Multi-channel follow-up — automated email/WhatsApp after calls
- [ ] Call recording & transcript storage in CRM
- [ ] Configurable qualification criteria per client
- [ ] A/B testing for different system prompts / conversation approaches

---

## 15. Changelog

| Date | Change | Files Affected |
|---|---|---|
| 2026-03-28 | Initial project setup — repurposed automobile voice assistant | All files |
| 2026-03-29 | Core implementation complete: agent.py rewrite, CRM client, 3 tasks, demo runner, PRD | agent.py, crm.py, tasks/*, demo_runner.py, PRD.md |
| 2026-03-29 | Fixed: LLM not calling data capture tools — added mandatory Tool Calling section to system prompt | agent.py |
| 2026-03-29 | Clarified close logic: LLM decides meeting/followup/close from conversation context (score is post-call CRM metric only) | agent.py |
| 2026-03-29 | Stricter qualification: only ~20-30% get meetings (need+requirements+timeline+authority), rest go to nurture or disqualify | agent.py, PRD.md |
| 2026-03-29 | Added TEST_SCRIPTS.md with 10 realistic test personas + edge cases + scoring checklist | TEST_SCRIPTS.md |
| 2026-03-29 | Improved discovery: problem-first flow, 1 question per turn, deeper follow-ups, two paths (existing problem vs new project) | agent.py |
| 2026-03-30 | Aligned prompt enums with scoring: authority (DECISION_MAKER/INFLUENCER/UNKNOWN), budget (UNDER_5L/5L_TO_15L/15L_TO_50L/ABOVE_50L), timeline (IMMEDIATE/1_TO_3_MONTHS/3_TO_6_MONTHS/BEYOND_6_MONTHS) | agent.py |
| 2026-03-30 | Added local JSON dump: all call results saved to data/call_results.json on disconnect (works without CRM) | agent.py |
| 2026-03-30 | Added guardrail: agent cannot offer to send proposals/documents — only book meeting, schedule followup, or close | agent.py |
| 2026-03-30 | Fixed timeline confusion: clarified timeline = when to START, not project duration | agent.py |
| 2026-03-30 | Enforced pain point capture: agent must capture at least 1 pain point before moving to pitch | agent.py |
| 2026-03-30 | Major: Adaptive discovery — hot leads 3-4 Qs, warm 5-7 Qs, cold 8-10 Qs. Interleave value between questions. No premature technical scoping. Dynamic close timing | agent.py |
| 2026-03-30 | Fixed scripted close: "Tuesday 2 PM ya Thursday 10 AM" replaced with dynamic date suggestion based on today's date | agent.py |
| 2026-03-30 | Fixed tool calling: expanded pain_point triggers (any negative statement = pain), multi-tool per turn, explicit trigger words for each category | agent.py |
| 2026-03-30 | Value interleaving: service-specific examples from Netmaxims research (Clutch, cross-platform stats, SEO ROI), TTS-friendly format (no symbols) | agent.py |
| 2026-03-30 | Added objection rule: if prospect declines meeting, don't push — schedule follow-up for warm leads only | agent.py |
| 2026-03-30 | Fixed: EndCallTool not called after goodbye — added explicit instruction to end call after final action + no pending questions | agent.py |
| 2026-03-30 | Fixed: duplicate tool calls — agent must not re-capture data already stored in previous turns | agent.py |
| 2026-03-30 | Fixed: budget enum violation — reinforced ONLY exact enum values allowed, no custom buckets | agent.py |
| 2026-03-30 | Fixed: validation phrase repetition — agent must rotate between "Samajh gaya", "Bilkul", "Theek hai", "Clear hai" etc. | agent.py |
| 2026-04-01 | Fixed: repeated opening question after goodbye — replaced EndCallTool with custom end_call function_tool. Root cause: EndCallTool returned end_instructions as tool output, LLM generated a "tool reply" that restarted conversation. Custom tool uses delayed shutdown (5s) to let goodbye play, then disconnects without triggering tool reply | agent.py |
| 2026-04-01 | Fixed: zero data capture during calls — strengthened tool calling instruction with explicit failure mode warning. LLM was having great conversations but not calling record_requirement/record_pain_point tools | agent.py |
| 2026-04-01 | Added trust-building: Acknowledge-Prove-Bridge pattern for past bad experience objections. Agent pauses discovery to address trust before continuing. Added 6 real Netmaxims case studies as one-liner proof points (event, field service, transport, healthcare, education, AI) from netmaxims.com/case-studies | agent.py |
| 2026-04-01 | Fixed: content=null silence bug — added silence watchdog using function_tools_executed event. If LLM calls tools without speaking (content=null), watchdog detects 4s silence and forces generate_reply(). Skips end_call tool. Root cause: LLM sometimes generates tool-only responses ignoring TOOL DISCIPLINE prompt | agent.py |
| 2026-04-01 | Enhanced: silence watchdog now context-aware. Different recovery prompts based on conversation state: meeting confirmation, follow-up scheduling, lead disqualification, or discovery continuation. No tool names exposed to user. Prompts feel natural, not like recovery. | agent.py |
| 2026-04-01 | Fixed: TTS 1.5x speed inconsistency — Sarvam output at 16kHz was resampled to Cartesia's 24kHz (16k/24k = 1.5x). Fixed by setting Sarvam speech_sample_rate=24000 to match. Also reset speed/pace from 1.1 to 1.0 on both providers (Cartesia speed is experimental, varies per utterance) | agent.py |
| 2026-04-01 | ROOT CAUSE FIX: content=null silence — all tools returned None, so framework skipped re-call (reply_required=fnc_out is not None). Changed all tools to return str, triggering framework's built-in LLM re-call loop. Watchdog kept as safety net but should rarely fire now. This was causing 8 watchdog triggers per call in a cascading loop. | agent.py |
| 2026-04-01 | Fixed: decision maker question skipped for cold/exploring leads — was awkward to ask authority when no real need exists. Topic #8 now explicitly WARM/HOT leads only. COLD track restricted to topics 1-3. BEFORE PITCH requirements updated: "who decides" asked only after need is confirmed, not as a discovery gate. | agent.py |
| 2026-04-01 | Fixed: meeting booked without user confirmation — agent called book_meeting() while offering time slots instead of waiting for "haan/theek hai". Added explicit WAIT-FOR-YES rule before book_meeting() call. | agent.py |
| 2026-04-01 | Fixed: budget question too scripted — agent was exposing internal enum buckets ("Under 5L, 5-15L, ya zyada?"). Now asks naturally, never exposes categories. When prospect asks pricing, agent deflects to meeting ("team exact estimate degi"). | agent.py |
| 2026-04-01 | Fixed: date localization — agent said "Thursday" for tomorrow instead of "kal". Added natural Hinglish temporal words: "kal", "parson", "agle Monday". Bare day names replaced with natural relative references. | agent.py |
| 2026-04-01 | Added: natural conversational fillers — "अच्छा...", "हम्म...", "हाँ जी...", "बिल्कुल..." before ~1 in 3 responses. Production agents (Bland AI, Vapi, Retell) use prompt-level fillers for backchanneling. Varied contextually, skipped during direct moments (objections, closing). | agent.py |
| 2026-04-01 | TwentyCRM integration complete — crm.py rewritten to match actual REST API (filter syntax, bodyV2 for notes, response parsing). crm_setup.py creates 8+1 custom fields on Person + seeds 6 Indian demo leads with companies and inquiry details. Simplified lead stages to 4: NEW, CONTACTED, MEETING_BOOKED, DISQUALIFIED. Existing CRM data untouched. | crm.py, crm_setup.py, agent.py, demo_runner.py |
| 2026-04-02 | Fixed: LLM not capturing timeline and decision_maker via tools despite hearing them. Added explicit trigger examples ("2-3 mahine"→1_TO_3_MONTHS, "main CTO hoon"→DECISION_MAKER) with "Call IMMEDIATELY, do NOT skip" emphasis. Also fixed discovery-after-pitch: agent was asking decision maker question AFTER already offering meeting slots. Added rule: "Once you pitch, do NOT go back to discovery." | agent.py |
| 2026-04-02 | Fixed: TTS reading numbers as individual digits ("panch shunya shunya" for 500). Added NUMBERS rule — all digits must be spelled out in Devanagari ("पाँच सौ", "तीन हज़ार"). Converted all spoken examples (industry insights, case studies, value interleaving, objection handling) from digits to Devanagari words. | agent.py |
| 2026-04-02 | Fixed: agent speaking in paragraphs during discovery — recapping everything the prospect said before asking next question. Added BAD/GOOD examples showing the exact failure pattern. Tightened Response Format to "Max 2 sentences during discovery: one acknowledgment + one question. Under 35 words." Also added budget to BEFORE PITCH checklist (was being skipped). Pitch and close must be separate turns. | agent.py |
| 2026-04-02 | Fixed: LLM hallucinating timeline — agent said "Abhi start karna chahte hain, samajh gaya" when user never said that. Root cause: timeline trigger was too aggressive ("Call IMMEDIATELY, do NOT skip") causing LLM to infer urgency from present-tense pain description. Fix: changed to "Call ONLY when user EXPLICITLY states a timeline. Do NOT infer from context." Also added guardrail: "NEVER PUT WORDS IN THE USER'S MOUTH." | agent.py |
| 2026-04-03 | Fixed: "inquiry" TTS mispronunciation — changed to "contact kiya tha" in hook_permission.py. Fixed digits read as individual characters ("panch shunya shunya") — added NUMBERS rule for Devanagari words. | tasks/hook_permission.py, agent.py |
| 2026-04-03 | Fixed: agent self-assigning callback dates without user agreeing. Added WAIT-FOR-USER-TIMEFRAME rule. "Main khud contact kar lunga" now triggers mark_not_interested(), not callback. | agent.py |
| 2026-04-03 | Fixed: flush_call_data crash (AttributeError: 'NoneType' has no attribute 'get') — meeting datetime lines were outside `if meeting:` block. Also fixed CRM task showing wrong time (UTC vs IST) by passing full IST datetime `T{time}:00+05:30`. | agent.py |
| 2026-04-03 | Tightened endpointing: min_silence_duration 0.35→0.25, min_endpointing_delay 0.2→0.1, max_endpointing_delay 0.6→0.4. Previous values commented for rollback. | agent.py |
| 2026-04-03 | Added DeepEval automated testing — LLM-as-caller (GPT-4o-mini) + LLM-as-judge (GPT-4o-mini) + production agent (GPT-4.1-mini). 7 personas (2 hot, 2 warm, 1 disqualified, 2 edge cases), 7 metrics (completeness, role adherence, qualification quality, tool accuracy, Hinglish naturalness, brevity, compliance). Results saved to tests/eval_results_*.json. | tests/test_agent_eval.py |
| 2026-04-03 | Eval-driven fix: cold lead graceful exit — agent was probing 10 turns after "no need" instead of closing in 3-4. Added 3-step exit: acknowledge → plant one seed → warm goodbye. Also fixed mark_not_interested tool docstring that was blocking early calls ("NEVER call after first no" → now allows immediate call for zero-need cold leads). | agent.py |
| 2026-04-03 | Eval-driven fix: case studies not used in trust objections — agent deflected 3 times with "meeting mein batayenge" instead of using the real case studies already in the prompt. Reinforced: USE a case study verbally, don't defer to meeting. | agent.py |
| 2026-04-03 | Eval-driven fix: pain point recorded from neutral statements — agent captured "manually karte hain" as pain when user was just answering factually, not complaining. Tightened: only record when user expresses frustration, not neutral descriptions. | agent.py |
| 2026-04-03 | Eval-driven fix: warm leads getting meetings instead of callbacks — research showed callbacks convert 3x better for warm leads (70-80% show rate vs 45-55%). Made schedule_followup the default for warm leads (budget unclear, not DM, vague timeline). Meeting only when ALL BANT criteria met or lead explicitly asks. Added budget-realistic check to meeting criteria. | agent.py |
