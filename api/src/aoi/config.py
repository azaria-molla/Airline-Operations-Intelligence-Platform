from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AOI_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://aoi:aoi@localhost:5432/aoi"
    run_id: str = "local"


settings = Settings()
