"""Chiffres des signalements pour l'administration : statistiques d'usage et bilan citoyen du mois.

Le délai de réparation d'un signalement = date de son passage à « Résolu » (dans le suivi) − date du signalement.
"""
from collections import Counter, defaultdict
from datetime import timedelta

from django.db.models import Min
from django.urls import reverse
from django.utils import timezone

from core.models import Message, Sondage, Vote
from .models import Signalement, Suivi

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
CATEGORIES = dict(Signalement.CATEGORIES)
PERIODES = [("7", "7 jours"), ("30", "30 jours"), ("tout", "Tout")]
OBJECTIF_JOURS = Signalement.JOURS_RETARD  # « dans les délais » = réparé en 3 jours ou moins


def _dates_resolution():
    """{id du signalement : date de son premier passage à « Résolu »}."""
    return dict(Suivi.objects.filter(statut="resolu").values("signalement").annotate(d=Min("created_at")).values_list("signalement", "d"))


def _jours(debut, fin):
    return (fin - debut).total_seconds() / 86400


def _moyenne(valeurs):
    return round(sum(valeurs) / len(valeurs), 1) if valeurs else None


def _pct(part, total):
    return round(part * 100 / total) if total else 0


def _variation(now, before):
    return round((now - before) * 100 / before) if before else None


# ------------------------------------------------------------------ Statistiques


def _tranches(periode, now):
    """Découpage du graphique « reçus / réparés » : par jour (7 j), par semaine (30 j), par mois (tout)."""
    local = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if periode == "7":
        return [(local - timedelta(days=i), local - timedelta(days=i - 1), f"{JOURS[(local - timedelta(days=i)).weekday()][:3]}.") for i in range(6, -1, -1)]
    if periode == "30":
        debut = local - timedelta(days=local.weekday())
        return [(debut - timedelta(weeks=i), debut - timedelta(weeks=i - 1), f"sem. {(debut - timedelta(weeks=i)):%d/%m}") for i in range(4, -1, -1)]
    out, annee, mois = [], local.year, local.month
    for _ in range(6):
        d = local.replace(year=annee, month=mois, day=1)
        f = d.replace(year=annee + (mois == 12), month=mois % 12 + 1)
        out.append((d, f, MOIS_COURT[mois - 1]))
        annee, mois = (annee - 1, 12) if mois == 1 else (annee, mois - 1)
    return out[::-1]


def statistiques(periode):
    now = timezone.now()
    resolus_le = _dates_resolution()
    qs = Signalement.objects.select_related("equipe", "quartier").prefetch_related("soutiens")
    if periode != "tout":
        qs = qs.filter(created_at__gte=now - timedelta(days=int(periode)))
    rows = list(qs)
    resolus = [r for r in rows if r.statut == "resolu" and r.pk in resolus_le]
    delai = {r.pk: _jours(r.created_at, resolus_le[r.pk]) for r in resolus}

    # Reçus et réparés par tranche de temps (réparés comptés à leur date de réparation).
    tranches = _tranches(periode, now)
    tous_resolus = Signalement.objects.filter(statut="resolu").values_list("pk", flat=True)
    dates_rep = [resolus_le[pk] for pk in tous_resolus if pk in resolus_le]
    timeline = [
        {"label": label, "received": Signalement.objects.filter(created_at__gte=d, created_at__lt=f).count(), "fixed": sum(1 for x in dates_rep if d <= x < f)}
        for d, f, label in tranches
    ]

    heat = [[0] * 24 for _ in range(7)]
    for r in rows:
        d = timezone.localtime(r.created_at)
        heat[d.weekday()][d.hour] += 1

    par_cat = defaultdict(lambda: {"count": 0, "fixed": 0, "delays": []})
    for r in rows:
        c = par_cat[r.categorie]
        c["count"] += 1
        if r.pk in delai:
            c["fixed"] += 1
            c["delays"].append(delai[r.pk])
    categories = sorted(
        ({"value": k, "label": CATEGORIES.get(k, k), "count": v["count"], "fixed": v["fixed"], "avg_days": _moyenne(v["delays"])} for k, v in par_cat.items()),
        key=lambda c: -c["count"],
    )

    par_q = defaultdict(lambda: {"total": 0, "open": 0, "fixed": 0, "delays": []})
    for r in rows:
        q = par_q[r.quartier.nom if r.quartier else "Hors quartier"]
        q["total"] += 1
        q["open"] += r.statut != "resolu"
        if r.pk in delai:
            q["fixed"] += 1
            q["delays"].append(delai[r.pk])
    quartiers = sorted(({"name": k, **{x: v[x] for x in ("total", "open", "fixed")}, "avg_days": _moyenne(v["delays"])} for k, v in par_q.items()), key=lambda q: (-q["open"], -q["total"]))

    par_e = defaultdict(lambda: {"active": 0, "fixed": 0, "delays": []})
    for r in rows:
        if not r.equipe:
            continue
        e = par_e[r.equipe.nom]
        e["active"] += r.statut != "resolu"
        if r.pk in delai:
            e["fixed"] += 1
            e["delays"].append(delai[r.pk])
    equipes = sorted(
        (
            {"name": k, "active": v["active"], "fixed": v["fixed"], "avg_days": _moyenne(v["delays"]), "on_time": _pct(sum(1 for d in v["delays"] if d <= OBJECTIF_JOURS), len(v["delays"]))}
            for k, v in par_e.items()
        ),
        key=lambda e: -e["fixed"],
    )

    top = sorted(rows, key=lambda r: -len(r.soutiens.all()))[:5]
    return {
        "periods": [{"value": v, "label": label} for v, label in PERIODES],
        "kpis": {
            "received": len(rows),
            "fixed": len(resolus),
            "rate": _pct(len(resolus), len(rows)),
            "avg_days": _moyenne(list(delai.values())),
            "late": sum(1 for r in rows if r.statut == "ouvert" and r.created_at < now - timedelta(days=OBJECTIF_JOURS)),
            "urgent_open": sum(1 for r in rows if r.priorite == "urgente" and r.statut != "resolu"),
        },
        "timeline": timeline,
        "heatmap": heat,
        "days": JOURS,
        "categories": categories,
        "districts": quartiers,
        "teams": equipes,
        "objective_days": OBJECTIF_JOURS,
        "top_supported": [
            {"title": r.titre, "supports": len(r.soutiens.all()), "status": r.statut, "status_label": r.get_statut_display(), "district": r.quartier.nom if r.quartier else None, "url": reverse("infrastructures:detail", args=[r.pk])}
            for r in top
            if r.soutiens.all()
        ],
    }


