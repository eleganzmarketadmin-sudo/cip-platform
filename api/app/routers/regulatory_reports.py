"""Calendrier des rapports réglementaires (rubrique 65 — demande du
15/12/2026 : « considérer le tableau en attache pour les rapports
réglementaires et afin de permettre les relances automatiques à la date
souhaitée il y a une colonne sur les emails des personnes désignées
responsables de ce travail [...] rajouter une option de téléchargement de
différents rapport en formats excel, pdf etc. »).

Portée assumée (rien de caché) : pas de serveur SMTP connecté à ce jour — les
« relances automatiques » se traduisent ici par un calcul d'échéance/statut
fait à chaque lecture (jamais une tâche de fond invisible), affiché dans
l'interface, avec un lien "mailto:" pré-rempli vers le responsable désigné
pour un envoi manuel en un clic. Le jour où un service d'envoi réel (SMTP ou
API transactionnelle) est fourni par l'institution, un job planifié pourra
s'appuyer sur ces mêmes champs (prochaine_echeance, jours_relance,
email_responsable) sans changer le modèle de données.
"""
from datetime import date, datetime, timedelta
from typing import List, Optional

from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlmodel import Session, select

from ..database import get_session
from ..deps import EXPORT_ROLES, get_current_user, require_role
from ..export_utils import build_pdf_fiche, build_pdf_table, build_xlsx_table
from ..models import RegulatoryReport, RegulatoryReportHistory, RegulatoryText, User
from ..schemas import (
    RegulatoryReportCreate,
    RegulatoryReportHistoryOut,
    RegulatoryReportOut,
    RegulatoryReportSubmitRequest,
    RegulatoryReportUpdate,
)

router = APIRouter(prefix="/regulatory-reports", tags=["Calendrier des rapports réglementaires"])

EDIT_ROLES = (
    "admin_fonctionnel",
    "admin_technique",
    "responsable_reglementaire",
    "responsable_lbcftp",
    "responsable_kyc",
)

# Correspondance fréquence (texte libre, FR/EN tel que saisi dans le fichier
# source) → intervalle standard. Volontairement limitée aux cas non ambigus :
# une fréquence non reconnue ne propose pas de date suivante automatique —
# l'institution doit alors la fixer elle-même (voir honnêteté réglementaire,
# rubrique 53, dans models.RegulatoryReport).
_FREQUENCE_INTERVALLES = {
    "journalier": relativedelta(days=1),
    "quotidien": relativedelta(days=1),
    "daily": relativedelta(days=1),
    "hebdomadaire": relativedelta(weeks=1),
    "weekly": relativedelta(weeks=1),
    "mensuel": relativedelta(months=1),
    "monthly": relativedelta(months=1),
    "trimestriel": relativedelta(months=3),
    "quarterly": relativedelta(months=3),
    "semestriel": relativedelta(months=6),
    "semestrielle": relativedelta(months=6),
    "biannually": relativedelta(months=6),
    "annuel": relativedelta(years=1),
    "annuelle": relativedelta(years=1),
    "yearly": relativedelta(years=1),
    "annual": relativedelta(years=1),
}


def _next_date_from_frequence(frequence: str, base: date) -> Optional[date]:
    key = (frequence or "").strip().lower()
    for pattern, delta in _FREQUENCE_INTERVALLES.items():
        if pattern in key:
            return base + delta
    return None


def _parse_jours_relance(raw: str) -> List[int]:
    out = []
    for part in (raw or "").split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out or [7]


def _is_valid_jours_relance(raw: str) -> bool:
    """Validation stricte (pas de repli silencieux) : chaque élément séparé
    par une virgule doit être un entier positif, et il doit y en avoir au
    moins un."""
    parts = [p.strip() for p in (raw or "").split(",")]
    parts = [p for p in parts if p != ""]
    return bool(parts) and all(p.isdigit() for p in parts)


def _compute_statut(report: RegulatoryReport, today: Optional[date] = None) -> str:
    today = today or date.today()
    if not report.prochaine_echeance:
        return "à_planifier"
    try:
        echeance = date.fromisoformat(report.prochaine_echeance)
    except ValueError:
        return "à_planifier"
    if today > echeance:
        return "en_retard"
    jours = _parse_jours_relance(report.jours_relance)
    if today >= echeance - timedelta(days=max(jours)):
        return "à_relancer"
    return "à_venir"


def _out(report: RegulatoryReport) -> RegulatoryReportOut:
    data = report.model_dump()
    data["statut"] = _compute_statut(report)
    return RegulatoryReportOut(**data)


def _row_for_export(r: RegulatoryReport) -> List:
    libelle_statut = {
        "à_planifier": "À planifier",
        "à_venir": "À venir",
        "à_relancer": "À relancer",
        "en_retard": "En retard",
    }.get(_compute_statut(r), "—")
    return [
        r.code, r.nom_rapport, r.organisme_regulateur, r.departement, r.entite,
        r.canal or "—", r.frequence, r.regle_echeance or "—",
        r.prochaine_echeance or "—", libelle_statut,
        r.responsable_nom or "—", r.email_responsable or "—",
    ]


