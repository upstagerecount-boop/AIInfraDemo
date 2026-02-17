"""
LangGraph State Definition.

This is the central state object that flows through the entire workflow.
Each agent reads from and writes to this state.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional, TypedDict

from ai_ops.models.evidence import Evidence, Hypothesis
from ai_ops.models.diagnosis import Diagnosis
from ai_ops.models.action import ActionResult


class IncidentStatus(str, Enum):
    """Status of an incident as it flows through the workflow."""

    DETECTED = "detected"
    INVESTIGATING = "investigating"
    DIAGNOSED = "diagnosed"
    AWAITING_APPROVAL = "awaiting_approval"
    REMEDIATING = "remediating"
    VERIFYING = "verifying"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    FAILED = "failed"


class VerificationResult(TypedDict):
    """Result of a verification check."""

    verified: bool
    check_performed: str
    result: Any
    attempts: int
    timestamp: str


class IncidentState(TypedDict, total=False):
    """
    Complete state for one incident flowing through the LangGraph workflow.

    This TypedDict defines the schema of data that flows through all agents.
    Each agent reads what it needs and writes its outputs to this state.
    """

    # =========================================================================
    # Identity
    # =========================================================================
    incident_id: str  # Unique incident ID (e.g., INC-2026-00123)
    use_case_id: str  # Use case ID (e.g., UC001_ACCESS_GROUP)
    entity_id: str  # The affected entity ID (e.g., order ID)
    status: IncidentStatus

    # =========================================================================
    # Timestamps
    # =========================================================================
    detected_at: str  # ISO format
    started_at: str
    completed_at: Optional[str]

    # =========================================================================
    # Entity Data
    # =========================================================================
    # The full document from MongoDB for the affected entity
    entity_data: dict[str, Any]
    # Extracted fields as defined in use case config (alias -> value)
    extracted_fields: dict[str, Any]

    # =========================================================================
    # Investigation
    # =========================================================================
    # AI-generated hypotheses about what might be wrong
    hypotheses: list[Hypothesis]
    # Evidence collected from various sources
    evidence: list[Evidence]
    # AI's thinking notes during investigation
    investigation_notes: list[str]

    # =========================================================================
    # Diagnosis
    # =========================================================================
    diagnosis: Optional[Diagnosis]

    # =========================================================================
    # Remediation
    # =========================================================================
    # Whether action was approved (auto or by human)
    action_approved: bool
    # Result of the remediation action
    action_result: Optional[ActionResult]

    # =========================================================================
    # Verification
    # =========================================================================
    verification_attempts: int
    verification_result: Optional[VerificationResult]

    # =========================================================================
    # Learning
    # =========================================================================
    outcome: Optional[str]  # SUCCESS, FAILURE, ESCALATED
    human_feedback: Optional[dict[str, Any]]
    lessons_learned: list[str]

    # =========================================================================
    # Metadata
    # =========================================================================
    error: Optional[str]  # Any error that occurred
    messages: list[dict[str, str]]  # Agent communication log


def create_initial_state(
    incident_id: str,
    use_case_id: str,
    entity_id: str,
    entity_data: dict[str, Any],
    extracted_fields: dict[str, Any],
) -> IncidentState:
    """
    Create initial state for a new incident.

    Args:
        incident_id: Unique identifier for this incident
        use_case_id: The use case that detected this incident
        entity_id: ID of the affected entity (e.g., order ID)
        entity_data: Full document from MongoDB
        extracted_fields: Fields extracted as per use case config

    Returns:
        Initial IncidentState ready for the workflow
    """
    now = datetime.utcnow().isoformat()

    return IncidentState(
        # Identity
        incident_id=incident_id,
        use_case_id=use_case_id,
        entity_id=entity_id,
        status=IncidentStatus.DETECTED,
        # Timestamps
        detected_at=now,
        started_at=now,
        completed_at=None,
        # Entity
        entity_data=entity_data,
        extracted_fields=extracted_fields,
        # Investigation
        hypotheses=[],
        evidence=[],
        investigation_notes=[],
        # Diagnosis
        diagnosis=None,
        # Remediation
        action_approved=False,
        action_result=None,
        # Verification
        verification_attempts=0,
        verification_result=None,
        # Learning
        outcome=None,
        human_feedback=None,
        lessons_learned=[],
        # Metadata
        error=None,
        messages=[],
    )
