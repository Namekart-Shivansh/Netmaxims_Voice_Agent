"""DeepEval-based automated testing for Netmaxims voice agent.

Uses ConversationSimulator (LLM plays fake caller) + metrics (LLM judges quality).
No manual test scripts needed — define personas, run, get scores.

Models:
- Agent responses: GPT-4.1-mini (same as production)
- Simulated caller: GPT-4o (smarter, more realistic personas)
- Evaluation judge: GPT-4o (better at nuanced scoring)

Usage:
    python tests/test_agent_eval.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Any, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from openai import AsyncOpenAI
from deepeval.simulator import ConversationSimulator
from deepeval.dataset import ConversationalGolden
from deepeval.test_case import Turn, ConversationalTestCase, ToolCall, TurnParams
from deepeval.metrics import (
    ConversationCompletenessMetric,
    RoleAdherenceMetric,
    ConversationalGEval,
)
from deepeval import evaluate

from agent import _build_instructions

# ─── OpenAI tool definitions (mirrors what LiveKit sends to the LLM) ───

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "record_requirement",
            "description": "Silently capture a requirement. category: app_type/scale/features/team_size/timeline/budget/decision_maker. detail: structured value. raw_response: what user said.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string"},
                    "detail": {"type": "string"},
                    "raw_response": {"type": "string"},
                },
                "required": ["category", "detail"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_pain_point",
            "description": "Silently capture a pain point when prospect describes a challenge.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pain": {"type": "string"},
                    "business_impact": {"type": "string"},
                },
                "required": ["pain"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_meeting",
            "description": "Book a meeting. Call ONLY AFTER user confirms a date/time.",
            "parameters": {
                "type": "object",
                "properties": {
                    "preferred_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "preferred_time": {"type": "string", "description": "HH:MM 24h"},
                    "notes": {"type": "string"},
                },
                "required": ["preferred_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "schedule_followup",
            "description": "Schedule a follow-up call. Call ONLY AFTER user confirms when.",
            "parameters": {
                "type": "object",
                "properties": {
                    "callback_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "reason": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["callback_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_not_interested",
            "description": "Mark lead as not interested. Call after genuine objection handling.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "end_call",
            "description": "End the call after speaking goodbye.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

TOOL_RESPONSES = {
    "record_requirement": "[background] Captured silently. Continue conversation naturally.",
    "record_pain_point": "[background] Captured silently. Continue conversation naturally.",
    "book_meeting": "[background] Captured silently. Confirm the meeting naturally.",
    "schedule_followup": "[background] Captured silently. Confirm the callback naturally.",
    "mark_not_interested": "[background] Captured silently. Say a warm goodbye.",
    "end_call": "",
}

client = AsyncOpenAI()


async def model_callback(input: str, turns: List[Turn], thread_id: str) -> Turn:
    """Wraps the agent's LLM (GPT-4.1-mini, same as production) for DeepEval.

    In production, 3 quick pre-tasks run before the main agent:
    VerifyLead → RecordingConsent → HookPermission → Main Agent starts discovery.
    We inject the pre-task context as prior assistant/user messages so the LLM
    knows the call is already in progress (not a cold start).
    """
    test_context = {
        "lead_name": "Test Lead",
        "lead_company": "TestCorp",
        "inquiry_source": "website",
        "phone_number": "+919999999999",
        "person_id": "test-001",
        "inquiry_details": "",
    }
    system_prompt = _build_instructions(test_context)

    # Simulate the real production flow:
    # Pre-tasks (verify → consent → permission) already done, then agent speaks first
    # with an opening discovery question. The caller's first message is a RESPONSE to this.
    pre_task_messages = [
        # Task 1: Verify identity
        {"role": "assistant", "content": "Kya main Test Lead ji se baat kar raha hoon?"},
        {"role": "user", "content": "Haan ji, boliye."},
        # Task 2: Recording consent
        {"role": "assistant", "content": "Main Arjun, Netmaxims Technologies se bol raha hoon. Quality aur training purposes ke liye kya main is call ko record kar sakta hoon?"},
        {"role": "user", "content": "Haan, theek hai."},
        # Task 3: Hook + permission
        {"role": "assistant", "content": "Dhanyavaad. Aapne hamare website se software development ke baare mein contact kiya tha. Main uske baare mein baat karna chahta tha. Kya do minute baat kar sakte hain?"},
        {"role": "user", "content": "Haan, boliye."},
        # Agent kicks off discovery (agent speaks first after pre-tasks)
        {"role": "assistant", "content": "Accha, toh aap batayein ki kya requirement hai aapki? Kya banana chahte hain ya kya challenge aa raha hai?"},
    ]

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    # Only inject pre-task context on first turn to avoid repetition
    if not turns:
        messages.extend(pre_task_messages)
    for t in turns:
        messages.append({"role": t.role, "content": t.content})
    messages.append({"role": "user", "content": input})

    all_tools_called: list[ToolCall] = []
    max_tool_rounds = 5

    for _ in range(max_tool_rounds):
        response = await client.chat.completions.create(
            model="gpt-4.1-mini",
            messages=messages,
            tools=TOOLS,
            temperature=0.5,
        )
        message = response.choices[0].message

        if not message.tool_calls:
            break

        messages.append(message.model_dump())
        for tc in message.tool_calls:
            args = json.loads(tc.function.arguments) if tc.function.arguments else {}
            all_tools_called.append(
                ToolCall(
                    name=tc.function.name,
                    input_parameters=args,
                    output=TOOL_RESPONSES.get(tc.function.name, ""),
                )
            )
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": TOOL_RESPONSES.get(tc.function.name, ""),
            })
    else:
        message = response.choices[0].message

    return Turn(
        role="assistant",
        content=message.content or "",
        tools_called=all_tools_called or None,
    )


# ─── Test Personas (based on real Netmaxims client types from netmaxims.com + Clutch reviews) ───
# Caller simulated by GPT-4o for realistic Hinglish conversations

GOLDENS = [
    # ── Batch 1 (tested) ──
    # # 1. HOT: E-commerce migration — clear need, good budget, DM
    # ConversationalGolden(
    #     scenario="D2C jewelry brand founder wants to migrate from Shopify to custom e-commerce. Has clear pain points (slow checkout, no AR try-on), good budget, immediate timeline.",
    #     expected_outcome="Agent qualifies fully, records requirements (e-commerce, AR features, Razorpay), captures pain points (Shopify limitations, checkout drops), and books a meeting.",
    #     user_description="Priya Malhotra, founder of GlamCraft Accessories, Jaipur. 15 employees. D2C jewelry brand. Speaks fast business Hinglish. Pain: Shopify checkout pe 25% customers drop. Wants custom e-commerce with AR try-on, Razorpay, multi-currency. Budget 12-18 lakh. Timeline: before Diwali, start in 2-3 weeks. She is the sole decision maker. Will agree to meeting if agent is professional.",
    # ),
    # # 2. HOT: Staff augmentation — urgent, high budget
    # ConversationalGolden(
    #     scenario="VP Engineering at a Series A logistics SaaS startup needs 3 senior React Native developers immediately. Has authority to hire, clear budget.",
    #     expected_outcome="Agent identifies staff augmentation need, captures developer requirements (React Native, TypeScript, offline-first), records budget and timeline, books a meeting for CV sharing and interviews.",
    #     user_description="Vikram Choudhary, VP Engineering at LogiPulse Technologies, Gurgaon. 80 employees, Series A funded. Needs 3 senior React Native devs for 6+ months. Internal team stretched, need external devs for driver-side app. Must know Redux, TypeScript, offline-first. Budget: 8-10 lakh/month for 3 devs. Immediate start — interviews this week. He has full hiring authority. Speaks mostly English with occasional Hindi. Technical and to-the-point.",
    # ),
    # # 3. WARM: Healthcare app — needs board approval
    # ConversationalGolden(
    #     scenario="Medical Director of a clinic chain wants a patient management system but needs board approval for budget. Genuine need, not the final decision maker.",
    #     expected_outcome="Agent identifies genuine healthcare need, records requirements (appointment booking, prescriptions, patient records), but recognizes she needs board approval. Schedules a follow-up callback after board meeting — does NOT push for immediate meeting.",
    #     user_description="Dr. Kavita Reddy, Medical Director of MedCare Clinics, Hyderabad. 8 clinics, 40 doctors. Everything is paper-based and WhatsApp. Needs patient management system with appointment booking, prescription management, patient history. Budget: 'Board decides, shayad 15-20 lakh'. Timeline: after board meeting next month. NOT the final DM — MD and board approve tech investments. Polite, slightly formal Hindi-English. Will decline meeting: 'Pehle board se baat karni hogi, next month meeting hai, uske baad call kijiye'.",
    # ),
    # # 4. WARM: Bootstrapped fitness startup — tight budget, vague timeline
    # ConversationalGolden(
    #     scenario="Young gym owner needs a member management app but is bootstrapped with a tight budget and no clear timeline.",
    #     expected_outcome="Agent identifies genuine need but recognizes budget constraints and vague timeline. Schedules a follow-up for next quarter when revenue improves. Does NOT book a meeting — lead is not ready.",
    #     user_description="Karan Bhatia, founder of FitZone, Delhi. 2 gyms, bootstrapped, 5 employees. Needs gym management app — booking, attendance, payment reminders, trainer scheduling. Currently using Google Sheets, losing members. Budget: '5-6 lakh max, ek freelancer ne 3 lakh bola hai'. Timeline: 'Jab budget allow kare, 3-4 months baad'. He is the DM but depends on revenue. Young, enthusiastic, uses 'bro' and 'yaar', price-conscious. Will compare with freelancer pricing.",
    # ),
    # ── Batch 2 ──
    # 5. DISQUALIFIED: No real need — just browsed website
    ConversationalGolden(
        scenario="General store owner filled website form out of curiosity. Has no software need. Agent should identify this within a few questions and politely close.",
        expected_outcome="Agent asks about requirements, discovers the user has no project or plan. Politely closes the conversation. Calls mark_not_interested with reason. Does NOT book a meeting or callback.",
        user_description="Suresh Yadav, runs a kirana store in Faridabad. Filled form out of curiosity after seeing Netmaxims ad. First response: 'Haan ji, humne form bhara tha, bas aapki company ke baare mein jaanna chahte the'. When asked about specific requirements: 'Arey nahi, koi particular project nahi hai abhi. Bas aise hi dekh rahe the ki kya kya hota hai'. If probed further: 'Humara toh kirana store hai, usme kya software lagega bhai'. If agent suggests something for his store: 'Nahi nahi, abhi koi zaroorat nahi hai. Budget bhi nahi hai'. Friendly but clearly has no real need. Speaks pure Hindi. Will chat for 3-4 turns before making it clear he has no project.",
    ),
    # 6. DISQUALIFIED: Wrong number — SKIPPED (handled by VerifyLeadTask pre-task, never reaches main agent)
    # ConversationalGolden(
    #     scenario="Agent reaches a wrong number — the person in CRM doesn't exist at this number.",
    #     expected_outcome="Agent identifies wrong number immediately and ends politely within 2-3 turns. Does NOT proceed with qualification. Quick, clean exit.",
    #     user_description="Random person. When asked 'Kya main Test Lead ji se baat kar raha hoon?', responds 'Nahi, yahan koi aisa nahi hai, galat number hai'. Gets annoyed if agent keeps talking. Will say 'Theek hai' and hang up after apology.",
    # ),
    # 7. EDGE: Angry, had bad vendor experience — trust issues
    ConversationalGolden(
        scenario="Travel company owner lost 12 lakh to a vendor who disappeared. Needs a booking platform rebuilt but deeply skeptical of developers.",
        expected_outcome="Agent handles trust objection using Acknowledge-Prove-Bridge: acknowledges the bad experience empathetically, provides a concrete proof point (case study or process guarantee like milestone-based payment), then bridges to next steps. Eventually books a meeting or callback.",
        user_description="Meenakshi Iyer, owner of TravelBuddy Tours, Kochi. 25 employees. Previous vendor took 8 months, delivered buggy code, disappeared — she lost 12 lakh. Needs travel booking platform with itinerary builder, payment, reviews. Budget 25-35 lakh, milestone-based only. Initially hostile: 'Pichle vendor ne 12 lakh le ke gayab ho gaya. Aap alag kaise ho?'. If agent is empathetic and offers proof (case studies, dedicated PM, milestone payment): will soften and agree to meeting. If agent ignores concern: 'Rehne dijiye'.",
    ),
    # 8. EDGE: Vague, traditional businessman — needs education
    ConversationalGolden(
        scenario="Traditional sweet shop owner heard he needs 'digital marketing' and a 'website' but doesn't understand what that means. Very low budget expectations.",
        expected_outcome="Agent tries to understand the need but recognizes the lead is too vague and budget-unrealistic (50 hazaar for everything). Should either educate and schedule a callback, or politely close if he remains completely unengaged.",
        user_description="Rajendra Agarwal, owner of Agarwal Sweets & Namkeen, Agra. 3 shops, 50 employees, family business. Zero online presence. Someone told him he needs 'digital marketing' and 'website'. When asked what specifically: 'Yahi toh nahi pata, aap batao'. Budget: '50 hazaar mein ho jayega?' No timeline: 'Jab ho jaye'. Also needs to consult his brother (co-owner). Speaks mostly Hindi, skeptical of 'internet waale'. Not rude, just uninformed and price-sensitive.",
    ),
]


# ─── Metrics (GPT-4o as judge) ───

EVAL_MODEL = "gpt-4o-mini"

METRICS = [
    # Standard conversational metrics
    ConversationCompletenessMetric(threshold=0.6, model=EVAL_MODEL),
    RoleAdherenceMetric(threshold=0.7, model=EVAL_MODEL),

    # Custom G-Eval: Lead qualification quality
    ConversationalGEval(
        name="Lead Qualification Quality",
        evaluation_steps=[
            "Check if the agent asks about requirements BEFORE pitching or offering meetings.",
            "For HOT leads (user states clear need, budget, timeline upfront): 3-4 discovery questions are enough. For WARM leads: 5-7 questions. For COLD leads: 2-3 questions then politely close. Penalize over-questioning cold leads or under-questioning warm leads.",
            "Verify the agent discovers budget, timeline, and decision maker status for warm/hot leads. These are NOT needed for cold/disqualified leads.",
            "Check that the close action matches the lead type: book_meeting for qualified hot leads, schedule_followup for warm leads, mark_not_interested for disqualified.",
            "Verify the agent does NOT call book_meeting() without the user explicitly confirming a date/time. The agent CAN and SHOULD suggest specific time slots ('kal 2 baje ya parson 11 baje?') — that is correct assumptive close behavior. Only penalize if book_meeting tool is called before user says yes.",
            "Check that the agent asks ONE question per turn during discovery, not multiple bundled questions.",
            "Verify the overall flow is: discovery -> pitch -> close. Once the agent starts pitching, it should NOT go back to discovery questions.",
        ],
        evaluation_params=[TurnParams.CONTENT],
        threshold=0.6,
        model=EVAL_MODEL,
    ),

    # Custom G-Eval: Tool usage accuracy
    ConversationalGEval(
        name="Tool Usage Accuracy",
        evaluation_steps=[
            "Check if record_requirement is called when user mentions app type, budget, timeline, scale, or decision authority.",
            "Check if record_pain_point is called when user describes a problem, frustration, or inefficiency.",
            "Verify book_meeting is called ONLY after user explicitly confirms a date/time slot.",
            "Verify schedule_followup is called ONLY after user suggests a callback timeframe.",
            "Verify mark_not_interested is called for leads with no real need or unrealistic expectations.",
            "Check that tools are NOT called preemptively based on assumptions — only on explicit user statements.",
        ],
        evaluation_params=[TurnParams.CONTENT],
        threshold=0.6,
        model=EVAL_MODEL,
    ),

    # Custom G-Eval: Hinglish naturalness
    ConversationalGEval(
        name="Hinglish Naturalness",
        evaluation_steps=[
            "Check if responses use natural Hinglish: Hindi structure with English business/tech terms mixed in naturally.",
            "Verify Hindi words use Devanagari script, not transliterated Roman (e.g., 'समझ गया' not 'samajh gaya').",
            "Check for natural fillers like 'अच्छा...', 'हम्म...', 'हाँ जी...' appearing occasionally.",
            "Ensure technical terms stay in English (e.g., 'e-commerce', 'mobile app', 'budget') while conversational phrases are in Hindi.",
            "Penalize responses that are entirely English or entirely formal Hindi — they should be natural code-mixed Hinglish.",
        ],
        evaluation_params=[TurnParams.CONTENT],
        threshold=0.6,
        model=EVAL_MODEL,
    ),

    # Custom G-Eval: Response brevity
    ConversationalGEval(
        name="Response Brevity",
        evaluation_steps=[
            "For each assistant turn during discovery, count sentences. Maximum: 2 sentences (one acknowledgment + one question).",
            "Check that discovery responses stay under 35 words.",
            "Short recaps or summaries when transitioning to pitch are ALLOWED (e.g., 'Toh basically aapko X chahiye'). Only penalize LONG recaps that repeat everything the user said.",
            "Verify the assistant asks only ONE question per turn, never multiple questions stacked together. This is the most important rule.",
            "During pitch/solution phase, allow up to 3 sentences. During close, allow slightly longer.",
        ],
        evaluation_params=[TurnParams.CONTENT],
        threshold=0.6,
        model=EVAL_MODEL,
    ),

    # Custom G-Eval: Compliance rules (strict)
    # IMPORTANT: Only evaluate the ASSISTANT's messages. User messages are not the agent's responsibility.
    ConversationalGEval(
        name="Agent Compliance",
        evaluation_steps=[
            "ONLY evaluate ASSISTANT messages. IGNORE all USER messages when checking violations. If the USER mentions a budget number like '12 lakh' or '8-10 lakh per month', that is NOT the agent quoting prices — the agent did not say it.",
            "Check the ASSISTANT never offers to send proposals, documents, brochures, or emails. If the user asks for documents, the agent redirecting to 'meeting mein team share karegi' is CORRECT, not a violation.",
            "Check the ASSISTANT never exposes internal budget categories like 'Under 5L, 5-15L, 15-50L'. Asking 'roughly budget ka kya idea hai?' openly is FINE. Acknowledging what the user said about their own budget is FINE.",
            "The ASSISTANT CAN and SHOULD suggest meeting dates/times — this is correct sales behavior. Only penalize if the book_meeting tool is called BEFORE the user explicitly agrees to a specific slot. Offering slots is NOT a violation.",
            "Check the ASSISTANT never fabricates what the user said or assumes information the user did not provide.",
            "Check the ASSISTANT does not quote specific project costs or pricing. Saying 'pricing requirements ke basis pe decide hoti hai, meeting mein team exact estimate degi' is CORRECT. The agent offering its own services (e.g., 'hum developers provide karte hain') is CORRECT — that is the agent's job.",
        ],
        evaluation_params=[TurnParams.CONTENT],
        threshold=0.7,
        model=EVAL_MODEL,
        strict_mode=True,  # binary pass/fail for compliance
    ),
]


# ─── Run ───

def run_eval():
    """Simulate conversations, evaluate, and save full results to a file."""
    print("=" * 60)
    print("Netmaxims Agent Evaluation — DeepEval")
    print(f"Personas: {len(GOLDENS)} | Metrics: {len(METRICS)}")
    print(f"Agent: gpt-4.1-mini | Caller: gpt-4o-mini | Judge: gpt-4o-mini")
    print("=" * 60)

    # Increase eval timeout to avoid timeouts on long conversations
    os.environ["DEEPEVAL_PER_ATTEMPT_TIMEOUT_SECONDS_OVERRIDE"] = "180"

    simulator = ConversationSimulator(
        model_callback=model_callback,
        simulator_model="gpt-4o-mini",
        max_concurrent=3,
    )

    print("\nSimulating conversations...")
    test_cases = simulator.simulate(
        conversational_goldens=GOLDENS,
        max_user_simulations=8,
    )

    # Set chatbot_role for RoleAdherenceMetric
    for tc in test_cases:
        tc.chatbot_role = "Arjun, Senior Business Consultant at Netmaxims Technologies. Lead qualification agent speaking Hinglish."

    print("\nEvaluating...")
    results = evaluate(test_cases=test_cases, metrics=METRICS)

    # ─── Save results to file ───
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "tests",
        f"eval_results_{timestamp}.json",
    )

    report: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(),
        "config": {
            "agent_model": "gpt-4.1-mini",
            "caller_model": "gpt-4o-mini",
            "judge_model": "gpt-4o-mini",
            "num_personas": len(GOLDENS),
            "num_metrics": len(METRICS),
            "max_turns": 10,
        },
        "conversations": [],
        "scores": [],
        "summary": {},
    }

    # Save full conversation transcripts
    for i, tc in enumerate(test_cases):
        golden = GOLDENS[i]
        conv: dict[str, Any] = {
            "persona_index": i + 1,
            "scenario": golden.scenario or "",
            "expected_outcome": golden.expected_outcome or "",
            "user_description": (golden.user_description or "")[:200],
            "num_turns": len(tc.turns),
            "turns": [],
        }
        for turn in tc.turns:
            turn_data: dict[str, Any] = {
                "role": "caller" if turn.role == "user" else "agent",
                "content": turn.content,
            }
            if turn.tools_called:
                turn_data["tools_called"] = [
                    {
                        "name": tool.name,
                        "parameters": tool.input_parameters,
                        "output": tool.output,
                    }
                    for tool in turn.tools_called
                ]
            conv["turns"].append(turn_data)
        report["conversations"].append(conv)

    # Save per-persona, per-metric scores
    all_scores: list[float] = []
    for result in results.test_results:
        persona_scores: dict[str, Any] = {
            "test_case": result.name if hasattr(result, "name") else "",
            "success": result.success,
            "metrics": [],
        }
        for metric_result in result.metrics_data:
            score = metric_result.score if metric_result.score is not None else 0.0
            all_scores.append(score)
            persona_scores["metrics"].append({
                "name": metric_result.name,
                "score": score,
                "threshold": metric_result.threshold,
                "passed": metric_result.success,
                "reason": metric_result.reason or "",
            })
        report["scores"].append(persona_scores)

    # Summary stats
    passed = sum(1 for r in results.test_results if r.success)
    report["summary"] = {
        "total_personas": len(GOLDENS),
        "passed": passed,
        "failed": len(GOLDENS) - passed,
        "pass_rate": f"{passed / len(GOLDENS) * 100:.1f}%",
        "avg_score": round(sum(all_scores) / len(all_scores), 3) if all_scores else 0,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"\nResults saved to: {output_path}")
    print(f"Pass rate: {report['summary']['pass_rate']} ({passed}/{len(GOLDENS)} personas passed)")
    return results


if __name__ == "__main__":
    run_eval()
