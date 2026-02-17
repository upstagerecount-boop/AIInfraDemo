"""
Diagnoser Agent.

Analyzes all evidence using Chain-of-Thought + Reflection to reach a diagnosis.
This is where the deep reasoning happens.
"""

from datetime import datetime

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus
from ai_ops.models.diagnosis import Diagnosis, create_diagnosis
from ai_ops.models.incident_store import build_update_fields


class DiagnoserAgent(BaseAgent):
    """
    Agent responsible for diagnosing the root cause.

    Uses:
    - Chain-of-Thought: Step-by-step reasoning through evidence
    - Reflection: Self-critique and potential revision
    - Confidence scoring: From multiple factors
    """

    INCIDENTS_COLLECTION = "aios_incidents"

    @property
    def name(self) -> str:
        return "Diagnoser"

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Diagnose the root cause.

        Args:
            state: Current incident state with hypotheses and evidence

        Returns:
            Updated state with diagnosis
        """
        self.log_info("Starting diagnosis", state)
        state["status"] = IncidentStatus.DIAGNOSED

        # Build comprehensive context for reasoning
        context = self._build_diagnosis_context(state)

        # Get the top hypothesis from investigation
        hypotheses = state.get("hypotheses", [])
        if not hypotheses:
            self.add_message(state, "No hypotheses to diagnose. Escalating.")
            state["status"] = IncidentStatus.ESCALATED
            state["error"] = "No hypotheses generated during investigation"
            await self._update_incident(state)
            return state

        top_hypothesis = max(hypotheses, key=lambda h: h["posterior_probability"])

        # Use Chain-of-Thought + Reflection for diagnosis
        reasoning_result = await self.llm.reason_and_reflect(
            task=self._build_diagnosis_task(top_hypothesis, hypotheses),
            context=context,
        )

        # Calculate confidence from multiple sources
        confidence = self._calculate_confidence(
            llm_confidence=reasoning_result.get("confidence", 0.5),
            top_hypothesis=top_hypothesis,
            evidence_count=len(state.get("evidence", [])),
        )

        # Get category details from use case config
        category = self.use_case.get_category(top_hypothesis["category"])
        is_auto_remediable = category.auto_remediable if category else False

        # Get recommended action
        recommended_action = top_hypothesis["category"]  # Maps to remediation config

        # Create diagnosis
        diagnosis = create_diagnosis(
            category=top_hypothesis["category"],
            confidence=confidence,
            thinking=reasoning_result.get("thinking", ""),
            initial_conclusion=reasoning_result.get("initial_answer", ""),
            reflection=reasoning_result.get("reflection", ""),
            reflection_changed_diagnosis=reasoning_result.get("reflection_changed", False),
            reasoning=reasoning_result.get("final_answer", ""),
            evidence_summary=self._summarize_evidence(state),
            recommended_action=recommended_action,
            is_auto_remediable=is_auto_remediable,
            key_evidence=top_hypothesis.get("evidence_for", []),
            confidence_breakdown={
                "llm_confidence": reasoning_result.get("confidence", 0.5),
                "hypothesis_probability": top_hypothesis["posterior_probability"],
                "evidence_support": len(top_hypothesis.get("evidence_for", [])) / max(1, len(state.get("evidence", []))),
            },
        )

        state["diagnosis"] = diagnosis

        # Log diagnosis
        self.add_message(
            state,
            f"Diagnosis: {diagnosis['category']} (confidence: {diagnosis['confidence']:.0%})"
        )

        if diagnosis["reflection_changed_diagnosis"]:
            self.add_investigation_note(state, "Reflection revised the initial diagnosis.")

        # Determine next step based on confidence and auto-remediation
        if confidence >= 0.7 and is_auto_remediable:
            state["action_approved"] = True
            self.add_message(state, "High confidence + auto-remediable. Proceeding to remediation.")
        elif confidence >= 0.5:
            state["status"] = IncidentStatus.AWAITING_APPROVAL
            self.add_message(state, "Awaiting human approval for remediation.")
        else:
            state["status"] = IncidentStatus.ESCALATED
            self.add_message(state, "Low confidence. Escalating to human review.")

        await self._update_incident(state)
        self.log_info(f"Diagnosis complete: {diagnosis['category']}", state)

        return state

    def _build_diagnosis_context(self, state: IncidentState) -> str:
        """Build comprehensive context for LLM diagnosis."""
        lines = [
            "=== INCIDENT CONTEXT ===",
            self.get_context_summary(state),
            "",
            "=== USE CASE CONTEXT ===",
            self.use_case.diagnosis.context,
            "",
            "=== HYPOTHESES ===",
        ]

        for h in state.get("hypotheses", []):
            lines.append(
                f"- {h['id']} ({h['category']}): {h['description']}"
                f" | Probability: {h['posterior_probability']:.0%}"
                f" | Evidence for: {', '.join(h.get('evidence_for', [])) or 'none'}"
                f" | Evidence against: {', '.join(h.get('evidence_against', [])) or 'none'}"
            )

        lines.append("")
        lines.append("=== EVIDENCE ===")

        for e in state.get("evidence", []):
            status = "✓" if e["success"] else "✗"
            lines.append(f"[{status}] {e['source_name']} ({e['source']})")
            if e.get("interpretation"):
                lines.append(f"    Interpretation: {e['interpretation']}")
            if e.get("error"):
                lines.append(f"    Error: {e['error']}")

        lines.append("")
        lines.append("=== ISSUE CATEGORIES ===")
        for cat in self.use_case.diagnosis.categories:
            auto = "auto-remediable" if cat.auto_remediable else "manual"
            lines.append(f"- {cat.id}: {cat.description} [{auto}]")
            lines.append(f"  Indicators: {', '.join(cat.indicators)}")

        return "\n".join(lines)

    def _build_diagnosis_task(self, top_hypothesis, all_hypotheses) -> str:
        """Build the diagnosis task/question for LLM."""
        return f"""Based on the evidence collected, determine the root cause of this incident.

