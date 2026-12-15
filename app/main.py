from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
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
from app.core.local_analyzer import analyze_locally
from app.core.pdf_parser import PdfParseError, parse_resume_pdf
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
            "assistant_enabled": True,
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
    if not has_context(body):
        raise HTTPException(
            status_code=422,
            detail=(
                "Cole a descrição da vaga ou preencha cargo, resumo, experiência ou habilidades."
            ),
        )
    if not settings.assistant_enabled:
        return analyze_locally(body)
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
    except AssistantError:
        return analyze_locally(body)


MAX_PDF_BYTES = 5 * 1024 * 1024


@app.post("/api/parse-pdf", include_in_schema=False)
async def parse_pdf(request: Request, file: UploadFile = File(...)) -> dict[str, object]:
    host = request.headers.get("host", "")
    if not origin_allowed(request.headers.get("origin"), host):
        raise HTTPException(status_code=403, detail="Origem não permitida.")

    filename = (file.filename or "").lower()
    content_type = (file.content_type or "").lower()
    if not filename.endswith(".pdf") and content_type != "application/pdf":
        raise HTTPException(status_code=422, detail="Envie um arquivo no formato PDF.")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="O arquivo PDF está vazio.")
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="O arquivo PDF deve ter no máximo 5 MB.")

    try:
        return parse_resume_pdf(data)
    except PdfParseError as exc:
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
