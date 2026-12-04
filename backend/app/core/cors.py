"""Browser origins allowed to call the API (local development only).

CORS_ALLOW_ORIGINS is a comma-separated list of exact origins. Unset or blank
means the default Next.js dev origin. "*" is refused so the dev API is never
opened to every origin.
"""

import os

from dotenv import load_dotenv

from app.core.database import ENV_PATH

ENV_VAR = "CORS_ALLOW_ORIGINS"
DEFAULT_CORS_ORIGINS = ("http://localhost:3000",)


def parse_cors_origins(raw: str | None) -> list[str]:
    """Split, trim, drop trailing slashes and duplicates. Blank gives the default."""
    origins: list[str] = []
    for part in (raw or "").split(","):
        origin = part.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            raise ValueError(
                f'{ENV_VAR} must list exact origins such as http://localhost:3000; "*" is not allowed.'
            )
        if origin not in origins:
            origins.append(origin)
    return origins or list(DEFAULT_CORS_ORIGINS)


def cors_origins_from_env() -> list[str]:
    """Read CORS_ALLOW_ORIGINS from backend/.env or the environment."""
    load_dotenv(ENV_PATH)
    return parse_cors_origins(os.getenv(ENV_VAR))
