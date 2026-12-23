"""Prédiction de la demande et de la disponibilité des véhicules (sprint 3).

Deux modèles d'apprentissage (scikit-learn, gradient boosting avec perte de Poisson, adaptée aux comptages)
prévoient, pour une station, un type de véhicule, un jour de la semaine et une heure :
  - les DÉPARTS : nombre de véhicules qui partent de la station ;
  - les RETOURS : nombre de véhicules qui y arrivent en fin de trajet.
Ils sont entraînés sur l'historique des réservations (commande « entrainer_demande »).

Disponibilité prévue d'une station à l'instant T (règle métier) :
    stock réservable maintenant
  + retours déjà connus avant T (réservations confirmées ou en cours qui arrivent à cette station)
  + retours prévus par le modèle, pas encore réservés, d'ici T
  - départs prévus par le modèle, pas encore réservés, d'ici T
Les réservations déjà faites ont déjà retiré leurs véhicules du stock : on ne retire donc que la demande
prévue qui n'est pas encore réservée (prévision du créneau moins ce qui y est déjà réservé).
Fourchette : les comptages suivent une loi de Poisson, la variance est la somme des flux prévus (intervalle à 80 %).
"""

import logging
import math
import threading
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from django.db.models import Q
from django.utils import timezone

log = logging.getLogger(__name__)

FICHIER = Path(__file__).resolve().parent / "modeles" / "demande.joblib"
HORIZON = timedelta(days=7)  # au-delà, la prévision n'a plus de sens
DUREE_DEFAUT = {"velo": 35, "trottinette": 25, "scooter": 25, "bus": 40}  # minutes, si pas d'historique
Z80 = 1.2816  # quantile de la loi normale pour un intervalle à 80 %
HISTORIQUE_MIN = 30
DEMI_VIE_SEMAINES = 6  # en dessous, la confiance est faible (station récente)
_verrou = threading.Lock()
_cache = {}


# ------------------------------------------------------------------ Données d'entraînement


def _historique():
    """Réservations non annulées : un départ et un retour par réservation, en heure locale."""
    from mobilite.models import Reservation

    lignes = Reservation.objects.exclude(statut="annulee").values("depart_id", "arrivee_id", "transport__type", "nombre", "date_depart", "debut", "fin")
    df = pd.DataFrame(list(lignes))
    if df.empty:
        return df
    df = df.rename(columns={"transport__type": "type"})
    tz = timezone.get_current_timezone()
    df["depart_t"] = pd.to_datetime(df["date_depart"], utc=True).dt.tz_convert(tz)
    duree = (pd.to_datetime(df["fin"], utc=True) - pd.to_datetime(df["debut"], utc=True)).dt.total_seconds() / 60
    df["duree"] = duree.where(duree > 0)
    moyennes = df.groupby("type")["duree"].median()
    df["duree"] = df["duree"].fillna(df["type"].map(moyennes)).fillna(df["type"].map(DUREE_DEFAUT)).fillna(30)
    fin = pd.to_datetime(df["fin"], utc=True).dt.tz_convert(tz)
    df["arrivee_t"] = fin.fillna(df["depart_t"] + pd.to_timedelta(df["duree"], unit="m"))
    return df


def _caracteristiques(station, type_, t, codes):
    """Variables d'entrée du modèle pour des créneaux horaires (t : série de dates locales)."""
    return pd.DataFrame(
        {
            "station": [codes["station"].get(s, np.nan) for s in station],
            "type": [codes["type"].get(x, np.nan) for x in type_],
            "jour": t.dt.dayofweek.to_numpy(),
            "heure": t.dt.hour.to_numpy(),
            "weekend": (t.dt.dayofweek >= 5).astype(int).to_numpy(),
        }
    )


def _grille(df, debut, fin):
    """Tous les créneaux d'une heure × (station, type) connus, avec le nombre de départs et de retours (0 si aucun)."""
    from mobilite.models import Transport

    paires = set(Transport.stock().values_list("station_id", "type")) | set(zip(df["depart_id"], df["type"])) | set(zip(df["arrivee_id"], df["type"]))
    heures = pd.date_range(debut.floor("h"), fin.floor("h"), freq="h")
    grille = pd.MultiIndex.from_product([sorted(paires), heures], names=["paire", "t"]).to_frame(index=False)
    grille[["station", "type"]] = pd.DataFrame(grille.pop("paire").tolist(), index=grille.index)
    deps = df.assign(t=df["depart_t"].dt.floor("h")).groupby(["depart_id", "type", "t"])["nombre"].sum().rename("departs")
    rets = df.assign(t=df["arrivee_t"].dt.floor("h")).groupby(["arrivee_id", "type", "t"])["nombre"].sum().rename("retours")
    grille = grille.join(deps, on=["station", "type", "t"]).join(rets, on=["station", "type", "t"])
    return grille.fillna({"departs": 0, "retours": 0})


