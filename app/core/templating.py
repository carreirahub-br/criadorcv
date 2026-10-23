from pathlib import Path

from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from app.core.config import get_settings

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def request_context(request: Request) -> dict:
    settings = get_settings()
    canonical_path = request.url.path
    return {
        "app_name": settings.app_name,
        "base_url": settings.base_url,
        "canonical_url": f"{settings.base_url}{canonical_path}",
        "contact_email": settings.contact_email,
        "assistant_enabled": settings.assistant_enabled,
        "current_path": request.url.path,
    }


templates = Jinja2Templates(directory=str(TEMPLATES_DIR), context_processors=[request_context])
