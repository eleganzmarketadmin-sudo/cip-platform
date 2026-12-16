"""Rapprochement entre textes déjà présents à plusieurs endroits de la
plateforme (rubrique 65 — demande du 16/12/2026) : « il n'est pas possible
que dans la même plateforme une instruction soit dispo dans un menu et pas
dans un autre [...] il faut une clé ID unique à un texte créé afin d'avoir
une cohérence et continuité dans la plateforme ».

Contexte : le Pack réglementaire RDC (RegulatoryText — y compris le corpus
réel de ~105 PDF BCC importés le 14/12/2026) et la Bibliothèque réglementaire
/ référentiel documentaire par pays (DocReferenceItem) sont deux inventaires
construits indépendamment, à partir de sources différentes (compilation
publique pour l'un, fichier Excel fourni par l'institution pour l'autre).
Une même instruction BCC s'y retrouve donc souvent sous deux formes de
référence légèrement différentes :

    Pack réglementaire   : reference="INSTRUCTION N°35"
                           titre="INSTRUCTION N°35 RELATIVE A L'ACTIVITE DE
                                  CREDIT-BAIL OAI (Modification 1) ..."
    Bibliothèque         : reference_identifiant="Instruction 35, mod. 1"

IMPORTANT (honnêteté réglementaire, rubrique 53) : ce module ne RAPPROCHE
JAMAIS automatiquement un lien en base — voir DocReferenceItem.regulatory_text_id,
dont la description précise que ce lien reste « EXPLICITE uniquement, jamais
déduit automatiquement ». Il ne fait que calculer une clé de rapprochement
stable et proposer des SUGGESTIONS classées par confiance, pour remplacer une
recherche manuelle dans ~100+ textes par une liste courte à valider d'un
clic. La décision finale — et donc la responsabilité de l'identification —
reste humaine à chaque fois (voir routers/doc_reference.py,
reconciliation-suggestions / reconciliation-confirm).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Optional

_TYPE_RE = re.compile(
    r"\b(LOI|INSTRUCTION|DECRET|CIRCULAIRE|ARRETE|REGLEMENT|ORDONNANCE|RECOMMANDATION|NOTE)S?\b"
)
_NUM_WINDOW_RE = re.compile(r"\d{1,4}(?:\s+\d{2,4})?")
_MOD_RE = re.compile(r"\bMOD(?:IFICATION|IF)?\s*N?\s*(\d+)\b")
_NUM_WINDOW_CHARS = 40


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _normalize(s: str) -> str:
    s = _strip_accents(s or "").upper()
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def canonical_key(*parts: Optional[str]) -> Optional[str]:
    """Calcule une clé de rapprochement stable à partir de la référence et/ou
    du titre d'un texte (peu importe d'où il vient : pack réglementaire,
    bibliothèque documentaire ou veille réglementaire).

    Combine volontairement le TYPE du texte (loi, instruction...), son
    numéro principal et son numéro de modification s'il y en a un — jamais
    une comparaison de texte brut, qui confondrait deux versions différentes
    du même numéro d'instruction (ex. Instruction n°15 et Instruction n°15
    bis, ou une instruction avant/après sa modification n°2).

    Retourne None si aucun type de texte ni numéro n'a pu être identifié
    (cas des entrées encore trop vagues pour être rapprochées — normal, pas
    une erreur).
    """
    blob = _normalize(" ".join(p for p in parts if p))
    if not blob:
        return None
    type_m = _TYPE_RE.search(blob)
    if not type_m:
        return None
    window = blob[type_m.end(): type_m.end() + _NUM_WINDOW_CHARS]
    num_m = _NUM_WINDOW_RE.search(window)
    if not num_m:
        return None
    num_part = num_m.group(0).replace(" ", "-")
    key = f"{type_m.group(1)}-{num_part}"
    mod_m = _MOD_RE.search(blob)
    if mod_m:
        key += f"-MOD{mod_m.group(1)}"
    return key


def title_similarity(a: Optional[str], b: Optional[str]) -> float:
    """Ressemblance 0.0–1.0 entre deux intitulés, utilisée comme repli quand
    aucune clé canonique n'a pu être extraite des deux côtés (ex. un
    intitulé trop abîmé par un OCR de mauvaise qualité)."""
    na, nb = _normalize(a or ""), _normalize(b or "")
    if not na or not nb:
        return 0.0
    return SequenceMatcher(None, na, nb).ratio()


@dataclass
class MatchCandidate:
    regulatory_text_id: int
    reference: str
    titre: str
    methode: str  # "cle_canonique" | "titre_proche"
    confiance: float  # 0.0–1.0
    cle_canonique: Optional[str]


def find_candidates(
    doc_reference_identifiant: Optional[str],
    doc_referentiel_document: Optional[str],
    pack_index: list[tuple[int, str, str, Optional[str]]],
    *,
    title_threshold: float = 0.60,
    max_candidates: int = 3,
) -> list[MatchCandidate]:
    """`pack_index` : liste précalculée de (id, reference, titre, cle_canonique)
    pour tous les RegulatoryText — précalculée une fois par appel de l'API,
    jamais par entrée, pour rester praticable sur ~230 x ~130 comparaisons."""
    doc_key = canonical_key(doc_reference_identifiant, doc_referentiel_document)

    if doc_key:
        exacts = [p for p in pack_index if p[3] == doc_key]
        if exacts:
            # Toutes les entrées du pack partageant cette clé sont a priori le
            # même texte réel (éventuellement plusieurs PDF du même texte,
            # déjà signalés via `doublon_note` côté pack) : on les propose
            # toutes, la plus confiante en tête.
            return [
                MatchCandidate(p[0], p[1], p[2], "cle_canonique", 0.95, p[3])
                for p in sorted(
                    exacts,
                    key=lambda p: title_similarity(doc_referentiel_document, p[2]),
                    reverse=True,
                )
            ][:max_candidates]

    # Repli : ressemblance d'intitulé (couvre les cas où le type ou le
    # numéro n'a pas pu être extrait proprement d'un côté — ex. référence
    # « (à confirmer manuellement) » côté pack, ou OCR dégradé).
    scored = []
    for pid, reference, titre, pkey in pack_index:
        score = max(
            title_similarity(doc_referentiel_document, titre),
            title_similarity(doc_reference_identifiant, reference) * 0.9,
        )
        if score >= title_threshold:
            scored.append(MatchCandidate(pid, reference, titre, "titre_proche", round(score, 2), pkey))
    scored.sort(key=lambda c: c.confiance, reverse=True)
    return scored[:max_candidates]


def backfill_canonical_keys(session) -> dict:
    """Calcule `cle_canonique` pour toutes les lignes qui ne l'ont pas encore
    (ALTER TABLE ajoute la colonne à NULL — voir database._add_missing_columns
    — il faut ensuite la remplir pour les lignes déjà en base). Idempotent et
    bon marché (quelques centaines de lignes au plus) : appelé à chaque
    démarrage, pas seulement une fois (contrairement aux imports en masse
    gardés par variable d'environnement), pour couvrir aussi les lignes
    ajoutées depuis l'interface (formulaires de création)."""
    # Import différé : évite tout risque de cycle (models -> ... -> reconciliation).
    from .models import DocReferenceItem, RegulatoryText, RegulatoryWatchItem
    from sqlmodel import select

    counts = {"regulatorytext": 0, "docreferenceitem": 0, "regulatorywatchitem": 0}

    for text in session.exec(select(RegulatoryText).where(RegulatoryText.cle_canonique.is_(None))).all():
        key = canonical_key(text.reference, text.titre)
        if key:
            text.cle_canonique = key
            session.add(text)
            counts["regulatorytext"] += 1

    for item in session.exec(select(DocReferenceItem).where(DocReferenceItem.cle_canonique.is_(None))).all():
        key = canonical_key(item.reference_identifiant, item.referentiel_document)
        if key:
            item.cle_canonique = key
            session.add(item)
            counts["docreferenceitem"] += 1

    for watch in session.exec(select(RegulatoryWatchItem).where(RegulatoryWatchItem.cle_canonique.is_(None))).all():
        key = canonical_key(watch.source, watch.titre)
        if key:
            watch.cle_canonique = key
            session.add(watch)
            counts["regulatorywatchitem"] += 1

    if any(counts.values()):
        session.commit()
    return counts
