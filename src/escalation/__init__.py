"""Escalation module for human-in-the-loop."""

from .escalation_manager import (
    EscalationManager,
    EscalationContext,
    RetryCounter,
    IncidentDeduplicator,
)

__all__ = [
    "EscalationManager",
    "EscalationContext",
    "RetryCounter",
    "IncidentDeduplicator",
]
