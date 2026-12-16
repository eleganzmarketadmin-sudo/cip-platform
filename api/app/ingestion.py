"""
Pipeline d'extraction et de structuration d'un texte réglementaire PDF.

Reprend, en code réutilisable par l'API, la méthode appliquée manuellement le
14/12/2026 sur l'ensemble du corpus BCC reçu par l'institution (105 fichiers
PDF) : extraction du texte (numérique, puis OCR en repli si nécessaire),
classification thématique, puis découpage article par article. Cette méthode
est désormais celle que la plateforme applique AUTOMATIQUEMENT à chaque
nouveau texte téléversé (demande explicite de l'utilisateur du 14/12/2026 :
"ce qui a été fait [...] c'est ce que la plateforme devra faire après
téléversement de chaque nouveau texte").

Honnêteté (rubrique 53) : ce pipeline ne fait QUE ce que l'extraction
manuelle a montré être fiable — il ne devine jamais un contenu, une sanction
chiffrée, une entité responsable ou un statut de conformité. Quand la
structure en articles n'est pas détectée, le texte est conservé tel quel
("texte_integral"), jamais forcé dans un découpage trompeur.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# 1. Extraction du texte (numérique, puis OCR en repli)
# ---------------------------------------------------------------------------

def _pdftotext(pdf_path: str) -> str:
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", pdf_path, "-"],
            capture_output=True, text=True, timeout=120,
        )
        return result.stdout or ""
    except Exception:
        return ""


def _pdf_page_count(pdf_path: str) -> int:
    try:
        result = subprocess.run(["pdfinfo", pdf_path], capture_output=True, text=True, timeout=30)
        for line in result.stdout.splitlines():
            if line.startswith("Pages:"):
                return int(line.split(":", 1)[1].strip())
    except Exception:
        pass
    return 0


def _ocr_pdf(pdf_path: str, max_pages: int = 150) -> str:
    """OCR image par image (poppler + tesseract), psm 3 (multi-colonnes) comme
    retenu après test manuel le 14/12/2026 — très supérieur à psm 6 sur les
    scans Journal Officiel / BCC à mise en page complexe."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(
                ["pdftoppm", "-r", "200", "-png", pdf_path, os.path.join(tmp, "p")],
                capture_output=True, timeout=900,
            )
        except Exception:
            return ""
        imgs = sorted(f for f in os.listdir(tmp) if f.endswith(".png"))[:max_pages]
        parts = []
        for i, img in enumerate(imgs, 1):
            try:
                r = subprocess.run(
                    ["tesseract", os.path.join(tmp, img), "stdout", "-l", "fra", "--psm", "3"],
                    capture_output=True, text=True, timeout=120,
                )
                parts.append(f"\n--PAGE {i}--\n" + (r.stdout or ""))
            except Exception:
                continue
        return "".join(parts)


@dataclass
class ExtractionResult:
    texte: str
    pages: int
    qualite: str  # ok | ocr_faible | echec_extraction
    methode: str  # pdftotext | ocr


def extract_text(pdf_path: str) -> ExtractionResult:
    pages = _pdf_page_count(pdf_path)
    texte = _pdftotext(pdf_path)
    if len(texte.strip()) >= 200:
        return ExtractionResult(texte=texte, pages=pages, qualite="ok", methode="pdftotext")

    # Texte numérique absent ou trop court (scan, ou police corrompue comme
    # rencontré deux fois sur le corpus BCC) : repli sur l'OCR image.
    ocr_texte = _ocr_pdf(pdf_path)
    if len(ocr_texte.strip()) >= 200:
        return ExtractionResult(texte=ocr_texte, pages=pages, qualite="ok", methode="ocr")
    if ocr_texte.strip():
        return ExtractionResult(texte=ocr_texte, pages=pages, qualite="ocr_faible", methode="ocr")
    return ExtractionResult(texte="", pages=pages, qualite="echec_extraction", methode="aucune")