def _poids_jusqua(t):
    age = (t.max() - t).dt.total_seconds() / (7 * 86400)
    return np.power(0.5, age / DEMI_VIE_SEMAINES).to_numpy()


def _modele():
    from sklearn.ensemble import HistGradientBoostingRegressor

    # Perte de Poisson : on prévoit des comptages (0, 1, 2… véhicules par heure), souvent nuls.
    return HistGradientBoostingRegressor(loss="poisson", categorical_features=[0, 1], learning_rate=0.06, max_iter=250, max_leaf_nodes=15, min_samples_leaf=40, l2_regularization=1.0, random_state=0)


def entrainer(jours_test=28):
    """Entraîne les deux modèles, les évalue sur les dernières semaines puis les réentraîne sur tout l'historique.

    Renvoie les métriques : erreur moyenne (MAE) par jour et par station/type, comparée à une référence
    naïve (moyenne historique du même jour de la semaine et de la même heure).
    """
    import joblib
    from sklearn.metrics import mean_poisson_deviance

    df = _historique()
    if len(df) < 50:
        raise ValueError("Pas assez de réservations pour entraîner le modèle (50 au minimum).")
    maintenant = pd.Timestamp(timezone.localtime())
    debut, fin = df["depart_t"].min(), min(df["arrivee_t"].max(), maintenant)
    grille = _grille(df[df["depart_t"] <= maintenant], debut, fin)
    codes = {
        "station": {s: i for i, s in enumerate(sorted(grille["station"].unique()))},
        "type": {x: i for i, x in enumerate(sorted(grille["type"].unique()))},
    }
    X = _caracteristiques(grille["station"], grille["type"], grille["t"], codes)

    # Les semaines récentes comptent plus (demi-vie de 6 semaines) : la demande évolue, le modèle suit son niveau actuel.
    poids = _poids_jusqua(grille["t"])

    # Évaluation honnête : on apprend sur le passé et on teste sur les dernières semaines qui ont des données,
    # jamais vues pendant l'apprentissage (un historique peut s'arrêter avant aujourd'hui).
    fin_donnees = df.loc[df["depart_t"] <= maintenant, "depart_t"].quantile(0.99)
    coupure = fin_donnees - pd.Timedelta(days=jours_test)
    app = (grille["t"] < coupure).to_numpy()
    test = ((grille["t"] >= coupure) & (grille["t"] <= fin_donnees)).to_numpy()
    metriques = {"reservations": int(len(df)), "creneaux": int(len(grille)), "jours_test": jours_test, "test_du": str(coupure.date()), "test_au": str(fin_donnees.date())}
    for cible in ("departs", "retours"):
        m = _modele().fit(X[app], grille.loc[app, cible], sample_weight=_poids_jusqua(grille["t"][app]))
        t = grille.loc[test].assign(prevu=m.predict(X[test]), jour=lambda d: d["t"].dt.dayofweek, heure=lambda d: d["t"].dt.hour)
        # Référence naïve : moyenne des 8 dernières semaines au même jour et à la même heure.
        recent = grille.loc[app & (grille["t"] >= coupure - pd.Timedelta(weeks=8)).to_numpy()]
        ref = recent.assign(jour=lambda d: d["t"].dt.dayofweek, heure=lambda d: d["t"].dt.hour).groupby(["station", "type", "jour", "heure"])[cible].mean().rename("ref")
        t = t.join(ref, on=["station", "type", "jour", "heure"]).fillna({"ref": 0})
        # Déviance de Poisson : l'indicateur adapté aux comptages rares (une prévision « 0 » là où un véhicule part
        # est lourdement pénalisée). Erreur absolue moyenne par station et par semaine : lisible par l'administration.
        par_semaine = t.assign(s=t["t"].dt.tz_localize(None).dt.to_period("W")).groupby(["station", "s"])[[cible, "prevu", "ref"]].sum()
        profil = t.groupby("heure")[[cible, "prevu"]].sum()
        metriques[cible] = {
            "deviance_modele": round(float(mean_poisson_deviance(t[cible], np.clip(t["prevu"], 1e-6, None))), 4),
            "deviance_reference": round(float(mean_poisson_deviance(t[cible], np.clip(t["ref"], 1e-6, None))), 4),
            "mae_semaine_modele": round(float((par_semaine["prevu"] - par_semaine[cible]).abs().mean()), 2),
            "mae_semaine_reference": round(float((par_semaine["ref"] - par_semaine[cible]).abs().mean()), 2),
            "moyenne_semaine": round(float(par_semaine[cible].mean()), 2),
            "correlation_horaire": round(float(np.corrcoef(profil["prevu"], profil[cible])[0, 1]), 2),
            "total_reel": round(float(t[cible].sum()), 1),
            "total_prevu": round(float(t["prevu"].sum()), 1),
        }

    modeles = {cible: _modele().fit(X, grille[cible], sample_weight=poids) for cible in ("departs", "retours")}
    historique = df.groupby("depart_id").size().add(df.groupby("arrivee_id").size(), fill_value=0)
    duree = df.groupby("type")["duree"].median().round(1).to_dict()
    paquet = {
        "modeles": modeles,
        "codes": codes,
        "duree": duree,
        "historique": {int(k): int(v) for k, v in historique.items()},
        "metriques": metriques,
        "entraine_le": timezone.now().isoformat(),
        # Un modèle enregistré n'est garanti qu'avec la version de scikit-learn qui l'a créé.
        "sklearn": _version_sklearn(),
    }
    FICHIER.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(paquet, FICHIER)
    _cache.clear()
    return metriques


