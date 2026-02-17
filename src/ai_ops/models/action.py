"""
Action and Remediation models.

Defines the structure for remediation actions and their results.
"""

from typing import Any, TypedDict


class ActionResult(TypedDict):
    """
    Result of a remediation action.

    Captures what action was taken, whether it succeeded,
    and any relevant details for learning.
    """

    # Action identification
    action_type: str  # e.g., "restart_pod", "call_api", "update_document"
    category_id: str  # Issue category this action addresses

    # Execution details
    executed: bool  # Whether the action was actually executed
    success: bool  # Whether the action succeeded
    error: str | None  # Error message if failed

    # Action specifics
    target: str  # What was acted upon (pod name, API endpoint, etc.)
    params_used: dict[str, Any]  # Parameters used in the action
    response: Any  # Raw response from the action

    # Timing
    started_at: str  # ISO format
    completed_at: str  # ISO format
    duration_seconds: float

    # For learning
    pre_state: dict[str, Any]  # State before action (for comparison)
    post_state: dict[str, Any]  # State after action


def create_action_result(
    action_type: str,
    category_id: str,
    target: str,
    started_at: str,
    completed_at: str,
    duration_seconds: float,
    executed: bool = True,
    success: bool = False,
    error: str | None = None,
    params_used: dict[str, Any] | None = None,
    response: Any = None,
    pre_state: dict[str, Any] | None = None,
    post_state: dict[str, Any] | None = None,
) -> ActionResult:
    """Create an ActionResult object."""
    return ActionResult(
        action_type=action_type,
        category_id=category_id,
        executed=executed,
        success=success,
        error=error,
        target=target,
        params_used=params_used or {},
        response=response,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=duration_seconds,
        pre_state=pre_state or {},
        post_state=post_state or {},
    )
