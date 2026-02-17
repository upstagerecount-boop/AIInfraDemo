"""
Learner Agent.

Learns from incident outcomes to improve future detection and diagnosis.
Stores patterns in MongoDB for similarity matching.
"""

from datetime import datetime
from typing import Any, Optional

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus
from ai_ops.models.incident_store import build_update_fields


class LearnerAgent(BaseAgent):
    """
    Agent responsible for learning from incident outcomes.

    Capabilities:
    - Store resolved incident patterns for future reference
    - Track success/failure rates per category
    - Find similar past incidents for diagnosis
    - Generate lessons learned
    """

    INCIDENTS_COLLECTION = "aios_incidents"
    PATTERNS_COLLECTION = "aios_patterns"
    STATS_COLLECTION = "aios_stats"

    @property
    def name(self) -> str:
        return "Learner"

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Learn from a completed incident.

        Args:
            state: Final incident state

        Returns:
            State with lessons learned added
        """
        self.log_info("Learning from incident outcome", state)

        outcome = state.get("outcome")
        if not outcome:
            return state

        # Extract pattern from this incident
        pattern = await self._extract_pattern(state)

        # Store pattern for future similarity matching
        await self._store_pattern(pattern)

        # Update category statistics
        await self._update_stats(state)

        # Generate lessons learned
        lessons = await self._generate_lessons(state)
        state["lessons_learned"] = lessons

        # Update incident with lessons
        await self._update_incident(state)

        self.add_message(state, f"Learned from incident. {len(lessons)} lessons recorded.")
        return state

    async def _extract_pattern(self, state: IncidentState) -> dict[str, Any]:
        """Extract a learnable pattern from the incident."""
        diagnosis = state.get("diagnosis", {})

        # Build pattern signature
        pattern = {
            "incident_id": state.get("incident_id"),
            "use_case_id": state.get("use_case_id"),
            "category": diagnosis.get("category", "UNKNOWN"),
            "outcome": state.get("outcome"),
            "confidence": diagnosis.get("confidence", 0),
            "created_at": datetime.utcnow(),

            # Key indicators that led to this diagnosis
            "indicators": {
                "key_evidence": diagnosis.get("key_evidence", []),
                "evidence_summary": diagnosis.get("evidence_summary", ""),
            },

            # What worked or didn't
            "action_taken": None,
            "action_success": False,
        }

        action_result = state.get("action_result")
        if action_result:
            pattern["action_taken"] = action_result.get("action_type")
            pattern["action_success"] = action_result.get("success", False)

        # Create embedding text for similarity search
        pattern["embedding_text"] = self._create_embedding_text(state)

        return pattern

    def _create_embedding_text(self, state: IncidentState) -> str:
        """Create text for embedding/similarity search."""
        parts = []

        # Use case context
        parts.append(f"Use case: {self.use_case.name}")
        parts.append(f"Description: {self.use_case.description}")

        # Diagnosis
        diagnosis = state.get("diagnosis", {})
        if diagnosis:
            parts.append(f"Category: {diagnosis.get('category', 'unknown')}")
            parts.append(f"Reasoning: {diagnosis.get('reasoning', '')}")
            parts.append(f"Evidence: {diagnosis.get('evidence_summary', '')}")

        # Outcome
        parts.append(f"Outcome: {state.get('outcome', 'unknown')}")

        return "\n".join(parts)

    async def _store_pattern(self, pattern: dict[str, Any]) -> None:
        """Store pattern in patterns collection."""
        pattern["_id"] = f"{pattern['incident_id']}_pattern"

        await self.mongo.db[self.PATTERNS_COLLECTION].update_one(
            {"_id": pattern["_id"]},
            {"$set": pattern},
            upsert=True,
        )

    async def _update_stats(self, state: IncidentState) -> None:
        """Update category statistics."""
        diagnosis = state.get("diagnosis", {})
        category = diagnosis.get("category", "UNKNOWN")
        outcome = state.get("outcome", "UNKNOWN")

        # Increment counters
        update = {
            "$inc": {
                "total_incidents": 1,
                f"outcomes.{outcome}": 1,
            },
            "$set": {
                "last_updated": datetime.utcnow(),
            }
        }

        await self.mongo.db[self.STATS_COLLECTION].update_one(
            {"_id": f"{self.use_case.id}_{category}"},
            update,
            upsert=True,
        )

    async def _generate_lessons(self, state: IncidentState) -> list[str]:
        """Generate lessons learned from this incident."""
        lessons = []
        outcome = state.get("outcome")
        diagnosis = state.get("diagnosis", {})

        if outcome == "SUCCESS":
            # What worked well
            if diagnosis.get("confidence", 0) >= 0.8:
                lessons.append(
                    f"High confidence diagnosis ({diagnosis['confidence']:.0%}) "
                    f"for {diagnosis.get('category')} was correct."
                )

            action_result = state.get("action_result", {})
            if action_result.get("success"):
                lessons.append(
                    f"Action '{action_result.get('action_type')}' successfully resolved "
                    f"{diagnosis.get('category')} issue."
                )

        elif outcome == "FAILURE":
            # What went wrong
            action_result = state.get("action_result", {})
            if action_result and not action_result.get("success"):
                lessons.append(
                    f"Action '{action_result.get('action_type')}' failed: "
                    f"{action_result.get('error', 'unknown error')}"
                )

            verification = state.get("verification_result", {})
            if verification and not verification.get("verified"):
                lessons.append(
                    f"Verification failed after {verification.get('attempts', 0)} attempts. "
                    "May need longer wait time or different verification criteria."
                )

            if diagnosis.get("reflection_changed_diagnosis"):
                lessons.append(
                    "Reflection changed the diagnosis - initial analysis may have been too quick."
                )

        elif outcome == "ESCALATED":
            # Why we couldn't auto-resolve
            if diagnosis.get("confidence", 0) < 0.5:
                lessons.append(
                    f"Low confidence ({diagnosis.get('confidence', 0):.0%}) led to escalation. "
                    "Need more evidence sources or clearer indicators."
                )

            hypotheses = state.get("hypotheses", [])
            if hypotheses:
                top_two = sorted(hypotheses, key=lambda h: h["posterior_probability"], reverse=True)[:2]
                if len(top_two) == 2:
                    diff = top_two[0]["posterior_probability"] - top_two[1]["posterior_probability"]
                    if diff < 0.2:
                        lessons.append(
                            f"Close probabilities between {top_two[0]['category']} and "
                            f"{top_two[1]['category']} made diagnosis uncertain."
                        )

        return lessons

    async def find_similar_incidents(
        self,
        state: IncidentState,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Find similar past incidents for reference.

        Uses text similarity on the embedding_text field.
        For better results, integrate with vector database.
        """
        # Simple approach: find by same category and use case
        diagnosis = state.get("diagnosis", {})
        category = diagnosis.get("category")

        if not category:
            return []

        cursor = self.mongo.db[self.PATTERNS_COLLECTION].find(
            {
                "use_case_id": state.get("use_case_id"),
                "category": category,
                "outcome": "SUCCESS",  # Prefer successful resolutions
            }
        ).sort("created_at", -1).limit(limit)

        return await cursor.to_list(length=limit)

    async def get_historical_success_rate(
        self,
        use_case_id: str,
        category: str,
    ) -> float:
        """Get historical success rate for a category."""
        stats = await self.mongo.db[self.STATS_COLLECTION].find_one(
            {"_id": f"{use_case_id}_{category}"}
        )

        if not stats:
            return 0.5  # Default 50% if no history

        total = stats.get("total_incidents", 0)
        if total == 0:
            return 0.5

        successes = stats.get("outcomes", {}).get("SUCCESS", 0)
        return successes / total

    async def _update_incident(self, state: IncidentState) -> None:
        """Save learning results to incident (simplified format)."""
        update_fields = build_update_fields(state, stage="completed")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )
