"""Entraînement, comparaison, calibration et évaluation des modèles d'estimation de prix.

Exécution directe :
    python -m marketplace.ml.train
Ou via Django :
    python manage.py train_price_model
"""
import argparse
import json
import tempfile
from datetime import datetime, timezone

import joblib
import matplotlib
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.compose import ColumnTransformer
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import ElasticNet, Ridge
from sklearn.metrics import f1_score, mean_absolute_error, precision_score, r2_score, recall_score
from sklearn.model_selection import GridSearchCV, GroupKFold, learning_curve
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import (
    ARTIFACTS_DIR,
    BASELINE_ARTIFACT,
    DOCS_DIR,
    INTERVAL_QUANTILE_HIGH,
    INTERVAL_QUANTILE_LOW,
    MARGE_BASSE_DEFAUT,
    MARGE_HAUTE_DEFAUT,
    METADATA_ARTIFACT,
    METRICS_REPORT_MD,
    MIN_SAMPLES_CATEGORY_UNIT,
    MIN_SAMPLES_FAMILY,
    MODEL_ARTIFACT,
    MODEL_VERSION,
    RANDOM_SEED,
    TEST_CSV,
    TRAIN_CSV,
    VAL_CSV,
)
from .data_pipeline import run_pipeline


class BaselineMedianRegressor(BaseEstimator, RegressorMixin):
    """Baseline interprétable : médiane du log(prix unitaire) par famille+unité, puis catégorie+unité, puis unité."""

    def fit(self, df: pd.DataFrame, y: np.ndarray):
        work = df.copy()
        work["_y"] = y
        self.global_med_ = float(np.median(y))
        self.unit_med_ = work.groupby("unite_std")["_y"].median().to_dict()
        self.unit_cnt_ = work.groupby("unite_std")["_y"].count().to_dict()

        self.cat_unit_med_ = {
            f"{k[0]}__{k[1]}": float(v)
            for k, v in work.groupby(["categorie_marketplace", "unite_std"])["_y"].median().items()
        }
        self.cat_unit_cnt_ = {
            f"{k[0]}__{k[1]}": int(v)
            for k, v in work.groupby(["categorie_marketplace", "unite_std"])["_y"].count().items()
        }

        self.fam_unit_med_ = {
            f"{k[0]}__{k[1]}": float(v)
            for k, v in work.groupby(["famille_produit", "unite_std"])["_y"].median().items()
        }
        self.fam_unit_cnt_ = {
            f"{k[0]}__{k[1]}": int(v)
            for k, v in work.groupby(["famille_produit", "unite_std"])["_y"].count().items()
        }
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        preds = []
        for _, row in df.iterrows():
            u = row["unite_std"]
            fk = f"{row['famille_produit']}__{u}"
            ck = f"{row['categorie_marketplace']}__{u}"
            if fk in self.fam_unit_med_ and self.fam_unit_cnt_.get(fk, 0) >= MIN_SAMPLES_FAMILY and row["famille_produit"] != "autre_famille":
                preds.append(self.fam_unit_med_[fk])
            elif ck in self.cat_unit_med_ and self.cat_unit_cnt_.get(ck, 0) >= MIN_SAMPLES_CATEGORY_UNIT:
                preds.append(self.cat_unit_med_[ck])
            elif u in self.unit_med_:
                preds.append(self.unit_med_[u])
            else:
                preds.append(self.global_med_)
        return np.array(preds, dtype=float)

    def to_json_dict(self) -> dict:
        return {
            "global_log_median": round(self.global_med_, 6),
            "unit_log_median": {k: round(float(v), 6) for k, v in self.unit_med_.items()},
            "unit_counts": {k: int(v) for k, v in self.unit_cnt_.items()},
            "category_unit_log_median": {k: round(float(v), 6) for k, v in self.cat_unit_med_.items()},
            "category_unit_counts": {k: int(v) for k, v in self.cat_unit_cnt_.items()},
            "family_unit_log_median": {k: round(float(v), 6) for k, v in self.fam_unit_med_.items()},
            "family_unit_counts": {k: int(v) for k, v in self.fam_unit_cnt_.items()},
        }


def _prepare_features_df(df: pd.DataFrame) -> pd.DataFrame:
    """Sélectionne uniquement les variables connues à la publication (ni vendeur ni source)."""
    out = pd.DataFrame(index=df.index)
    out["nom_normalise"] = df["nom_normalise"].fillna("").astype(str)
    out["categorie_marketplace"] = df["categorie_marketplace"].fillna("autre").astype(str)
    out["unite_std"] = df["unite_std"].fillna("piece").astype(str)
    out["log_quantite"] = np.log(np.clip(df["quantite"].astype(float), 1e-4, None))
    out["est_bio"] = df["est_bio"].astype(float)
    return out


