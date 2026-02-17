"""Tests for use case loader."""

import os
import tempfile
from pathlib import Path

import pytest

from ai_ops.core.use_case_loader import load_use_case


SAMPLE_USE_CASE_YAML = """
id: UC001_TEST
name: Test Use Case
description: A test use case for unit testing

schedule:
  type: interval
  every: 5m

detection:
  collection: test_collection
  query:
    - field: status
      operator: eq
      value: pending
    - field: created_at
      operator: older_than_minutes
      value: 30
  sla_minutes: 30
  extract:
    entity_id: entityInfo.id
    status: status

investigation:
  parallel: true
  sources:
    - name: test_logs
      type: splunk
      query: "index=test entity_id={entity_id}"
      time_range: "-1h"
    - name: test_db
      type: mongodb
      collection: related_collection
      key_field: entity_id

diagnosis:
  context: "Testing context for diagnosis"
  categories:
    - id: ISSUE_TYPE_A
      description: First type of issue
      indicators:
        - error in logs
        - timeout
      auto_remediable: true
    - id: ISSUE_TYPE_B
      description: Second type of issue
      indicators:
        - connection refused
      auto_remediable: false

remediation:
  ISSUE_TYPE_A:
    action: restart_pod
    params:
      deployment: test-service
      namespace: default
    verify_after: 60

verification:
  collection: test_collection
  find_by:
    entityInfo.id: entity_id
  success_condition:
    - field: status
      operator: eq
      value: completed
  timeout: 300
  retry_interval: 30
"""


def test_load_use_case():
    """Test loading a use case from YAML."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(SAMPLE_USE_CASE_YAML)
        f.flush()

        try:
            use_case = load_use_case(Path(f.name))

            # Basic info
            assert use_case.id == "UC001_TEST"
            assert use_case.name == "Test Use Case"

            # Schedule
            assert use_case.schedule.type == "interval"
            assert use_case.schedule.every == "5m"

            # Detection
            assert use_case.detection.collection == "test_collection"
            assert len(use_case.detection.query) == 2
            assert use_case.detection.query[0].field == "status"
            assert use_case.detection.extract["entity_id"] == "entityInfo.id"

            # Investigation
            assert use_case.investigation.parallel is True
            assert len(use_case.investigation.sources) == 2

            # Diagnosis
            assert len(use_case.diagnosis.categories) == 2
            assert use_case.diagnosis.categories[0].id == "ISSUE_TYPE_A"
            assert use_case.diagnosis.categories[0].auto_remediable is True

            # Remediation
            assert "ISSUE_TYPE_A" in use_case.remediation
            assert use_case.remediation["ISSUE_TYPE_A"].action == "restart_pod"

            # Verification
            assert use_case.verification.collection == "test_collection"
            assert use_case.verification.timeout == 300

            # Helper methods
            assert use_case.is_auto_remediable("ISSUE_TYPE_A") is True
            assert use_case.is_auto_remediable("ISSUE_TYPE_B") is False

        finally:
            os.unlink(f.name)


def test_get_category():
    """Test getting category by ID."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(SAMPLE_USE_CASE_YAML)
        f.flush()

        try:
            use_case = load_use_case(Path(f.name))

            cat = use_case.get_category("ISSUE_TYPE_A")
            assert cat is not None
            assert cat.description == "First type of issue"

            cat = use_case.get_category("NONEXISTENT")
            assert cat is None

        finally:
            os.unlink(f.name)
