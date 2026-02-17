"""
Evidence and Hypothesis models.

Used during the investigation phase to track what we've found
and what we think might be wrong.
"""

from typing import Any, TypedDict


class Hypothesis(TypedDict):
    """
    A hypothesis about what might be wrong.

    The investigator agent generates these based on use case context,
    then gathers evidence to test each one.
    """

    id: str  # e.g., "H1", "H2"
    category: str  # Maps to issue category ID (e.g., "KAFKA_CONSUMER_DOWN")
    description: str  # Human-readable description
    prior_probability: float  # Initial belief (0-1) before evidence
    posterior_probability: float  # Updated belief (0-1) after evidence
    evidence_for: list[str]  # Evidence supporting this hypothesis
    evidence_against: list[str]  # Evidence against this hypothesis
    tested: bool  # Whether we've gathered evidence to test this


class Evidence(TypedDict):
    """
    Evidence collected during investigation.

    Each piece of evidence comes from a configured investigation source
    (Splunk, Kafka, K8s, MongoDB, etc.)
    """

    source: str  # Source type: splunk, kafka, kubernetes, mongodb
    source_name: str  # Name from config (e.g., "service_logs", "kafka_consumer")
    query: str  # The query or action that was performed
    raw_result: Any  # Raw result from the source
    timestamp: str  # When this evidence was collected (ISO format)

    # AI interpretation
    interpretation: str  # AI's interpretation of what this evidence means
    supports_hypotheses: list[str]  # Hypothesis IDs this evidence supports
    contradicts_hypotheses: list[str]  # Hypothesis IDs this evidence contradicts

    # Status
    success: bool  # Whether the evidence collection succeeded
    error: str | None  # Error message if collection failed


def create_evidence(
    source: str,
    source_name: str,
    query: str,
    raw_result: Any,
    timestamp: str,
    success: bool = True,
    error: str | None = None,
) -> Evidence:
    """Create an Evidence object with default values for AI fields."""
    return Evidence(
        source=source,
        source_name=source_name,
        query=query,
        raw_result=raw_result,
        timestamp=timestamp,
        interpretation="",  # Set by AI later
        supports_hypotheses=[],
        contradicts_hypotheses=[],
        success=success,
        error=error,
    )


def create_hypothesis(
    id: str,
    category: str,
    description: str,
    prior_probability: float,
) -> Hypothesis:
    """Create a Hypothesis object with default values."""
    return Hypothesis(
        id=id,
        category=category,
        description=description,
        prior_probability=prior_probability,
        posterior_probability=prior_probability,  # Start same as prior
        evidence_for=[],
        evidence_against=[],
        tested=False,
    )