def _make_sparse_preprocessor() -> ColumnTransformer:
    """Préprocesseur creux pour modèles linéaires (TF-IDF mots FR/AR + n-grammes de caractères + cat + num)."""
    # (?u)\b[\w\u0600-\u06FF]{2,}\b capture à la fois le français et l'arabe normalisés
    tfidf_word = TfidfVectorizer(
        token_pattern=r"(?u)\b[a-z0-9\u0600-\u06FF]{2,}\b",
        ngram_range=(1, 2),
        min_df=2,
        max_features=4000,
        sublinear_tf=True,
    )
    tfidf_char = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=3,
        max_features=4000,
        sublinear_tf=True,
    )
    return ColumnTransformer(
        transformers=[
            ("tfidf_word", tfidf_word, "nom_normalise"),
            ("tfidf_char", tfidf_char, "nom_normalise"),
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["categorie_marketplace", "unite_std"]),
            ("num", StandardScaler(), ["log_quantite", "est_bio"]),
        ],
        remainder="drop",
    )


def _make_dense_preprocessor(n_components: int = 80) -> Pipeline:
    """Préprocesseur dense (SVD tronquée sur TF-IDF) pour Gradient Boosting et MLP."""
    sparse_pre = _make_sparse_preprocessor()
    return Pipeline(
        steps=[
            ("sparse", sparse_pre),
            ("svd", TruncatedSVD(n_components=n_components, random_state=RANDOM_SEED)),
            ("scale", StandardScaler()),
        ]
    )


def _compute_metrics(df_eval: pd.DataFrame, y_log_true: np.ndarray, y_log_pred: np.ndarray) -> dict:
    """Calcule MAE (DT total), MAPE (%), médiane erreur relative (%) et R² sur log(prix unitaire)."""
    qty = df_eval["quantite"].astype(float).to_numpy()
    prix_true = np.exp(y_log_true) * qty
    prix_pred = np.exp(y_log_pred) * qty

    rel_err = np.abs(prix_true - prix_pred) / np.clip(prix_true, 1e-6, None)
    return {
        "n": int(len(y_log_true)),
        "mae_dt": round(float(mean_absolute_error(prix_true, prix_pred)), 2),
        "mape_pct": round(float(np.mean(rel_err) * 100), 2),
        "median_rel_err_pct": round(float(np.median(rel_err) * 100), 2),
        "r2_log": round(float(r2_score(y_log_true, y_log_pred)), 4) if len(y_log_true) > 1 else None,
        "rmse_log": round(float(np.sqrt(np.mean((y_log_true - y_log_pred) ** 2))), 4),
    }


def _evaluate_group_table(df_eval: pd.DataFrame, y_log_true: np.ndarray, y_log_pred: np.ndarray, group_col: str) -> dict:
    results = {}
    for val, sub in df_eval.groupby(group_col):
        pos = df_eval.index.get_indexer(sub.index)
        results[str(val)] = _compute_metrics(sub, y_log_true[pos], y_log_pred[pos])
    return results


def _calibrate_alert_margins(y_val_log: np.ndarray, y_val_pred_log: np.ndarray, q_low: float, q_high: float):
    """Calibre les marges haute et basse sur la validation pour garder peu de faux positifs (~3-5%)."""
    prix_true = np.exp(y_val_log)
    prix_pred = np.exp(y_val_pred_log)
    p_bas = prix_pred * np.exp(q_low)
    p_haut = prix_pred * np.exp(q_high)

    # Grille de marges candidates (plus la marge est large, moins il y a de faux positifs)
    candidates_hi = [1.10, 1.15, 1.20, 1.25, 1.35, 1.50]
    candidates_lo = [0.90, 0.85, 0.80, 0.75, 0.65, 0.55]

    best = (MARGE_BASSE_DEFAUT, MARGE_HAUTE_DEFAUT, -1.0, 1.0)
    for m_hi in candidates_hi:
        for m_lo in candidates_lo:
            fp_rate = float(np.mean((prix_true > p_haut * m_hi) | (prix_true < p_bas * m_lo)))
            if fp_rate > 0.05:
                continue
            # Taux de détection sur anomalies simulées sur la validation (×2, ×3, ÷2, ÷3)
            detected = []
            for factor in (2.0, 3.0, 0.5, 1.0 / 3.0):
                p_anom = prix_true * factor
                hit = (p_anom > p_haut * m_hi) | (p_anom < p_bas * m_lo)
                detected.append(hit)
            recall_anom = float(np.mean(np.concatenate(detected)))
            # Objectif : bon rappel sur anomalies avec faux positifs <= 5%
            precision_proxy = recall_anom / max(recall_anom + fp_rate * 4.0, 1e-6)
            f1 = 2 * precision_proxy * recall_anom / max(precision_proxy + recall_anom, 1e-6)
            if f1 > best[2]:
                best = (m_lo, m_hi, f1, fp_rate)

    return round(float(best[0]), 2), round(float(best[1]), 2), round(float(best[3]) * 100, 2)