# ---------------------------------------------------------------------------
# 2. Classification thématique (reprend la liste de thèmes du 14/12/2026)
# ---------------------------------------------------------------------------

THEMES: list[tuple[str, list[str]]] = [
    ("Réglementation de change", [r"change\b", r"devises?\b", r"r[ée]sidents? et non.r[ée]sidents?", r"exportation", r"importation"]),
    ("LBC/FTP - vigilance", [r"blanchiment", r"financement du terrorisme", r"lbc[/-]?ftp", r"vigilance"]),
    ("Gouvernance, agrément et normes prudentielles", [r"agr[ée]ment", r"gouvernance", r"normes? prudentielles?", r"dirigeants?", r"actionnaires?", r"contr[oô]le interne"]),
    ("Crédit, centrale des risques et parties apparentées", [r"centrale des risques", r"cr[ée]dit.bail", r"parties? apparent[ée]es?", r"personnes? apparent[ée]es?"]),
    ("COOPEC et microfinance", [r"coop[ée]rative", r"coopec", r"micro.?finance"]),
    ("Systèmes de paiement, ATS et monétique", [r"syst[èe]mes? de paiement", r"monétique", r"\bats\b", r"monnaie électronique"]),
    ("Réserves obligatoires et marché monétaire", [r"r[ée]serve obligatoire", r"march[ée] mon[ée]taire", r"bons bcc", r"adjudication"]),
    ("Tarifs et conditions", [r"tarifs? et conditions", r"grille tarifaire", r"taux effectif global"]),
    ("Protection clientèle et conduite de marché", [r"protection.{0,20}client", r"discipline de march[ée]", r"plaintes? de la client[èe]le", r"d[ée]marchage"]),
    ("Textes organiques BCC", [r"loi organique", r"organisation et (?:du )?fonctionnement de la banque centrale"]),
    ("Assurances", [r"assurances?\b"]),
]


def classify_theme(filename: str, texte: str) -> str:
    haystack = (filename + " " + texte[:3000]).lower()
    for theme, patterns in THEMES:
        for pat in patterns:
            if re.search(pat, haystack, re.IGNORECASE):
                return theme
    return "À classer manuellement"


# ---------------------------------------------------------------------------
# 3. Détection de référence / date / objet (Niveau 1)
# ---------------------------------------------------------------------------

REF_PATTERNS = [
    r"(INSTRUCTION\s+N[°o]\s*[\w/.\-]+)",
    r"(LOI\s+(?:ORGANIQUE\s+)?N[°o]\s*[\w/.\-]+)",
    r"(CIRCULAIRE\s+N[°o]\s*[\w/.\-]+)",
    r"(R[ÈE]GLEMENT\s+N[°o]\s*[\w/.\-]+)",
    r"(DIRECTIVE\s+N[°o]\s*[\w/.\-]+)",
]

DATE_RE = re.compile(
    r"(\d{1,2}\s+(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[ûu]t|septembre|octobre|novembre|d[ée]cembre)\s+\d{4})",
    re.IGNORECASE,
)


def detect_reference(filename: str, texte: str) -> dict:
    head = texte[:2000]
    ref = None
    for pat in REF_PATTERNS:
        m = re.search(pat, head, re.IGNORECASE)
        if m:
            ref = m.group(1).strip()
            break
    date_m = DATE_RE.search(head)
    date = date_m.group(1) if date_m else None
    titre = re.sub(r"\s+", " ", head[:220]).strip()
    return {"reference": ref or "(à confirmer manuellement)", "date": date, "extrait_titre": titre}


# ---------------------------------------------------------------------------
# 4. Découpage article par article
# ---------------------------------------------------------------------------

