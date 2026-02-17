"""
Incident Storage Helper.

Provides functions to build simplified incident documents for MongoDB storage.
Keeps incidents small and human-readable by avoiding redundant data.
"""

from datetime import datetime
from typing import Any, Optional

from ai_ops.models.state import IncidentState


def build_incident_doc(state: IncidentState, stage: str = "detected") -> dict[str, Any]:
    """
    Build a simplified incident document for MongoDB storage.

    This function creates a clean, human-readable document without redundant
    data like full entity documents stored multiple times.

    Args:
        state: The full IncidentState from the workflow
        stage: Current stage (detected, investigating, diagnosed, remediated, verified)

    Returns:
        Simplified document for MongoDB storage
    """
    now = datetime.utcnow()

    doc = {
        "_id": state["incident_id"],
        "incident_id": state["incident_id"],
        "use_case_id": state["use_case_id"],
        "entity_id": state["entity_id"],
        "status": state.get("status", "detected"),
        "updated_at": now,
    }

    # Timeline - only store relevant timestamps
    doc["timeline"] = {
        "detected_at": state.get("detected_at"),
    }

    # Entity summary - just the extracted fields, not the full document
    doc["entity_summary"] = state.get("extracted_fields", {})

    # Stage-specific data
    if stage == "detected":
        doc["created_at"] = now

    elif stage == "investigating":
        # Store hypothesis summary, not full objects
        hypotheses = state.get("hypotheses", [])
        doc["hypotheses_summary"] = [
            {
                "category": h.get("category") if isinstance(h, dict) else h.category,
                "probability": round(
                    (h.get("posterior_probability") if isinstance(h, dict) else h.posterior_probability) * 100
                ),
            }
            for h in hypotheses
        ]

        # Store evidence summary, not full raw results
        evidence = state.get("evidence", [])
        doc["evidence_summary"] = [
            {
                "source": e.get("source_name") if isinstance(e, dict) else e.source_name,
                "finding": (e.get("interpretation") if isinstance(e, dict) else e.interpretation)[:100] if (e.get("interpretation") if isinstance(e, dict) else getattr(e, "interpretation", None)) else "Data collected",
                "success": e.get("success") if isinstance(e, dict) else e.success,
            }
            for e in evidence
        ]

        doc["investigation_notes"] = state.get("investigation_notes", [])

    elif stage == "diagnosed":
        diagnosis = state.get("diagnosis", {})
        if diagnosis:
            doc["diagnosis"] = {
                "category": diagnosis.get("category"),
                "confidence": round(diagnosis.get("confidence", 0) * 100),
                "reasoning": diagnosis.get("reasoning", "")[:500],  # Truncate long reasoning
                "is_auto_remediable": diagnosis.get("is_auto_remediable", False),
                "key_evidence": diagnosis.get("key_evidence", []),
            }
            doc["timeline"]["diagnosed_at"] = now.isoformat()

    elif stage == "remediated":
        action_result = state.get("action_result", {})
        if action_result:
            doc["action"] = {
                "type": action_result.get("action_type"),
                "target": action_result.get("target"),
                "success": action_result.get("success"),
                "error": action_result.get("error"),
                "duration_seconds": action_result.get("duration_seconds"),
            }
            doc["timeline"]["remediated_at"] = now.isoformat()
        doc["action_approved"] = state.get("action_approved", False)

    elif stage == "verified":
        verification = state.get("verification_result", {})
        if verification:
            doc["verification"] = {
                "verified": verification.get("verified"),
                "attempts": verification.get("attempts"),
                "check": verification.get("check_performed"),
            }
            doc["timeline"]["verified_at"] = now.isoformat()

        # Calculate duration
        detected_at = state.get("detected_at")
        if detected_at:
            try:
                start = datetime.fromisoformat(detected_at)
                doc["timeline"]["duration_seconds"] = (now - start).total_seconds()
            except (ValueError, TypeError):
                pass

    elif stage == "completed":
        doc["outcome"] = state.get("outcome")
        doc["lessons_learned"] = state.get("lessons_learned", [])
        doc["completed_at"] = now.isoformat()
        doc["timeline"]["completed_at"] = now.isoformat()

        # Final messages summary - just last 5
        messages = state.get("messages", [])
        doc["messages"] = messages[-5:] if len(messages) > 5 else messages

    # Always include error if present
    if state.get("error"):
        doc["error"] = state.get("error")

    return doc


def build_initial_incident(state: IncidentState) -> dict[str, Any]:
    """Build initial incident document when first detected."""
    return build_incident_doc(state, stage="detected")


def build_update_fields(state: IncidentState, stage: str) -> dict[str, Any]:
    """
    Build only the fields that need updating for a specific stage.

    Uses $set to update specific fields rather than replacing the whole document.
    """
    now = datetime.utcnow()

    update = {
        "status": state.get("status", "unknown"),
        "updated_at": now,
    }

    if stage == "investigating":
        hypotheses = state.get("hypotheses", [])
        update["hypotheses_summary"] = [
            {
                "category": h.get("category") if isinstance(h, dict) else h.category,
                "probability": round(
                    (h.get("posterior_probability") if isinstance(h, dict) else h.posterior_probability) * 100
                ),
            }
            for h in hypotheses
        ]

        evidence = state.get("evidence", [])
        update["evidence_summary"] = [
            {
                "source": e.get("source_name") if isinstance(e, dict) else e.source_name,
                "finding": (e.get("interpretation") if isinstance(e, dict) else e.interpretation)[:100] if (e.get("interpretation") if isinstance(e, dict) else getattr(e, "interpretation", None)) else "Data collected",
                "success": e.get("success") if isinstance(e, dict) else e.success,
            }
            for e in evidence
        ]

        update["investigation_notes"] = state.get("investigation_notes", [])

    elif stage == "diagnosed":
        diagnosis = state.get("diagnosis", {})
        if diagnosis:
            update["diagnosis"] = {
                "category": diagnosis.get("category"),
                "confidence": round(diagnosis.get("confidence", 0) * 100),
                "reasoning": diagnosis.get("reasoning", "")[:500],
                "is_auto_remediable": diagnosis.get("is_auto_remediable", False),
                "key_evidence": diagnosis.get("key_evidence", []),
            }
            update["timeline.diagnosed_at"] = now.isoformat()

    elif stage == "remediated":
        action_result = state.get("action_result", {})
        if action_result:
            update["action"] = {
                "type": action_result.get("action_type"),
                "target": action_result.get("target"),
                "success": action_result.get("success"),
                "error": action_result.get("error"),
                "duration_seconds": action_result.get("duration_seconds"),
            }
            update["timeline.remediated_at"] = now.isoformat()
        update["action_approved"] = state.get("action_approved", False)

    elif stage == "verified":
        verification = state.get("verification_result", {})
        if verification:
            update["verification"] = {
                "verified": verification.get("verified"),
                "attempts": verification.get("attempts"),
                "check": verification.get("check_performed"),
            }
            update["timeline.verified_at"] = now.isoformat()

    elif stage == "completed":
        update["outcome"] = state.get("outcome")
        update["lessons_learned"] = state.get("lessons_learned", [])
        update["timeline.completed_at"] = now.isoformat()

        # Calculate duration
        detected_at = state.get("detected_at")
        if detected_at:
            try:
                start = datetime.fromisoformat(detected_at)
                update["timeline.duration_seconds"] = (now - start).total_seconds()
            except (ValueError, TypeError):
                pass

        messages = state.get("messages", [])
        update["messages"] = messages[-5:] if len(messages) > 5 else messages

    if state.get("error"):
        update["error"] = state.get("error")

    return update