# ------------------------------------------------------------------ Bilan citoyen


def _cle(d):
    d = timezone.localtime(d)
    return f"{d.year}-{d.month:02d}"


def _libelle(cle, court=False):
    annee, mois = cle.split("-")
    return MOIS_COURT[int(mois) - 1] if court else f"{MOIS[int(mois) - 1].capitalize()} {annee}"


def _mois_precedents(cle, n):
    annee, mois = map(int, cle.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{annee}-{mois:02d}")
        annee, mois = (annee - 1, 12) if mois == 1 else (annee, mois - 1)
    return out[::-1]


def _par_mois():
    """Totaux de chaque mois : signalements, réparations, participation (salons, sondages)."""
    resolus_le = _dates_resolution()
    mois = defaultdict(lambda: {"reported": 0, "fixed": 0, "delays": [], "people": set(), "categories": Counter(), "messages": 0, "polls": 0, "votes": 0, "districts": Counter(), "teams": defaultdict(list)})
    for r in Signalement.objects.select_related("equipe", "quartier"):
        m = mois[_cle(r.created_at)]
        m["reported"] += 1
        m["people"].add(r.user_id)
        m["categories"][r.categorie] += 1
        if r.quartier:
            m["districts"][r.quartier.nom] += 1
        if r.statut == "resolu" and r.pk in resolus_le:
            f = mois[_cle(resolus_le[r.pk])]
            f["fixed"] += 1
            d = _jours(r.created_at, resolus_le[r.pk])
            f["delays"].append(d)
            if r.equipe:
                f["teams"][r.equipe.nom].append(d)
    for auteur, quartier, cree in Message.objects.filter(type="texte", officiel=False, auteur__isnull=False).values_list("auteur_id", "quartier__nom", "created_at"):
        m = mois[_cle(cree)]
        m["messages"] += 1
        m["people"].add(auteur)
        m["districts"][quartier] += 1
    for sd in Sondage.objects.filter(supprime=False).prefetch_related("votes"):
        m = mois[_cle(sd.created_at)]
        m["polls"] += 1
        votants = [v.user_id for v in sd.votes.all()]
        m["votes"] += len(votants)
        m["people"].update(votants)
    return mois


VIDE = {"reported": 0, "fixed": 0, "delays": [], "people": set(), "categories": Counter(), "messages": 0, "polls": 0, "votes": 0, "districts": Counter(), "teams": {}}


def bilan(choix=None):
    mois = _par_mois()
    courant = _cle(timezone.now())
    disponibles = sorted(set(mois) | {courant}, reverse=True)
    cle = choix if choix in disponibles else courant
    m, p = mois.get(cle, VIDE), mois.get(_mois_precedents(cle, 2)[0], VIDE)
    delai, delai_avant = _moyenne(m["delays"]), _moyenne(p["delays"])
    rapides = [(nom, _moyenne(d)) for nom, d in m["teams"].items() if len(d) >= 2]
    equipe = min(rapides, key=lambda x: x[1]) if rapides else None
    actif = m["districts"].most_common(1)
    return {
        "month": cle,
        "month_label": _libelle(cle),
        "months": [{"value": k, "label": _libelle(k)} for k in disponibles],
        "totals": {"reported": m["reported"], "fixed": m["fixed"], "avg_days": delai, "people": len(m["people"]), "messages": m["messages"], "polls": m["polls"], "votes": m["votes"]},
        "changes": {
            "reported": _variation(m["reported"], p["reported"]),
            "fixed": _variation(m["fixed"], p["fixed"]),
            "people": _variation(len(m["people"]), len(p["people"])),
            # Délai : une baisse est une bonne nouvelle.
            "avg_days": round(delai - delai_avant, 1) if delai is not None and delai_avant is not None else None,
        },
        "series": [{"key": k, "label": _libelle(k, court=True), "reported": mois[k]["reported"] if k in mois else 0, "fixed": mois[k]["fixed"] if k in mois else 0} for k in _mois_precedents(cle, 6)],
        "categories": [{"value": c, "label": CATEGORIES.get(c, c), "count": n, "share": _pct(n, m["reported"])} for c, n in m["categories"].most_common()],
        "fastest_team": {"name": equipe[0], "avg_days": equipe[1]} if equipe else None,
        "most_active": {"name": actif[0][0], "count": actif[0][1]} if actif else None,
    }


def bilan_csv_rows():
    mois = _par_mois()
    cats = [c for c, _ in Signalement.CATEGORIES]
    yield ["Mois", "Signalés", "Réparés", "Délai moyen (jours)", "Citoyens mobilisés", "Messages", "Sondages", "Votes"] + [CATEGORIES[c] for c in cats]
    for cle in sorted(mois):
        m = mois[cle]
        yield [cle, m["reported"], m["fixed"], _moyenne(m["delays"]) or "", len(m["people"]), m["messages"], m["polls"], m["votes"]] + [m["categories"][c] for c in cats]