TITRE_RE = re.compile(r"^TITRE\s+[IVXLCERier]+\s*:\s*(.+)$", re.MULTILINE)
ARTICLE_RE = re.compile(r"Article\s+(\d+)[a-zA-Z°'’“\"*]{0,3}\s*:?[ \t.]*\n", re.IGNORECASE)
ARTICLE_INLINE_RE = re.compile(r"Article\s+(\d+)[a-zA-Z°'’“\"*]{0,3}\s*:\s*[^\n]*\n", re.IGNORECASE)
SANCTION_RE = re.compile(
    r"\b(amende|peine|puni[te]?|servitude p[ée]nale|sanction|confiscat|interdiction d[’']exerc)",
    re.IGNORECASE,
)


def _titre_for_pos(titre_matches, pos):
    current = None
    for m in titre_matches:
        if m.start() <= pos:
            current = m.group(0).strip()
        else:
            break
    return current


def _build_rows(matches, text, titre_matches):
    rows = []
    for i, m in enumerate(matches):
        num = m.group(1)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = re.sub(r"--PAGE \d+--", " ", text[start:end])
        content = re.sub(r"\s+", " ", content).strip()
        if len(content) > 4000:
            content = content[:4000].rsplit(" ", 1)[0] + " [...texte tronqué...]"
        rows.append({
            "numero": num,
            "titre_section": _titre_for_pos(titre_matches, m.start()),
            "contenu": content,
            "sanction_detectee": bool(SANCTION_RE.search(content)),
        })
    return rows


def _merge_duplicate_numbers(rows: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    order: list[str] = []
    for r in rows:
        key = r["numero"]
        if key not in merged:
            merged[key] = r
            order.append(key)
        else:
            existing = merged[key]
            if r["contenu"] and r["contenu"] not in existing["contenu"]:
                existing["contenu"] = (existing["contenu"] + " " + r["contenu"]).strip()
            existing["sanction_detectee"] = existing["sanction_detectee"] or r["sanction_detectee"]
    return [merged[k] for k in order]


def parse_articles(texte: str) -> list[dict]:
    """Retourne une liste de dicts {numero, titre_section, contenu,
    sanction_detectee}, ou [] si aucune structure en articles n'est détectée
    (le texte est alors conservé en "texte_integral" par l'appelant — jamais
    forcé dans un découpage trompeur)."""
    titre_matches = list(TITRE_RE.finditer(texte))
    matches = list(ARTICLE_RE.finditer(texte))
    if not matches:
        matches = list(ARTICLE_INLINE_RE.finditer(texte))
    if not matches:
        return []
    rows = _build_rows(matches, texte, titre_matches)
    return _merge_duplicate_numbers(rows)


# ---------------------------------------------------------------------------
# 4bis. Repli : découpage par chapitre, puis par page (demande du 16/12/2026,
# veille réglementaire — « regrouper article par article ou chapitre par
# chapitre ou page par page suivant la complexité de chaque fichier et
# disposition »). Un texte qui n'a pas de structure en "Article N" n'est pas
# pour autant forcément un bloc unique : beaucoup de textes RDC sont
# structurés en chapitres/sections ("CHAPITRE II : ...") sans article numéroté,
# et à défaut la pagination elle-même reste un repère de navigation utile —
# jamais une interprétation du contenu, uniquement une autre façon de le
# découper pour la lecture.
# ---------------------------------------------------------------------------

CHAPITRE_RE = re.compile(
    r"^\s*(CHAPITRE|SECTION)\s+([IVXLCDM]+|\d+)\s*[:\.\-]?\s*(.*)$",
    re.MULTILINE | re.IGNORECASE,
)

PAGE_SPLIT_RE = re.compile(r"\x0c|--PAGE \d+--")

_MAX_SECTION_CHARS = 6000


def _truncate(content: str) -> str:
    if len(content) > _MAX_SECTION_CHARS:
        return content[:_MAX_SECTION_CHARS].rsplit(" ", 1)[0] + " [...texte tronqué...]"
    return content


def parse_chapters(texte: str) -> list[dict]:
    """Découpage par CHAPITRE/SECTION — seulement si au moins deux en-têtes
    sont détectés (sinon le découpage n'apporterait rien par rapport au texte
    intégral)."""
    matches = list(CHAPITRE_RE.finditer(texte))
    if len(matches) < 2:
        return []
    rows = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(texte)
        content = re.sub(r"--PAGE \d+--", " ", texte[start:end])
        content = _truncate(re.sub(r"\s+", " ", content).strip())
        titre_section = (m.group(3) or "").strip() or None
        rows.append({
            "numero": m.group(2),
            "titre_section": titre_section,
            "contenu": content,
            "sanction_detectee": bool(SANCTION_RE.search(content)),
        })
    return rows


def parse_pages(texte: str) -> list[dict]:
    """Dernier repli : une section par page du document (saut de page détecté
    par `pdftotext`, ou marqueur "--PAGE N--" inséré par l'OCR) — seulement si
    au moins deux pages distinctes sont trouvées."""
    parts = [re.sub(r"\s+", " ", p).strip() for p in PAGE_SPLIT_RE.split(texte)]
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return []
    rows = []
    for i, content in enumerate(parts, 1):
        content = _truncate(content)
        rows.append({
            "numero": f"Page {i}",
            "titre_section": None,
            "contenu": content,
            "sanction_detectee": bool(SANCTION_RE.search(content)),
        })
    return rows


def extract_resume_auto(texte: str, max_chars: int = 600) -> str:
    """Extrait automatique (début du texte, tel quel) — jamais une
    interprétation ou une reformulation du contenu (honnêteté réglementaire,
    rubrique 53) : sert de point de départ à vérifier et à reformuler en un
    vrai résumé par un responsable, jamais affiché comme un résumé validé."""
    clean = re.sub(r"--PAGE \d+--", " ", texte)
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) <= max_chars:
        return clean
    return clean[:max_chars].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------------------
