"""
MongoDB Connector.

Async MongoDB client for detection queries, evidence gathering, and verification.
Uses Motor for async operations.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from ai_ops.core.config import get_settings
from ai_ops.core.use_case_loader import QueryCondition


class MongoDBConnector:
    """
    Async MongoDB connector for the AIOS system.

    Handles all MongoDB operations including:
    - Detection queries (finding entities that match use case criteria)
    - Evidence gathering (fetching related documents)
    - Verification (checking if remediation succeeded)
    - Document updates (for remediation actions)
    """

    def __init__(self, uri: Optional[str] = None, database: Optional[str] = None):
        """
        Initialize MongoDB connector.

        Args:
            uri: MongoDB connection URI. If not provided, uses settings.
            database: Database name. If not provided, uses settings.
        """
        settings = get_settings()
        self._uri = uri or settings.mongodb_uri
        self._database_name = database or settings.mongodb_database
        self._client: Optional[AsyncIOMotorClient] = None
        self._db: Optional[AsyncIOMotorDatabase] = None

    async def connect(self) -> None:
        """Establish connection to MongoDB."""
        if self._client is None:
            self._client = AsyncIOMotorClient(self._uri)
            self._db = self._client[self._database_name]

    async def disconnect(self) -> None:
        """Close MongoDB connection."""
        if self._client:
            self._client.close()
            self._client = None
            self._db = None

    async def __aenter__(self) -> "MongoDBConnector":
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.disconnect()

    @property
    def db(self) -> AsyncIOMotorDatabase:
        """Get database instance."""
        if self._db is None:
            raise RuntimeError("Not connected to MongoDB. Call connect() first.")
        return self._db

    def _build_mongo_query(self, conditions: list[QueryCondition]) -> dict[str, Any]:
        """
        Convert QueryCondition list to MongoDB query.

        Supports operators:
        - eq: equals
        - ne: not equals
        - gt, gte, lt, lte: comparisons
        - in, nin: in/not in array
        - exists: field exists
        - regex: regular expression match
        - older_than_minutes: timestamp older than X minutes
        """
        query = {}

        for cond in conditions:
            field = cond.field
            op = cond.operator
            value = cond.value

            if op == "eq":
                query[field] = value
            elif op == "ne":
                query[field] = {"$ne": value}
            elif op == "gt":
                query[field] = {"$gt": value}
            elif op == "gte":
                query[field] = {"$gte": value}
            elif op == "lt":
                query[field] = {"$lt": value}
            elif op == "lte":
                query[field] = {"$lte": value}
            elif op == "in":
                query[field] = {"$in": value}
            elif op == "nin":
                query[field] = {"$nin": value}
            elif op == "exists":
                query[field] = {"$exists": value}
            elif op == "regex":
                query[field] = {"$regex": value}
            elif op == "older_than_minutes":
                # Calculate threshold timestamp
                # Use ISO format string for comparison (works with string dates)
                threshold = datetime.utcnow() - timedelta(minutes=value)
                query[field] = {"$lt": threshold.isoformat()}
            elif op == "is_null":
                if value:
                    query[field] = None
                else:
                    query[field] = {"$ne": None}
            elif op == "is_empty":
                # Empty string, null, empty array, or missing
                if value is True or value is None:
                    query["$or"] = [
                        {field: ""},
                        {field: None},
                        {field: []},
                        {field: {"$exists": False}},
                        {field: {"$size": 0}}
                    ]
                else:
                    query[field] = {"$nin": ["", None, []]}

        return query

    async def find_matching_entities(
        self,
        collection: str,
        conditions: list[QueryCondition],
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Find entities matching detection criteria.

        Args:
            collection: Collection name
            conditions: List of query conditions
            limit: Maximum number of results

        Returns:
            List of matching documents
        """
        query = self._build_mongo_query(conditions)
        cursor = self.db[collection].find(query).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_document_by_id(
        self,
        collection: str,
        doc_id: str,
        id_field: str = "_id",
    ) -> Optional[dict[str, Any]]:
        """
        Get a single document by ID.

        Args:
            collection: Collection name
            doc_id: Document ID value
            id_field: Field name for ID (default: _id)

        Returns:
            Document if found, None otherwise
        """
        return await self.db[collection].find_one({id_field: doc_id})

    async def find_by_field(
        self,
        collection: str,
        field: str,
        value: Any,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """
        Find documents by a field value.

        Args:
            collection: Collection name
            field: Field to search
            value: Value to match
            limit: Maximum results

        Returns:
            List of matching documents
        """
        cursor = self.db[collection].find({field: value}).limit(limit)
        return await cursor.to_list(length=limit)

    async def find_related_documents(
        self,
        collection: str,
        find_by: dict[str, str],
        extracted_fields: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """
        Find documents related to an entity using extracted field mappings.

        Args:
            collection: Collection to search
            find_by: Mapping of collection_field -> extracted_field_alias
            extracted_fields: Extracted fields from the source entity

        Returns:
            List of related documents
        """
        query = {}
        for collection_field, alias in find_by.items():
            if alias in extracted_fields:
                query[collection_field] = extracted_fields[alias]

        if not query:
            return []

        cursor = self.db[collection].find(query)
        return await cursor.to_list(length=100)

    async def update_document(
        self,
        collection: str,
        filter_query: dict[str, Any],
        update: dict[str, Any],
    ) -> bool:
        """
        Update a document.

        Args:
            collection: Collection name
            filter_query: Query to find the document
            update: Update operations (e.g., {"$set": {...}})

        Returns:
            True if document was updated
        """
        result = await self.db[collection].update_one(filter_query, update)
        return result.modified_count > 0

    async def check_condition(
        self,
        collection: str,
        find_by: dict[str, str],
        extracted_fields: dict[str, Any],
        success_condition: list[QueryCondition],
    ) -> tuple[bool, Optional[dict[str, Any]]]:
        """
        Check if a verification condition is met.

        Args:
            collection: Collection to check
            find_by: How to find the document
            extracted_fields: Extracted fields for lookup
            success_condition: Conditions that indicate success

        Returns:
            Tuple of (condition_met, document)
        """
        # Build the find query
        find_query = {}
        for collection_field, alias in find_by.items():
            if alias in extracted_fields:
                find_query[collection_field] = extracted_fields[alias]

        # Add success conditions to the query
        success_query = self._build_mongo_query(success_condition)
        find_query.update(success_query)

        # Try to find a document matching all conditions
        doc = await self.db[collection].find_one(find_query)
        return (doc is not None, doc)

    def extract_fields(
        self,
        document: dict[str, Any],
        extract_config: dict[str, str],
    ) -> dict[str, Any]:
        """
        Extract fields from a document using dot notation paths.

        Args:
            document: Source document
            extract_config: Mapping of alias -> field_path (e.g., {"order_id": "orderInfo.orderId"})

        Returns:
            Dictionary of alias -> extracted_value
        """
        extracted = {}

        for alias, field_path in extract_config.items():
            value = self._get_nested_value(document, field_path)
            extracted[alias] = value

        return extracted

    def _get_nested_value(self, document: dict[str, Any], path: str) -> Any:
        """
        Get a nested value using dot notation.

        Args:
            document: Source document
            path: Dot-notated path (e.g., "userProductInfo.productGroupId")

        Returns:
            Value at path, or None if not found
        """
        parts = path.split(".")
        current = document

        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None

        return current

    async def aggregate(
        self,
        collection: str,
        pipeline: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """
        Run an aggregation pipeline.

        Args:
            collection: Collection name
            pipeline: Aggregation pipeline stages

        Returns:
            Aggregation results
        """
        cursor = self.db[collection].aggregate(pipeline)
        return await cursor.to_list(length=1000)

    async def count_documents(
        self,
        collection: str,
        conditions: list[QueryCondition],
    ) -> int:
        """
        Count documents matching conditions.

        Args:
            collection: Collection name
            conditions: Query conditions

        Returns:
            Count of matching documents
        """
        query = self._build_mongo_query(conditions)
        return await self.db[collection].count_documents(query)
