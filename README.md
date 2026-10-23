# Criador de currículo

Ferramenta gratuita para montar um currículo profissional, com pré-visualização A4 em tempo real e exportação em PDF. O rascunho fica no localStorage e o PDF é gerado pela impressão do próprio navegador. O assistente da vaga, quando `OPENAI_API_KEY` está configurada, recebe a descrição da vaga e só o cargo, o resumo, as experiências e as habilidades. Ele estima a compatibilidade do texto com a vaga e a sugestão só entra no currículo se a pessoa aplicar. A nota não é a de um ATS.

Stack: Python 3.12+, FastAPI, Jinja2 (SSR), Tailwind CSS e Alpine.js. Não usa banco de dados.

## Rodar localmente

Requisitos: Python 3.12+ e Node.js LTS.

```powershell
python -m venv .venv
.\.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
npm install
npm run css:build
uvicorn app.main:app --reload
```

Abra `http://localhost:8000`.

Para ligar o assistente da vaga, copie `.env.example` para `.env` e preencha `OPENAI_API_KEY`. Sem essa chave, o painel da vaga continua na página e o rascunho segue só no navegador.

- `npm run css:watch` recompila o CSS automaticamente enquanto você edita templates.
- `pytest` roda os testes.

## Estrutura

```text
app/
├── main.py                         rotas: /, /privacidade, /health, robots, sitemap
├── core/                           configuração, Jinja2 e assistente da vaga
├── templates/
│   ├── base.html                   layout (cabeçalho, rodapé, metadados)
│   ├── pages/index.html            página do criador
│   ├── pages/privacy.html
│   └── components/
│       ├── resume_builder.html     editor + pré-visualização
│       └── icons.html
└── static/
    ├── css/input.css               fonte do Tailwind (app.css é gerado)
    ├── js/resume.js                estado, rascunho local, PDF
    └── js/alpine.min.js
```

## Deploy no Render

1. Crie um repositório no GitHub e envie este projeto.
2. No Render: **New → Blueprint** → selecione o repositório. O `render.yaml` cria um Web Service Docker no plano Free.
3. Depois do primeiro deploy, defina `APP_BASE_URL` com a URL pública (ou o domínio próprio).

O plano Free dorme sem visitas; o primeiro acesso depois disso demora alguns segundos.
