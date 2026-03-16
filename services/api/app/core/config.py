import os
from dataclasses import dataclass, field
from pathlib import Path


def _csv_env(name: str, default: str) -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


DEFAULT_UPLOAD_DIR = str(Path(__file__).resolve().parents[2] / "data" / "uploads")


@dataclass
class Settings:
    project_name: str = "Stats-R Agent API"
    api_prefix: str = "/v1"
    upload_dir: str = os.getenv("UPLOAD_DIR", DEFAULT_UPLOAD_DIR)
    runner_url: str = os.getenv("RUNNER_URL", "http://localhost:8090")
    llm_base_url: str = os.getenv("LLM_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    llm_api_key: str = os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", ""))
    llm_model: str = os.getenv("LLM_MODEL", os.getenv("OPENAI_MODEL", ""))
    llm_timeout_sec: int = int(os.getenv("LLM_TIMEOUT_SEC", "60"))
    cors_origins: list[str] = field(
        default_factory=lambda: _csv_env(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        )
    )
    allowed_r_packages: list[str] = field(
        default_factory=lambda: _csv_env(
            "ALLOWED_R_PACKAGES",
            "stats,utils,graphics,grDevices,datasets,ggplot2,readxl,jsonlite",
        )
    )
    runner_mock_on_error: bool = os.getenv("RUNNER_MOCK_ON_ERROR", "true").lower() == "true"
    default_timeout_sec: int = int(os.getenv("DEFAULT_R_TIMEOUT_SEC", "30"))

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key and self.llm_model)


settings = Settings()
