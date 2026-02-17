"""
Mock Connectors for Testing.

Simulates Splunk, Kafka, and Kubernetes responses for local testing
without requiring actual external services.
"""

import random
from datetime import datetime, timedelta
from typing import Any, Optional


class MockSplunkConnector:
    """
    Mock Splunk connector that returns simulated log data.
    """

    def __init__(self):
        self._connected = False

    async def connect(self) -> None:
        self._connected = True

    async def search(
        self,
        query: str,
        earliest_time: str = "-1h",
        latest_time: str = "now",
        max_results: int = 100,
    ) -> dict[str, Any]:
        """Return simulated Splunk search results."""

        # Simulate different scenarios based on query content
        events = []

        if "error" in query.lower() or "exception" in query.lower():
            # Simulate error logs
            events = [
                {
                    "timestamp": (datetime.utcnow() - timedelta(minutes=i*5)).isoformat(),
                    "level": "ERROR",
                    "message": f"Connection timeout to downstream service",
                    "service": "order-processor",
                }
                for i in range(3)
            ]
        elif "consumer" in query.lower() or "kafka" in query.lower():
            # Simulate Kafka consumer logs
            events = [
                {
                    "timestamp": (datetime.utcnow() - timedelta(minutes=15)).isoformat(),
                    "level": "WARN",
                    "message": "Consumer lag detected: 1500 messages behind",
                    "consumer_group": "order-consumer-group",
                },
                {
                    "timestamp": (datetime.utcnow() - timedelta(minutes=10)).isoformat(),
                    "level": "ERROR",
                    "message": "Consumer heartbeat failed, rebalancing",
                    "consumer_group": "order-consumer-group",
                },
            ]
        else:
            # Normal logs
            events = [
                {
                    "timestamp": (datetime.utcnow() - timedelta(minutes=i)).isoformat(),
                    "level": "INFO",
                    "message": f"Processing request {1000 + i}",
                    "service": "order-processor",
                }
                for i in range(5)
            ]

        return {
            "status": "success",
            "query": query,
            "event_count": len(events),
            "events": events,
            "_mock": True,
        }

    async def search_for_patterns(
        self,
        query: str,
        patterns: list[dict[str, Any]],
        time_range: str = "-1h",
    ) -> dict[str, Any]:
        """Search and check for patterns."""
        result = await self.search(query, earliest_time=time_range)

        pattern_matches = []
        for pattern_def in patterns:
            pattern = pattern_def.get("pattern", "")
            severity = pattern_def.get("severity", "info")

            # Simulate pattern matching
            match_count = 0
            if "error" in pattern.lower():
                match_count = random.randint(1, 5)
            elif "timeout" in pattern.lower():
                match_count = random.randint(0, 3)

            if match_count > 0:
                pattern_matches.append({
                    "pattern": pattern,
                    "severity": severity,
                    "match_count": match_count,
                })

        result["pattern_matches"] = pattern_matches
        result["any_high_severity"] = any(
            p["severity"] == "high" and p["match_count"] > 0
            for p in pattern_matches
        )
        return result