Current leading hypothesis: {top_hypothesis['category']} ({top_hypothesis['posterior_probability']:.0%} probability)
- Description: {top_hypothesis['description']}
- Supporting evidence: {', '.join(top_hypothesis.get('evidence_for', [])) or 'none'}
- Contradicting evidence: {', '.join(top_hypothesis.get('evidence_against', [])) or 'none'}

Questions to answer:
1. Is {top_hypothesis['category']} the correct diagnosis?
2. Could any other hypothesis better explain the evidence?
3. What is your confidence level in this diagnosis?
4. What action should be taken to remediate?

Provide your diagnosis with clear reasoning."""

    def _calculate_confidence(
        self,
        llm_confidence: float,
        top_hypothesis: dict,
        evidence_count: int,
    ) -> float:
        """
        Calculate overall confidence from multiple factors.

        Factors:
        - LLM's stated confidence
        - Hypothesis probability from Bayesian updates
        - Amount of supporting vs contradicting evidence
        """
        # Get evidence support ratio
        evidence_for = len(top_hypothesis.get("evidence_for", []))
        evidence_against = len(top_hypothesis.get("evidence_against", []))
        total_relevant = evidence_for + evidence_against

        if total_relevant > 0:
            evidence_ratio = evidence_for / total_relevant
        else:
            evidence_ratio = 0.5  # Neutral if no relevant evidence

        # Weighted combination
        confidence = (
            0.4 * llm_confidence +
            0.4 * top_hypothesis["posterior_probability"] +
            0.2 * evidence_ratio
        )

        # Penalize if we have very little evidence
        if evidence_count < 2:
            confidence *= 0.8

        return min(0.99, max(0.01, confidence))

    def _summarize_evidence(self, state: IncidentState) -> str:
        """Create a brief summary of key evidence."""
        evidence = state.get("evidence", [])
        successful = [e for e in evidence if e["success"]]

        if not successful:
            return "No evidence successfully collected."

        summaries = []
        for e in successful[:5]:  # Top 5
            if e.get("interpretation"):
                summaries.append(f"{e['source_name']}: {e['interpretation'][:100]}")
            else:
                summaries.append(f"{e['source_name']}: Data collected")

        return "; ".join(summaries)

    async def _update_incident(self, state: IncidentState) -> None:
        """Save diagnosis progress to database (simplified format)."""
        update_fields = build_update_fields(state, stage="diagnosed")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )
