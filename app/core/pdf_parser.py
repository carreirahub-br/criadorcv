from __future__ import annotations

import io
import re
import unicodedata
from typing import Any

from pypdf import PdfReader

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+/?", re.IGNORECASE)
WEBSITE_RE = re.compile(r"https?://(?!.*linkedin\.com)[^\s,;)]+", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2}\)?[\s.-]?)?\d{4,5}[\s.-]?\d{4}")
YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
BULLET_RE = re.compile(r"^[\s•●▪◦‣\-–—*]+")
CITY_UF_RE = re.compile(
    r"\b([A-ZÀ-Ÿ][A-Za-zÀ-ÿ\s]{2,35})\s*(?:[-–—,/]|\()\s*(AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO)\)?\b"
)

SECTION_ALIASES: dict[str, set[str]] = {
    "summary": {
        "resumo",
        "resumo profissional",
        "sobre",
        "sobre mim",
        "objetivo",
        "objetivo profissional",
        "perfil",
        "perfil profissional",
        "summary",
        "about",
        "profile",
    },
    "experiences": {
        "experiencia",
        "experiencias",
        "experiencia profissional",
        "experiencias profissionais",
        "historico profissional",
        "atuacao profissional",
        "experience",
        "work experience",
    },
    "education": {
        "formacao",
        "formacao academica",
        "educacao",
        "escolaridade",
        "graduacao",
        "education",
        "academic background",
    },
    "skills": {
        "habilidades",
        "competencias",
        "competencias tecnicas",
        "conhecimentos",
        "tecnologias",
        "skills",
        "technical skills",
    },
    "languages": {
        "idiomas",
        "linguas",
        "languages",
    },
    "courses": {
        "cursos",
        "certificacoes",
        "certificados",
        "cursos e certificacoes",
        "courses",
        "certifications",
    },
}

LANGUAGE_LEVELS: dict[str, str] = {
    "nativo": "nativo",
    "native": "nativo",
    "fluente": "fluente",
    "fluent": "fluente",
    "avancado": "avancado",
    "advanced": "avancado",
    "intermediario": "intermediario",
    "intermediate": "intermediario",
    "basico": "basico",
    "basic": "basico",
    "iniciante": "basico",
}


class PdfParseError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9\s]", "", ascii_text.lower()).strip()


def _detect_section(line: str) -> str | None:
    cleaned = line.strip().rstrip(":").strip()
    if not cleaned or len(cleaned) > 50:
        return None
    norm = _normalize(cleaned)
    for section, aliases in SECTION_ALIASES.items():
        if norm in aliases:
            return section
    return None


def _split_blocks(lines: list[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if not line.strip():
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line.strip())
    if current:
        blocks.append(current)
    return blocks


def _parse_skills(lines: list[str]) -> list[str]:
    raw = "\n".join(lines)
    parts = re.split(r"[,;•●▪|·\n]+", raw)
    seen: set[str] = set()
    skills: list[str] = []
    for part in parts:
        item = BULLET_RE.sub("", part).strip()
        if not item or len(item) > 50:
            continue
        key = item.lower()
        if key not in seen:
            seen.add(key)
            skills.append(item)
        if len(skills) >= 30:
            break
    return skills


def _parse_languages(lines: list[str]) -> list[dict[str, str]]:
    languages: list[dict[str, str]] = []
    for line in lines:
        cleaned = BULLET_RE.sub("", line).strip()
        if not cleaned:
            continue
        norm = _normalize(cleaned)
        level = "intermediario"
        for key, mapped in LANGUAGE_LEVELS.items():
            if key in norm:
                level = mapped
                break
        name = re.split(r"[-–—:(|/]", cleaned, maxsplit=1)[0].strip()
        if name:
            languages.append({"name": name, "level": level})
    return languages


def _parse_courses(lines: list[str]) -> list[dict[str, str]]:
    courses: list[dict[str, str]] = []
    for line in lines:
        cleaned = BULLET_RE.sub("", line).strip()
        if not cleaned:
            continue
        year_match = YEAR_RE.search(cleaned)
        year = year_match.group(1) if year_match else ""
        parts = [p.strip() for p in re.split(r"\s*[-–—|]\s*", cleaned) if p.strip()]
        name = parts[0] if parts else cleaned
        institution = parts[1] if len(parts) > 1 and not YEAR_RE.fullmatch(parts[1]) else ""
        courses.append({"name": name, "institution": institution, "year": year})
    return courses


def _parse_education(lines: list[str]) -> list[dict[str, str]]:
    blocks = _split_blocks(lines)
    if len(blocks) == 1 and len(blocks[0]) >= 2:
        # Sem linhas em branco separando: agrupa de 2 em 2 (curso + instituição)
        flat = blocks[0]
        blocks = [flat[i : i + 2] for i in range(0, len(flat), 2)]
    items: list[dict[str, str]] = []
    for block in blocks:
        joined = " ".join(block)
        norm = _normalize(joined)
        status = "cursando" if any(w in norm for w in ("cursando", "andamento", "atual")) else "concluido"
        course = BULLET_RE.sub("", block[0]).strip()
        institution = BULLET_RE.sub("", block[1]).strip() if len(block) > 1 else ""
        items.append(
            {
                "course": course,
                "institution": institution,
                "start": "",
                "end": "",
                "status": status,
            }
        )
    return items


DATE_LINE_RE = re.compile(
    r"(?:jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez|\d{2}/\d{4}|19\d{2}|20\d{2})\s*[-–—a/]+\s*(?:atual|presente|atualmente|present|jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez|\d{2}/\d{4}|19\d{2}|20\d{2})",
    re.IGNORECASE,
)


def _split_experience_blocks(lines: list[str]) -> list[list[str]]:
    blocks = _split_blocks(lines)
    if len(blocks) > 2:
        return blocks
    # Se o PDF não tiver linhas em branco entre experiências, divide por cabeçalhos de cargo/empresa ou datas
    flat = [line.strip() for line in lines if line.strip()]
    result: list[list[str]] = []
    current: list[str] = []
    for line in flat:
        is_bullet = bool(re.match(r"^[•●▪◦‣\-–—*]\s+", line))
        has_sep = bool(re.search(r"\s[-–—|@]\s", line)) and not is_bullet and len(line) < 90
        has_date = bool(DATE_LINE_RE.search(line)) and len(line) < 90
        if current and (has_sep or has_date) and len(current) >= 2:
            result.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        result.append(current)
    return result


def _parse_experiences(lines: list[str]) -> list[dict[str, Any]]:
    blocks = _split_experience_blocks(lines)
    items: list[dict[str, Any]] = []
    for block in blocks:
        first = BULLET_RE.sub("", block[0]).strip()
        parts = [p.strip() for p in re.split(r"\s*[-–—|@]\s*", first, maxsplit=1) if p.strip()]
        role = parts[0] if parts else first
        company = parts[1] if len(parts) > 1 else ""
        rest = block[1:]
        if not company and rest and len(rest[0]) < 70 and not rest[0].startswith(("•", "-", "*")):
            company = rest[0]
            rest = rest[1:]
        city = ""
        cleaned_rest: list[str] = []
        for line in rest:
            stripped = BULLET_RE.sub("", line).strip()
            if not stripped:
                continue
            city_match = CITY_UF_RE.search(stripped)
            if not city and city_match and len(stripped) < 60:
                city = f"{city_match.group(1).strip()} - {city_match.group(2)}"
                continue
            cleaned_rest.append(stripped)
        joined_norm = _normalize(" ".join(block))
        current = any(w in joined_norm for w in ("atual", "presente", "atualmente", "present"))
        description = "\n".join(cleaned_rest)
        items.append(
            {
                "role": role,
                "company": company,
                "city": city,
                "start": "",
                "end": "",
                "current": current,
                "description": description,
            }
        )
    return items


def parse_resume_pdf(data: bytes) -> dict[str, Any]:
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise PdfParseError(422, "Não foi possível ler o arquivo PDF. Verifique se ele não está corrompido.") from exc

    pages_text = [page.extract_text() or "" for page in reader.pages]
    full_text = "\n".join(pages_text).strip()
    if not full_text:
        raise PdfParseError(
            422,
            "O PDF não possui texto selecionável (pode ser uma imagem escaneada).",
        )

    lines = [
        line.rstrip()
        for line in full_text.splitlines()
        if not re.fullmatch(r"[\s\-–—_=*~•●▪·.]{3,}", line.strip())
    ]

    email_match = EMAIL_RE.search(full_text)
    linkedin_match = LINKEDIN_RE.search(full_text)
    website_match = WEBSITE_RE.search(full_text)
    phone_match = PHONE_RE.search(full_text)

    personal: dict[str, str] = {
        "name": "",
        "title": "",
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "city": "",
        "linkedin": linkedin_match.group(0) if linkedin_match else "",
        "website": website_match.group(0) if website_match else "",
    }

    sections: dict[str, list[str]] = {
        "summary": [],
        "experiences": [],
        "education": [],
        "skills": [],
        "languages": [],
        "courses": [],
    }
    header_lines: list[str] = []
    current_section: str | None = None

    for line in lines:
        detected = _detect_section(line)
        if detected:
            current_section = detected
            continue
        if current_section is None:
            if line.strip():
                header_lines.append(line.strip())
        else:
            sections[current_section].append(line)

    for line in header_lines:
        if EMAIL_RE.search(line) or PHONE_RE.search(line) or LINKEDIN_RE.search(line) or WEBSITE_RE.search(line):
            continue
        if not personal["name"]:
            personal["name"] = line
        elif (
            len(personal["name"].split()) == 1
            and len(line.split()) <= 3
            and not any(ch in line for ch in ("|", "-", "/", "@", ":"))
        ):
            personal["name"] = f"{personal['name']} {line}"
        elif not personal["title"] and len(line) < 80:
            personal["title"] = line
            break

    return {
        "personal": personal,
        "summary": " ".join(line.strip() for line in sections["summary"] if line.strip()),
        "experiences": _parse_experiences(sections["experiences"]),
        "education": _parse_education(sections["education"]),
        "skills": _parse_skills(sections["skills"]),
        "languages": _parse_languages(sections["languages"]),
        "courses": _parse_courses(sections["courses"]),
    }
