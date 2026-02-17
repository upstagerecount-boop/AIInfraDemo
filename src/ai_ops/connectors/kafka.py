"""
Kafka Connector.

Checks Kafka consumer lag and topic status during investigation.
Supports SASL_SSL authentication for enterprise Kafka clusters.

Install: pip install aiokafka
"""

import os
import ssl
from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)


class KafkaConnector:
    """
    Kafka connector for consumer/topic monitoring.

    Supports:
    - SASL_SSL authentication (kk Kafka)
    - Consumer group lag monitoring
    - Topic health checks
    - Message existence checks

    Configuration via environment variables:
    - KAFKA_BOOTSTRAP_SERVERS: Broker addresses (e.g., server:9093)
    - KAFKA_SECURITY_PROTOCOL: SASL_SSL, SSL, PLAINTEXT
    - KAFKA_SASL_MECHANISM: PLAIN, SCRAM-SHA-256, etc.
    - KAFKA_SASL_USERNAME: Username for SASL auth
    - KAFKA_SASL_PASSWORD: Password for SASL auth
    - KAFKA_SSL_TRUSTSTORE: Path to truststore JKS file
    - KAFKA_SSL_TRUSTSTORE_PASSWORD: Truststore password
    """

    def __init__(
        self,
        bootstrap_servers: Optional[str] = None,
        security_protocol: Optional[str] = None,
        sasl_mechanism: Optional[str] = None,
        sasl_username: Optional[str] = None,
        sasl_password: Optional[str] = None,
        ssl_cafile: Optional[str] = None,
    ):
        """
        Initialize Kafka connector.

        Args:
            bootstrap_servers: Comma-separated list of Kafka brokers
            security_protocol: SASL_SSL, SSL, or PLAINTEXT
            sasl_mechanism: PLAIN, SCRAM-SHA-256, etc.
            sasl_username: SASL username
            sasl_password: SASL password
            ssl_cafile: Path to CA certificate file (PEM format)
        """
        # Load from environment if not provided
        self._bootstrap_servers = bootstrap_servers or os.getenv(
            "KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"
        )
        self._security_protocol = security_protocol or os.getenv(
            "KAFKA_SECURITY_PROTOCOL", "PLAINTEXT"
        )
        self._sasl_mechanism = sasl_mechanism or os.getenv(
            "KAFKA_SASL_MECHANISM", "PLAIN"
        )
        self._sasl_username = sasl_username or os.getenv("KAFKA_SASL_USERNAME")
        self._sasl_password = sasl_password or os.getenv("KAFKA_SASL_PASSWORD")
        self._ssl_cafile = ssl_cafile or os.getenv("KAFKA_SSL_CAFILE")

        self._admin_client = None
        self._consumer = None
        self._connected = False

    def _get_ssl_context(self) -> Optional[ssl.SSLContext]:
        """Create SSL context for secure connections."""
        if self._security_protocol not in ("SSL", "SASL_SSL"):
            return None

        ssl_context = ssl.create_default_context()

        # Load CA certificate if provided
        if self._ssl_cafile and os.path.exists(self._ssl_cafile):
            ssl_context.load_verify_locations(self._ssl_cafile)
        else:
            # Don't verify certificates (for testing only)
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
            logger.warning("SSL certificate verification disabled. Set KAFKA_SSL_CAFILE for production.")

        return ssl_context

    def _get_connection_params(self) -> dict[str, Any]:
        """Get connection parameters for Kafka client."""
        params = {
            "bootstrap_servers": self._bootstrap_servers,
        }

        if self._security_protocol != "PLAINTEXT":
            params["security_protocol"] = self._security_protocol

        if self._security_protocol in ("SASL_SSL", "SASL_PLAINTEXT"):
            params["sasl_mechanism"] = self._sasl_mechanism
            params["sasl_plain_username"] = self._sasl_username
            params["sasl_plain_password"] = self._sasl_password

        if self._security_protocol in ("SSL", "SASL_SSL"):
            params["ssl_context"] = self._get_ssl_context()

        return params

    async def connect(self) -> bool:
        """
        Connect to Kafka.

        Returns:
            True if connected successfully
        """
        try:
            from aiokafka import AIOKafkaConsumer
            from aiokafka.admin import AIOKafkaAdminClient

            params = self._get_connection_params()

            # Create admin client for metadata operations
            self._admin_client = AIOKafkaAdminClient(**params)
            await self._admin_client.start()

            self._connected = True
            logger.info(f"Connected to Kafka: {self._bootstrap_servers}")
            return True

        except ImportError:
            logger.warning("aiokafka not installed. Run: pip install aiokafka")
            return False
        except Exception as e:
            logger.error(f"Failed to connect to Kafka: {e}")
            return False

    async def disconnect(self) -> None:
        """Disconnect from Kafka."""
        if self._admin_client:
            await self._admin_client.close()
            self._admin_client = None
        if self._consumer:
            await self._consumer.stop()
            self._consumer = None
        self._connected = False
        logger.info("Disconnected from Kafka")

    async def check_consumer_health(
        self,
        consumer_group: str,
    ) -> dict[str, Any]:
        """
        Check if a consumer group is active and processing.

        Args:
            consumer_group: Consumer group name

        Returns:
            Consumer health information including:
            - active: Whether consumer is active
            - members: Number of members in group
            - state: Group state (Stable, Empty, etc.)
            - lag: Total lag across all partitions
        """
        if not self._connected:
            return {
                "status": "not_connected",
                "active": False,
                "message": "Kafka not connected. Check configuration.",
                "consumer_group": consumer_group,
            }

        try:
            # Describe consumer group
            from aiokafka.admin import AIOKafkaAdminClient

            groups = await self._admin_client.describe_consumer_groups([consumer_group])

            if not groups:
                return {
                    "status": "not_found",
                    "active": False,
                    "consumer_group": consumer_group,
                    "message": f"Consumer group '{consumer_group}' not found",
                }

            group = groups[0]

            # Determine if consumer is healthy
            is_active = group.state in ("Stable", "PreparingRebalance", "CompletingRebalance")
            member_count = len(group.members) if group.members else 0

            return {
                "status": "ok",
                "active": is_active,
                "consumer_group": consumer_group,
                "state": group.state,
                "members": member_count,
                "coordinator": str(group.coordinator),
                "message": f"Consumer group is {group.state} with {member_count} members",
            }

        except Exception as e:
            logger.error(f"Failed to check consumer health: {e}")
            return {
                "status": "error",
                "active": False,
                "consumer_group": consumer_group,
                "error": str(e),
            }

    async def get_consumer_lag(
        self,
        consumer_group: str,
        topic: str,
    ) -> dict[str, Any]:
        """
        Get consumer lag for a consumer group on a topic.

        Args:
            consumer_group: Consumer group name
            topic: Topic name

        Returns:
            Lag information including total lag and per-partition breakdown
        """
        if not self._connected:
            return {
                "status": "not_connected",
                "message": "Kafka not connected.",
                "consumer_group": consumer_group,
                "topic": topic,
            }

        try:
            from aiokafka import AIOKafkaConsumer, TopicPartition

            # Get consumer group offsets
            offsets = await self._admin_client.list_consumer_group_offsets(consumer_group)

            # Filter for our topic
            topic_offsets = {
                tp: offset for tp, offset in offsets.items()
                if tp.topic == topic
            }

            if not topic_offsets:
                return {
                    "status": "no_offsets",
                    "consumer_group": consumer_group,
                    "topic": topic,
                    "message": f"No committed offsets found for {consumer_group} on {topic}",
                }

            # Create consumer to get end offsets
            params = self._get_connection_params()
            consumer = AIOKafkaConsumer(topic, **params)
            await consumer.start()

            try:
                # Get end offsets for each partition
                partitions = [TopicPartition(topic, p.partition) for p in topic_offsets.keys()]
                end_offsets = await consumer.end_offsets(partitions)

                # Calculate lag
                partition_lag = {}
                total_lag = 0

                for tp, committed_offset in topic_offsets.items():
                    end_offset = end_offsets.get(TopicPartition(tp.topic, tp.partition), 0)
                    lag = max(0, end_offset - committed_offset.offset)
                    partition_lag[tp.partition] = {
                        "committed": committed_offset.offset,
                        "end": end_offset,
                        "lag": lag,
                    }
                    total_lag += lag

                return {
                    "status": "ok",
                    "consumer_group": consumer_group,
                    "topic": topic,
                    "total_lag": total_lag,
                    "partitions": partition_lag,
                    "is_lagging": total_lag > 1000,  # Configurable threshold
                    "message": f"Total lag: {total_lag} messages",
                }

            finally:
                await consumer.stop()

        except Exception as e:
            logger.error(f"Failed to get consumer lag: {e}")
            return {
                "status": "error",
                "consumer_group": consumer_group,
                "topic": topic,
                "error": str(e),
            }

    async def check_message_exists(
        self,
        topic: str,
        key: str,
        search_limit: int = 1000,
    ) -> dict[str, Any]:
        """
        Check if a message with given key exists in topic.

        Args:
            topic: Topic name
            key: Message key to search for
            search_limit: Maximum messages to search

        Returns:
            Whether message was found
        """
        if not self._connected:
            return {
                "status": "not_connected",
                "exists": False,
                "message": "Kafka not connected.",
            }

        try:
            from aiokafka import AIOKafkaConsumer

            params = self._get_connection_params()
            params["auto_offset_reset"] = "earliest"
            params["enable_auto_commit"] = False
            params["group_id"] = f"aios-search-{key[:8]}"

            consumer = AIOKafkaConsumer(topic, **params)
            await consumer.start()

            try:
                found = False
                count = 0

                async for msg in consumer:
                    count += 1
                    msg_key = msg.key.decode("utf-8") if msg.key else None

                    if msg_key == key:
                        found = True
                        break

                    if count >= search_limit:
                        break

                return {
                    "status": "ok",
                    "exists": found,
                    "topic": topic,
                    "key": key,
                    "messages_searched": count,
                    "message": f"Message {'found' if found else 'not found'} (searched {count} messages)",
                }

            finally:
                await consumer.stop()

        except Exception as e:
            logger.error(f"Failed to search for message: {e}")
            return {
                "status": "error",
                "exists": False,
                "topic": topic,
                "key": key,
                "error": str(e),
            }

    async def check_topic_health(
        self,
        topic: str,
    ) -> dict[str, Any]:
        """
        Check topic health (partitions, replicas, ISR).

        Args:
            topic: Topic name

        Returns:
            Topic health information
        """
        if not self._connected:
            return {
                "status": "not_connected",
                "healthy": False,
                "message": "Kafka not connected.",
            }

        try:
            # Describe topic
            topic_metadata = await self._admin_client.describe_topics([topic])

            if not topic_metadata:
                return {
                    "status": "not_found",
                    "healthy": False,
                    "topic": topic,
                    "message": f"Topic '{topic}' not found",
                }

            topic_info = topic_metadata[0]
            partitions = topic_info.partitions

            # Check if all partitions have sufficient ISR
            unhealthy_partitions = []
            for p in partitions:
                if len(p.isr) < len(p.replicas):
                    unhealthy_partitions.append(p.partition)

            is_healthy = len(unhealthy_partitions) == 0

            return {
                "status": "ok",
                "healthy": is_healthy,
                "topic": topic,
                "partition_count": len(partitions),
                "unhealthy_partitions": unhealthy_partitions,
                "message": f"Topic has {len(partitions)} partitions, {len(unhealthy_partitions)} unhealthy",
            }

        except Exception as e:
            logger.error(f"Failed to check topic health: {e}")
            return {
                "status": "error",
                "healthy": False,
                "topic": topic,
                "error": str(e),
            }


# Convenience function for investigation
async def check_kafka_evidence(
    action: str,
    topic: Optional[str] = None,
    consumer_group: Optional[str] = None,
    key: Optional[str] = None,
) -> dict[str, Any]:
    """
    Convenience function for gathering Kafka evidence.

    Args:
        action: check_consumer_health, check_message_exists, get_consumer_lag, check_topic_health
        topic: Topic name (if needed)
        consumer_group: Consumer group (if needed)
        key: Message key (if needed)

    Returns:
        Evidence result
    """
    connector = KafkaConnector()

    if not await connector.connect():
        return {
            "status": "connection_failed",
            "action": action,
            "message": "Could not connect to Kafka. Check KAFKA_* environment variables.",
        }

    try:
        if action == "check_consumer_health":
            return await connector.check_consumer_health(consumer_group)
        elif action == "check_message_exists":
            return await connector.check_message_exists(topic, key)
        elif action == "get_consumer_lag":
            return await connector.get_consumer_lag(consumer_group, topic)
        elif action == "check_topic_health":
            return await connector.check_topic_health(topic)
        else:
            return {"status": "error", "message": f"Unknown action: {action}"}
    finally:
        await connector.disconnect()
