"""
Investigator Agent.

Gathers evidence from multiple sources to understand the issue.
Uses hypothesis-driven investigation with Bayesian reasoning.
"""

import asyncio
from datetime import datetime
from typing import Any

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus
from ai_ops.models.evidence import Evidence, Hypothesis, create_evidence, create_hypothesis
from ai_ops.models.incident_store import build_update_fields


class InvestigatorAgent(BaseAgent):
    """
    Agent responsible for investigating why an issue occurred.

    Process:
    1. Generate hypotheses from use case categories
    2. Gather evidence from configured sources (Splunk, Kafka, K8s, MongoDB)
    3. Interpret evidence and update hypothesis probabilities
    """

    INCIDENTS_COLLECTION = "aios_incidents"

    @property
    def name(self) -> str:
        return "Investigator"

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Investigate the incident.

        Args:
            state: Current incident state

        Returns:
            Updated state with hypotheses and evidence
        """
        self.log_info("Starting investigation", state)
        state["status"] = IncidentStatus.INVESTIGATING

        # Step 1: Generate hypotheses
        hypotheses = await self._generate_hypotheses(state)
        state["hypotheses"] = hypotheses
        self.add_message(state, f"Generated {len(hypotheses)} hypotheses to test.")

        # Step 2: Gather evidence from all sources
        evidence_list = await self._gather_evidence(state)
        state["evidence"] = evidence_list
        self.add_message(state, f"Collected {len(evidence_list)} pieces of evidence.")

        # Step 3: Interpret evidence and update hypothesis probabilities
        updated_hypotheses = await self._interpret_all_evidence(state, hypotheses, evidence_list)
        state["hypotheses"] = updated_hypotheses

        # Log findings
        if updated_hypotheses:
            top = max(updated_hypotheses, key=lambda h: h["posterior_probability"])
            self.add_investigation_note(
                state,
                f"Most likely cause: {top['category']} ({top['posterior_probability']:.0%} confidence)"
            )

        # Save progress
        await self._update_incident(state)

        self.log_info("Investigation complete", state)
        return state

    async def _generate_hypotheses(self, state: IncidentState) -> list[Hypothesis]:
        """Generate hypotheses based on use case categories."""
        context = self.get_context_summary(state)

        # Get categories from use case config
        categories = [
            {
                "id": cat.id,
                "description": cat.description,
                "indicators": cat.indicators,
            }
            for cat in self.use_case.diagnosis.categories
        ]

        # Ask LLM to generate hypotheses with initial probabilities
        llm_hypotheses = await self.llm.generate_hypotheses(
            context=f"{context}\n\nContext: {self.use_case.diagnosis.context}",
            categories=categories,
            max_hypotheses=len(categories),
        )

        # Convert to Hypothesis objects
        hypotheses = []
        for i, h in enumerate(llm_hypotheses):
            cat_id = h.get("category", categories[i]["id"] if i < len(categories) else "UNKNOWN")
            hypothesis = create_hypothesis(
                id=f"H{i+1}",
                category=cat_id,
                description=h.get("description", f"Issue related to {cat_id}"),
                prior_probability=h.get("prior_probability", 0.2),
            )
            hypotheses.append(hypothesis)

        return hypotheses

    async def _gather_evidence(self, state: IncidentState) -> list[Evidence]:
        """Gather evidence from all configured sources."""
        sources = self.use_case.investigation.sources
        run_parallel = self.use_case.investigation.parallel

        if run_parallel:
            tasks = [self._gather_from_source(state, src) for src in sources]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            evidence_list = []
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    self.logger.error(f"Evidence gathering failed for {sources[i].name}: {result}")
                elif result:
                    evidence_list.append(result)
            return evidence_list
        else:
            evidence_list = []
            for src in sources:
                try:
                    evidence = await self._gather_from_source(state, src)
                    if evidence:
                        evidence_list.append(evidence)
                except Exception as e:
                    self.logger.error(f"Evidence gathering failed for {src.name}: {e}")
            return evidence_list

    async def _gather_from_source(self, state: IncidentState, source) -> Evidence | None:
        """Gather evidence from a single source."""
        timestamp = datetime.utcnow().isoformat()
        extracted = state.get("extracted_fields", {})

        try:
            if source.type == "mongodb":
                result = await self._query_mongodb(state, source)
            elif source.type == "splunk":
                result = await self._query_splunk(state, source)
            elif source.type == "kafka":
                result = await self._check_kafka(state, source)
            elif source.type == "kubernetes":
                result = await self._check_kubernetes(state, source)
            else:
                self.logger.warning(f"Unknown source type: {source.type}")
                return None

            return create_evidence(
                source=source.type,
                source_name=source.name,
                query=source.query or source.action or "check",
                raw_result=result,
                timestamp=timestamp,
                success=True,
            )

        except Exception as e:
            return create_evidence(
                source=source.type,
                source_name=source.name,
                query=source.query or source.action or "check",
                raw_result=None,
                timestamp=timestamp,
                success=False,
                error=str(e),
            )

    async def _query_mongodb(self, state: IncidentState, source) -> dict:
        """Query MongoDB for related documents."""
        extracted = state.get("extracted_fields", {})

        if source.collection and source.key_field:
            # Get the key value from extracted fields
            key_alias = source.key_field.split(".")[-1]
            key_value = extracted.get(key_alias) or extracted.get(source.key_field)

            if key_value:
                docs = await self.mongo.find_by_field(
                    collection=source.collection,
                    field=source.key_field,
                    value=key_value,
                )
                return {
                    "found": len(docs) > 0,
                    "count": len(docs),
                    "documents": docs[:5],  # Limit for readability
                }

        return {"found": False, "count": 0, "error": "Missing key field configuration"}

    async def _query_splunk(self, state: IncidentState, source) -> dict:
        """
        Query Splunk for logs.

        TODO: Implement actual Splunk SDK integration.
        """
        extracted = state.get("extracted_fields", {})

        # Substitute variables in query
        query = source.query or ""
        for alias, value in extracted.items():
            query = query.replace(f"{{{alias}}}", str(value))

        # Placeholder response
        return {
            "status": "placeholder",
            "query": query,
            "time_range": source.time_range,
            "look_for": source.look_for,
            "message": "Splunk integration not yet implemented. Connect splunk-sdk here.",
        }

    async def _check_kafka(self, state: IncidentState, source) -> dict:
        """
        Check Kafka consumer/topic status.

        TODO: Implement actual Kafka client integration.
        """
        return {
            "status": "placeholder",
            "topic": source.topic,
            "consumer_group": source.consumer_group,
            "action": source.action,
            "message": "Kafka integration not yet implemented. Connect kafka-python here.",
        }

    async def _check_kubernetes(self, state: IncidentState, source) -> dict:
        """
        Check Kubernetes deployment/pod status.

        TODO: Implement actual K8s client integration.
        """
        return {
            "status": "placeholder",
            "deployment": source.deployment,
            "namespace": source.namespace,
            "action": source.action,
            "message": "Kubernetes integration not yet implemented. Connect kubernetes-client here.",
        }

    async def _interpret_all_evidence(
        self,
        state: IncidentState,
        hypotheses: list[Hypothesis],
        evidence_list: list[Evidence],
    ) -> list[Hypothesis]:
        """Interpret evidence and update hypothesis probabilities."""
        context = self.get_context_summary(state)

        # Work with mutable copies
        hyp_dicts = [dict(h) for h in hypotheses]

        for evidence in evidence_list:
            if not evidence["success"]:
                continue

            # Get LLM interpretation of this evidence
            interpretation = await self.llm.interpret_evidence(
                evidence=dict(evidence),
                hypotheses=hyp_dicts,
                context=context,
            )

            # Update evidence record
            evidence["interpretation"] = interpretation.get("interpretation", "")
            evidence["supports_hypotheses"] = interpretation.get("supports", [])
            evidence["contradicts_hypotheses"] = interpretation.get("contradicts", [])

            # Update probabilities using likelihood ratios
            likelihood_ratios = interpretation.get("likelihood_ratios", {})
            for hyp in hyp_dicts:
                hyp_id = hyp["id"]

                # Apply Bayesian update if we have a likelihood ratio
                if hyp_id in likelihood_ratios:
                    lr = float(likelihood_ratios[hyp_id])
                    hyp["posterior_probability"] = min(
                        0.99,
                        max(0.01, hyp["posterior_probability"] * lr)
                    )

                # Track which evidence supports/contradicts
                if hyp_id in evidence["supports_hypotheses"]:
                    if evidence["source_name"] not in hyp["evidence_for"]:
                        hyp["evidence_for"].append(evidence["source_name"])
                if hyp_id in evidence["contradicts_hypotheses"]:
                    if evidence["source_name"] not in hyp["evidence_against"]:
                        hyp["evidence_against"].append(evidence["source_name"])

                hyp["tested"] = True

        # Normalize probabilities so they sum to 1
        total = sum(h["posterior_probability"] for h in hyp_dicts)
        if total > 0:
            for h in hyp_dicts:
                h["posterior_probability"] = h["posterior_probability"] / total

        return [Hypothesis(**h) for h in hyp_dicts]

    async def _update_incident(self, state: IncidentState) -> None:
        """Save investigation progress to database (simplified format)."""
        update_fields = build_update_fields(state, stage="investigating")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )
