"""RAG du module Transport : retrouver dans les documents de la ville les passages utiles à une question.

1. Indexation (commande « indexer_connaissances ») : chaque fichier de connaissances/ est découpé en sections
   (« ## Titre »), chaque section reçoit un vecteur Gemini, le tout est rangé dans le modèle Connaissance.
2. Recherche : la question reçoit aussi un vecteur ; on garde les sections les plus proches (similarité cosinus).
3. Les sections retenues sont données à l'IA avec la question, et elle cite leur source.
"""
import hashlib
import re
from pathlib import Path

import numpy as np

from . import service

DOSSIER = Path(__file__).parent / "connaissances"
SCORE_MIN = 0.60  # mesuré : passages pertinents >= 0,65 ; question hors sujet <= 0,55


def decouper(fichier):
    """[(titre, texte)] : une entrée par section « ## » ; le titre du document (« # ») précède chaque texte."""
    contenu = fichier.read_text(encoding="utf-8")
    doc = re.search(r"^# (.+)$", contenu, re.M)
    doc = doc.group(1).strip() if doc else fichier.stem
    sections = []
    for bloc in re.split(r"^## ", contenu, flags=re.M)[1:]:
        titre, _, corps = bloc.partition("\n")
        corps = corps.strip()
        if corps:
            sections.append((titre.strip(), f"{doc} — {titre.strip()}\n{corps}"))
    return sections


def _empreinte(texte):
    return hashlib.sha1(texte.encode("utf-8")).hexdigest()


def indexer():
    """Met la base à jour avec les fichiers. Seules les sections nouvelles ou modifiées appellent Gemini.
    Renvoie (sections au total, vecteurs recalculés)."""
    from ..models import Connaissance

    voulues = [(f.stem, titre, texte) for f in sorted(DOSSIER.glob("*.md")) for titre, texte in decouper(f)]
    connues = {c.empreinte: c.vecteur for c in Connaissance.objects.all()}
    a_calculer = [texte for _, _, texte in voulues if _empreinte(texte) not in connues]
    nouveaux = dict(zip(map(_empreinte, a_calculer), service.embeddings(a_calculer))) if a_calculer else {}

    lignes = []
    for source, titre, texte in voulues:
        e = _empreinte(texte)
        lignes.append(Connaissance(source=source, titre=titre, texte=texte, empreinte=e, vecteur=connues.get(e) or nouveaux[e]))
    Connaissance.objects.all().delete()  # les vecteurs utiles sont dans « lignes » : rien n'est recalculé
    Connaissance.objects.bulk_create(lignes)
    return len(lignes), len(a_calculer)


def rechercher(question, k=4, sources=None):
    """Les k passages les plus proches de la question : [{"source", "titre", "texte", "score"}].
    sources : limiter à certains documents, ex. ["badges", "conseils_eco"]."""
    from ..models import Connaissance

    qs = Connaissance.objects.all()
    if sources:
        qs = qs.filter(source__in=sources)
    passages = list(qs)
    if not passages:
        return []
    docs = np.array([p.vecteur for p in passages], dtype=float)
    q = np.array(service.embeddings([question], pour_recherche=True)[0], dtype=float)
    scores = docs @ q / (np.linalg.norm(docs, axis=1) * np.linalg.norm(q) + 1e-12)
    ordre = np.argsort(-scores)[:k]
    return [
        {"source": passages[i].source, "titre": passages[i].titre, "texte": passages[i].texte, "score": round(float(scores[i]), 3)}
        for i in ordre
        if scores[i] >= SCORE_MIN
    ]


def contexte(question, k=4, sources=None):
    """Bloc de texte à placer dans la consigne de l'IA, avec la source de chaque passage."""
    passages = rechercher(question, k=k, sources=sources)
    if not passages:
        return "(Aucun document de référence ne concerne cette question.)", []
    texte = "\n\n".join(f"[Source : {p['source']} — {p['titre']}]\n{p['texte']}" for p in passages)
    return texte, passages
