"""
Charge, au démarrage (voir main.py, gardé par CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS),
les PDF sources réels du pack BCC commités dans
app/data/regulatory_pdf_attachments/ — demande du 15/12/2026 :

    « pourriez vous charger ou joindre le fichier pdf correspondant à chaque
    texte et le faire d'abord en accedant au même emplacement local sur la
    machine et joindre les fichier. l'idée étant d'éviter de le faire un à un »

Retour du 18/12/2026 (capture d'écran, Instruction n°62 sans PDF malgré 35
articles extraits) : « je ne comprends pas pourquoi un texte extrait peut
manquer des pièces jointes pdf [...] merci d'arranger le cas échéant ».

ENQUÊTE : la correspondance d'origine se faisait par égalité EXACTE entre
`RegulatoryText.source_fichier` (renseigné lors de l'import initial du
corpus, voir bulk_import_bcc_loader.py) et le nom du fichier PDF commité
ici. Un contrôle de cohérence (comparer la clé canonique du texte — type +
numéro + modification, voir app/reconciliation.py — à celle calculée sur le
nom du fichier qui lui était attribué) a révélé que CE CHAMP LUI-MÊME EST
FAUX pour 33 des 149 textes du corpus : le PDF de l'Instruction n°62
(« transport physique de fonds ») était par exemple associé par erreur à la
Loi n°22/068 (blanchiment de capitaux) — une erreur de métadonnées de
l'extraction initiale du corpus (14/12/2026), pas une perte de fichier ni
une régression de ce qui a été fait ensuite. L'Instruction n°62 n'avait donc
tout simplement jamais pu recevoir son PDF : celui-ci était déjà
« consommé » par une entrée sans rapport.

CORRECTIF — en 3 étapes, jamais par déduction approximative (honnêteté
réglementaire, rubrique 53), uniquement par égalité exacte sur le nom de
fichier ou par clé canonique strictement unique des deux côtés :

1. Pour chaque texte dont `source_fichier` désigne (après les 2 alias
   manuels documentés ci-dessous) un PDF réellement présent sur disque, ce
   candidat n'est CONFIRMÉ que si la clé canonique du fichier correspond à
   celle du texte lui-même (ou si le texte n'a aucune clé calculable, auquel
   cas rien ne permet de le contredire : on continue de lui faire confiance
   comme avant ce correctif). Un candidat dont la clé contredit celle du
   texte est rejeté et son fichier est libéré pour l'étape 3 — c'est
   exactement ce qui corrige le cas de l'Instruction n°62.
2. Un texte dont le candidat a été rejeté, et qui avait déjà reçu CE fichier
   précis lors d'un démarrage antérieur (même nom, même taille), se voit
   retirer cette pièce jointe erronée : une pièce jointe fausse dans un
   dispositif de conformité réglementaire est pire qu'aucune pièce jointe.
   Ne touche jamais une pièce jointe de taille ou de nom différents (signe
   possible d'un remplacement manuel par un utilisateur via l'écran du pack
   réglementaire — jamais écrasé).
3. Sur tout ce qui reste sans PDF confirmé (textes au `source_fichier` non
   exploitable comme un fichier d'articles JSON, ou rejetés à l'étape 1) et
   tous les PDF encore disponibles, un rattachement par clé canonique n'a
   lieu que lorsque la clé est unique des DEUX côtés (exactement un texte et
   exactement un fichier candidats) — jamais en cas d'ambiguïté (ex. deux
   « Instruction n°25 » distinctes dans le corpus partagent ce numéro).

Alias manuels (2 entrées du corpus référencent un fichier qui avait en
réalité été renommé par l'institution sur son poste — mapping explicite et
commenté, jamais une déduction) :

- "Codification des opérations de change - Edition 2024.pdf" (nom attendu
  par le corpus) → "codification_des_operations_de_change_en_reprublique_
  democratique_du_congo_edition_2024 (1).pdf" (nom réel du fichier fourni)
- "tarifs_conditions_2026.pdf" → "tarifs_et_conditions_des_operations_2026.pdf"

Idempotent : si un RegulatoryTextAttachment existe déjà pour un texte avec
la même taille de fichier, il n'est pas réécrit (évite de réécrire
potentiellement des centaines de Mo à chaque redémarrage tant que
CIP_RUN_BULK_IMPORT_PDF_ATTACHMENTS reste à true plus longtemps que
nécessaire).
"""
import os

from sqlmodel import Session, select

from .database import engine
from .models import RegulatoryText, RegulatoryTextAttachment
from .reconciliation import canonical_key

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "regulatory_pdf_attachments")

SOURCE_FICHIER_ALIASES = {
    "Codification des opérations de change - Edition 2024.pdf": (
        "codification_des_operations_de_change_en_reprublique_democratique_du_congo_edition_2024 (1).pdf"
    ),
    "tarifs_conditions_2026.pdf": "tarifs_et_conditions_des_operations_2026.pdf",
}


