"""
Global configuration management.

Loads settings from config/settings.yaml and environment variables.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class LLMConfig(BaseModel):
    """LLM provider configuration."""

    provider: str = "openai_compatible"
    base_url: str
    api_key: str
    model: str = "gpt-4"
    temperature: float = 0.1
    max_tokens: int = 4096
    timeout: int = 120


class EmbeddingConfig(BaseModel):
    """Embedding model configuration."""

    provider: str = "openai_compatible"
    base_url: str
    api_key: str
    model: str = "text-embedding-3-small"
    dimensions: int = 1536


class DatabaseConfig(BaseModel):
    """MongoDB configuration."""

    uri: str
    database: str
    max_pool_size: int = 10
    min_pool_size: int = 1


class AIOSDBConfig(BaseModel):
    """AIOS internal database configuration."""

    uri: str
    database: str = "aios"
    collections: dict = Field(
        default_factory=lambda: {
            "incidents": "incidents",
            "patterns": "patterns",
            "outcomes": "outcomes",
            "embeddings": "incident_embeddings",
            "feedback": "feedback",
        }
    )


class ConfidenceConfig(BaseModel):
    """Confidence scoring configuration."""

    auto_remediate_threshold: float = 0.85
    suggest_threshold: float = 0.60
    min_historical_samples: int = 5
    weights: dict = Field(
        default_factory=lambda: {
            "llm_confidence": 0.30,
            "historical_success": 0.40,
            "evidence_strength": 0.20,
            "pattern_frequency": 0.10,
        }
    )


class LearningConfig(BaseModel):
    """Learning system configuration."""

    enabled: bool = True
    similar_incidents_count: int = 5
    similarity_threshold: float = 0.75


class Settings(BaseSettings):
    """
    Application settings.

    Loaded from environment variables and config/settings.yaml
    """

    # App info
    app_name: str = "AI Operations Monitor"
    environment: str = "development"
    log_level: str = "INFO"

    # LLM
    llm_base_url: str = Field(alias="LLM_BASE_URL")
    llm_api_key: str = Field(alias="LLM_API_KEY")
    llm_model: str = Field(default="gpt-4", alias="LLM_MODEL")

    # Embedding
    embedding_base_url: Optional[str] = Field(default=None, alias="EMBEDDING_BASE_URL")
    embedding_api_key: Optional[str] = Field(default=None, alias="EMBEDDING_API_KEY")
    embedding_model: str = Field(default="text-embedding-3-small", alias="EMBEDDING_MODEL")

    # Source Database
    mongodb_uri: str = Field(alias="MONGODB_URI")
    mongodb_database: str = Field(alias="MONGODB_DATABASE")

    # AIOS Database
    aios_mongodb_uri: Optional[str] = Field(default=None, alias="AIOS_MONGODB_URI")
    aios_mongodb_database: str = Field(default="aios", alias="AIOS_MONGODB_DATABASE")

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    # Optional: Splunk
    splunk_host: Optional[str] = Field(default=None, alias="SPLUNK_HOST")
    splunk_port: int = Field(default=8089, alias="SPLUNK_PORT")
    splunk_token: Optional[str] = Field(default=None, alias="SPLUNK_TOKEN")

    # Optional: Kafka
    kafka_bootstrap_servers: Optional[str] = Field(default=None, alias="KAFKA_BOOTSTRAP_SERVERS")

    # Optional: Kubernetes
    kubeconfig: Optional[str] = Field(default=None, alias="KUBECONFIG")
    k8s_namespace: str = Field(default="default", alias="K8S_NAMESPACE")

    # Optional: Slack
    slack_webhook_url: Optional[str] = Field(default=None, alias="SLACK_WEBHOOK_URL")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

    def get_llm_config(self) -> LLMConfig:
        """Get LLM configuration."""
        return LLMConfig(
            base_url=self.llm_base_url,
            api_key=self.llm_api_key,
            model=self.llm_model,
        )

    def get_embedding_config(self) -> EmbeddingConfig:
        """Get embedding configuration."""
        return EmbeddingConfig(
            base_url=self.embedding_base_url or self.llm_base_url,
            api_key=self.embedding_api_key or self.llm_api_key,
            model=self.embedding_model,
        )

    def get_source_db_config(self) -> DatabaseConfig:
        """Get source database configuration."""
        return DatabaseConfig(
            uri=self.mongodb_uri,
            database=self.mongodb_database,
        )

    def get_aios_db_config(self) -> AIOSDBConfig:
        """Get AIOS internal database configuration."""
        return AIOSDBConfig(
            uri=self.aios_mongodb_uri or self.mongodb_uri,
            database=self.aios_mongodb_database,
        )


def load_yaml_config(config_path: Path) -> dict:
    """Load and parse a YAML configuration file with environment variable substitution."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Substitute environment variables: ${VAR_NAME} or ${VAR_NAME:default}
    import re

    def replace_env_var(match):
        var_expr = match.group(1)
        if ":" in var_expr:
            var_name, default = var_expr.split(":", 1)
        else:
            var_name = var_expr
            default = ""
        return os.environ.get(var_name, default)

    content = re.sub(r"\$\{([^}]+)\}", replace_env_var, content)

    return yaml.safe_load(content)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


def get_project_root() -> Path:
    """Get the project root directory."""
    # Navigate up from this file to find project root
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    # Fallback to current working directory
    return Path.cwd()


def get_config_dir() -> Path:
    """Get the config directory path."""
    return get_project_root() / "config"


def get_use_cases_dir() -> Path:
    """Get the use cases directory path."""
    return get_config_dir() / "use_cases"
