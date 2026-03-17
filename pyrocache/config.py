"""Centralized configuration — reads from environment variables with sane defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class ServerConfig:
    """PyroCache server configuration."""
    host: str = "127.0.0.1"
    port: int = 6380
    max_keys: int = 10000
    aof_path: str = "pyrocache.aof"
    password: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "ServerConfig":
        return cls(
            host=os.environ.get("PYROCACHE_HOST", "127.0.0.1"),
            port=int(os.environ.get("PYROCACHE_PORT", "6380")),
            max_keys=int(os.environ.get("PYROCACHE_MAX_KEYS", "10000")),
            aof_path=os.environ.get("PYROCACHE_AOF_PATH", "pyrocache.aof"),
            password=os.environ.get("PYROCACHE_PASSWORD"),
            log_level=os.environ.get("PYROCACHE_LOG_LEVEL", "INFO"),
        )


@dataclass
class WebAppConfig:
    """Web dashboard configuration."""
    host: str = "127.0.0.1"
    port: int = 8000
    cache_host: str = "127.0.0.1"
    cache_port: int = 6380
    api_key: str | None = None
    apify_token: str | None = None
    cors_origins: list[str] = field(default_factory=lambda: ["*"])
    rate_limit_max: int = 30
    rate_limit_window: int = 60
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "WebAppConfig":
        origins = os.environ.get("CORS_ORIGINS", "*").split(",")
        return cls(
            host=os.environ.get("WEBAPP_HOST", "127.0.0.1"),
            port=int(os.environ.get("WEBAPP_PORT", "8000")),
            cache_host=os.environ.get("PYROCACHE_HOST", "127.0.0.1"),
            cache_port=int(os.environ.get("PYROCACHE_PORT", "6380")),
            api_key=os.environ.get("WEBAPP_API_KEY"),
            apify_token=os.environ.get("APIFY_API_TOKEN"),
            cors_origins=[o.strip() for o in origins],
            rate_limit_max=int(os.environ.get("RATE_LIMIT_MAX", "30")),
            rate_limit_window=int(os.environ.get("RATE_LIMIT_WINDOW", "60")),
            log_level=os.environ.get("LOG_LEVEL", "INFO"),
        )


@dataclass
class AIConfig:
    """AI predictor configuration."""
    vertex_ai_key: str | None = None
    anthropic_key: str | None = None
    gcp_project_id: str | None = None
    prefetch_interval: int = 60

    @classmethod
    def from_env(cls) -> "AIConfig":
        return cls(
            vertex_ai_key=os.environ.get("VERTEX_AI_KEY"),
            anthropic_key=os.environ.get("ANTHROPIC_API_KEY"),
            gcp_project_id=os.environ.get("GCP_PROJECT_ID"),
            prefetch_interval=int(os.environ.get("PREFETCH_INTERVAL", "60")),
        )