def _test_simulated_anomalies(df_test: pd.DataFrame, y_test_log: np.ndarray, y_test_pred_log: np.ndarray, q_low: float, q_high: float, marge_basse: float, marge_haute: float) -> dict:
    """Évalue la détection d'alerte sur des anomalies simulées sur le jeu de test (×2, ×3, ÷2, ÷3)."""
    qty = df_test["quantite"].astype(float).to_numpy()
    prix_real = np.exp(y_test_log) * qty
    prix_est = np.exp(y_test_pred_log) * qty
    p_bas = prix_est * np.exp(q_low)
    p_haut = prix_est * np.exp(q_high)

    def alert_flag(prices):
        return ((prices > p_haut * marge_haute) | (prices < p_bas * marge_basse)).astype(int)

    normal_pred = alert_flag(prix_real)
    fpr = float(np.mean(normal_pred))

    results = {
        "taux_faux_positifs_normal_pct": round(fpr * 100, 2),
        "n_normal": int(len(prix_real)),
        "scenarios": {},
    }

    y_true_all = [np.zeros(len(prix_real), dtype=int)]
    y_pred_all = [normal_pred]

    for label, factor in (("x2", 2.0), ("x3", 3.0), ("div2", 0.5), ("div3", 1.0 / 3.0)):
        anom_pred = alert_flag(prix_real * factor)
        y_t = np.concatenate([np.zeros(len(prix_real), dtype=int), np.ones(len(prix_real), dtype=int)])
        y_p = np.concatenate([normal_pred, anom_pred])
        y_true_all.append(np.ones(len(prix_real), dtype=int))
        y_pred_all.append(anom_pred)
        results["scenarios"][label] = {
            "precision_pct": round(float(precision_score(y_t, y_p, zero_division=0)) * 100, 2),
            "rappel_pct": round(float(recall_score(y_t, y_p, zero_division=0)) * 100, 2),
            "f1_pct": round(float(f1_score(y_t, y_p, zero_division=0)) * 100, 2),
        }

    yt_glob = np.concatenate(y_true_all)
    yp_glob = np.concatenate(y_pred_all)
    results["global_combine"] = {
        "precision_pct": round(float(precision_score(yt_glob, yp_glob, zero_division=0)) * 100, 2),
        "rappel_pct": round(float(recall_score(yt_glob, yp_glob, zero_division=0)) * 100, 2),
        "f1_pct": round(float(f1_score(yt_glob, yp_glob, zero_division=0)) * 100, 2),
    }
    return results


def _save_plots(estimator, X_train, y_train, groups_train, df_test, y_test_log, y_test_pred_log, model_label: str):
    """Génère et sauvegarde les courbes d'apprentissage et le graphique prédit vs réel."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Graphique Prédit vs Réel (échelle log et prix total DT)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), dpi=140)
    # Gauche : log(prix unitaire)
    ax = axes[0]
    ax.scatter(y_test_log, y_test_pred_log, alpha=0.55, s=28, color="#087a5b", edgecolors="none")
    mn = min(float(y_test_log.min()), float(y_test_pred_log.min()))
    mx = max(float(y_test_log.max()), float(y_test_pred_log.max()))
    ax.plot([mn, mx], [mn, mx], "--", color="#e0603a", linewidth=1.6, label="Idéal (y = ŷ)")
    ax.set_xlabel("Log(prix unitaire réel)")
    ax.set_ylabel("Log(prix unitaire prédit)")
    ax.set_title(f"{model_label} — Log du prix unitaire (Test)")
    ax.legend()
    ax.grid(alpha=0.25)

    # Droite : prix total DT (échelle log-log pour lisibilité)
    ax = axes[1]
    qty = df_test["quantite"].astype(float).to_numpy()
    pt = np.exp(y_test_log) * qty
    pp = np.exp(y_test_pred_log) * qty
    ax.scatter(pt, pp, alpha=0.55, s=28, color="#0b2a23", edgecolors="none")
    mn2 = max(1.0, min(float(pt.min()), float(pp.min())))
    mx2 = max(float(pt.max()), float(pp.max()))
    ax.plot([mn2, mx2], [mn2, mx2], "--", color="#e0603a", linewidth=1.6, label="Idéal")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Prix réel (DT, échelle log)")
    ax.set_ylabel("Prix prédit (DT, échelle log)")
    ax.set_title(f"{model_label} — Prix total en DT (Test)")
    ax.legend()
    ax.grid(alpha=0.25, which="both")

    plt.tight_layout()
    plt.savefig(ARTIFACTS_DIR / "pred_vs_real.png")
    plt.close(fig)

    # 2. Courbe d'apprentissage (validation croisée groupée sur le jeu d'entraînement)
    try:
        gkf = GroupKFold(n_splits=5)
        train_sizes, train_scores, val_scores = learning_curve(
            estimator,
            X_train,
            y_train,
            groups=groups_train,
            cv=gkf,
            scoring="neg_root_mean_squared_error",
            train_sizes=np.linspace(0.25, 1.0, 5),
            n_jobs=1,
        )
        fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=140)
        tr_mean = -train_scores.mean(axis=1)
        tr_std = train_scores.std(axis=1)
        va_mean = -val_scores.mean(axis=1)
        va_std = val_scores.std(axis=1)
        ax.plot(train_sizes, tr_mean, "o-", color="#087a5b", label="Train RMSE (log)")
        ax.fill_between(train_sizes, tr_mean - tr_std, tr_mean + tr_std, alpha=0.15, color="#087a5b")
        ax.plot(train_sizes, va_mean, "o-", color="#e0603a", label="Validation croisée groupée RMSE (log)")
        ax.fill_between(train_sizes, va_mean - va_std, va_mean + va_std, alpha=0.15, color="#e0603a")
        ax.set_xlabel("Nombre d'exemples d'entraînement")
        ax.set_ylabel("RMSE sur log(prix unitaire)")
        ax.set_title(f"Courbe d'apprentissage — {model_label}")
        ax.legend()
        ax.grid(alpha=0.25)
        plt.tight_layout()
        plt.savefig(ARTIFACTS_DIR / "learning_curves.png")
        plt.close(fig)
    except Exception as exc:
        print(f"Avertissement : impossible de tracer la courbe d'apprentissage ({exc})")


def _optional_boosting_estimator():
    """Utilise LightGBM ou XGBoost s'ils sont installés, sinon HistGradientBoostingRegressor (scikit-learn)."""
    try:
        from lightgbm import LGBMRegressor
        return "lightgbm", LGBMRegressor(random_state=RANDOM_SEED, verbosity=-1, n_estimators=200), {
            "model__num_leaves": [15, 31],
            "model__learning_rate": [0.05, 0.1],
            "model__min_child_samples": [10, 20],
        }
    except ImportError:
        pass
    try:
        from xgboost import XGBRegressor
        return "xgboost", XGBRegressor(random_state=RANDOM_SEED, verbosity=0, n_estimators=200), {
            "model__max_depth": [3, 5],
            "model__learning_rate": [0.05, 0.1],
            "model__min_child_weight": [5, 10],
        }
    except ImportError:
        pass
    return "sklearn_hgb", HistGradientBoostingRegressor(random_state=RANDOM_SEED, max_iter=200), {
        "model__max_depth": [4, 6],
        "model__learning_rate": [0.05, 0.08],
        "model__min_samples_leaf": [15, 25],
    }