def _version_sklearn():
    import sklearn

    return sklearn.__version__


def _lire():
    """Le modèle enregistré, ou None s'il est illisible ou créé par une autre version de scikit-learn."""
    import warnings

    import joblib

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # l'écart de version est vérifié juste après, sans avertissement inutile
            paquet = joblib.load(FICHIER)
    except Exception:  # fichier abîmé ou incompatible : on le refait plutôt que de casser la page
        log.warning("Modèle de demande illisible : réentraînement.", exc_info=True)
        return None
    if not isinstance(paquet, dict) or paquet.get("sklearn") != _version_sklearn():
        log.info("Modèle de demande créé avec scikit-learn %s : réentraînement.", paquet.get("sklearn") if isinstance(paquet, dict) else "?")
        return None
    return paquet


def _charger():
    """Modèle en mémoire ; entraîné automatiquement s'il n'existe pas, s'il a plus d'une semaine
    ou s'il a été créé par une autre version de scikit-learn (après un changement de requirements.txt)."""
    with _verrou:
        mtime = FICHIER.stat().st_mtime if FICHIER.exists() else None
        frais = mtime is not None and timezone.now().timestamp() - mtime <= 7 * 86400
        if frais and _cache.get("mtime") == mtime:
            return _cache["paquet"]
        paquet = _lire() if frais else None
        if paquet is None:
            try:
                entrainer()
            except ValueError:
                return None
            mtime = FICHIER.stat().st_mtime
            paquet = _lire()
            if paquet is None:
                return None
        _cache.update(mtime=mtime, paquet=paquet)
        return paquet


# ------------------------------------------------------------------ Prévision


def _flux(paquet, station_id, types, heures):
    """Départs et retours prévus par le modèle, par type et par créneau horaire."""
    n = len(heures)
    lignes = pd.DataFrame({"type": np.repeat(types, n), "t": pd.Series(list(heures) * len(types))})
    X = _caracteristiques([station_id] * len(lignes), lignes["type"], lignes["t"], paquet["codes"])
    lignes["departs"] = np.clip(paquet["modeles"]["departs"].predict(X), 0, None)
    lignes["retours"] = np.clip(paquet["modeles"]["retours"].predict(X), 0, None)
    return lignes


