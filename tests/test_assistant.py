import json

import httpx
import pytest

from app.core.assistant import (
    ChatRequest,
    RateLimiter,
    contains_phrase,
    limiter,
    origin_allowed,
    patch_from_analysis,
    sanitize_analysis,
    sanitize_patch,
)
from app.core.config import get_settings

SAMPLE = {
    "job": "Analista administrativo com rotina de planilhas",
    "messages": [{"role": "user", "content": "Adapte o resumo"}],
    "resume": {
        "title": "Assistente administrativo",
        "summary": "Organizei planilhas e atendimento.",
        "experiences": [
            {
                "role": "Assistente",
                "company": "Mercado Azul",
                "description": "Organizei planilhas e relatórios.",
                "email": "a@b.com",
            }
        ],
        "skills": ["Excel"],
        "email": "a@b.com",
    },
    "personal": {"name": "Zulmira", "email": "a@b.com"},
}


@pytest.fixture
def assistant_ready(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test")
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT", "20")
    get_settings.cache_clear()
    limiter.reset()
    yield
    limiter.reset()
    get_settings.cache_clear()


def test_origin_allowed():
    assert origin_allowed(None, "localhost:8000")
    assert origin_allowed("http://localhost:8000", "localhost:8000")
    assert not origin_allowed("https://evil.example", "localhost:8000")
    assert not origin_allowed("null", "localhost:8000")


def test_rate_limiter_blocks_inside_the_window():
    gate = RateLimiter()
    assert gate.allow("ip", 1, 600, now=100)
    assert not gate.allow("ip", 1, 600, now=101)
    assert gate.allow("ip", 1, 600, now=700)


def test_sanitize_patch_keeps_only_grounded_changes():
    request = ChatRequest.model_validate(SAMPLE)
    patch = sanitize_patch(
        {
            "title": "Analista administrativo",
            "summary": "Rotina administrativa com planilhas.",
            "experiences": [
                {"index": 0, "description": "Organizei planilhas e relatórios."},
                {"index": 5, "description": "Experiência inventada."},
                {"index": True, "description": "índice inválido"},
            ],
            "skills": ["Excel", "planilhas", "Kubernetes", "Java"],
        },
        request,
    )
    assert patch == {
        "title": "Analista administrativo",
        "summary": "Rotina administrativa com planilhas.",
        "experiences": [{"index": 0, "description": "Organizei planilhas e relatórios."}],
        "skills": ["Excel", "planilhas"],
    }
    source = "javascript e excel avançado"
    assert contains_phrase(source, "excel")
    assert not contains_phrase(source, "java")


def test_chat_requires_configuration(client):
    get_settings.cache_clear()
    response = client.post("/api/chat", json=SAMPLE)
    assert response.status_code == 503
    assert response.json()["detail"] == "O assistente não está configurado neste servidor."


def test_chat_rejects_empty_context(client, assistant_ready):
    response = client.post(
        "/api/chat",
        json={"job": "  ", "messages": [{"role": "user", "content": "Oi"}], "resume": {}},
    )
    assert response.status_code == 422


def test_chat_rejects_foreign_origin(client, assistant_ready):
    response = client.post("/api/chat", json=SAMPLE, headers={"origin": "https://evil.example"})
    assert response.status_code == 403


def test_chat_returns_sanitized_patch(client, assistant_ready, monkeypatch):
    captured = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            captured["timeout"] = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None):
            captured["url"] = url
            captured["json"] = json
            captured["headers"] = headers
            body = {
                "message": "Ajustei o resumo para a vaga.",
                "patch": {
                    "title": "Analista administrativo",
                    "summary": "Rotina administrativa com planilhas.",
                    "experiences": [
                        {"index": 0, "description": "Organizei planilhas e relatórios."},
                        {"index": 5, "description": "Experiência inventada."},
                    ],
                    "skills": ["Excel", "Kubernetes"],
                },
            }
            content = json_dumps(body)
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr("app.core.assistant.httpx.AsyncClient", FakeAsyncClient)
    response = client.post("/api/chat", json=SAMPLE)
    assert response.status_code == 200
    assert response.json() == {
        "message": "Ajustei o resumo para a vaga.",
        "patch": {
            "title": "Analista administrativo",
            "summary": "Rotina administrativa com planilhas.",
            "experiences": [{"index": 0, "description": "Organizei planilhas e relatórios."}],
            "skills": ["Excel"],
        },
        "analysis": None,
    }
    assert captured["url"] == "https://example.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["model"] == "gpt-test"
    sent = json.dumps(captured["json"], ensure_ascii=False)
    assert "Mercado Azul" in sent
    assert "a@b.com" not in sent
    assert "Zulmira" not in sent


