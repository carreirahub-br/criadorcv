from app.core.config import Settings


def test_builder_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert html.count("<h1") == 1
    assert "Criar currículo" in html
    assert 'x-data="resumeBuilder"' in html
    assert html.index("/static/js/resume.js") < html.index("/static/js/alpine.min.js")
    assert 'rel="canonical" href="http://testserver/"' in html
    assert "WebApplication" in html
    assert "Baixar PDF" in html


def test_builder_posts_only_through_the_assistant(client):
    html = client.get("/").text
    assert 'method="post"' not in html.lower()
    assert "hx-post" not in html
    assert "Descrição da vaga" in html
    assert 'data-assistant-enabled="false"' in html
    assert 'fetch("/api/chat"' in client.get("/static/js/resume.js").text
    script = client.get("/static/js/resume.js").text
    payload = script[script.index("chatResume: function") : script.index("sendChat:")]
    for field in ("email", "phone", "linkedin", "website", "name", "city"):
        assert field not in payload


def test_static_assets_are_served(client):
    for path in ("/static/js/resume.js", "/static/js/alpine.min.js", "/static/css/app.css"):
        assert client.get(path).status_code == 200


def test_privacy_page(client):
    response = client.get("/privacidade")
    assert response.status_code == 200
    assert "localStorage" in response.text
    assert "Aplicar no currículo" in response.text
    assert "não entram nesse envio" in response.text


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_robots_and_sitemap(client):
    assert "Sitemap: http://testserver/sitemap.xml" in client.get("/robots.txt").text
    sitemap = client.get("/sitemap.xml").text
    assert "<loc>http://testserver/</loc>" in sitemap
    assert "<loc>http://testserver/privacidade</loc>" in sitemap


def test_base_url_uses_render_url_when_localhost():
    settings = Settings(app_base_url="http://localhost:8000", render_external_url="https://x.onrender.com")
    assert settings.base_url == "https://x.onrender.com"
