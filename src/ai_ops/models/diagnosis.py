"""
Diagnosis model.

The final output from the diagnoser agent after analyzing all evidence.
"""

from typing import TypedDict


class Diagnosis(TypedDict):
    """
    Final diagnosis from the diagnoser agent.

    Contains the conclusion, reasoning chain, confidence, and recommended action.
    """

    # Core diagnosis
    category: str  # Issue category ID (e.g., "KAFKA_CONSUMER_DOWN")
    confidence: float  # Final confidence score (0-1)

    # Reasoning (Chain-of-Thought + Reflection)
    thinking: str  # Step-by-step analysis of evidence
    initial_conclusion: str  # First conclusion before reflection
    reflection: str  # Self-critique and reconsideration
    reflection_changed_diagnosis: bool  # Whether reflection changed the conclusion

    # Evidence summary
    reasoning: str  # Concise summary of why this diagnosis
    evidence_summary: str  # Key evidence points
    key_evidence: list[str]  # List of critical evidence items

    # Historical context
    similar_incidents: list[str]  # IDs of similar past incidents
    historical_success_rate: float  # Past success rate for this pattern (0-1)

    # Recommendation
    recommended_action: str  # Action type to take
    is_auto_remediable: bool  # Whether this can be auto-fixed

    # Confidence breakdown
    confidence_breakdown: dict[str, float]  # Individual confidence components


def create_diagnosis(
    category: str,
    confidence: float,
    thinking: str,
    initial_conclusion: str,
    reflection: str,
    reflection_changed_diagnosis: bool,
    reasoning: str,
    evidence_summary: str,
    recommended_action: str,
    is_auto_remediable: bool,
    key_evidence: list[str] | None = None,
    similar_incidents: list[str] | None = None,
    historical_success_rate: float = 0.0,
    confidence_breakdown: dict[str, float] | None = None,
) -> Diagnosis:
    """Create a Diagnosis object."""
    return Diagnosis(
        category=category,
        confidence=confidence,
        thinking=thinking,
        initial_conclusion=initial_conclusion,
        reflection=reflection,
        reflection_changed_diagnosis=reflection_changed_diagnosis,
        reasoning=reasoning,
        evidence_summary=evidence_summary,
        key_evidence=key_evidence or [],
        similar_incidents=similar_incidents or [],
        historical_success_rate=historical_success_rate,
        recommended_action=recommended_action,
        is_auto_remediable=is_auto_remediable,
        confidence_breakdown=confidence_breakdown or {},
    )
