"""
Splunk Connector.

Queries Splunk for log evidence during investigation.
Install splunk-sdk if you need this: pip install splunk-sdk
"""

from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)


class SplunkConnector:
    """
    Splunk connector for log queries.

    To use:
    1. pip install splunk-sdk
    2. Configure SPLUNK_HOST, SPLUNK_PORT, SPLUNK_TOKEN in .env
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: int = 8089,
        token: Optional[str] = None,
    ):
        """
        Initialize Splunk connector.

        Args:
            host: Splunk host
            port: Splunk management port (default: 8089)
            token: Splunk auth token
        """
        self._host = host
        self._port = port
        self._token = token
        self._service = None

    async def connect(self) -> None:
        """Connect to Splunk."""
        try:
            import splunklib.client as client

            self._service = client.connect(
                host=self._host,
                port=self._port,
                token=self._token,
            )
            logger.info("Connected to Splunk")
        except ImportError:
            logger.warning("splunk-sdk not installed. Run: pip install splunk-sdk")
        except Exception as e:
            logger.error(f"Failed to connect to Splunk: {e}")

    async def search(
        self,
        query: str,
        earliest_time: str = "-1h",
        latest_time: str = "now",
        max_results: int = 100,
    ) -> dict[str, Any]:
        """
        Run a Splunk search.

        Args:
            query: SPL query string
            earliest_time: Start of time range (e.g., "-1h", "-24h")
            latest_time: End of time range (e.g., "now")
            max_results: Maximum results to return

        Returns:
            Search results with events
        """
        if not self._service:
            return {
                "status": "not_connected",
                "message": "Splunk not connected. Install splunk-sdk and configure credentials.",
                "query": query,
            }

        try:
            import splunklib.results as results

            # Create search job
            search_query = f"search {query}"
            job = self._service.jobs.create(
                search_query,
                earliest_time=earliest_time,
                latest_time=latest_time,
            )

            # Wait for completion
            while not job.is_done():
                pass

            # Get results
            reader = results.ResultsReader(job.results(count=max_results))
            events = [dict(event) for event in reader]

            return {
                "status": "success",
                "query": query,
                "event_count": len(events),
                "events": events,
            }

        except Exception as e:
            logger.error(f"Splunk search failed: {e}")
            return {
                "status": "error",
                "query": query,
                "error": str(e),
            }

    async def search_for_patterns(
        self,
        query: str,
        patterns: list[dict[str, Any]],
        time_range: str = "-1h",
    ) -> dict[str, Any]:
        """
        Search and check for specific patterns in logs.

        Args:
            query: Base SPL query
            patterns: List of patterns to look for, e.g.:
                      [{"pattern": "error", "severity": "high"}]
            time_range: Time range to search

        Returns:
            Results with pattern matches
        """
        result = await self.search(query, earliest_time=time_range)

        if result.get("status") != "success":
            return result

        # Check for patterns
        pattern_matches = []
        events = result.get("events", [])

        for pattern_def in patterns:
            pattern = pattern_def.get("pattern", "")
            severity = pattern_def.get("severity", "info")

            matching_events = [
                e for e in events
                if pattern.lower() in str(e).lower()
            ]

            if matching_events:
                pattern_matches.append({
                    "pattern": pattern,
                    "severity": severity,
                    "match_count": len(matching_events),
                    "sample_events": matching_events[:3],
                })

        result["pattern_matches"] = pattern_matches
        result["any_high_severity"] = any(
            p["severity"] == "high" and p["match_count"] > 0
            for p in pattern_matches
        )

        return result