class MockKafkaConnector:
    """
    Mock Kafka connector that returns simulated consumer/topic status.
    """

    def __init__(self):
        self._connected = False
        # Simulate different states
        self._consumer_healthy = random.choice([True, False, True])  # 66% healthy

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def get_consumer_lag(
        self,
        consumer_group: str,
        topic: str,
    ) -> dict[str, Any]:
        """Return simulated consumer lag."""
        if self._consumer_healthy:
            lag = random.randint(0, 100)  # Low lag
        else:
            lag = random.randint(1000, 5000)  # High lag - problem!

        return {
            "status": "success",
            "consumer_group": consumer_group,
            "topic": topic,
            "total_lag": lag,
            "partitions": [
                {"partition": i, "lag": lag // 3}
                for i in range(3)
            ],
            "is_healthy": lag < 500,
            "_mock": True,
        }

    async def check_consumer_status(
        self,
        consumer_group: str,
    ) -> dict[str, Any]:
        """Return simulated consumer status."""
        if self._consumer_healthy:
            state = "Stable"
            members = 3
        else:
            state = random.choice(["Empty", "Rebalancing", "Dead"])
            members = 0 if state == "Empty" else random.randint(0, 2)

        return {
            "status": "success",
            "consumer_group": consumer_group,
            "state": state,
            "members": members,
            "is_healthy": state == "Stable" and members > 0,
            "_mock": True,
        }

    async def check_topic_health(
        self,
        topic: str,
    ) -> dict[str, Any]:
        """Return simulated topic health."""
        return {
            "status": "success",
            "topic": topic,
            "partitions": 3,
            "replication_factor": 2,
            "in_sync_replicas": 2,
            "is_healthy": True,
            "_mock": True,
        }


class MockKubernetesConnector:
    """
    Mock Kubernetes connector that returns simulated pod/deployment status.
    """

    def __init__(self):
        self._connected = False
        # Simulate different states
        self._deployment_healthy = random.choice([True, False, True])  # 66% healthy

    async def connect(self) -> None:
        self._connected = True

    async def get_deployment_status(
        self,
        deployment: str,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """Return simulated deployment status."""
        if self._deployment_healthy:
            ready = 3
            unavailable = 0
            conditions = [
                {"type": "Available", "status": "True", "reason": "MinimumReplicasAvailable"},
                {"type": "Progressing", "status": "True", "reason": "NewReplicaSetAvailable"},
            ]
        else:
            ready = random.randint(0, 2)
            unavailable = 3 - ready
            conditions = [
                {"type": "Available", "status": "False", "reason": "MinimumReplicasUnavailable"},
                {"type": "Progressing", "status": "True", "reason": "ReplicaSetUpdated"},
            ]

        return {
            "status": "success",
            "deployment": deployment,
            "namespace": namespace,
            "replicas": {
                "desired": 3,
                "ready": ready,
                "available": ready,
                "unavailable": unavailable,
            },
            "conditions": conditions,
            "is_healthy": ready == 3,
            "_mock": True,
        }

    async def get_pod_status(
        self,
        pod_name: Optional[str] = None,
        label_selector: Optional[str] = None,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """Return simulated pod status."""
        pods = []

        for i in range(3):
            if self._deployment_healthy or i < 2:
                phase = "Running"
                ready = True
                restarts = random.randint(0, 2)
            else:
                phase = random.choice(["Pending", "CrashLoopBackOff", "Error"])
                ready = False
                restarts = random.randint(5, 20)

            pods.append({
                "name": f"{label_selector.split('=')[1] if label_selector else 'pod'}-{i}",
                "phase": phase,
                "ready": ready,
                "restarts": restarts,
                "containers": [
                    {
                        "name": "main",
                        "ready": ready,
                        "restart_count": restarts,
                        "state": "running" if ready else "waiting",
                    }
                ],
            })

        return {
            "status": "success",
            "namespace": namespace,
            "pod_count": len(pods),
            "pods": pods,
            "all_healthy": all(p["ready"] for p in pods),
            "_mock": True,
        }

    async def restart_deployment(
        self,
        deployment: str,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """Simulate deployment restart."""
        # After restart, deployment becomes healthy
        self._deployment_healthy = True

        return {
            "status": "success",
            "action": "restart",
            "deployment": deployment,
            "namespace": namespace,
            "message": f"Deployment {deployment} restart initiated (mock)",
            "_mock": True,
        }

    async def scale_deployment(
        self,
        deployment: str,
        replicas: int,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """Simulate deployment scaling."""
        return {
            "status": "success",
            "action": "scale",
            "deployment": deployment,
            "namespace": namespace,
            "replicas": replicas,
            "_mock": True,
        }


class MockMongoDBConnector:
    """
    Mock MongoDB connector for testing without a real database.
    Simulates a collection with sample data.
    """

    def __init__(self):
        self._connected = False
        self._data = {}
        self._setup_sample_data()

    def _setup_sample_data(self):
        """Create sample data for testing - User Group scenario (UC001_USERGROUP)."""
        now = datetime.utcnow()

        # Simulate entitlement collection (User Group use case)
        # Matches the uc001_usergroup.yaml detection query
        self._data["entitlement"] = [
            # Problem record: old (>10 min), no productGroupId, active status
            {
                "_id": "ENT001",
                "entitlementInfo": {
                    "dlfEntitlementId": "DLF-ENT-001",
                    "cirrusEntitlementId": "CIR-001",
                    "email": "john.doe@example.com",
                    "entType": "NEW",
                    "isNewCo": False,
                },
                "orderInfo": {
                    "orderId": "ORD-12345",
                    "fulfillmentId": "FUL-001",
                    "dpID": "DP-001",
                    "orderBuId": "BU-123",
                    "orderProfile": "STANDARD",
                },
                "productInfo": {
                    "itemNumber": "ITEM-001",
                    "productName": "Support Premium",
                    "keyFulfillmentType": "DIGITAL",
                },
                "customerInfo": [
                    {
                        "type": "soldTo",
                        "partyId": "PARTY-001",
                        "partySiteId": "SITE-001",
                        "customerNumber": "CUST-12345",
                    }
                ],
                "deviceInfo": {"deviceAssetId": "DEV-001"},
                "downloadInfo": {"statusCode": "0"},  # Active
                "userProductInfo": {"productGroupId": None},  # Missing! Problem!
                "metaData": {
                    "createdDate": now - timedelta(minutes=25),  # 25 min old > 10 min SLA
                    "lastUpdatedDate": now - timedelta(minutes=25),
                },
            },
            # Problem record: old, empty productGroupId array
            {
                "_id": "ENT002",
                "entitlementInfo": {
                    "dlfEntitlementId": "DLF-ENT-002",
                    "cirrusEntitlementId": "CIR-002",
                    "email": "jane.smith@example.com",
                    "entType": "RENEWAL",
                    "isNewCo": True,
                },
                "orderInfo": {
                    "orderId": "ORD-12346",
                    "fulfillmentId": "FUL-002",
                    "dpID": "DP-002",
                    "orderBuId": "BU-456",
                    "orderProfile": "PREMIUM",
                },
                "productInfo": {
                    "itemNumber": "ITEM-002",
                    "productName": "ProSupport Plus",
                    "keyFulfillmentType": "DIGITAL",
                },
                "customerInfo": [
                    {
                        "type": "soldTo",
                        "partyId": "PARTY-002",
                        "partySiteId": "SITE-002",
                        "customerNumber": "CUST-67890",
                    }
                ],
                "deviceInfo": {"deviceAssetId": "DEV-002"},
                "downloadInfo": {"statusCode": "0"},  # Active
                "userProductInfo": {"productGroupId": ""},  # Empty string! Problem!
                "metaData": {
                    "createdDate": now - timedelta(minutes=15),  # 15 min old > 10 min SLA
                    "lastUpdatedDate": now - timedelta(minutes=15),
                },
            },
            # Good record: has productGroupId
            {
                "_id": "ENT003",
                "entitlementInfo": {
                    "dlfEntitlementId": "DLF-ENT-003",
                    "cirrusEntitlementId": "CIR-003",
                    "email": "good.user@example.com",
                    "entType": "NEW",
                    "isNewCo": False,
                },
                "orderInfo": {
                    "orderId": "ORD-12347",
                    "fulfillmentId": "FUL-003",
                    "dpID": "DP-003",
                    "orderBuId": "BU-789",
                    "orderProfile": "STANDARD",
                },
                "productInfo": {
                    "itemNumber": "ITEM-003",
                    "productName": "Basic Support",
                    "keyFulfillmentType": "DIGITAL",
                },
                "customerInfo": [
                    {
                        "type": "soldTo",
                        "partyId": "PARTY-003",
                        "partySiteId": "SITE-003",
                        "customerNumber": "CUST-11111",
                    }
                ],
                "deviceInfo": {"deviceAssetId": "DEV-003"},
                "downloadInfo": {"statusCode": "0"},  # Active
                "userProductInfo": {"productGroupId": "GRP-789"},  # Has group ID - Good!
                "metaData": {
                    "createdDate": now - timedelta(minutes=60),
                    "lastUpdatedDate": now - timedelta(minutes=55),
                },
            },
            # Good record: recent (within 10 min SLA)
            {
                "_id": "ENT004",
                "entitlementInfo": {
                    "dlfEntitlementId": "DLF-ENT-004",
                    "cirrusEntitlementId": "CIR-004",
                    "email": "new.user@example.com",
                    "entType": "NEW",
                    "isNewCo": False,
                },
                "orderInfo": {
                    "orderId": "ORD-12348",
                    "fulfillmentId": "FUL-004",
                    "dpID": "DP-004",
                    "orderBuId": "BU-999",
                    "orderProfile": "STANDARD",
                },
                "productInfo": {
                    "itemNumber": "ITEM-004",
                    "productName": "Support",
                    "keyFulfillmentType": "DIGITAL",
                },
                "customerInfo": [
                    {
                        "type": "soldTo",
                        "partyId": "PARTY-004",
                        "partySiteId": "SITE-004",
                        "customerNumber": "CUST-22222",
                    }
                ],
                "deviceInfo": {"deviceAssetId": "DEV-004"},
                "downloadInfo": {"statusCode": "0"},  # Active
                "userProductInfo": {"productGroupId": None},  # Missing but within SLA - OK
                "metaData": {
                    "createdDate": now - timedelta(minutes=3),  # Only 3 min old - within SLA
                    "lastUpdatedDate": now - timedelta(minutes=3),
                },
            },
        ]

        # Keep old collection name for backwards compatibility
        self._data["entitlements"] = self._data["entitlement"]

        # Simulate userProduct collection
        self._data["userProduct"] = [
            {
                "_id": "UP001",
                "emailAddress": "good.user@example.com",
                "productGroupId": "GRP-789",
                "isDeleted": "N",
            },
        ]

        # Simulate failed_orders collection
        self._data["failed_orders"] = []

        # AIOS internal collections (empty initially)
        self._data["aios_incidents"] = []
        self._data["aios_patterns"] = []
        self._data["aios_stats"] = []

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *args):
        await self.disconnect()

    @property
    def db(self):
        """Return mock db accessor."""
        return MockDatabase(self._data)

    def _build_mongo_query(self, conditions) -> dict:
        """Build query dict from conditions."""
        query = {}
        for cond in conditions:
            field = cond.field
            op = cond.operator
            value = cond.value

            if op == "eq":
                query[field] = value
            elif op == "ne":
                query[field] = {"$ne": value}
            elif op == "is_null":
                query[field] = None if value else {"$ne": None}
            elif op == "is_empty":
                query[f"{field}_empty"] = value
            elif op == "older_than_minutes":
                query[f"{field}_older_than"] = value

        return query

    async def find_matching_entities(
        self,
        collection: str,
        conditions: list,
        limit: int = 100,
    ) -> list[dict]:
        """Find entities matching conditions."""
        docs = self._data.get(collection, [])
        results = []
        now = datetime.utcnow()

        for doc in docs:
            matches = True
            for cond in conditions:
                field_value = self._get_nested_value(doc, cond.field)

                if cond.operator == "eq":
                    if field_value != cond.value:
                        matches = False
                elif cond.operator == "ne":
                    if field_value == cond.value:
                        matches = False
                elif cond.operator == "is_null":
                    if cond.value and field_value is not None:
                        matches = False
                    if not cond.value and field_value is None:
                        matches = False
                elif cond.operator == "is_empty":
                    # Check for None, empty string, or empty list/array
                    is_empty = (
                        field_value is None or
                        field_value == "" or
                        (isinstance(field_value, list) and len(field_value) == 0)
                    )
                    # Default to True if value not specified (is_empty with no value = check if empty)
                    check_for_empty = cond.value if cond.value is not None else True
                    if check_for_empty and not is_empty:
                        matches = False
                    if not check_for_empty and is_empty:
                        matches = False
                elif cond.operator == "older_than_minutes":
                    if isinstance(field_value, datetime):
                        age_minutes = (now - field_value).total_seconds() / 60
                        if age_minutes < cond.value:
                            matches = False
                    else:
                        matches = False

            if matches:
                results.append(doc)
                if len(results) >= limit:
                    break

        return results

    async def find_by_field(
        self,
        collection: str,
        field: str,
        value: Any,
        limit: int = 100,
    ) -> list[dict]:
        """Find documents by field value."""
        docs = self._data.get(collection, [])
        results = []

        for doc in docs:
            if self._get_nested_value(doc, field) == value:
                results.append(doc)
                if len(results) >= limit:
                    break

        return results

    async def check_condition(
        self,
        collection: str,
        find_by: dict,
        extracted_fields: dict,
        success_condition: list,
    ) -> tuple[bool, Optional[dict]]:
        """Check if success condition is met."""
        docs = self._data.get(collection, [])

        for doc in docs:
            # Check find_by
            match = True
            for coll_field, alias in find_by.items():
                expected = extracted_fields.get(alias)
                actual = self._get_nested_value(doc, coll_field)
                if actual != expected:
                    match = False
                    break

            if not match:
                continue

            # Check success conditions
            for cond in success_condition:
                field_value = self._get_nested_value(doc, cond.field)
                if cond.operator == "eq" and field_value != cond.value:
                    match = False
                elif cond.operator == "ne" and field_value == cond.value:
                    match = False

            if match:
                return True, doc

        return False, None

    def extract_fields(self, document: dict, extract_config: dict) -> dict:
        """Extract fields from document."""
        return {
            alias: self._get_nested_value(document, path)
            for alias, path in extract_config.items()
        }

    def _get_nested_value(self, document: dict, path: str) -> Any:
        """Get nested value using dot notation."""
        parts = path.split(".")
        current = document
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return current

    async def update_document(
        self,
        collection: str,
        filter_query: dict,
        update: dict,
    ) -> bool:
        """Update a document (mock)."""
        return True


class MockDatabase:
    """Mock database accessor."""

    def __init__(self, data: dict):
        self._data = data

    def __getitem__(self, collection: str):
        return MockCollection(self._data, collection)


class MockCollection:
    """Mock collection accessor."""

    def __init__(self, data: dict, collection: str):
        self._data = data
        self._collection = collection

    async def find_one(self, query: dict) -> Optional[dict]:
        """Find one document."""
        docs = self._data.get(self._collection, [])
        for doc in docs:
            match = True
            for key, value in query.items():
                if key == "_id":
                    if doc.get("_id") != value:
                        match = False
                elif isinstance(value, dict):
                    # Handle operators like $nin
                    if "$nin" in value:
                        if doc.get(key) in value["$nin"]:
                            match = False
                else:
                    if doc.get(key) != value:
                        match = False
            if match:
                return doc
        return None

    async def insert_one(self, doc: dict):
        """Insert a document."""
        if self._collection not in self._data:
            self._data[self._collection] = []
        self._data[self._collection].append(doc)

    async def update_one(self, filter_query: dict, update: dict, upsert: bool = False):
        """Update a document."""
        docs = self._data.get(self._collection, [])
        for i, doc in enumerate(docs):
            match = True
            for key, value in filter_query.items():
                if doc.get(key if key != "_id" else "_id") != value:
                    match = False
            if match:
                if "$set" in update:
                    doc.update(update["$set"])
                if "$inc" in update:
                    for k, v in update["$inc"].items():
                        doc[k] = doc.get(k, 0) + v
                return

        # Upsert
        if upsert:
            new_doc = dict(filter_query)
            if "$set" in update:
                new_doc.update(update["$set"])
            if "$inc" in update:
                for k, v in update["$inc"].items():
                    new_doc[k] = v
            await self.insert_one(new_doc)

    def find(self, query: dict):
        """Return cursor."""
        return MockCursor(self._data.get(self._collection, []), query)


class MockCursor:
    """Mock cursor for find operations."""

    def __init__(self, docs: list, query: dict):
        self._docs = docs
        self._query = query
        self._limit = 100

    def sort(self, field: str, direction: int):
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    async def to_list(self, length: int) -> list:
        return self._docs[:min(length, self._limit)]
