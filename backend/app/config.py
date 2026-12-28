"""Runtime configuration. Auto mode prefers semantic AI when credentials are configured."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    extraction_mode: str = os.getenv("EXTRACTION_MODE", "auto").lower()
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    claude_model: str = os.getenv("CLAUDE_MODEL", "")
    max_tokens: int = int(os.getenv("CLAUDE_MAX_TOKENS", "4096"))
    claude_max_requests: int = int(os.getenv("CLAUDE_MAX_REQUESTS", "25"))
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    gemini_max_requests: int = int(os.getenv("GEMINI_MAX_REQUESTS", "25"))


settings = Settings()
