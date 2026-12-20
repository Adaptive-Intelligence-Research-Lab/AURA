"""
Configuration Model — AURA-SPEC-010

Structured configuration with layered precedence.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import yaml

from .._version import __version__


@dataclass
class RuntimeConfig:
    name: str = "aura"
    version: str = field(default_factory=lambda: __version__)


@dataclass
class EventBusConfig:
    queue_size: int = 1000


@dataclass
class ObservabilityConfig:
    logging: bool = True
    metrics: bool = True


@dataclass
class GovernanceConfig:
    default_policy: str = "allow"


@dataclass
class ExecutionConfig:
    default_timeout_ms: int = 30000
    max_retry_count: int = 3


@dataclass
class SessionConfig:
    """Session Manager settings — AURA-008."""
    timeout_ms: int = 300000
    max_sessions: int = 16
    archive_on_complete: bool = True


@dataclass
class ContextConfig:
    """Context Engine settings — AURA-009."""
    max_tokens: int = 4096
    retrieval_depth: int = 3
    compression_strategy: str = "priority"
    reuse_cache: bool = True


@dataclass
class SchedulerConfig:
    """Agent Scheduler settings — AURA-010."""
    max_concurrency: int = 4
    default_timeout_ms: int = 30000
    max_retries: int = 3


@dataclass
class ResourceConfig:
    """Resource Manager settings — AURA-011."""
    cpu_units: float = 8.0
    gpu_units: float = 2.0
    memory_mb: float = 4096.0
    tokens: int = 100000
    enable_degradation: bool = True


@dataclass
class AuraConfig:
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    event_bus: EventBusConfig = field(default_factory=EventBusConfig)
    observability: ObservabilityConfig = field(default_factory=ObservabilityConfig)
    governance: GovernanceConfig = field(default_factory=GovernanceConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    session: SessionConfig = field(default_factory=SessionConfig)
    context: ContextConfig = field(default_factory=ContextConfig)
    scheduler: SchedulerConfig = field(default_factory=SchedulerConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)

    @classmethod
    def from_dict(cls, data: dict) -> AuraConfig:
        """Create config from dictionary."""
        return cls(
            runtime=RuntimeConfig(**data.get("runtime", {})),
            event_bus=EventBusConfig(**data.get("event_bus", {})),
            observability=ObservabilityConfig(**data.get("observability", {})),
            governance=GovernanceConfig(**data.get("governance", {})),
            execution=ExecutionConfig(**data.get("execution", {})),
            session=SessionConfig(**data.get("session", {})),
            context=ContextConfig(**data.get("context", {})),
            scheduler=SchedulerConfig(**data.get("scheduler", {})),
            resources=ResourceConfig(**data.get("resources", {})),
        )

    @classmethod
    def from_file(cls, path: str) -> AuraConfig:
        """Load configuration from YAML file."""
        with open(path, "r") as f:
            data = yaml.safe_load(f)
        return cls.from_dict(data)