def _affluence(paquet, station_id, types, quand):
    """Départs prévus à l'heure demandée comparés à la moyenne de la semaine : « calme », « normale » ou « forte »."""
    lundi = (pd.Timestamp(quand).floor("h") - pd.Timedelta(days=quand.weekday(), hours=quand.hour))
    semaine = pd.date_range(lundi, periods=7 * 24, freq="h")
    flux = _flux(paquet, station_id, types, semaine)
    h = pd.Timestamp(quand).floor("h")
    resultat = {}
    for type_ in types:
        f = flux[flux["type"] == type_]
        moyenne, ici = f["departs"].mean(), f.loc[f["t"] == h, "departs"].iloc[0]
        ratio = ici / moyenne if moyenne > 1e-6 else 1
        resultat[type_] = "forte" if ratio >= 1.8 else "calme" if ratio <= 0.5 else "normale"
    return resultat


def _reservations_connues(station, types, maintenant, quand, duree):
    """Réservations déjà faites : elles ont déjà retiré leurs véhicules du stock ; leurs retours ici sont connus.

    Renvoie (départs déjà réservés par (type, heure), retours déjà en route par (type, heure),
    liste des retours connus (type, heure d'arrivée, nombre)).
    """
    from mobilite.models import Reservation

    actives = Reservation.objects.filter(statut__in=("confirmee", "en_cours"), transport__type__in=types).filter(Q(depart=station) | Q(arrivee=station)).select_related("transport")
    deja_departs, deja_retours, retours_connus = {}, {}, []
    # Une réservation confirmée dont le créneau de déverrouillage est passé ne partira plus : on l'ignore.
    encore_valides = Q(statut="en_cours") | Q(date_depart__gte=maintenant - Reservation.RETARD)
    for r in actives.filter(encore_valides, date_depart__lt=quand + timedelta(hours=2)):
        type_ = r.transport.type
        if r.depart_id == station.pk:
            h = pd.Timestamp(timezone.localtime(r.date_depart)).floor("h")
            deja_departs[(type_, h)] = deja_departs.get((type_, h), 0) + r.nombre
        if r.arrivee_id == station.pk:
            arrivee = timezone.localtime(r.date_depart) + timedelta(minutes=duree.get(type_, DUREE_DEFAUT.get(type_, 30)))
            if r.statut == "en_cours" and r.debut:
                arrivee = max(timezone.localtime(r.debut) + timedelta(minutes=duree.get(type_, 30)), maintenant)
            h = pd.Timestamp(arrivee).floor("h")
            deja_retours[(type_, h)] = deja_retours.get((type_, h), 0) + r.nombre
            retours_connus.append((type_, arrivee, r.nombre))
    return deja_departs, deja_retours, retours_connus


def _projection(station, stock, paquet, maintenant, quand):
    """Disponibilité prévue heure par heure de chaque type de la station, de maintenant jusqu'à « quand ».

    stock : {type: Transport}. Renvoie {type: {actuel, prevu, variance, connus, departs, retours, points}} ;
    chaque point : début du créneau (h), fin du créneau (fin), disponibilité attendue et variance cumulée.
    """
    types = sorted(stock)
    duree = (paquet or {}).get("duree", {})

    # Créneaux horaires entre maintenant et « quand » : la part restante de l'heure en cours compte au prorata.
    heures = pd.date_range(pd.Timestamp(maintenant).floor("h"), pd.Timestamp(quand).floor("h"), freq="h")
    poids = np.ones(len(heures))
    poids[0] = max(0.0, 1 - (maintenant.minute / 60))
    if len(heures) > 1:
        poids[-1] = quand.minute / 60
    else:
        poids[0] = max(0.0, (quand - maintenant).total_seconds() / 3600)

    deja_departs, deja_retours, retours_connus = _reservations_connues(station, types, maintenant, quand, duree)
    flux = _flux(paquet, station.pk, types, heures).set_index(["type", "t"]) if paquet else None
    resultat = {}
    for type_ in types:
        dispo = float(stock[type_].unites_disponibles)
        dep = ret = variance = 0.0
        points = []
        for i, h in enumerate(heures):
            if flux is not None:
                ligne = flux.loc[(type_, h)]
                # Demande pas encore réservée : la prévision du créneau moins ce qui y est déjà réservé.
                d = max(0.0, ligne["departs"] - deja_departs.get((type_, h), 0)) * poids[i]
                rt = max(0.0, ligne["retours"] - deja_retours.get((type_, h), 0)) * poids[i]
                dep, ret, variance = dep + d, ret + rt, variance + d + rt
            fin = min(h + pd.Timedelta(hours=1), pd.Timestamp(quand))
            connus_h = sum(n for x, a, n in retours_connus if x == type_ and pd.Timestamp(a) <= fin)
            # base : stock + retours déjà réservés (certains) ; dep et ret : flux prévus par le modèle (incertains).
            points.append({"h": h, "fin": fin, "dispo": float(max(0.0, dispo + connus_h + ret - dep)), "variance": float(variance), "base": dispo + connus_h, "departs": float(dep), "retours_prevus": float(ret)})
        connus = sum(n for x, a, n in retours_connus if x == type_ and a <= quand)
        resultat[type_] = {
            "actuel": stock[type_].unites_disponibles,
            "prevu": float(max(0.0, dispo + connus + ret - dep)),
            "variance": float(variance),
            "connus": int(connus),
            "departs": float(dep),
            "retours": float(ret),
            "points": points,
        }
    return resultat


