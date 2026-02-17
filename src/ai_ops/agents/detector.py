"""
Detector Agent.

Scans MongoDB collections to find entities matching use case criteria.
Creates incident records for each detected issue.
"""

import uuid
from datetime import datetime
from typing import AsyncGenerator

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus, create_initial_state
from ai_ops.models.incident_store import build_initial_incident, build_update_fields
from ai_ops.core.use_case_loader import UseCaseConfig
from ai_ops.llm.client import LLMClient
from ai_ops.connectors.mongodb import MongoDBConnector


class DetectorAgent(BaseAgent):
    """
    Agent responsible for detecting issues in production data.

    Runs detection queries against MongoDB based on use case configuration.
    For each matching entity, creates an incident record for tracking.
    """

    # Collection where we store our incident tracking records
    INCIDENTS_COLLECTION = "aios_incidents"

    @property
    def name(self) -> str:
        return "Detector"

    async def detect(self) -> AsyncGenerator[IncidentState, None]:
        """
        Scan for entities matching detection criteria.

        Yields:
            IncidentState for each detected issue
        """
        self.logger.info(f"Running detection for use case: {self.use_case.id}")

        # Run the detection query against production collection
        detection = self.use_case.detection
        matching_entities = await self.mongo.find_matching_entities(
            collection=detection.collection,
            conditions=detection.query,
        )

        self.logger.info(f"Found {len(matching_entities)} entities with issues")

        for entity in matching_entities:
            # Check if we already have an open incident for this entity
            entity_id = self._get_entity_id(entity, detection.extract)

            existing = await self._find_existing_incident(entity_id)
            if existing:
                self.logger.debug(f"Skipping {entity_id} - incident already exists")
                continue

            # Extract fields as per configuration
            extracted = self.mongo.extract_fields(entity, detection.extract)

            # Generate incident ID
            incident_id = self._generate_incident_id()

            # Create initial state
            state = create_initial_state(
                incident_id=incident_id,
                use_case_id=self.use_case.id,
                entity_id=entity_id,
                entity_data=entity,
                extracted_fields=extracted,
            )

            self.add_message(state, f"Issue detected: Entity matches {self.use_case.name} criteria.")

            # Save incident to our tracking collection
            await self._save_incident(state)

            self.logger.info(f"Created incident {incident_id} for entity {entity_id}")

            yield state

    async def _find_existing_incident(self, entity_id: str) -> bool:
        """Check if there's already an open incident for this entity."""
        existing = await self.mongo.db[self.INCIDENTS_COLLECTION].find_one({
            "entity_id": entity_id,
            "use_case_id": self.use_case.id,
            "status": {"$nin": ["resolved", "failed", "escalated"]},
        })
        return existing is not None

    async def _save_incident(self, state: IncidentState) -> None:
        """Save incident to tracking collection (simplified format)."""
        doc = build_initial_incident(state)
        await self.mongo.db[self.INCIDENTS_COLLECTION].insert_one(doc)

    async def update_incident(self, state: IncidentState) -> None:
        """Update existing incident in tracking collection (simplified format)."""
        update_fields = build_update_fields(state, stage="detected")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Re-verify that entity still has the issue.

        Called before investigation to confirm the problem persists.
        """
        detection = self.use_case.detection
        entity_id = state.get("entity_id")

        # Find the entity again
        id_field = list(detection.extract.values())[0] if detection.extract else "_id"
        docs = await self.mongo.find_by_field(
            collection=detection.collection,
            field=id_field,
            value=entity_id,
            limit=1,
        )

        if not docs:
            self.add_message(state, "Entity no longer found - may have been deleted.")
            state["status"] = IncidentStatus.RESOLVED
            await self.update_incident(state)
            return state

        # Re-extract fields in case they changed
        entity = docs[0]
        extracted = self.mongo.extract_fields(entity, detection.extract)
        state["entity_data"] = entity
        state["extracted_fields"] = extracted

        self.add_message(state, "Entity verified. Proceeding with investigation.")
        state["status"] = IncidentStatus.INVESTIGATING
        await self.update_incident(state)

        return state

    def _get_entity_id(self, entity: dict, extract_config: dict) -> str:
        """Get entity ID from document."""
        if extract_config:
            first_field = list(extract_config.values())[0]
            value = self.mongo._get_nested_value(entity, first_field)
            if value:
                return str(value)
        return str(entity.get("_id", "unknown"))

    def _generate_incident_id(self) -> str:
        """Generate a unique incident ID."""
        now = datetime.utcnow()
        short_uuid = str(uuid.uuid4())[:8]
        return f"INC-{now.year}-{short_uuid.upper()}"
