"""Verify we're speaking with the intended lead. Three outcomes: verified, wrong_number, not_available."""
import logging
from dataclasses import dataclass

from livekit.agents import AgentTask, function_tool
from tasks import TASK_GUARDRAILS

logger = logging.getLogger(__name__)


@dataclass
class VerifyResult:
    """Result of verification: exactly one of verified, wrong_number, or not_available is True."""
    verified: bool = False
    wrong_number: bool = False
    not_available: bool = False

    @classmethod
    def verified_result(cls) -> "VerifyResult":
        return cls(verified=True)

    @classmethod
    def wrong_number_result(cls) -> "VerifyResult":
        return cls(wrong_number=True)

    @classmethod
    def not_available_result(cls) -> "VerifyResult":
        return cls(not_available=True)


class VerifyLeadTask(AgentTask[VerifyResult]):
    """Verify we're speaking with the intended lead contact.
    Returns VerifyResult (verified / wrong_number / not_available).
    Quick task — should complete in under 15 seconds."""

    def __init__(self, *, chat_ctx=None, lead_name: str = "the contact") -> None:
        super().__init__(
            instructions="""Task: Confirm you are speaking with the right person. One sentence max per reply. Hinglish.
If unclear/not heard → re-ask in one short line.
Tools: lead_verified() ONLY when user clearly confirms identity. lead_wrong_number() ONLY when user clearly says wrong number/wrong person. lead_not_available() ONLY when user says the named person is unavailable.
NEVER call any tool on ambiguous replies (hmm, what, huh). NEVER respond to off-topic — re-ask the verification question. If user is angry, acknowledge once briefly ("Main samajh sakta hoon"), then re-ask.\n""" + TASK_GUARDRAILS,
            chat_ctx=chat_ctx,
        )
        self._lead_name = lead_name

    async def on_enter(self) -> None:
        name = self._lead_name.strip() or "the contact"
        logger.info("VerifyLeadTask on_enter: asking for verification for lead_name=%s", name)
        # session.say = TTS only (~200ms), faster than generate_reply (LLM + TTS ~500-800ms)
        await self.session.say(
            f"Kya main {name} ji se baat kar raha hoon?"
        )
        logger.info("VerifyLeadTask: verification question sent, waiting for user response")

    @function_tool
    async def lead_verified(self, unused: str = "") -> None:
        """Call ONLY when user clearly confirms they are the named person. NEVER call on ambiguous replies like 'hmm' or 'what?'."""
        logger.info("VerifyLeadTask: lead_verified called -> completing with verified=True")
        self.complete(VerifyResult.verified_result())

    @function_tool
    async def lead_wrong_number(self, unused: str = "") -> None:
        """Call ONLY when user explicitly says wrong number or wrong person. NEVER call if user is confused or asking to repeat."""
        logger.info("VerifyLeadTask: lead_wrong_number called -> completing with wrong_number=True")
        self.complete(VerifyResult.wrong_number_result())

    @function_tool
    async def lead_not_available(self, unused: str = "") -> None:
        """Call when user says the named person is not available right now (busy, out, in a meeting)."""
        logger.info("VerifyLeadTask: lead_not_available called -> completing with not_available=True")
        self.complete(VerifyResult.not_available_result())
