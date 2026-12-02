from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    redis_url: str = "redis://localhost:6379/0"
    secret_enc_key: str = ""
    secret_enc_key_id: str = "k1"

    public_base_url: str = "http://localhost:8000"
    lemeau_owner_email: str = ""          # single-user dev mode: who owns the connections
    google_client_id: str = ""
    google_client_secret: str = ""
    slack_bot_token: str = ""
    ai_provider: str = "anthropic"        # anthropic | nvidia | gemini
    anthropic_api_key: str = ""
    nvidia_api_key: str = ""
    nvidia_model: str = "mistralai/mistral-large-4-1t-a52b"
    nvidia_chat_model: str = ""           # fast model for conversation; empty = use NVIDIA_MODEL
    gemini_api_key: str = ""              # Google AI Studio key (aistudio.google.com), free tier
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_chat_model: str = "gemini-3.5-flash-lite"   # fast model for chat; empty = use GEMINI_MODEL
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    smtp_host: str = ""                   # email when a workflow fails; leave empty to keep messages in the app only
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    lemeau_require_rehearsal: bool = True
    chat_max_tokens: int = 2500          # reasoning models spend part of this thinking before they answer
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    anthropic_model: str = "claude-haiku-5-5"
    lemeau_debug_sheets_429_count: int = 0   # test only: first N Sheets requests get a fake 429
    lemeau_lease_s: float = 60   # how long a worker owns a run without a heartbeat; raise only for slow-motion tests
    lemeau_debug_force_refresh_in_steps: bool = False   # test only: every Google step fetches a fresh token (revoked grants fail at once)
    lemeau_debug_before_step_delay_s: float = 0   # test only: pause before each step runs
    lemeau_debug_step_delay_s: float = 0   # test only: seconds to pause after each step runs, before its result is saved
    lemeau_allow_signup: bool = True      # local dev: anyone who can reach the API may register; set false once your account exists
    lemeau_session_days: int = 30
    lemeau_cookie_secure: bool = False    # set true when served over HTTPS (Render)
    lemeau_demo: bool = False             # public demo: anyone may open a guest session with sample data (rehearsal only, no Google)
    lemeau_guest_hours: int = 24          # a guest session and its data are deleted after this long
    lemeau_max_guests: int = 300          # live guest accounts at once; protects a free database
    google_testing_mode: bool = True      # Testing status: refresh tokens expire after 7 days

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.public_base_url.rstrip('/')}/oauth/google/callback"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
