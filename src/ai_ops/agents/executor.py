"""
Executor Agent.

Performs remediation actions based on diagnosis.
Actions are defined in use case configuration.
"""

from datetime import datetime
from typing import Any

from ai_ops.agents.base import BaseAgent
from ai_ops.models.state import IncidentState, IncidentStatus
from ai_ops.models.action import ActionResult, create_action_result
from ai_ops.models.incident_store import build_update_fields


class ExecutorAgent(BaseAgent):
    """
    Agent responsible for executing remediation actions.

    Supported action types (defined in use case YAML):
    - restart_pod: Restart a Kubernetes pod/deployment
    - call_api: Make an HTTP API call
    - publish_message: Publish to Kafka/RabbitMQ
    - update_document: Update MongoDB document
    - run_script: Execute a remediation script
    """

    INCIDENTS_COLLECTION = "aios_incidents"

    @property
    def name(self) -> str:
        return "Executor"

    async def run(self, state: IncidentState) -> IncidentState:
        """
        Execute remediation action.

        Args:
            state: Current incident state with diagnosis

        Returns:
            Updated state with action result
        """
        self.log_info("Starting remediation", state)

        # Check if action is approved
        if not state.get("action_approved", False):
            self.add_message(state, "Action not approved. Skipping remediation.")
            state["status"] = IncidentStatus.AWAITING_APPROVAL
            await self._update_incident(state)
            return state

        # Get diagnosis and action
        diagnosis = state.get("diagnosis")
        if not diagnosis:
            self.add_message(state, "No diagnosis available. Cannot remediate.")
            state["status"] = IncidentStatus.FAILED
            state["error"] = "No diagnosis for remediation"
            await self._update_incident(state)
            return state

        category_id = diagnosis["category"]
        action_config = self.use_case.get_remediation_action(category_id)

        if not action_config:
            self.add_message(state, f"No remediation action defined for {category_id}.")
            state["status"] = IncidentStatus.ESCALATED
            await self._update_incident(state)
            return state

        state["status"] = IncidentStatus.REMEDIATING

        # Capture pre-action state
        pre_state = await self._capture_state(state)

        # Execute the action
        started_at = datetime.utcnow()
        try:
            result = await self._execute_action(state, action_config)
            success = True
            error = None
        except Exception as e:
            self.log_error(f"Remediation failed: {e}", state, e)
            result = None
            success = False
            error = str(e)

        completed_at = datetime.utcnow()
        duration = (completed_at - started_at).total_seconds()

        # Capture post-action state
        post_state = await self._capture_state(state)

        # Create action result
        action_result = create_action_result(
            action_type=action_config.action,
            category_id=category_id,
            target=self._get_action_target(action_config, state),
            started_at=started_at.isoformat(),
            completed_at=completed_at.isoformat(),
            duration_seconds=duration,
            executed=True,
            success=success,
            error=error,
            params_used=self._resolve_params(action_config.params, state),
            response=result,
            pre_state=pre_state,
            post_state=post_state,
        )

        state["action_result"] = action_result

        if success:
            self.add_message(state, f"Remediation executed: {action_config.action}")
            state["status"] = IncidentStatus.VERIFYING
        else:
            self.add_message(state, f"Remediation failed: {error}")
            state["status"] = IncidentStatus.FAILED

        await self._update_incident(state)
        return state

    async def _execute_action(self, state: IncidentState, action_config) -> Any:
        """Execute the configured action."""
        action_type = action_config.action
        params = self._resolve_params(action_config.params, state)

        if action_type == "restart_pod":
            return await self._restart_pod(params)
        elif action_type == "call_api":
            return await self._call_api(params)
        elif action_type == "publish_message":
            return await self._publish_message(params)
        elif action_type == "update_document":
            return await self._update_document(params)
        elif action_type == "run_script":
            return await self._run_script(params)
        elif action_type == "reprocess":
            return await self._reprocess(params)
        else:
            raise ValueError(f"Unknown action type: {action_type}")

    def _resolve_params(self, params: dict, state: IncidentState) -> dict:
        """Resolve parameter placeholders with actual values."""
        resolved = {}
        extracted = state.get("extracted_fields", {})
        entity_data = state.get("entity_data", {})

        for key, value in params.items():
            if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
                # Placeholder like {order_id}
                field_name = value[1:-1]
                resolved[key] = extracted.get(field_name) or entity_data.get(field_name, value)
            else:
                resolved[key] = value

        return resolved

    def _get_action_target(self, action_config, state: IncidentState) -> str:
        """Get the target description for the action."""
        params = self._resolve_params(action_config.params, state)

        if action_config.action == "restart_pod":
            return f"{params.get('namespace', 'default')}/{params.get('deployment', 'unknown')}"
        elif action_config.action == "call_api":
            return params.get("url", "unknown")
        elif action_config.action == "publish_message":
            return params.get("topic", "unknown")
        elif action_config.action == "update_document":
            return f"{params.get('collection', 'unknown')}"
        elif action_config.action == "reprocess":
            return f"reprocess:{params.get('entity_id', state.get('entity_id', 'unknown'))}"
        else:
            return action_config.action

    async def _capture_state(self, state: IncidentState) -> dict:
        """Capture current state of the affected entity for comparison."""
        try:
            detection = self.use_case.detection
            entity_id = state.get("entity_id")

            id_field = list(detection.extract.values())[0] if detection.extract else "_id"
            docs = await self.mongo.find_by_field(
                collection=detection.collection,
                field=id_field,
                value=entity_id,
                limit=1,
            )

            if docs:
                return {"found": True, "document": docs[0]}
            return {"found": False}
        except Exception as e:
            return {"error": str(e)}

    async def _restart_pod(self, params: dict) -> dict:
        """
        Restart a Kubernetes pod/deployment.

        TODO: Implement actual K8s client.
        """
        return {
            "status": "placeholder",
            "deployment": params.get("deployment"),
            "namespace": params.get("namespace"),
            "message": "K8s integration not yet implemented.",
        }

    async def _call_api(self, params: dict) -> dict:
        """
        Call an external API.

        TODO: Implement actual HTTP client with retries.
        """
        return {
            "status": "placeholder",
            "url": params.get("url"),
            "method": params.get("method", "POST"),
            "message": "API call integration not yet implemented.",
        }

    async def _publish_message(self, params: dict) -> dict:
        """
        Publish message to Kafka/RabbitMQ.

        TODO: Implement actual messaging client.
        """
        return {
            "status": "placeholder",
            "topic": params.get("topic"),
            "message": "Message publishing not yet implemented.",
        }

    async def _update_document(self, params: dict) -> dict:
        """Update a MongoDB document."""
        collection = params.get("collection")
        filter_query = params.get("filter", {})
        update = params.get("update", {})

        if collection and filter_query and update:
            success = await self.mongo.update_document(collection, filter_query, update)
            return {"success": success, "collection": collection}

        return {"success": False, "error": "Missing required parameters"}

    async def _run_script(self, params: dict) -> dict:
        """
        Run a remediation script.

        TODO: Implement safe script execution.
        """
        return {
            "status": "placeholder",
            "script": params.get("script"),
            "message": "Script execution not yet implemented.",
        }

    async def _reprocess(self, params: dict) -> dict:
        """
        Trigger reprocessing of an entity.

        TODO: Implement reprocessing logic.
        """
        return {
            "status": "placeholder",
            "entity_id": params.get("entity_id"),
            "message": "Reprocessing not yet implemented.",
        }

    async def _update_incident(self, state: IncidentState) -> None:
        """Save remediation progress to database (simplified format)."""
        update_fields = build_update_fields(state, stage="remediated")
        await self.mongo.db[self.INCIDENTS_COLLECTION].update_one(
            {"_id": state["incident_id"]},
            {"$set": update_fields},
        )