_EXPORT_HEADERS = [
    "Code", "Rapport", "Organisme", "Département", "Entité", "Canal", "Fréquence",
    "Règle d'échéance", "Prochaine échéance", "Statut", "Responsable", "Email responsable",
]


@router.get("", response_model=List[RegulatoryReportOut])
def list_reports(
    departement: Optional[str] = None,
    organisme: Optional[str] = None,
    statut: Optional[str] = None,
    q: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    query = select(RegulatoryReport)
    if departement:
        query = query.where(RegulatoryReport.departement == departement)
    if organisme:
        query = query.where(RegulatoryReport.organisme_regulateur == organisme)
    rows = session.exec(query.order_by(RegulatoryReport.departement, RegulatoryReport.nom_rapport)).all()
    out = [_out(r) for r in rows]
    if statut:
        out = [o for o in out if o.statut == statut]
    if q:
        needle = q.lower()
        out = [
            o for o in out
            if needle in o.nom_rapport.lower()
            or needle in o.organisme_regulateur.lower()
            or (o.responsable_nom or "").lower().find(needle) >= 0
            or (o.email_responsable or "").lower().find(needle) >= 0
        ]
    return out


@router.get("/departements", response_model=List[str])
def list_departements(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    return sorted(session.exec(select(RegulatoryReport.departement).distinct()).all())


@router.get("/organismes", response_model=List[str])
def list_organismes(session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    return sorted(session.exec(select(RegulatoryReport.organisme_regulateur).distinct()).all())


@router.post("", response_model=RegulatoryReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: RegulatoryReportCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    if not _is_valid_jours_relance(payload.jours_relance):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="jours_relance doit être une liste d'entiers séparés par des virgules, ex. '7,1'")
    if payload.regulatory_text_id is not None and not session.get(RegulatoryText, payload.regulatory_text_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Texte réglementaire #{payload.regulatory_text_id} introuvable")
    existing_codes = set(session.exec(select(RegulatoryReport.code)).all())
    next_n = len(existing_codes) + 1
    code = f"RR-{next_n:03d}"
    while code in existing_codes:
        next_n += 1
        code = f"RR-{next_n:03d}"
    report = RegulatoryReport(code=code, **payload.model_dump(), modifie_manuellement=True)
    session.add(report)
    session.commit()
    session.refresh(report)
    return _out(report)


@router.patch("/{report_id}", response_model=RegulatoryReportOut)
def update_report(
    report_id: int,
    payload: RegulatoryReportUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    report = session.get(RegulatoryReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rapport réglementaire introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "prochaine_echeance" in data and data["prochaine_echeance"]:
        try:
            date.fromisoformat(data["prochaine_echeance"])
        except ValueError:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="prochaine_echeance doit être au format AAAA-MM-JJ")
    if "jours_relance" in data and data["jours_relance"] is not None:
        if not _is_valid_jours_relance(data["jours_relance"]):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="jours_relance doit être une liste d'entiers séparés par des virgules, ex. '7,1'")
    if "regulatory_text_id" in data and data["regulatory_text_id"] is not None:
        if not session.get(RegulatoryText, data["regulatory_text_id"]):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Texte réglementaire #{data['regulatory_text_id']} introuvable")
    for field, value in data.items():
        setattr(report, field, value)
    report.modifie_manuellement = True
    report.updated_at = datetime.utcnow()
    session.add(report)
    session.commit()
    session.refresh(report)
    return _out(report)


@router.post("/{report_id}/submit", response_model=RegulatoryReportOut)
def submit_report(
    report_id: int,
    payload: RegulatoryReportSubmitRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EDIT_ROLES)),
):
    """Marque le cycle courant comme soumis : historise, puis propose (sans
    l'imposer) la date de la prochaine échéance à partir de la fréquence."""
    report = session.get(RegulatoryReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rapport réglementaire introuvable")

    history = RegulatoryReportHistory(
        regulatory_report_id=report.id,
        echeance=report.prochaine_echeance,
        commentaire=payload.commentaire,
        soumis_par=current_user.full_name,
    )
    session.add(history)

    if payload.prochaine_echeance_suivante:
        try:
            date.fromisoformat(payload.prochaine_echeance_suivante)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="prochaine_echeance_suivante doit être au format AAAA-MM-JJ")
        report.prochaine_echeance = payload.prochaine_echeance_suivante
    else:
        base = date.fromisoformat(report.prochaine_echeance) if report.prochaine_echeance else date.today()
        proposee = _next_date_from_frequence(report.frequence, base)
        report.prochaine_echeance = proposee.isoformat() if proposee else None

    report.date_derniere_soumission = datetime.utcnow()
    report.updated_at = datetime.utcnow()
    session.add(report)
    session.commit()
    session.refresh(report)
    return _out(report)


@router.get("/{report_id}/history", response_model=List[RegulatoryReportHistoryOut])
def get_history(
    report_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    report = session.get(RegulatoryReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rapport réglementaire introuvable")
    rows = session.exec(
        select(RegulatoryReportHistory)
        .where(RegulatoryReportHistory.regulatory_report_id == report_id)
        .order_by(RegulatoryReportHistory.date_soumission.desc())
    ).all()
    return rows


# ---------------------------------------------------------------------------
# Exports (demande du 15/12/2026, point 2)
# ---------------------------------------------------------------------------

@router.get("/export.xlsx")
def export_xlsx(
    departement: Optional[str] = None,
    statut: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    """Réservé aux responsables de département et à la direction (rubrique
    65 — demande du 15/12/2026 : « qu'on peut extraire que par les
    responsables des départements et ou directeur »)."""
    reports = list_reports(departement=departement, organisme=None, statut=statut, q=None, session=session, current_user=current_user)
    rows = []
    for o in reports:
        rows.append([
            o.code, o.nom_rapport, o.organisme_regulateur, o.departement, o.entite, o.canal or "—",
            o.frequence, o.regle_echeance or "—", o.prochaine_echeance or "—",
            {"à_planifier": "À planifier", "à_venir": "À venir", "à_relancer": "À relancer", "en_retard": "En retard"}.get(o.statut, "—"),
            o.responsable_nom or "—", o.email_responsable or "—",
        ])
    content = build_xlsx_table("Rapports réglementaires", _EXPORT_HEADERS, rows)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="rapports-reglementaires.xlsx"'},
    )


@router.get("/export.pdf")
def export_pdf(
    departement: Optional[str] = None,
    statut: Optional[str] = None,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    reports = list_reports(departement=departement, organisme=None, statut=statut, q=None, session=session, current_user=current_user)
    rows = []
    for o in reports:
        rows.append([
            o.code, o.nom_rapport, o.organisme_regulateur, o.departement, o.frequence,
            o.prochaine_echeance or "—",
            {"à_planifier": "À planifier", "à_venir": "À venir", "à_relancer": "À relancer", "en_retard": "En retard"}.get(o.statut, "—"),
            o.responsable_nom or o.email_responsable or "—",
        ])
    content = build_pdf_table(
        "Calendrier des rapports réglementaires",
        f"{len(rows)} rapport(s)" + (f" — département : {departement}" if departement else ""),
        ["Code", "Rapport", "Organisme", "Département", "Fréquence", "Prochaine échéance", "Statut", "Responsable"],
        rows,
        generated_note=f"Généré le {datetime.utcnow().strftime('%d/%m/%Y %H:%M')} UTC",
    )
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="rapports-reglementaires.pdf"'},
    )


@router.get("/{report_id}/export.pdf")
def export_fiche_pdf(
    report_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(*EXPORT_ROLES)),
):
    report = session.get(RegulatoryReport, report_id)
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rapport réglementaire introuvable")
    out = _out(report)
    libelle_statut = {"à_planifier": "À planifier", "à_venir": "À venir", "à_relancer": "À relancer", "en_retard": "En retard"}[out.statut]
    texte_lie = session.get(RegulatoryText, report.regulatory_text_id) if report.regulatory_text_id else None
    texte_reference_affichee = report.texte_reference
    if texte_lie:
        texte_reference_affichee = f"{texte_lie.reference} — {texte_lie.titre}" + (f" ({report.texte_reference})" if report.texte_reference and report.texte_reference != texte_lie.reference else "")
    history = session.exec(
        select(RegulatoryReportHistory)
        .where(RegulatoryReportHistory.regulatory_report_id == report_id)
        .order_by(RegulatoryReportHistory.date_soumission.desc())
    ).all()
    sections = [
        {"fields": [
            ("Code", report.code),
            ("Organisme régulateur", report.organisme_regulateur),
            ("Texte de référence", texte_reference_affichee),
            ("Conséquence en cas de non-conformité", report.consequence_non_conformite),
            ("Canal de transmission", report.canal),
            ("Département", report.departement),
            ("Entité", report.entite),
            ("Fréquence", report.frequence),
            ("Règle d'échéance", report.regle_echeance),
        ]},
        {"heading": "Suivi et relance", "fields": [
            ("Prochaine échéance", report.prochaine_echeance),
            ("Statut", libelle_statut),
            ("Jours de relance (avant échéance)", report.jours_relance),
            ("Responsable désigné", report.responsable_nom),
            ("Email du responsable", report.email_responsable),
            ("Dernière soumission", report.date_derniere_soumission.strftime("%d/%m/%Y %H:%M") if report.date_derniere_soumission else None),
        ]},
        {"heading": "Historique des soumissions", "table": {
            "headers": ["Échéance", "Soumis le", "Par", "Commentaire"],
            "rows": [[h.echeance, h.date_soumission.strftime("%d/%m/%Y %H:%M"), h.soumis_par, h.commentaire] for h in history],
        }},
    ]
    content = build_pdf_fiche(report.nom_rapport, f"Fiche rapport réglementaire — {report.code}", sections)
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="rapport-{report.code}.pdf"'},
    )
