from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.core.assistant import ChatRequest

_STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "por", "para", "com", "sem", "sob", "sobre",
    "entre", "ate", "desde", "que", "e", "ou", "mas", "se", "como", "quando", "onde",
    "qual", "quais", "quem", "cujo", "cuja", "ser", "estar", "ter", "haver", "fazer",
    "ir", "vir", "poder", "dever", "querer", "saber", "ver", "dar", "usar", "atuar",
    "trabalhar", "experiencias", "experiencia", "vaga", "empresa", "equipe", "time",
    "area", "trabalho", "anos", "ano", "nivel", "requisitos", "desejavel", "obrigatorio",
    "conhecimento", "conhecimentos", "habilidades", "atividades", "responsabilidades",
    "buscamos", "procuramos", "oferecemos", "beneficios", "salario", "remoto", "hibrido",
    "presencial", "brasil", "sp", "rj", "mg", "clt", "pj", "pleno", "senior", "junior",
    "the", "and", "for", "with", "that", "this", "from", "are", "you", "will", "have",
    "not", "but", "all", "can", "our", "your", "work", "team", "role", "job",
}


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return ascii_text.lower()


def _extract_keywords(text: str, limit: int = 18) -> list[str]:
    tokens = re.findall(r"[A-Za-zÀ-ÿ0-9+#./-]{2,}", text)
    freq: dict[str, int] = {}
    display: dict[str, str] = {}
    for raw in tokens:
        cleaned = raw.strip(".,;:!?()[]{}\"'")
        if len(cleaned) < 2:
            continue
        norm = _normalize(cleaned)
        if norm in _STOPWORDS or norm.isdigit():
            continue
        freq[norm] = freq.get(norm, 0) + 1
        if norm not in display or cleaned[0].isupper():
            display[norm] = cleaned

    ranked = sorted(freq.items(), key=lambda item: (-item[1], -len(item[0]), item[0]))
    return [display[norm] for norm, _ in ranked[:limit]]


def analyze_locally(body: ChatRequest) -> dict[str, Any]:
    resume = body.resume
    job_text = body.job or ""

    resume_parts = [
        resume.title,
        resume.summary,
        " ".join(resume.skills),
        " ".join(f"{exp.role} {exp.company} {exp.description}" for exp in resume.experiences),
    ]
    resume_text = " ".join(part for part in resume_parts if part)
    resume_norm = _normalize(resume_text)

    job_keywords = _extract_keywords(job_text, limit=18) if job_text.strip() else []
    present = [kw for kw in job_keywords if _normalize(kw) in resume_norm]
    missing = [kw for kw in job_keywords if _normalize(kw) not in resume_norm]

    if job_keywords:
        ratio = len(present) / len(job_keywords)
        score = max(15, min(95, round(ratio * 100)))
    else:
        score = 50 if resume_text.strip() else 20

    if score >= 70:
        level = "alta"
    elif score >= 45:
        level = "media"
    else:
        level = "baixa"

    strengths: list[str] = []
    if resume.title:
        strengths.append(f"Cargo-alvo definido ({resume.title}).")
    if resume.experiences:
        strengths.append(f"{len(resume.experiences)} experiência(s) profissional(is) listada(s).")
    if resume.skills:
        strengths.append(f"{len(resume.skills)} habilidade(s) declarada(s).")
    if present:
        strengths.append(f"Palavras-chave da vaga já presentes: {', '.join(present[:6])}.")
    if not strengths:
        strengths.append("Estrutura inicial pronta para receber suas experiências.")

    weaknesses: list[str] = []
    if not resume.summary:
        weaknesses.append("Resumo profissional ainda não preenchido.")
    if missing:
        weaknesses.append(
            f"Termos da vaga não encontrados no currículo: {', '.join(missing[:6])}."
        )

    role_label = resume.title or "Profissional"
    skills_label = ", ".join((present or resume.skills)[:6])
    if resume.summary.strip():
        base_summary = resume.summary.strip().rstrip(".")
        if skills_label and any(_normalize(s) not in _normalize(base_summary) for s in (present or [])[:3]):
            suggested_summary = f"{base_summary}. Experiência e foco em {skills_label}."
        else:
            suggested_summary = resume.summary.strip()
    elif skills_label:
        suggested_summary = (
            f"{role_label} com experiência prática em {skills_label}, "
            "focado em entregas consistentes e alinhamento às demandas da área."
        )
    else:
        suggested_summary = (
            f"{role_label} com foco em resultados, organização e melhoria contínua."
        )

    adjustments = []
    if missing:
        adjustments.append(
            "Inclua nos seus textos (somente onde for verdade) as palavras-chave da vaga: "
            + ", ".join(missing[:8])
            + "."
        )
    if not resume.summary:
        adjustments.append("Adicione um resumo profissional objetivo logo no topo do currículo.")
    if resume.experiences:
        unrelated = []
        for exp in resume.experiences:
            exp_norm = _normalize(f"{exp.role} {exp.company} {exp.description}")
            if job_keywords and not any(_normalize(kw) in exp_norm for kw in job_keywords):
                unrelated.append(exp.role or exp.company or "uma experiência")
        if unrelated:
            adjustments.append(
                "Experiência(s) sem relação direta com as palavras-chave da vaga (considere remover para deixar o currículo mais focado): "
                + ", ".join(unrelated)
                + "."
            )
        else:
            adjustments.append(
                "Nas experiências, destaque resultados mensuráveis e ferramentas usadas no dia a dia."
            )

    reply_lines = [
        f"Análise ATS local (aderência estimada: {score}% — {level}).",
        "",
        "Pontos fortes: " + " ".join(strengths),
    ]
    if present:
        reply_lines.append("Palavras-chave encontradas: " + ", ".join(present[:10]) + ".")
    if missing:
        reply_lines.append("Palavras-chave ausentes (use só o que você domina): " + ", ".join(missing[:10]) + ".")

    return {
        "reply": "\n".join(reply_lines),
        "patch": {"summary": suggested_summary} if suggested_summary else None,
        "analysis": {
            "resumo_analise": {
                "nota_estimada": score,
                "nivel_aderencia": level,
                "pontos_fortes": strengths,
                "pontos_fracos": weaknesses,
                "limitacoes": "Análise feita localmente por correspondência de palavras-chave (sem IA externa).",
            },
            "requisitos": [],
            "palavras_chave": {
                "presentes_no_curriculo": present[:12],
                "ausentes_ou_fracas": missing[:12],
            },
            "feedback_final": {
                "principais_ajustes_recomendados": adjustments,
                "risco_de_reprovacao_ats": "medio" if missing else "baixo",
            },
            "resumo_profissional_sugerido": {
                "texto_sugerido": suggested_summary,
            },
            "plano_de_melhoria": [],
        },
    }