def _check_pretrained_multilingual_status() -> dict:
    """Vérifie si un modèle d'embeddings multilingues est disponible localement sans téléchargement réseau."""
    import os
    from pathlib import Path

    hf_home = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface"))
    hub_dir = hf_home / "hub"
    local_models = []
    if hub_dir.is_dir():
        for entry in hub_dir.iterdir():
            name = entry.name.lower()
            if any(k in name for k in ("minilm", "camembert", "xlm", "multilingual", "e5", "labse", "bge")):
                local_models.append(entry.name)
    return {
        "disponible_localement": bool(local_models),
        "modeles_cache_trouves": local_models,
        "note": (
            "Aucun modèle d'embeddings multilingue pré-entraîné en cache local (exécution strictement hors ligne)."
            if not local_models
            else f"Modèles détectés en cache local : {', '.join(local_models)}."
        ),
    }


def train_and_evaluate():
    """Orchestre Phase 1 (si nécessaire) + Phase 2 complète."""
    if not (TRAIN_CSV.exists() and VAL_CSV.exists() and TEST_CSV.exists()):
        print("Splits introuvables : exécution préalable du pipeline de données...")
        _, quality_report = run_pipeline(write_outputs=True)
    else:
        _, quality_report = run_pipeline(write_outputs=True)

    df_train = pd.read_csv(TRAIN_CSV, sep=";", encoding="utf-8-sig")
    df_val = pd.read_csv(VAL_CSV, sep=";", encoding="utf-8-sig")
    df_test = pd.read_csv(TEST_CSV, sep=";", encoding="utf-8-sig")

    X_train = _prepare_features_df(df_train)
    X_val = _prepare_features_df(df_val)
    X_test = _prepare_features_df(df_test)

    y_train = df_train["log_prix_unitaire"].to_numpy(dtype=float)
    y_val = df_val["log_prix_unitaire"].to_numpy(dtype=float)
    y_test = df_test["log_prix_unitaire"].to_numpy(dtype=float)
    groups_train = df_train["cle_groupe"].to_numpy()

    gkf = GroupKFold(n_splits=5)

    print(f"Jeux chargés — train: {len(df_train)}, val: {len(df_val)}, test: {len(df_test)}", flush=True)

    # Cache temporaire pour éviter de recalculer TF-IDF/SVD à chaque combinaison d'hyperparamètres
    # (scikit-learn isole strictement les données par pli : aucune fuite de données).
    with tempfile.TemporaryDirectory() as cache_dir:
        return _run_training_with_cache(
            df_train, df_val, df_test, X_train, X_val, X_test,
            y_train, y_val, y_test, groups_train, gkf, quality_report, cache_dir,
        )


