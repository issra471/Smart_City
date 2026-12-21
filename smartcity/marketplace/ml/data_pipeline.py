"""Pipeline reproductible de chargement, nettoyage, unification et découpage des 3 catalogues CSV.

Exécution directe :
    python -m marketplace.ml.data_pipeline
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    CATEGORY_MAPPING,
    MAX_PRICE_TND,
    MIN_PRICE_TND,
    OUTLIER_IQR_FACTOR,
    OUTLIER_MIN_GROUP_SIZE,
    PROCESSED_DIR,
    QUALITY_REPORT_JSON,
    QUALITY_REPORT_MD,
    RANDOM_SEED,
    RAW_FILES,
    TEST_CSV,
    TEST_RATIO,
    TRAIN_CSV,
    TRAIN_RATIO,
    UNIFIED_CSV,
    VAL_CSV,
    VAL_RATIO,
)
from .text_utils import (
    detect_bio,
    detect_famille,
    extract_quantity_unit,
    has_arabic,
    is_artisanat_override,
    make_group_key,
    normalize_text,
)

_NUM_RE = re.compile(r"^\d+(?:[.,]\d+)?$")
_VARIABLE_PRICE_RE = re.compile(r"(à\s*partir\s*de|a\s*partir\s*de|plage\s*:|choix\s+des\s+options|options)", re.IGNORECASE)


def _parse_price(raw: str):
    """Convertit une chaîne de prix en float (ou None si invalide)."""
    if raw is None:
        return None
    s = str(raw).replace("\xa0", "").replace(" ", "").strip()
    if not s:
        return None
    # Enlever les suffixes de devise éventuels (DT, TND)
    s = re.sub(r"(?i)(tnd|dt)$", "", s).strip()
    s = s.replace(",", ".")
    if not _NUM_RE.fullmatch(s):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _reconstruct_shifted_row(cells: list, expected_cols: int):
    """Reconstruit une ligne décalée à cause d'un ';' non échappé dans le nom du produit.

    Stratégie : repérer l'indice de la première colonne contenant un prix numérique valide
    au-delà de la position attendue (index 3), puis recoller les fragments du titre.
    """
    # Retirer les cellules vides de fin si elles dépassent le schéma nominal
    cleaned = [c.strip() for c in cells]
    # Chercher la position du premier prix (index 3 attendu : produit, marque, categorie, prix_vente)
    price_idx = None
    for idx in range(3, min(len(cleaned), 7)):
        if _parse_price(cleaned[idx]) is not None:
            price_idx = idx
            break
    if price_idx is None:
        return None
    shift = price_idx - 3
    if shift <= 0:
        return cleaned[:expected_cols]
    # Recoller les morceaux initiaux du titre (indices 0 .. shift)
    titre = ", ".join(p for p in cleaned[: shift + 1] if p)
    rest = cleaned[shift + 1 :]
    reconstructed = [titre] + rest
    while len(reconstructed) < expected_cols:
        reconstructed.append("")
    return reconstructed[:expected_cols]


def _load_source_csv(source: str, path: Path):
    """Charge un CSV source en gérant les colonnes vides finales et les lignes décalées."""
    stats = {
        "source": source,
        "fichier": path.name,
        "lignes_brutes": 0,
        "lignes_decalees_reparees": 0,
        "lignes_decalees_rejetees": 0,
    }
    records = []

    if source == "sevellia":
        expected = 9  # Produit, Vendeur/Marque, Catégorie, Prix vente, Prix normal, Économie, Remise, Dispo, Page
    elif source == "ileycom":
        expected = 8  # Produit, Marque/Vendeur, Catégorie, Prix vente, Prix normal, Économie, Dispo/Note, Page
    elif source == "letsbebio":
        expected = 9  # Produit, Marque, Catégorie, Prix vente, Prix normal, Économie, Remise, Dispo/Note, Page
    else:
        raise ValueError(f"Source inconnue : {source}")

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        _header = next(reader, None)
        for raw_cells in reader:
            if not any(c.strip() for c in raw_cells):
                continue
            stats["lignes_brutes"] += 1
            cells = [c.strip() for c in raw_cells]
            prix_check = _parse_price(cells[3]) if len(cells) > 3 else None

            if prix_check is None:
                fixed = _reconstruct_shifted_row(cells, expected)
                if fixed is None or _parse_price(fixed[3]) is None:
                    stats["lignes_decalees_rejetees"] += 1
                    continue
                cells = fixed
                stats["lignes_decalees_reparees"] += 1
            else:
                cells = cells[:expected]
                while len(cells) < expected:
                    cells.append("")

            if source == "sevellia":
                produit, _marque, cat_src, pv, pn, _econ, _rem, dispo, _page = cells
            elif source == "ileycom":
                produit, _marque, cat_src, pv, pn, _econ, dispo, _page = cells
            else:  # letsbebio
                produit, _marque, cat_src, pv, pn, _econ, _rem, dispo, _page = cells

            records.append(
                {
                    "nom_produit": produit,
                    "categorie_source": cat_src,
                    "prix_vente_raw": pv,
                    "prix_normal_raw": pn,
                    "dispo_note": dispo,
                    "source": source,
                }
            )
    return records, stats


def _split_grouped_70_15_15(df: pd.DataFrame, seed: int = RANDOM_SEED):
    """Découpage groupé reproductible 70 / 15 / 15 par `cle_groupe` (sans fuite de données).

    Les groupes sont répartis par catégorie majoritaire puis mélangés avec la graine fixe
    pour préserver l'équilibre des catégories entre train, validation et test.
    """
    rng = np.random.default_rng(seed)
    # Catégorie majoritaire de chaque groupe
    grp_cat = (
        df.groupby("cle_groupe")["categorie_marketplace"]
        .agg(lambda s: s.mode().iloc[0] if len(s.mode()) else s.iloc[0])
        .reset_index()
    )
    grp_sizes = df.groupby("cle_groupe").size().rename("n").reset_index()
    grp_df = grp_cat.merge(grp_sizes, on="cle_groupe")

    train_groups, val_groups, test_groups = set(), set(), set()
    for _cat, sub in grp_df.groupby("categorie_marketplace"):
        sub_keys = sub["cle_groupe"].to_numpy(copy=True)
        rng.shuffle(sub_keys)
        n_total = len(sub_keys)
        if n_total < 3:
            # Trop peu de groupes : tout dans train pour éviter des ensembles dégénérés
            train_groups.update(sub_keys)
            continue
        n_test = max(1, int(round(n_total * TEST_RATIO)))
        n_val = max(1, int(round(n_total * VAL_RATIO)))
        # S'assurer qu'il reste au moins 1 groupe dans train
        if n_test + n_val >= n_total:
            n_test = 1
            n_val = max(0, n_total - 2)
        test_groups.update(sub_keys[:n_test])
        val_groups.update(sub_keys[n_test : n_test + n_val])
        train_groups.update(sub_keys[n_test + n_val :])

    split = df["cle_groupe"].map(
        lambda k: "test" if k in test_groups else ("val" if k in val_groups else "train")
    )
    out = df.copy()
    out["split"] = split
    # Vérification stricte d'absence de fuite
    tr_k = set(out.loc[out["split"] == "train", "cle_groupe"])
    va_k = set(out.loc[out["split"] == "val", "cle_groupe"])
    te_k = set(out.loc[out["split"] == "test", "cle_groupe"])
    assert not (tr_k & va_k), "Fuite de données détectée entre train et val !"
    assert not (tr_k & te_k), "Fuite de données détectée entre train et test !"
    assert not (va_k & te_k), "Fuite de données détectée entre val et test !"
    return out


def run_pipeline(write_outputs: bool = True):
    """Exécute tout le pipeline de nettoyage et retourne (df_unifie, rapport_dict)."""
    all_records = []
    source_stats = {}

    for source, path in RAW_FILES.items():
        if not path.exists():
            raise FileNotFoundError(f"Fichier CSV introuvable : {path}")
        recs, st = _load_source_csv(source, path)
        all_records.extend(recs)
        source_stats[source] = st

    df = pd.DataFrame(all_records)
    raw_total = sum(s["lignes_brutes"] for s in source_stats.values())

    # Normalisation des textes et extraction des prix effectifs
    df["nom_produit"] = df["nom_produit"].astype(str).str.strip()
    df["nom_normalise"] = df["nom_produit"].apply(normalize_text)
    df["contient_arabe"] = df["nom_produit"].apply(has_arabic).astype(int)
    df["prix_tnd"] = df["prix_vente_raw"].apply(_parse_price)
    df["prix_normal_tnd"] = df["prix_normal_raw"].apply(_parse_price)
    df["prix_normal_tnd"] = df["prix_normal_tnd"].fillna(df["prix_tnd"])
    df["est_promo"] = (df["prix_normal_tnd"] > df["prix_tnd"] * 1.001).astype(int)
    df["est_variable"] = df["dispo_note"].astype(str).apply(lambda s: 1 if _VARIABLE_PRICE_RE.search(s) else 0)

    # Comptage des exclusions avant suppression
    exclusions = Counter()

    # 1. Noms vides ou prix invalides / <= 0
    mask_invalid_price = df["prix_tnd"].isna() | (df["prix_tnd"] <= 0) | (df["nom_normalise"] == "")
    exclusions["prix_invalide_ou_nom_vide"] = int(mask_invalid_price.sum())
    df = df.loc[~mask_invalid_price].copy()

    # 2. Prix variables (« à partir de », « Plage: », « Choix des options »)
    mask_var = df["est_variable"] == 1
    exclusions["prix_variable_exclu"] = int(mask_var.sum())
    df = df.loc[~mask_var].copy()

    # 3. Mapping des catégories vers le référentiel Marketplace
    def map_cat(row):
        src = row["source"]
        cat_s = row["categorie_source"]
        if is_artisanat_override(row["nom_produit"], cat_s, src):
            return "artisanat"
        return CATEGORY_MAPPING.get((src, cat_s), "autre")

    df["categorie_marketplace"] = df.apply(map_cat, axis=1)

    # 4. Extraction quantité / unité standardisée (kg, L ou piece)
    extracted = df["nom_produit"].apply(lambda t: extract_quantity_unit(t))
    df["quantite"] = [x[0] for x in extracted]
    df["unite_std"] = [x[1] for x in extracted]
    df["extraction_source"] = [x[2] for x in extracted]

    # Variable cible : prix par unité standard et son logarithme
    df["prix_unitaire_tnd"] = df["prix_tnd"] / df["quantite"]
    df["log_prix_unitaire"] = np.log(df["prix_unitaire_tnd"])

    # Indicateur bio, famille produit et clé de regroupement
    df["est_bio"] = df.apply(lambda r: int(detect_bio(r["nom_produit"], "", r["categorie_source"])), axis=1)
    df["famille_produit"] = df["nom_produit"].apply(detect_famille)
    df["cle_groupe"] = df["nom_produit"].apply(make_group_key)

    # 5. Suppression des doublons (même nom normalisé + même source)
    before_dup = len(df)
    df = df.drop_duplicates(subset=["nom_normalise", "source"], keep="first").copy()
    exclusions["doublons_intra_source"] = int(before_dup - len(df))

    # 6. Filtrage des prix totaux hors domaine marché local
    mask_abs_out = (df["prix_tnd"] < MIN_PRICE_TND) | (df["prix_tnd"] > MAX_PRICE_TND)
    exclusions["hors_bornes_absolues_tnd"] = int(mask_abs_out.sum())
    df = df.loc[~mask_abs_out].copy()

    # 7. Filtrage des valeurs extrêmes (IQR sur log_prix_unitaire par catégorie + unité)
    keep_mask = pd.Series(True, index=df.index)
    outlier_bounds = {}
    for (cat_m, unit_s), sub in df.groupby(["categorie_marketplace", "unite_std"]):
        if len(sub) < OUTLIER_MIN_GROUP_SIZE:
            continue
        q1 = float(sub["log_prix_unitaire"].quantile(0.25))
        q3 = float(sub["log_prix_unitaire"].quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lo = q1 - OUTLIER_IQR_FACTOR * iqr
        hi = q3 + OUTLIER_IQR_FACTOR * iqr
        bad_idx = sub.index[(sub["log_prix_unitaire"] < lo) | (sub["log_prix_unitaire"] > hi)]
        keep_mask.loc[bad_idx] = False
        outlier_bounds[f"{cat_m}__{unit_s}"] = {
            "n_avant": int(len(sub)),
            "n_exclus": int(len(bad_idx)),
            "borne_basse_tnd_par_unite": round(float(np.exp(lo)), 2),
            "borne_haute_tnd_par_unite": round(float(np.exp(hi)), 2),
        }

    exclusions["outliers_iqr_log_prix_unitaire"] = int((~keep_mask).sum())
    df = df.loc[keep_mask].copy().reset_index(drop=True)

    # 8. Découpage groupé 70 / 15 / 15 sans fuite de données
    df = _split_grouped_70_15_15(df, seed=RANDOM_SEED)

    # Colonnes finales ordonnées (aucune donnée personnelle)
    final_cols = [
        "nom_produit",
        "nom_normalise",
        "cle_groupe",
        "famille_produit",
        "categorie_source",
        "categorie_marketplace",
        "quantite",
        "unite_std",
        "extraction_source",
        "prix_tnd",
        "prix_normal_tnd",
        "prix_unitaire_tnd",
        "log_prix_unitaire",
        "est_bio",
        "est_promo",
        "contient_arabe",
        "source",
        "split",
    ]
    df = df[final_cols]

    # Construction du rapport de qualité
    by_source = {
        src: {
            **source_stats[src],
            "lignes_apres_nettoyage": int((df["source"] == src).sum()),
        }
        for src in RAW_FILES
    }
    by_category = {
        cat: int((df["categorie_marketplace"] == cat).sum())
        for cat in ("alimentaire", "artisanat", "vetements", "services", "autre")
    }
    by_unit = {k: int(v) for k, v in df["unite_std"].value_counts().to_dict().items()}
    by_split = {k: int(v) for k, v in df["split"].value_counts().to_dict().items()}
    by_famille = {k: int(v) for k, v in df["famille_produit"].value_counts().head(20).to_dict().items()}

    report = {
        "graine_aleatoire": RANDOM_SEED,
        "lignes_brutes_total": int(raw_total),
        "lignes_finales_total": int(len(df)),
        "taux_conservation_pct": round(len(df) / max(raw_total, 1) * 100, 1),
        "regles_nettoyage": {
            "bornes_prix_total_tnd": [MIN_PRICE_TND, MAX_PRICE_TND],
            "iqr_factor": OUTLIER_IQR_FACTOR,
            "iqr_min_group_size": OUTLIER_MIN_GROUP_SIZE,
            "ratios_split": {"train": TRAIN_RATIO, "val": VAL_RATIO, "test": TEST_RATIO},
        },
        "exclusions": dict(exclusions),
        "par_source": by_source,
        "par_categorie_marketplace": by_category,
        "par_unite_std": by_unit,
        "par_split": by_split,
        "groupes_uniques": int(df["cle_groupe"].nunique()),
        "produits_bio": int(df["est_bio"].sum()),
        "produits_promo": int(df["est_promo"].sum()),
        "produits_avec_arabe": int(df["contient_arabe"].sum()),
        "extraction_quantite": {k: int(v) for k, v in df["extraction_source"].value_counts().to_dict().items()},
        "top_familles": by_famille,
        "bornes_iqr_groupes": outlier_bounds,
    }

    if write_outputs:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        df.to_csv(UNIFIED_CSV, index=False, sep=";", encoding="utf-8-sig")
        df.loc[df["split"] == "train"].to_csv(TRAIN_CSV, index=False, sep=";", encoding="utf-8-sig")
        df.loc[df["split"] == "val"].to_csv(VAL_CSV, index=False, sep=";", encoding="utf-8-sig")
        df.loc[df["split"] == "test"].to_csv(TEST_CSV, index=False, sep=";", encoding="utf-8-sig")
        QUALITY_REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        QUALITY_REPORT_MD.write_text(_format_quality_md(report), encoding="utf-8")

    return df, report


def _format_quality_md(report: dict) -> str:
    lines = [
        "# Rapport de qualité des données — Phase 1",
        "",
        f"- **Graine aléatoire** : `{report['graine_aleatoire']}`",
        f"- **Lignes brutes totales** : {report['lignes_brutes_total']}",
        f"- **Lignes finales nettoyées** : {report['lignes_finales_total']} ({report['taux_conservation_pct']} %)",
        f"- **Groupes uniques (`cle_groupe`)** : {report['groupes_uniques']}",
        f"- **Produits bio détectés** : {report['produits_bio']}",
        f"- **Produits en promotion (prix de vente effectif utilisé)** : {report['produits_promo']}",
        f"- **Produits contenant de l'arabe** : {report['produits_avec_arabe']}",
        "",
        "## Bilan par source",
        "",
        "| Source | Brutes | Décalées réparées | Décalées rejetées | Finales |",
        "|---|---:|---:|---:|---:|",
    ]
    for src, st in report["par_source"].items():
        lines.append(
            f"| {src} | {st['lignes_brutes']} | {st['lignes_decalees_reparees']} | "
            f"{st['lignes_decalees_rejetees']} | {st['lignes_apres_nettoyage']} |"
        )

    lines += ["", "## Exclusions", ""]
    for k, v in report["exclusions"].items():
        lines.append(f"- `{k}` : **{v}**")

    lines += ["", "## Répartition par catégorie Marketplace", "", "| Catégorie | Nombre |", "|---|---:|"]
    for k, v in report["par_categorie_marketplace"].items():
        lines.append(f"| `{k}` | {v} |")

    lines += ["", "## Répartition par unité standard", ""]
    for k, v in report["par_unite_std"].items():
        lines.append(f"- `{k}` : **{v}**")

    lines += ["", "## Découpage sans fuite (groupé par `cle_groupe`)", ""]
    for k, v in report["par_split"].items():
        lines.append(f"- `{k}` : **{v}**")

    lines += ["", "## Méthode d'extraction quantité/unité", ""]
    for k, v in report["extraction_quantite"].items():
        lines.append(f"- `{k}` : **{v}**")

    lines += ["", "## Règles de filtrage des valeurs extrêmes (IQR sur `log_prix_unitaire`)", ""]
    lines.append(f"- Bornes prix total : `{report['regles_nettoyage']['bornes_prix_total_tnd']}` DT")
    lines.append(f"- Facteur IQR : `{report['regles_nettoyage']['iqr_factor']}` (groupes ≥ {report['regles_nettoyage']['iqr_min_group_size']} lignes)")
    lines.append("")
    lines.append("| Groupe (catégorie__unité) | N avant | Exclus | Borne basse (DT/u) | Borne haute (DT/u) |")
    lines.append("|---|---:|---:|---:|---:|")
    for grp, b in report["bornes_iqr_groupes"].items():
        lines.append(
            f"| `{grp}` | {b['n_avant']} | {b['n_exclus']} | "
            f"{b['borne_basse_tnd_par_unite']:.2f} | {b['borne_haute_tnd_par_unite']:.2f} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    _df, _rep = run_pipeline(write_outputs=True)
    print(f"Pipeline terminé : {_rep['lignes_brutes_total']} brutes -> {_rep['lignes_finales_total']} finales")
    print("Splits :", _rep["par_split"])
    print("Catégories :", _rep["par_categorie_marketplace"])
    print("Unités :", _rep["par_unite_std"])
    print("Exclusions :", _rep["exclusions"])
