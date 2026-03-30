# Shared guardrail for all tasks.
TASK_GUARDRAILS = (
    "If user says something related but outside this task — acknowledge briefly, then continue your task.\n"
    "If user says hold on or wait — wait silently. If angry — acknowledge once, continue.\n"
)

from tasks.verify_lead import VerifyLeadTask, VerifyResult
from tasks.recording_consent import RecordingConsentTask
from tasks.hook_permission import HookPermissionTask, PermissionResult

__all__ = [
    "VerifyLeadTask",
    "VerifyResult",
    "RecordingConsentTask",
    "HookPermissionTask",
    "PermissionResult",
]
