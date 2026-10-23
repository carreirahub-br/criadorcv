from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from app.core.assistant import (
    AssistantError,
    ChatRequest,
    ask_assistant,
    has_context,
    limiter,
    origin_allowed,
)
from app.core.config import get_settings
from app.core.templating import templates

settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent / "static"

PUBLIC_PATHS = ("/", "/privacidade")

app = FastAPI(title=settings.app_name, docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def resume_builder(request: Request):
    return templates.TemplateResponse(
        request,
        "pages/index.html",
        {
            "meta_title": "Criar currículo grátis",
            "meta_description": (
                "Monte um currículo profissional gratuito, com pré-visualização em tempo real "
                "e exportação em PDF. O rascunho fica no seu navegador."
            ),
        },
    )


@app.get("/privacidade", include_in_schema=False)
def privacy(request: Request):
    return templates.TemplateResponse(
        request,
        "pages/privacy.html",
        {
            "meta_title": "Privacidade | Criador de currículo",
            "meta_description": (
                "Como o criador de currículo trata o rascunho e o assistente da vaga."
            ),
        },
    )


@app.post("/api/chat", include_in_schema=False)
async def chat(body: ChatRequest, request: Request) -> dict[str, object]:
    settings = get_settings()
    host = request.headers.get("host", "")
    if not origin_allowed(request.headers.get("origin"), host):
        raise HTTPException(status_code=403, detail="Origem não permitida.")
    if not settings.assistant_enabled:
        raise HTTPException(
            status_code=503,
            detail="O assistente não está configurado neste servidor.",
        )
    if not has_context(body):
        raise HTTPException(
            status_code=422,
            detail=(
                "Cole a descrição da vaga ou preencha cargo, resumo, experiência ou habilidades."
            ),
        )
    client_host = request.client.host if request.client else "local"
    if not limiter.allow(
        client_host,
        settings.assistant_rate_limit,
        settings.assistant_rate_window,
    ):
        raise HTTPException(
            status_code=429,
            detail="Muitas mensagens em pouco tempo. Espere um pouco e tente de novo.",
        )
    try:
        return await ask_assistant(body, settings)
    except AssistantError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/robots.txt", include_in_schema=False)
def robots() -> PlainTextResponse:
    return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {settings.base_url}/sitemap.xml\n")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap() -> Response:
    urls = "\n".join(f"  <url><loc>{settings.base_url}{path}</loc></url>" for path in PUBLIC_PATHS)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n"
    )
    return Response(content=xml, media_type="application/xml")
