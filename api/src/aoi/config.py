from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_scenarios_dir() -> Path:
    # In the API container, scenarios are copied to /app/scenarios. In the
    # developer checkout they live at the repo root, two levels above the
    # package (api/src/aoi/config.py -> api/src/aoi -> api/src -> api -> repo).
    container = Path("/app/scenarios")
    if container.is_dir():
        return container
    return Path(__file__).resolve().parents[3] / "scenarios"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AOI_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://aoi:aoi@localhost:5432/aoi"
    deployment: str = "local"
    scenarios_dir: Path = _default_scenarios_dir()


settings = Settings()