def _confiance(paquet, station_id):
    historique = (paquet or {}).get("historique", {}).get(station_id, 0)
    return "faible" if not paquet or historique < HISTORIQUE_MIN else "moyenne" if historique < 120 else "bonne"


def prevoir_station(station, quand, nombre=1):
    """Disponibilité prévue de chaque type de véhicule d'une station à l'instant « quand » (aware).

    Renvoie une liste de dicts : type, actuel, prevu, bas, haut, niveau (« large », « juste », « rupture »),
    detail (retours connus, retours et départs prévus) et profil horaire (disponibilité heure par heure).
    """
    from mobilite.models import Transport

    maintenant = timezone.localtime()
    quand = timezone.localtime(quand)
    if quand < maintenant - timedelta(minutes=5):
        raise ValueError("Cette heure est déjà passée.")
    if quand > maintenant + HORIZON:
        raise ValueError("La prévision est possible jusqu'à 7 jours à l'avance.")

    stock = {t.type: t for t in Transport.stock().filter(station=station)}
    if not stock:
        return []
    paquet = _charger()
    projection = _projection(station, stock, paquet, maintenant, quand)
    affluence = _affluence(paquet, station.pk, sorted(stock), quand) if paquet else {}
    confiance = _confiance(paquet, station.pk)
    resultats = []
    for type_, p in projection.items():
        ecart = Z80 * math.sqrt(p["variance"])
        bas, haut = max(0, math.floor(p["prevu"] - ecart)), max(0, math.ceil(p["prevu"] + ecart))
        arrondi = int(round(p["prevu"]))
        niveau = "rupture" if arrondi < nombre else "juste" if bas < nombre or arrondi <= nombre + 1 else "large"
        resultats.append(
            {
                "type": type_,
                "type_label": stock[type_].get_type_display(),
                "actuel": p["actuel"],
                "prevu": arrondi,
                "bas": min(bas, arrondi),
                "haut": max(haut, arrondi),
                "niveau": niveau,
                "detail": {"retours_connus": p["connus"], "retours_prevus": round(p["retours"], 1), "departs_prevus": round(p["departs"], 1)},
                "affluence": affluence.get(type_, "normale"),
                "profil": [{"heure": pt["h"].strftime("%H:%M"), "jour": pt["h"].strftime("%Y-%m-%d"), "dispo": round(pt["dispo"], 1)} for pt in p["points"][-12:]],
                "confiance": confiance,
            }
        )
    return resultats


def projection_reseau(heures, types=None):
    """Toutes les stations sur les `heures` prochaines heures, pour le rééquilibrage.

    Renvoie (liste de {station, type, transport, actuel, prevu, departs, retours, points, confiance}, modèle chargé ?).
    """
    from mobilite.models import Station, Transport

    maintenant = timezone.localtime()
    quand = maintenant + timedelta(hours=heures)
    paquet = _charger()
    stocks = {}
    lignes = Transport.stock()
    if types:
        lignes = lignes.filter(type__in=types)
    for t in lignes:
        stocks.setdefault(t.station_id, {})[t.type] = t
    resultats = []
    for station in Station.objects.filter(pk__in=stocks):
        confiance = _confiance(paquet, station.pk)
        for type_, p in _projection(station, stocks[station.pk], paquet, maintenant, quand).items():
            resultats.append({"station": station, "type": type_, "transport": stocks[station.pk][type_], "confiance": confiance, **p})
    return resultats, paquet is not None
