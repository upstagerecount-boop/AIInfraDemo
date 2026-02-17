"""
Use Case Configuration Loader.

Loads use case definitions from YAML files.
Each use case is self-contained with its own collection names, field paths, etc.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from ai_ops.core.config import get_use_cases_dir


@dataclass
class QueryCondition:
    """A single query condition."""

    field: str
    operator: str
    value: Any


@dataclass
class DetectionConfig:
    """Detection configuration for a use case."""

    collection: str
    query: list[QueryCondition]
    sla_minutes: int
    extract: dict[str, str]  # alias -> field_path


@dataclass
class InvestigationSource:
    """Configuration for an investigation source."""

    name: str
    type: str  # splunk, kafka, kubernetes, mongodb
    query: Optional[str] = None
    action: Optional[str] = None
    topic: Optional[str] = None
    consumer_group: Optional[str] = None
    deployment: Optional[str] = None
    namespace: Optional[str] = None
    collection: Optional[str] = None
    time_range: Optional[str] = None
    look_for: Optional[list[dict]] = None
    key_field: Optional[str] = None


@dataclass
class InvestigationConfig:
    """Investigation configuration for a use case."""

    parallel: bool
    sources: list[InvestigationSource]


@dataclass
class IssueCategory:
    """Definition of an issue category."""

    id: str
    description: str
    indicators: list[str]
    auto_remediable: bool


@dataclass
class DiagnosisConfig:
    """Diagnosis configuration for a use case."""

    context: str
    categories: list[IssueCategory]


@dataclass
class RemediationAction:
    """Configuration for a remediation action."""

    action: str
    params: dict[str, Any]
    verify_after: int = 120


@dataclass
class VerificationConfig:
    """Verification configuration for a use case."""

    collection: str
    find_by: dict[str, str]
    success_condition: list[QueryCondition]
    timeout: int = 300
    retry_interval: int = 30


@dataclass
class ScheduleConfig:
    """Schedule configuration."""

    type: str  # interval, cron
    every: Optional[str] = None  # for interval: 5m, 10m, 1h
    cron: Optional[str] = None  # for cron expression


@dataclass
class UseCaseConfig:
    """Complete use case configuration."""

    id: str
    name: str
    description: str
    schedule: ScheduleConfig
    detection: DetectionConfig
    investigation: InvestigationConfig
    diagnosis: DiagnosisConfig
    remediation: dict[str, RemediationAction]
    verification: VerificationConfig

    def get_category(self, category_id: str) -> Optional[IssueCategory]:
        """Get a category by ID."""
        for cat in self.diagnosis.categories:
            if cat.id == category_id:
                return cat
        return None

    def get_remediation_action(self, category_id: str) -> Optional[RemediationAction]:
        """Get remediation action for a category."""
        return self.remediation.get(category_id)

    def is_auto_remediable(self, category_id: str) -> bool:
        """Check if a category is auto-remediable."""
        category = self.get_category(category_id)
        return category.auto_remediable if category else False


def _parse_query_conditions(conditions_data: list[dict]) -> list[QueryCondition]:
    """Parse query conditions from YAML data."""
    return [
        QueryCondition(
            field=cond["field"],
            operator=cond["operator"],
            value=cond.get("value"),
        )
        for cond in conditions_data
    ]


def _parse_investigation_sources(sources_data: list[dict]) -> list[InvestigationSource]:
    """Parse investigation sources from YAML data."""
    sources = []
    for src in sources_data:
        sources.append(
            InvestigationSource(
                name=src["name"],
                type=src["type"],
                query=src.get("query"),
                action=src.get("action"),
                topic=src.get("topic"),
                consumer_group=src.get("consumer_group"),
                deployment=src.get("deployment"),
                namespace=src.get("namespace"),
                collection=src.get("collection"),
                time_range=src.get("time_range"),
                look_for=src.get("look_for"),
                key_field=src.get("key_field"),
            )
        )
    return sources


def _parse_categories(categories_data: list[dict]) -> list[IssueCategory]:
    """Parse issue categories from YAML data."""
    return [
        IssueCategory(
            id=cat["id"],
            description=cat["description"],
            indicators=cat.get("indicators", []),
            auto_remediable=cat.get("auto_remediable", False),
        )
        for cat in categories_data
    ]


def _parse_remediation(remediation_data: dict) -> dict[str, RemediationAction]:
    """Parse remediation actions from YAML data."""
    actions = {}
    for category_id, action_data in remediation_data.items():
        actions[category_id] = RemediationAction(
            action=action_data["action"],
            params=action_data.get("params", {}),
            verify_after=action_data.get("verify_after", 120),
        )
    return actions


def load_use_case(yaml_path: Path) -> UseCaseConfig:
    """
    Load a use case configuration from a YAML file.

    Args:
        yaml_path: Path to the YAML configuration file

    Returns:
        UseCaseConfig object with all configuration loaded
    """
    import os
    import re

    with open(yaml_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Substitute environment variables
    def replace_env_var(match):
        var_expr = match.group(1)
        if ":" in var_expr:
            var_name, default = var_expr.split(":", 1)
        else:
            var_name = var_expr
            default = ""
        return os.environ.get(var_name, default)

    content = re.sub(r"\$\{([^}]+)\}", replace_env_var, content)
    data = yaml.safe_load(content)

    # Parse schedule
    schedule_data = data["schedule"]
    schedule = ScheduleConfig(
        type=schedule_data["type"],
        every=schedule_data.get("every"),
        cron=schedule_data.get("cron"),
    )

    # Parse detection
    detection_data = data["detection"]
    detection = DetectionConfig(
        collection=detection_data["collection"],
        query=_parse_query_conditions(detection_data["query"]),
        sla_minutes=detection_data.get("sla_minutes", 30),
        extract=detection_data.get("extract", {}),
    )

    # Parse investigation
    investigation_data = data["investigation"]
    investigation = InvestigationConfig(
        parallel=investigation_data.get("parallel", True),
        sources=_parse_investigation_sources(investigation_data.get("sources", [])),
    )

    # Parse diagnosis
    diagnosis_data = data["diagnosis"]
    diagnosis = DiagnosisConfig(
        context=diagnosis_data.get("context", ""),
        categories=_parse_categories(diagnosis_data.get("categories", [])),
    )

    # Parse remediation
    remediation = _parse_remediation(data.get("remediation", {}))

    # Parse verification
    verification_data = data["verification"]
    verification = VerificationConfig(
        collection=verification_data["collection"],
        find_by=verification_data["find_by"],
        success_condition=_parse_query_conditions(verification_data["success_condition"]),
        timeout=verification_data.get("timeout", 300),
        retry_interval=verification_data.get("retry_interval", 30),
    )

    return UseCaseConfig(
        id=data["id"],
        name=data["name"],
        description=data.get("description", ""),
        schedule=schedule,
        detection=detection,
        investigation=investigation,
        diagnosis=diagnosis,
        remediation=remediation,
        verification=verification,
    )


def load_all_use_cases() -> list[UseCaseConfig]:
    """Load all use case configurations from the use_cases directory."""
    use_cases_dir = get_use_cases_dir()
    use_cases = []

    if not use_cases_dir.exists():
        return use_cases

    for yaml_file in use_cases_dir.glob("*.yaml"):
        # Skip example files
        if yaml_file.name.endswith(".example.yaml"):
            continue
        try:
            use_case = load_use_case(yaml_file)
            use_cases.append(use_case)
        except Exception as e:
            print(f"Warning: Failed to load use case {yaml_file}: {e}")

    return use_cases
