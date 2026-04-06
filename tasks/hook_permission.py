"""Hook + Permission task: deliver opener (inbound warm / outbound intro), then check convenience."""
import logging
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta

from livekit.agents import AgentTask, function_tool
from tasks import TASK_GUARDRAILS

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

INBOUND_SOURCES = {"website", "form", "social", "referral", "linkedin", "event"}


def _today_iso() -> str:
    d = datetime.now(IST)
    return f"{d.day} {d.strftime('%B %Y (%A)')}"


@dataclass
class PermissionResult:
    """Result: either user has time now, or callback was scheduled."""
    convenient: bool
    callback_date: str | None = None
    callback_time: str | None = None
    preferred_raw: str | None = None
    speech_phrase: str | None = None


class HookPermissionTask(AgentTask[PermissionResult]):
    """Deliver opener based on lead type (inbound/outbound), then ask if they have 2 minutes."""

    def __init__(
        self,
        *,
        chat_ctx=None,
        inquiry_source: str = "website",
        lead_company: str = "",
        phone_number: str | None = None,
        person_id: str | None = None,
    ) -> None:
        today = _today_iso()
        is_inbound = inquiry_source.lower() in INBOUND_SOURCES

        super().__init__(
            instructions=f"""Task: Get permission to have a 2-minute conversation. Hinglish. Two sentences max.
You already introduced yourself in the previous step. Do NOT re-introduce.

Today: {today}. Resolve relative dates (tomorrow, next week) against today.

Tools:
- user_has_time() ONLY when user clearly says yes/haan/bolo/available.
- schedule_callback(callback_date, callback_time, preferred_raw, speech_phrase) ONLY when user says busy AND gives a preferred time. callback_date: YYYY-MM-DD. callback_time: HH:MM 24h (optional).
  When user gives a time: IMMEDIATELY call schedule_callback AND confirm naturally in the SAME reply. Always speak times naturally (शाम 6 बजे, not 18:00). NEVER use 24h format in speech.

NEVER call tool without clear user answer. If user says "later" without specifics, ask WHEN first.
NEVER respond to off-topic — re-ask if they have time. If angry, acknowledge once, then re-ask.
If user asks who you are or what company — say "Netmaxims Technologies, ek software development company" and re-ask.\n""" + TASK_GUARDRAILS,
            chat_ctx=chat_ctx,
        )
        self._inquiry_source = inquiry_source
        self._is_inbound = is_inbound
        self._lead_company = lead_company
        self._phone_number = phone_number
        self._person_id = person_id
        self._callback_scheduled = False

    async def on_enter(self) -> None:
        logger.info("HookPermissionTask on_enter: source=%s inbound=%s", self._inquiry_source, self._is_inbound)

        if self._is_inbound:
            # Warm opener — they already know Netmaxims
            source_map = {
                "website": "hamare website",
                "form": "hamare form",
                "social": "social media",
                "referral": "ek referral",
                "linkedin": "LinkedIn",
                "event": "ek event",
            }
            source_phrase = source_map.get(self._inquiry_source.lower(), self._inquiry_source)
            await self.session.say(
                f"Aapne {source_phrase} se software development ke baare mein contact kiya tha. "
                f"Main uske baare mein baat karna chahta tha. Kya do minute baat kar sakte hain?"
            )
        else:
            # Outbound — they may not know Netmaxims, brief intro + hook
            await self.session.say(
                "Hum Netmaxims Technologies se hain, businesses ko custom software solutions provide karte hain. "
                "Kya aapke paas do minute hain baat karne ke liye?"
            )

        logger.info("HookPermissionTask: opener + permission question sent")

    @function_tool
    async def user_has_time(self, unused: str = "") -> None:
        """Call ONLY when user clearly says they have time (yes, haan, bolo, chalo). NEVER on hesitant replies."""
        logger.info("HookPermissionTask: user_has_time -> completing with convenient=True")
        self.complete(PermissionResult(convenient=True))

    @function_tool
    async def schedule_callback(
        self,
        callback_date: str,
        callback_time: str | None = None,
        preferred_raw: str | None = None,
        speech_phrase: str | None = None,
    ) -> None:
        """Schedule callback. callback_date: YYYY-MM-DD. callback_time: HH:MM 24h (optional). speech_phrase: natural Hinglish."""
        if self._callback_scheduled:
            return
        callback_date = (callback_date or "").strip()
        if not callback_date:
            return
        self._callback_scheduled = True
        self.session.userdata["pending_callback"] = {
            "callback_date": callback_date,
            "phone_number": self._phone_number,
            "person_id": self._person_id,
            "callback_time": (callback_time or "").strip() or None,
            "preferred_raw": (preferred_raw or "").strip() or None,
        }
        phrase = (speech_phrase or "").strip() or None
        logger.info("HookPermissionTask: callback scheduled date=%s time=%s", callback_date, callback_time)
        self.complete(PermissionResult(
            convenient=False,
            callback_date=callback_date,
            callback_time=callback_time,
            preferred_raw=preferred_raw,
            speech_phrase=phrase,
        ))