# 5. Point d'entrée unique du pipeline
# ---------------------------------------------------------------------------

@dataclass
class IngestionResult:
    reference: str
    titre: str
    date_publication: str | None
    thematique: str
    qualite_extraction: str
    articles: list[dict] = field(default_factory=list)
    texte_integral: str = ""
    type_decoupage: str = "aucun"  # aucun | article | chapitre | page
    resume_auto: str = ""


def run_ingestion_pipeline(pdf_path: str, filename: str) -> IngestionResult:
    extraction = extract_text(pdf_path)
    if extraction.qualite == "echec_extraction":
        return IngestionResult(
            reference=filename,
            titre=filename,
            date_publication=None,
            thematique="À classer manuellement",
            qualite_extraction="echec_extraction",
            articles=[],
            texte_integral="",
            type_decoupage="aucun",
            resume_auto="",
        )

    ref_info = detect_reference(filename, extraction.texte)
    thematique = classify_theme(filename, extraction.texte)

    # Découpage adaptatif selon la structure réellement détectée dans le
    # document (demande du 16/12/2026) : article, à défaut chapitre/section, à
    # défaut page — jamais un découpage inventé ou forcé.
    articles = parse_articles(extraction.texte)
    type_decoupage = "article"
    if not articles:
        articles = parse_chapters(extraction.texte)
        type_decoupage = "chapitre"
    if not articles:
        articles = parse_pages(extraction.texte)
        type_decoupage = "page"
    if not articles:
        type_decoupage = "aucun"

    resume_auto = extract_resume_auto(extraction.texte) if extraction.texte.strip() else ""

    return IngestionResult(
        reference=ref_info["reference"],
        titre=ref_info["extrait_titre"],
        date_publication=ref_info["date"],
        thematique=thematique,
        qualite_extraction=extraction.qualite,
        articles=articles,
        texte_integral=extraction.texte if not articles else "",
        type_decoupage=type_decoupage,
        resume_auto=resume_auto,
    )