def _attacher(session, texte, nom_disque: str, chemin: str, compteurs: dict) -> None:
    taille = os.path.getsize(chemin)
    existing = session.exec(
        select(RegulatoryTextAttachment).where(
            RegulatoryTextAttachment.regulatory_text_id == texte.id
        )
    ).first()
    if existing and existing.taille_octets == taille and existing.nom_fichier == nom_disque:
        compteurs["skipped_same_size"] += 1
        return

    with open(chemin, "rb") as f:
        contenu = f.read()

    if existing:
        existing.nom_fichier = nom_disque
        existing.content_type = "application/pdf"
        existing.taille_octets = taille
        existing.contenu = contenu
        session.add(existing)
        compteurs["updated"] += 1
    else:
        session.add(RegulatoryTextAttachment(
            regulatory_text_id=texte.id,
            nom_fichier=nom_disque,
            content_type="application/pdf",
            taille_octets=taille,
            contenu=contenu,
        ))
        compteurs["created"] += 1


def run() -> None:
    if not os.path.isdir(DATA_DIR):
        print("[regulatory_pdf_attachments] aucun répertoire de PDF trouvé :", DATA_DIR)
        return

    disk_files = {f for f in os.listdir(DATA_DIR) if f.lower().endswith(".pdf")}
    if not disk_files:
        print("[regulatory_pdf_attachments] aucun PDF trouvé dans", DATA_DIR)
        return

    compteurs = {"created": 0, "updated": 0, "skipped_same_size": 0}
    retires = 0

    with Session(engine) as session:
        textes = session.exec(
            select(RegulatoryText).where(RegulatoryText.source_fichier.is_not(None))
        ).all()

        # Étape 1 : candidat déclaré (source_fichier) par texte, s'il existe sur disque.
        candidat_declare: dict = {}
        for t in textes:
            sf = t.source_fichier
            if sf and sf.lower().endswith(".pdf"):
                nom = SOURCE_FICHIER_ALIASES.get(sf, sf)
                if nom in disk_files:
                    candidat_declare[t.id] = nom

        # Contrôle de cohérence : un candidat n'est confirmé que si sa clé
        # canonique correspond à celle du texte (ou si le texte n'a pas de
        # clé calculable — rien ne permet alors de le contredire).
        confirmes: dict = {}
        suspects = []
        for t in textes:
            nom = candidat_declare.get(t.id)
            if not nom:
                continue
            cle_fichier = canonical_key(nom)
            if t.cle_canonique and cle_fichier and cle_fichier != t.cle_canonique:
                suspects.append((t, nom))
                continue
            confirmes[t.id] = nom

        fichiers_pris = set(confirmes.values())
        disponibles = disk_files - fichiers_pris

        # Étape 3 : rattachement par clé canonique unique, sur tout ce qui
        # n'a pas de candidat confirmé (JSON en source_fichier, ou candidat
        # rejeté à l'étape 1).
        a_apparier = [t for t in textes if t.id not in confirmes]
        cles_textes: dict = {}
        for t in a_apparier:
            if t.cle_canonique:
                cles_textes.setdefault(t.cle_canonique, []).append(t)
        cles_fichiers: dict = {}
        for f in disponibles:
            k = canonical_key(f)
            if k:
                cles_fichiers.setdefault(k, []).append(f)

        rattaches_cle = 0
        for cle, fichiers in cles_fichiers.items():
            textes_cle = cles_textes.get(cle, [])
            if len(fichiers) == 1 and len(textes_cle) == 1:
                confirmes[textes_cle[0].id] = fichiers[0]
                rattaches_cle += 1

        # Applique les rattachements confirmés.
        for t in textes:
            nom = confirmes.get(t.id)
            if nom:
                _attacher(session, t, nom, os.path.join(DATA_DIR, nom), compteurs)

        # Étape 2 : retire une pièce jointe erronée posée par CE chargeur lors
        # d'un démarrage antérieur (même nom ET même taille que le fichier
        # suspect) — jamais une pièce jointe de taille ou de nom différents,
        # qui signalerait un remplacement manuel par un utilisateur.
        for t, nom in suspects:
            if t.id in confirmes:
                continue
            chemin = os.path.join(DATA_DIR, nom)
            if not os.path.isfile(chemin):
                continue
            taille = os.path.getsize(chemin)
            existing = session.exec(
                select(RegulatoryTextAttachment).where(
                    RegulatoryTextAttachment.regulatory_text_id == t.id
                )
            ).first()
            if existing and existing.nom_fichier == nom and existing.taille_octets == taille:
                session.delete(existing)
                retires += 1

        session.commit()

    print(
        f"[regulatory_pdf_attachments] TERMINÉ : {compteurs['created']} créé(s), "
        f"{compteurs['updated']} mis à jour, {compteurs['skipped_same_size']} ignoré(s) "
        f"(déjà présent, identique) ; {len(suspects)} association(s) source_fichier "
        f"incohérente(s) avec la clé canonique du texte détectée(s) et écartée(s) "
        f"({retires} pièce(s) jointe erronée(s) retirée(s)) ; {rattaches_cle} "
        f"rattachement(s) supplémentaire(s) par clé canonique unique"
    )
