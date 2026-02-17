"""
Verifier Agent.

Verifies that remediation was successful by checking the affected entity.
Implements retry logic with configurable timeout.
"""

import asyncio
from datetime import datetime

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus, VerificationResult
from ai_ops.models.incident_store import build_update_fields


class VerifierAgent(BaseAgent):
    """
    Agent responsible for verifying remediation success.

    Checks if the affected entity now meets success criteria.
    Retries with configurable interval until timeout.
    """

    INCIDENTS_COLLECTION = "aios_incidents"

    @property
    def name(self) -> str:
        return "Verifier"

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Verify that remediation was successful.

        Args:
            state: Current incident state after remediation

        Returns:
            Updated state with verification result
        """
        self.log_info("Starting verification", state)
        state["status"] = IncidentStatus.VERIFYING

        verification_config = self.use_case.verification
        timeout = verification_config.timeout
        retry_interval = verification_config.retry_interval

        # Get verify_after from action config if available
        action_result = state.get("action_result")
        if action_result:
            category_id = action_result.get("category_id")
            action_config = self.use_case.get_remediation_action(category_id)
            if action_config and action_config.verify_after:
                # Wait before first check
                self.add_message(state, f"Waiting {action_config.verify_after}s before verification...")
                await asyncio.sleep(action_config.verify_after)

        # Retry loop
        attempts = 0
        max_attempts = timeout // retry_interval
        verified = False
        check_result = None

        while attempts < max_attempts and not verified:
            attempts += 1
            state["verification_attempts"] = attempts

            self.log_info(f"Verification attempt {attempts}/{max_attempts}", state)

            try:
                verified, check_result = await self._check_success_condition(state)

                if verified:
                    break

                if attempts < max_attempts:
                    self.add_message(state, f"Check {attempts} failed. Retrying in {retry_interval}s...")
                    await asyncio.sleep(retry_interval)

            except Exception as e:
                self.log_error(f"Verification check failed: {e}", state, e)
                if attempts < max_attempts:
                    await asyncio.sleep(retry_interval)

        # Create verification result
        verification_result: VerificationResult = {
            "verified": verified,
            "check_performed": self._describe_check(verification_config),
            "result": check_result,
            "attempts": attempts,
            "timestamp": datetime.utcnow().isoformat(),
        }

        state["verification_result"] = verification_result

        if verified:
            state["status"] = IncidentStatus.RESOLVED
            state["outcome"] = "SUCCESS"
            state["completed_at"] = datetime.utcnow().isoformat()
            self.add_message(state, f"Verification successful after {attempts} attempt(s). Issue resolved.")
        else:
            state["status"] = IncidentStatus.FAILED
            state["outcome"] = "FAILURE"
            state["completed_at"] = datetime.utcnow().isoformat()
            self.add_message(state, f"Verification failed after {attempts} attempts. Escalating.")

        await self._update_incident(state)
        self.log_info(f"Verification complete: {'SUCCESS' if verified else 'FAILED'}", state)

        return state

    async def _check_success_condition(self, state: IncidentState) -> tuple[bool, dict]:
        """
        Check if success condition is met.

        Returns:
            Tuple of (success, result_details)
        """
        verification = self.use_case.verification
        extracted = state.get("extracted_fields", {})

        # Check the condition
        success, doc = await self.mongo.check_condition(
            collection=verification.collection,
            find_by=verification.find_by,
            extracted_fields=extracted,
            success_condition=verification.success_condition,
        )

        result = {
            "collection": verification.collection,
            "condition_met": success,
            "document_found": doc is not None,
        }

        if doc:
            # Extract relevant fields for logging
            result["key_fields"] = {
                alias: self.mongo._get_nested_value(doc, path)
                for alias, path in self.use_case.detection.extract.items()
            }

        return success, result

    def _describe_check(self, verification_config) -> str:
        """Create human-readable description of the verification check."""
        conditions = verification_config.success_condition
        condition_strs = []

        for cond in conditions:
            condition_strs.append(f"{cond.field} {cond.operator} {cond.value}")

        return f"Check {verification_config.collection} where: {' AND '.join(condition_strs)}"

    async def _update_incident(self, state: IncidentState) -> None:
        """Save verification progress to database (simplified format)."""
        update_fields = build_update_fields(state, stage="verified")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )
