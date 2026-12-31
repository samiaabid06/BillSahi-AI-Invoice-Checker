"""Application settings. Every variable here must also be listed in env-contract.md and .env.example."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # Required: the app does not start without these.
    jwt_secret: str = Field(min_length=32)
    seed_password: str = Field(min_length=10)

    db_url: str = ""
    require_po: bool = False
    auto_approve: bool = True
    approval_limit: int = Field(0, ge=0)
    risk_weights: dict[str, int] = Field(default_factory=dict)
    # Optional, with safe defaults.
    jwt_expire_minutes: int = Field(480, ge=5, le=10080)
    cookie_secure: bool = False
    data_dir: Path = Path("data")
    max_upload_mb: int = Field(10, ge=1, le=50)
    max_pdf_pages: int = Field(5, ge=1, le=20)
    confidence_threshold: float = Field(0.80, ge=0, le=1)
    amount_tolerance: float = Field(1.0, ge=0, le=100)
    unusual_z_score: float = Field(3.0, gt=0)
    unusual_min_history: int = Field(5, ge=3)
    model_dir: Path = Path("models/layoutlmv3-billsahi")
    model_device: str = Field("auto", pattern="^(auto|cpu|cuda)$")

    @field_validator("data_dir", "model_dir")
    @classmethod
    def from_project_root(cls, value: Path) -> Path:
        return value if value.is_absolute() else ROOT / value

    @field_validator("jwt_secret", "seed_password")
    @classmethod
    def not_the_example(cls, value: str) -> str:
        if value.lower().startswith("change-me"):
            raise ValueError("still has the example value from .env.example")
        return value

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def page_dir(self) -> Path:
        return self.data_dir / "pages"

    @property
    def database_url(self) -> str:
        return self.db_url or f"sqlite:///{(self.data_dir / 'billsahi.db').as_posix()}"


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        lines = [f"  - {str(e['loc'][0]).upper()}: {e['msg']}" for e in error.errors()]
        raise SystemExit(
            "BillSahi cannot start because the settings in .env are not valid:\n"
            + "\n".join(lines)
            + "\nSee env-contract.md, or run scripts\\setup.ps1 to create the .env file."
        ) from None
