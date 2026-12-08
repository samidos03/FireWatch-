"""
Entraînement du modèle IA (Random Forest, scikit-learn).

Usage :
    python -m firewatch.ai.train                     # données synthétiques seules
    python -m firewatch.ai.train --csv data/real.csv # + mesures réelles étiquetées

Le CSV réel doit contenir les colonnes : smoke_pct, smoke_slope, flame, temp, humidity, label
(label : 0 normal, 1 pré-alerte, 2 feu). Il peut être construit à partir de
l'export de la base (tools/export_csv.py) en étiquetant les essais réalisés.

Les métriques (précision, matrice de confusion, latence) sont écrites dans
firewatch/ai/metrics.json pour le rapport.
"""
import argparse
import json
import os
import time

import numpy as np

from .. import config
from .model import FEATURES

rng = np.random.default_rng(42)


def _scenario(n, smoke, slope, flame_p, temp, hum, label):
    return np.column_stack([
        rng.uniform(*smoke, n),
        rng.uniform(*slope, n),
        (rng.random(n) < flame_p).astype(float),
        rng.uniform(*temp, n),
        rng.uniform(*hum, n),
        np.full(n, label),
    ])


def synthetic_dataset(n: int = 1500) -> np.ndarray:
    """Scénarios physiques plausibles, y compris des pièges (reflet solaire, poussière)."""
    blocks = [
        _scenario(n, (0, 15), (-0.5, 0.5), 0.01, (5, 40), (20, 90), 0),       # journée normale
        _scenario(n // 2, (0, 15), (-0.5, 0.5), 0.0, (35, 48), (8, 30), 0),   # canicule sans feu
        _scenario(n // 3, (0, 12), (-0.3, 0.3), 1.0, (15, 40), (20, 80), 0),  # reflet solaire sur le capteur IR
        _scenario(n, (15, 40), (-0.5, 1.0), 0.0, (10, 35), (20, 90), 1),      # fumée lointaine / poussière
        _scenario(n // 2, (8, 30), (0.8, 4.0), 0.05, (25, 42), (15, 60), 1),  # couvaison débutante
        _scenario(n // 2, (5, 25), (-0.3, 0.8), 0.0, (45, 58), (10, 40), 1),  # sol très chaud
        _scenario(n, (20, 55), (1.5, 12.0), 0.3, (35, 65), (5, 50), 2),       # départ de feu
        _scenario(n, (45, 100), (-1.0, 8.0), 0.8, (50, 95), (5, 50), 2),      # feu déclaré
    ]
    data = np.vstack(blocks)
    data[:, :5] += rng.normal(0, [1.0, 0.1, 0, 0.5, 1.0], data[:, :5].shape)  # bruit capteur
    return data


def load_csv(path: str) -> np.ndarray:
    import csv
    with open(path, newline="", encoding="utf-8") as f:
        rows = [[float(r[c]) for c in FEATURES + ["label"]] for r in csv.DictReader(f)]
    return np.array(rows)


def main():
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    import joblib

    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="mesures réelles étiquetées à ajouter")
    args = ap.parse_args()

    data = synthetic_dataset()
    if args.csv:
        real = load_csv(args.csv)
        data = np.vstack([data] + [real] * 3)  # on sur-pondère les données réelles
        print(f"{len(real)} mesures réelles ajoutées")

    X, y = data[:, :5], data[:, 5].astype(int)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, stratify=y, random_state=0)

    # Petite forêt peu profonde : rapide sur Raspberry Pi (< 1 ms/inférence visé)
    clf = RandomForestClassifier(n_estimators=40, max_depth=8, random_state=0, n_jobs=1)
    clf.fit(X_tr, y_tr)

    y_pred = clf.predict(X_te)
    acc = accuracy_score(y_te, y_pred)
    cm = confusion_matrix(y_te, y_pred).tolist()
    names = ["normal", "pre-alerte", "feu"]
    print(classification_report(y_te, y_pred, target_names=names, digits=3))
    print("Matrice de confusion (lignes = réel, colonnes = prédit) :", cm)

    # Latence d'une inférence unitaire (comme dans la boucle temps réel)
    sample = X_te[:200]
    t0 = time.perf_counter()
    for row in sample:
        clf.predict_proba([row])
    latency_ms = (time.perf_counter() - t0) * 1000 / len(sample)
    print(f"Précision : {acc:.3f} | latence moyenne : {latency_ms:.2f} ms/inférence")

    os.makedirs(os.path.dirname(config.AI_MODEL_PATH), exist_ok=True)
    joblib.dump(clf, config.AI_MODEL_PATH)
    metrics = {
        "accuracy": round(acc, 4), "confusion_matrix": cm, "labels": names,
        "latency_ms": round(latency_ms, 3), "n_train": len(X_tr), "n_test": len(X_te),
        "features": FEATURES,
        "feature_importance": dict(zip(FEATURES, map(lambda v: round(float(v), 3), clf.feature_importances_))),
    }
    with open(os.path.join(os.path.dirname(config.AI_MODEL_PATH), "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=2)
    print("Modèle enregistré :", config.AI_MODEL_PATH)


if __name__ == "__main__":
    main()