def _run_training_with_cache(
    df_train, df_val, df_test, X_train, X_val, X_test,
    y_train, y_val, y_test, groups_train, gkf, quality_report, cache_dir,
):
    # 1. Baseline médiane par famille/catégorie/unité
    baseline = BaselineMedianRegressor().fit(df_train, y_train)
    val_pred_base = baseline.predict(df_val)
    base_val_metrics = _compute_metrics(df_val, y_val, val_pred_base)
    print(f"[Baseline Médiane] Val RMSE_log={base_val_metrics['rmse_log']} R²={base_val_metrics['r2_log']} MAPE={base_val_metrics['mape_pct']}%", flush=True)

    candidates = [
        {
            "key": "baseline_median",
            "label": "Baseline (médiane famille/catégorie/unité)",
            "estimator": baseline,
            "best_params": {},
            "cv_rmse_log": None,
            "val_metrics": base_val_metrics,
            "val_pred": val_pred_base,
        }
    ]

    # 2a. Ridge TF-IDF (mots FR/AR + char n-grams + cat + log_qte + unité + bio)
    ridge_pipe = Pipeline([("pre", _make_sparse_preprocessor()), ("model", Ridge(random_state=RANDOM_SEED))], memory=cache_dir)
    ridge_gs = GridSearchCV(
        ridge_pipe,
        {"model__alpha": [0.5, 1.0, 2.0, 5.0, 10.0]},
        cv=gkf,
        scoring="neg_root_mean_squared_error",
        n_jobs=1,
    )
    ridge_gs.fit(X_train, y_train, groups=groups_train)
    val_pred_ridge = ridge_gs.predict(X_val)
    ridge_val_metrics = _compute_metrics(df_val, y_val, val_pred_ridge)
    print(f"[Ridge TF-IDF] CV RMSE_log={-ridge_gs.best_score_:.4f} | Val RMSE_log={ridge_val_metrics['rmse_log']} R²={ridge_val_metrics['r2_log']} MAPE={ridge_val_metrics['mape_pct']}% | {ridge_gs.best_params_}", flush=True)
    candidates.append({
        "key": "ridge_tfidf",
        "label": "Ridge (TF-IDF mots FR/AR + char n-grammes)",
        "estimator": ridge_gs.best_estimator_,
        "best_params": ridge_gs.best_params_,
        "cv_rmse_log": round(float(-ridge_gs.best_score_), 4),
        "val_metrics": ridge_val_metrics,
        "val_pred": val_pred_ridge,
    })

    # 2b. ElasticNet TF-IDF
    enet_pipe = Pipeline([("pre", _make_sparse_preprocessor()), ("model", ElasticNet(max_iter=5000, random_state=RANDOM_SEED))], memory=cache_dir)
    enet_gs = GridSearchCV(
        enet_pipe,
        {"model__alpha": [0.001, 0.005, 0.01], "model__l1_ratio": [0.2, 0.5]},
        cv=gkf,
        scoring="neg_root_mean_squared_error",
        n_jobs=1,
    )
    enet_gs.fit(X_train, y_train, groups=groups_train)
    val_pred_enet = enet_gs.predict(X_val)
    enet_val_metrics = _compute_metrics(df_val, y_val, val_pred_enet)
    print(f"[ElasticNet TF-IDF] CV RMSE_log={-enet_gs.best_score_:.4f} | Val RMSE_log={enet_val_metrics['rmse_log']} R²={enet_val_metrics['r2_log']} MAPE={enet_val_metrics['mape_pct']}% | {enet_gs.best_params_}", flush=True)
    candidates.append({
        "key": "elasticnet_tfidf",
        "label": "ElasticNet (TF-IDF mots FR/AR + char n-grammes)",
        "estimator": enet_gs.best_estimator_,
        "best_params": enet_gs.best_params_,
        "cv_rmse_log": round(float(-enet_gs.best_score_), 4),
        "val_metrics": enet_val_metrics,
        "val_pred": val_pred_enet,
    })

    # 3. Gradient Boosting (LightGBM / XGBoost si dispo, sinon HistGradientBoostingRegressor)
    gb_kind, gb_est, gb_grid = _optional_boosting_estimator()
    gb_pipe = Pipeline([("pre", _make_dense_preprocessor(n_components=80)), ("model", gb_est)], memory=cache_dir)
    gb_gs = GridSearchCV(
        gb_pipe,
        gb_grid,
        cv=gkf,
        scoring="neg_root_mean_squared_error",
        n_jobs=1,
    )
    gb_gs.fit(X_train, y_train, groups=groups_train)
    val_pred_gb = gb_gs.predict(X_val)
    gb_val_metrics = _compute_metrics(df_val, y_val, val_pred_gb)
    print(f"[Gradient Boosting ({gb_kind})] CV RMSE_log={-gb_gs.best_score_:.4f} | Val RMSE_log={gb_val_metrics['rmse_log']} R²={gb_val_metrics['r2_log']} MAPE={gb_val_metrics['mape_pct']}% | {gb_gs.best_params_}", flush=True)
    candidates.append({
        "key": f"gradient_boosting_{gb_kind}",
        "label": f"Gradient Boosting ({gb_kind}, TF-IDF+SVD)",
        "estimator": gb_gs.best_estimator_,
        "best_params": gb_gs.best_params_,
        "cv_rmse_log": round(float(-gb_gs.best_score_), 4),
        "val_metrics": gb_val_metrics,
        "val_pred": val_pred_gb,
    })

    # 4. Réseau de neurones (MLPRegressor scikit-learn — léger en local, aucune dépendance supplémentaire)
    mlp_pipe = Pipeline([
        ("pre", _make_dense_preprocessor(n_components=80)),
        ("model", MLPRegressor(max_iter=500, early_stopping=True, random_state=RANDOM_SEED)),
    ], memory=cache_dir)
    mlp_gs = GridSearchCV(
        mlp_pipe,
        {"model__hidden_layer_sizes": [(64, 32), (128, 64)], "model__alpha": [0.1, 1.0]},
        cv=gkf,
        scoring="neg_root_mean_squared_error",
        n_jobs=1,
    )
    mlp_gs.fit(X_train, y_train, groups=groups_train)
    val_pred_mlp = mlp_gs.predict(X_val)
    mlp_val_metrics = _compute_metrics(df_val, y_val, val_pred_mlp)
    print(f"[MLP scikit-learn] CV RMSE_log={-mlp_gs.best_score_:.4f} | Val RMSE_log={mlp_val_metrics['rmse_log']} R²={mlp_val_metrics['r2_log']} MAPE={mlp_val_metrics['mape_pct']}% | {mlp_gs.best_params_}", flush=True)
    candidates.append({
        "key": "mlp_sklearn",
        "label": "Réseau de neurones MLP (scikit-learn, TF-IDF+SVD)",
        "estimator": mlp_gs.best_estimator_,
        "best_params": mlp_gs.best_params_,
        "cv_rmse_log": round(float(-mlp_gs.best_score_), 4),
        "val_metrics": mlp_val_metrics,
        "val_pred": val_pred_mlp,
    })

    # Détacher memory avant sauvegarde joblib (ne pas sérialiser le chemin temporaire)
    for c in candidates:
        if isinstance(c["estimator"], Pipeline):
            c["estimator"].memory = None

    # 5. Vérification embeddings multilingues pré-entraînés (mode hors ligne strict)
    emb_status = _check_pretrained_multilingual_status()
    print(f"[Embeddings multilingues] {emb_status['note']}")

    # Sélection honnête du meilleur modèle sur le RMSE_log de VALIDATION
    best_cand = min(candidates, key=lambda c: c["val_metrics"]["rmse_log"])
    beats_baseline = best_cand["key"] != "baseline_median"
    print(f"\n==> Modèle retenu (meilleur RMSE_log validation) : {best_cand['label']} (bat baseline: {beats_baseline})")

    # Calibration des quantiles de résidus & des marges d'alerte sur la VALIDATION uniquement
    val_residuals = y_val - best_cand["val_pred"]
    q_low = float(np.quantile(val_residuals, INTERVAL_QUANTILE_LOW))
    q_high = float(np.quantile(val_residuals, INTERVAL_QUANTILE_HIGH))
    marge_basse, marge_haute, val_fpr_pct = _calibrate_alert_margins(y_val, best_cand["val_pred"], q_low, q_high)
    print(f"Quantiles validation : q5={q_low:.4f}, q95={q_high:.4f} | Marges calibrées : basse={marge_basse}, haute={marge_haute} (FP val={val_fpr_pct}%)")

    # Évaluation UNIQUE sur le jeu de TEST (pour tous les candidats, afin de remplir le tableau comparatif honnête)
    test_summary = {}
    for c in candidates:
        if c["key"] == "baseline_median":
            t_pred = c["estimator"].predict(df_test)
        else:
            t_pred = c["estimator"].predict(X_test)
        c["test_metrics"] = _compute_metrics(df_test, y_test, t_pred)
        test_summary[c["key"]] = c["test_metrics"]
        if c["key"] == best_cand["key"]:
            best_test_pred = t_pred

    # Tableaux par catégorie et par source sur TEST pour le modèle retenu
    by_cat_test = _evaluate_group_table(df_test, y_test, best_test_pred, "categorie_marketplace")
    by_src_test = _evaluate_group_table(df_test, y_test, best_test_pred, "source")

    # Test des anomalies simulées sur TEST
    anomaly_report = _test_simulated_anomalies(df_test, y_test, best_test_pred, q_low, q_high, marge_basse, marge_haute)
    print(f"Anomalies test — FP normal={anomaly_report['taux_faux_positifs_normal_pct']}% | Global F1={anomaly_report['global_combine']['f1_pct']}%")

    # Graphiques pour le modèle retenu (si modèle sklearn)
    if best_cand["key"] != "baseline_median":
        _save_plots(best_cand["estimator"], X_train, y_train, groups_train, df_test, y_test, best_test_pred, best_cand["label"])

    # Sauvegarde des artefacts versionnés (AUCUNE donnée personnelle)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Artefact baseline JSON (léger, utilisé pour le repli en mode_degrade)
    baseline_json = {
        "version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "quantiles_log": {"q_low": round(q_low, 6), "q_high": round(q_high, 6)},
        "seuils_alerte": {"marge_basse": marge_basse, "marge_haute": marge_haute},
        "seuils_effectif": {"min_samples_family": MIN_SAMPLES_FAMILY, "min_samples_category_unit": MIN_SAMPLES_CATEGORY_UNIT},
        **baseline.to_json_dict(),
    }
    BASELINE_ARTIFACT.write_text(json.dumps(baseline_json, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Modèle principal (joblib)
    model_bundle = {
        "version": MODEL_VERSION,
        "model_key": best_cand["key"],
        "model_label": best_cand["label"],
        "estimator": best_cand["estimator"],
        "quantiles_log": {"q_low": q_low, "q_high": q_high},
        "seuils_alerte": {"marge_basse": marge_basse, "marge_haute": marge_haute},
        "seuils_effectif": {"min_samples_family": MIN_SAMPLES_FAMILY, "min_samples_category_unit": MIN_SAMPLES_CATEGORY_UNIT},
        "counts": baseline.to_json_dict(),
    }
    joblib.dump(model_bundle, MODEL_ARTIFACT, compress=3)

    # 3. Métadonnées & métriques complètes
    metadata = {
        "version": MODEL_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "n_train": int(len(df_train)),
        "n_val": int(len(df_val)),
        "n_test": int(len(df_test)),
        "selected_model_key": best_cand["key"],
        "selected_model_label": best_cand["label"],
        "beats_baseline": beats_baseline,
        "best_params": best_cand["best_params"],
        "quantiles_log": {"q_low": round(q_low, 6), "q_high": round(q_high, 6), "low_p": INTERVAL_QUANTILE_LOW, "high_p": INTERVAL_QUANTILE_HIGH},
        "seuils_alerte": {"marge_basse": marge_basse, "marge_haute": marge_haute, "fp_validation_pct": val_fpr_pct},
        "seuils_effectif": {"min_samples_family": MIN_SAMPLES_FAMILY, "min_samples_category_unit": MIN_SAMPLES_CATEGORY_UNIT},
        "comparaison_modeles": [
            {
                "key": c["key"],
                "label": c["label"],
                "cv_rmse_log": c["cv_rmse_log"],
                "val": c["val_metrics"],
                "test": c["test_metrics"],
                "best_params": c["best_params"],
            }
            for c in candidates
        ],
        "embeddings_multilingues": emb_status,
        "test_par_categorie": by_cat_test,
        "test_par_source": by_src_test,
        "test_anomalies_simulees": anomaly_report,
    }
    METADATA_ARTIFACT.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    # 4. Rapport Markdown complet (docs/rapport_modele_prix.md)
    report_md = _build_markdown_report(metadata, quality_report)
    METRICS_REPORT_MD.write_text(report_md, encoding="utf-8")
    print(f"\nArtefacts sauvegardés dans : {ARTIFACTS_DIR}")
    print(f"Rapport sauvegardé dans : {METRICS_REPORT_MD}")
    return metadata


def _build_markdown_report(meta: dict, quality: dict) -> str:
    lines = [
        f"# Rapport d'évaluation du modèle d'estimation de prix ({meta['version']})",
        "",
        f"- **Date d'entraînement (UTC)** : `{meta['trained_at']}`",
        f"- **Graine aléatoire** : `{meta['random_seed']}`",
        f"- **Données** : {quality['lignes_brutes_total']} brutes → **{quality['lignes_finales_total']}** nettoyées "
        f"(train={meta['n_train']}, val={meta['n_val']}, test={meta['n_test']})",
        f"- **Modèle retenu** : **{meta['selected_model_label']}** (`{meta['selected_model_key']}`)",
        f"- **Bat la baseline ?** : **{'Oui' if meta['beats_baseline'] else 'Non'}**",
        f"- **Hyperparamètres retenus** : `{meta['best_params']}`",
        "",
        "## 1. Tableau comparatif des modèles (Validation croisée groupée & Test unique)",
        "",
        "| Modèle | CV RMSE (log) | Val RMSE (log) | Test MAE (DT) | Test MAPE (%) | Médiane err. rel. (%) | Test R² (log) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for c in meta["comparaison_modeles"]:
        cv_s = f"{c['cv_rmse_log']:.4f}" if c["cv_rmse_log"] is not None else "—"
        t = c["test"]
        v = c["val"]
        mark = " ★" if c["key"] == meta["selected_model_key"] else ""
        lines.append(
            f"| {c['label']}{mark} | {cv_s} | {v['rmse_log']:.4f} | "
            f"{t['mae_dt']:.2f} | {t['mape_pct']:.2f} | {t['median_rel_err_pct']:.2f} | "
            f"{t['r2_log'] if t['r2_log'] is not None else '—'} |"
        )

    lines += [
        "",
        "### Option 5 — Embeddings pré-entraînés multilingues (FR/AR)",
        f"- {meta['embeddings_multilingues']['note']}",
        "- **Décision** : piste d'amélioration documentée (un modèle multilingue type `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` représente ~470 Mo et une latence CPU supérieure ; non retenu pour garder Django léger et 100 % hors ligne sans téléchargement réseau).",
        "",
        "## 2. Performances sur le jeu de TEST par catégorie Marketplace",
        "",
        "| Catégorie | N | MAE (DT) | MAPE (%) | Médiane err. rel. (%) | R² (log) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for cat, m in meta["test_par_categorie"].items():
        lines.append(
            f"| `{cat}` | {m['n']} | {m['mae_dt']:.2f} | {m['mape_pct']:.2f} | "
            f"{m['median_rel_err_pct']:.2f} | {m['r2_log'] if m['r2_log'] is not None else '—'} |"
        )

    lines += [
        "",
        "## 3. Performances sur le jeu de TEST par source (hors feature d'entrée)",
        "",
        "| Source | N | MAE (DT) | MAPE (%) | Médiane err. rel. (%) | R² (log) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for src, m in meta["test_par_source"].items():
        lines.append(
            f"| `{src}` | {m['n']} | {m['mae_dt']:.2f} | {m['mape_pct']:.2f} | "
            f"{m['median_rel_err_pct']:.2f} | {m['r2_log'] if m['r2_log'] is not None else '—'} |"
        )

    q = meta["quantiles_log"]
    s = meta["seuils_alerte"]
    an = meta["test_anomalies_simulees"]
    lines += [
        "",
        "## 4. Construction de la fourchette et calibration des alertes",
        "",
        f"- Quantiles des résidus du log (sur **validation**) : `q{int(q['low_p']*100)}` = **{q['q_low']:.4f}** (×{np.exp(q['q_low']):.2f}), "
        f"`q{int(q['high_p']*100)}` = **{q['q_high']:.4f}** (×{np.exp(q['q_high']):.2f}).",
        f"- Marges d'alerte calibrées (validation) : `marge_basse` = **{s['marge_basse']}**, `marge_haute` = **{s['marge_haute']}** "
        f"(taux de faux positifs validation : **{s['fp_validation_pct']} %**).",
        f"- Effectif minimal pour émettre une estimation : `{meta['seuils_effectif']['min_samples_family']}` (famille+unité) / `{meta['seuils_effectif']['min_samples_category_unit']}` (catégorie+unité).",
        "",
        "## 5. Test de l'alerte sur anomalies simulées (jeu de TEST)",
        "",
        f"- **Taux de faux positifs sur prix normaux** : **{an['taux_faux_positifs_normal_pct']} %** (sur {an['n_normal']} produits).",
        "",
        "| Scénario | Précision (%) | Rappel (%) | F1 (%) |",
        "|---|---:|---:|---:|",
    ]
    for sc, m in an["scenarios"].items():
        lines.append(f"| Prix réel `{sc}` | {m['precision_pct']:.2f} | {m['rappel_pct']:.2f} | {m['f1_pct']:.2f} |")
    g = an["global_combine"]
    lines.append(f"| **Global combiné** | **{g['precision_pct']:.2f}** | **{g['rappel_pct']:.2f}** | **{g['f1_pct']:.2f}** |")

    lines += [
        "",
        "## 6. Graphiques sauvegardés",
        "",
        "- `marketplace/ml/artifacts/pred_vs_real.png` : Prédit vs Réel (log prix unitaire & prix total DT).",
        "- `marketplace/ml/artifacts/learning_curves.png` : Courbes d'apprentissage (CV groupée 5 plis).",
        "",
        "## 7. Limites connues et piste d'amélioration",
        "",
        "- **Catégorie `services` absente** des 3 catalogues CSV : le prédicteur renvoie explicitement `pas_assez_de_donnees` (aucune alerte).",
        "- **Faible représentation de l'arabe** : seuls 2 titres bilingues FR/AR dans `ileycom`. La normalisation arabe et le TF-IDF gèrent l'arabe, mais les prédictions purement en arabe restent moins fiables.",
        "- **Quantité par article extraite par regex (Option 1)** : si le vendeur ne précise pas `250g` / `500ml` dans le titre ou la description d'un produit vendu à la pièce, le système suppose 1 pièce sans poids.",
        "- **Variabilité intrinsèque** : en artisanat / bijoux / mode / coffrets, deux produits ayant un libellé similaire peuvent avoir des prix très différents (matériaux, finitions, marque), ce qui élargit naturellement la fourchette.",
        "- **Piste d'amélioration** : enrichir le corpus avec de vraies annonces locales validées (et plus de titres arabes), ou tester un modèle d'embeddings multilingues léger (ex. `MiniLM-L12-v2` quantifié ONNX) une fois le volume de données accru.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Entraîne le modèle d'estimation de prix du Marché local.")
    parser.parse_args()
    train_and_evaluate()


if __name__ == "__main__":
    main()