def test_analysis_keeps_score_in_range_and_known_experiences():
    request = ChatRequest.model_validate(SAMPLE)
    raw = {
        "resumo_analise": {
            "cargo_analisado": "Analista administrativo",
            "pontuacao_compatibilidade": 140,
            "confianca_analise": "media",
            "limitacoes": ["Formação não enviada."],
            "diagnostico": "O texto mostra rotina de planilhas.",
        },
        "requisitos": [
            {
                "requisito": "Planilhas",
                "categoria": "obrigatorio",
                "status": "atendido",
                "evidencia": "Organizei planilhas",
                "recomendacao": "Manter.",
            },
            {"requisito": "Excel", "status": "talvez"},
        ],
        "experiencias": [
            {
                "index": 0,
                "cargo": "Assistente",
                "avaliacao": "Dá para deixar o contexto mais claro.",
                "texto_sugerido": "Organizei planilhas e relatórios.",
            },
            {"index": 5, "texto_sugerido": "Experiência inventada."},
            {"index": True, "texto_sugerido": "índice inválido"},
            {"cargo": "Analista", "texto_sugerido": "Cargo que não existe."},
        ],
        "resumo_profissional_sugerido": "Rotina administrativa com planilhas.",
        "palavras_chave": {
            "ausentes_ou_pouco_evidenciadas": [
                {"termo": "Kubernetes", "importancia": "baixa", "recomendacao": "Não incluir."}
            ]
        },
    }
    analysis = sanitize_analysis(raw)
    assert analysis["pontuacao"] == 100
    assert analysis["confianca"] == "media"
    assert analysis["limitacoes"][0].startswith("Datas, formação")
    assert analysis["requisitos"] == [
        {
            "requisito": "Planilhas",
            "categoria": "obrigatorio",
            "status": "atendido",
            "evidencia": "Organizei planilhas",
            "recomendacao": "Manter.",
        }
    ]
    assert analysis["experiencias"] == [
        {"cargo": "Assistente", "avaliacao": "Dá para deixar o contexto mais claro."}
    ]
    patch = patch_from_analysis(raw, request)
    assert patch == {
        "summary": "Rotina administrativa com planilhas.",
        "experiences": [{"index": 0, "description": "Organizei planilhas e relatórios."}],
    }
    matched = patch_from_analysis(
        {"experiencias": [{"cargo": "Assistente", "texto_sugerido": "Organizei planilhas."}]},
        request,
    )
    assert matched == {
        "experiences": [{"index": 0, "description": "Organizei planilhas."}],
    }


def test_chat_returns_analysis(client, assistant_ready, monkeypatch):
    captured = {}

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None):
            captured["json"] = json
            body = {
                "resumo_analise": {
                    "cargo_analisado": "Analista administrativo",
                    "pontuacao_compatibilidade": 70,
                    "confianca_analise": "media",
                    "diagnostico": "Há evidência de planilhas.",
                },
                "resumo_profissional_sugerido": "Rotina administrativa com planilhas.",
                "experiencias": [
                    {"index": 0, "texto_sugerido": "Organizei planilhas e relatórios."},
                    {"index": 9, "texto_sugerido": "Experiência inventada."},
                ],
            }
            content = "```json\n" + json_dumps(body) + "\n```"
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr("app.core.assistant.httpx.AsyncClient", FakeAsyncClient)
    response = client.post("/api/chat", json=SAMPLE)
    assert response.status_code == 200
    payload = response.json()
    assert payload["analysis"]["pontuacao"] == 70
    assert "70/100" in payload["message"]
    assert "ATS" in payload["message"]
    assert payload["patch"] == {
        "summary": "Rotina administrativa com planilhas.",
        "experiences": [{"index": 0, "description": "Organizei planilhas e relatórios."}],
    }
    assert "skills" not in payload["patch"]
    sent = json.dumps(captured["json"], ensure_ascii=False)
    assert "pontuacao_compatibilidade" in sent
    assert "a@b.com" not in sent
    assert "Zulmira" not in sent
    assert captured["json"]["max_tokens"] == 4000


def test_chat_hides_upstream_failures(client, assistant_ready, monkeypatch):
    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None):
            return httpx.Response(500, json={"error": "invalid api key sk-secret"})

    monkeypatch.setattr("app.core.assistant.httpx.AsyncClient", FakeAsyncClient)
    response = client.post("/api/chat", json=SAMPLE)
    assert response.status_code == 502
    assert "sk-secret" not in response.text


def test_chat_rate_limit(client, assistant_ready, monkeypatch):
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT", "1")
    get_settings.cache_clear()
    limiter.reset()

    class FakeAsyncClient:
        calls = 0

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, json=None, headers=None):
            FakeAsyncClient.calls += 1
            body = {"message": "Ok.", "patch": None}
            content = json_dumps(body)
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr("app.core.assistant.httpx.AsyncClient", FakeAsyncClient)
    assert client.post("/api/chat", json=SAMPLE).status_code == 200
    blocked = client.post("/api/chat", json=SAMPLE)
    assert blocked.status_code == 429
    assert FakeAsyncClient.calls == 1


def json_dumps(body: dict) -> str:
    return json.dumps(body, ensure_ascii=False)
