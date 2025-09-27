"""Configuration management for the product analysis service."""

import os
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, field


@dataclass
class DatabaseConfig:
    """Database configuration settings."""
    path: str = "data/product_analysis.duckdb"
    chunk_size: int = 100000
    connection_timeout: int = 30
    max_memory: str = "2GB"


@dataclass
class APIConfig:
    """API configuration settings."""
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    cors_origins: list = field(default_factory=lambda: ["*"])
    max_request_size: int = 100 * 1024 * 1024  # 100MB


@dataclass
class LoggingConfig:
    """Logging configuration settings."""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file_path: str = "logs/app.log"
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5


@dataclass
class AnalysisConfig:
    """Analysis configuration settings."""
    significance_threshold: float = 0.05
    min_category_size: int = 5
    cache_ttl: int = 3600  # 1 hour in seconds
    max_categories: int = 1000


@dataclass
class Config:
    """Main configuration class."""
    environment: str = "development"
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    api: APIConfig = field(default_factory=APIConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    analysis: AnalysisConfig = field(default_factory=AnalysisConfig)

    @classmethod
    def from_env(cls) -> "Config":
        """Create configuration from environment variables."""
        config = cls()

        # Environment
        config.environment = os.getenv("ENVIRONMENT", "development")

        # Database
        config.database.path = os.getenv("DATABASE_PATH", config.database.path)
        config.database.chunk_size = int(os.getenv("DATABASE_CHUNK_SIZE", config.database.chunk_size))
        config.database.connection_timeout = int(os.getenv("DATABASE_TIMEOUT", config.database.connection_timeout))
        config.database.max_memory = os.getenv("DATABASE_MAX_MEMORY", config.database.max_memory)

        # API
        config.api.host = os.getenv("API_HOST", config.api.host)
        config.api.port = int(os.getenv("API_PORT", config.api.port))
        config.api.debug = os.getenv("API_DEBUG", "false").lower() == "true"

        cors_origins = os.getenv("CORS_ORIGINS")
        if cors_origins:
            config.api.cors_origins = cors_origins.split(",")

        # Logging
        config.logging.level = os.getenv("LOG_LEVEL", config.logging.level)
        config.logging.file_path = os.getenv("LOG_FILE", config.logging.file_path)

        # Analysis
        config.analysis.significance_threshold = float(os.getenv("SIGNIFICANCE_THRESHOLD", config.analysis.significance_threshold))
        config.analysis.min_category_size = int(os.getenv("MIN_CATEGORY_SIZE", config.analysis.min_category_size))
        config.analysis.cache_ttl = int(os.getenv("CACHE_TTL", config.analysis.cache_ttl))

        return config

    @classmethod
    def from_file(cls, config_path: Path) -> "Config":
        """Load configuration from YAML file."""
        try:
            import yaml
            with open(config_path, 'r') as f:
                data = yaml.safe_load(f)

            config = cls()
            config._update_from_dict(data)
            return config
        except ImportError:
            raise ImportError("PyYAML is required for file-based configuration")
        except FileNotFoundError:
            raise FileNotFoundError(f"Configuration file not found: {config_path}")

    def _update_from_dict(self, data: Dict[str, Any]) -> None:
        """Update configuration from dictionary."""
        if "database" in data:
            db_config = data["database"]
            self.database.path = db_config.get("path", self.database.path)
            self.database.chunk_size = db_config.get("chunk_size", self.database.chunk_size)
            self.database.connection_timeout = db_config.get("connection_timeout", self.database.connection_timeout)
            self.database.max_memory = db_config.get("max_memory", self.database.max_memory)

        if "api" in data:
            api_config = data["api"]
            self.api.host = api_config.get("host", self.api.host)
            self.api.port = api_config.get("port", self.api.port)
            self.api.debug = api_config.get("debug", self.api.debug)
            self.api.cors_origins = api_config.get("cors_origins", self.api.cors_origins)

        if "logging" in data:
            log_config = data["logging"]
            self.logging.level = log_config.get("level", self.logging.level)
            self.logging.file_path = log_config.get("file_path", self.logging.file_path)

        if "analysis" in data:
            analysis_config = data["analysis"]
            self.analysis.significance_threshold = analysis_config.get("significance_threshold", self.analysis.significance_threshold)
            self.analysis.min_category_size = analysis_config.get("min_category_size", self.analysis.min_category_size)
            self.analysis.cache_ttl = analysis_config.get("cache_ttl", self.analysis.cache_ttl)


# Global configuration instance
_config: Optional[Config] = None


def get_config() -> Config:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = Config.from_env()
    return _config


def set_config(config: Config) -> None:
    """Set the global configuration instance."""
    global _config
    _config = config