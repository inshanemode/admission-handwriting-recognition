from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Scholarship Extraction MVP"
    database_url: str = "sqlite:///./data/app.db"
    secret_key: str = "change-me-in-production"
    algorithm: str = "HS256"
    access_token_exp_minutes: int = 60 * 24
    upload_dir: str = "data/uploads"
    processed_dir: str = "data/processed"
    export_dir: str = "data/exports"
    vision_provider: str = "openai"
    vision_api_base_url: str = ""
    vision_api_key: str = ""
    vision_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    google_api_key: str = ""
    vision_reread_enabled: bool = True
    vision_reread_max_fields: int = 4
    yolo_field_model_path: str = "runs/detect/form_fields_v4_y11n/weights/best.pt"
    yolo_field_conf_threshold: float = 0.25
    yolo_field_overlap_threshold: float = 0.45
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    cors_origin_regex: str = r"http://(localhost|127\.0\.0\.1):517[3-9]"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def cors_origin_regex_value(self) -> str | None:
        return self.cors_origin_regex.strip() or None


settings = Settings()
