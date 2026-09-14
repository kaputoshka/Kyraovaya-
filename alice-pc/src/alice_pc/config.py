import json
import secrets
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_CONFIG = Path.home() / ".alice-pc" / "config.json"


class Settings(BaseModel):
    skill_id: str = Field(min_length=1)
    webhook_secret: str = Field(min_length=32)


def initialize(path: Path, skill_id: str) -> Settings:
    settings = Settings(skill_id=skill_id, webhook_secret=secrets.token_urlsafe(32))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("x", encoding="utf-8") as output:
        path.chmod(0o600)
        output.write(settings.model_dump_json(indent=2))
    return settings


def load_settings(path: Path) -> Settings:
    return Settings.model_validate(json.loads(path.read_text(encoding="utf-8")))
