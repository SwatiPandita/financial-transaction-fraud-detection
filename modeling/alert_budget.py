"""Alert-budget analysis: what would an investigation team actually get from the model?

Run after modeling/point_in_time_model.py:

    python modeling/alert_budget.py

A fraud team cannot review every transaction. It reviews the highest-scored ones up to a capacity limit.
For each review budget (the share of later-period transfers the team can check) this reports how many
fraud-labelled transfers land in that top slice, and compares with three reference rules:
random review, review by largest amount, and each model. 'Lift' is precision divided by the overall
fraud-label rate: 1.0 means no better than random review.

Synthetic dataset, educational only. Nothing here should be read as real-world fraud performance.
"""
from math import ceil, sqrt
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "modeling" / "outputs"
SCORES = OUT / "test_scores.csv.gz"
BUDGETS = [0.005, 0.01, 0.02, 0.05, 0.10, 0.20]
Z = 1.959964


def wilson(k, n):
    p, d = k / n, 1 + Z * Z / n
    centre = p + Z * Z / (2 * n)
    half = Z * sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return (centre - half) / d, (centre + half) / d


if not SCORES.exists():
    raise FileNotFoundError(f"{SCORES} not found. Run `python modeling/point_in_time_model.py` first.")

df = pd.read_csv(SCORES)
y = df["is_fraud"].to_numpy()
n, total_fraud = len(df), int(y.sum())
base_rate = y.mean()
rankers = {"Largest amount first": df["amount"].to_numpy()}
rankers.update({c: df[c].to_numpy() for c in df.columns if c not in {"step", "amount", "is_fraud"}})

rows = []
for budget in BUDGETS:
    k = ceil(budget * n)
    rows.append(dict(ranking="Random review (expected)", budget_pct=100 * budget, reviewed=k,
                     fraud_found=round(base_rate * k, 1), precision=base_rate, precision_lo=None,
                     precision_hi=None, recall=budget, lift=1.0))
    for name, score in rankers.items():
        top = np.argsort(-score, kind="stable")[:k]
        found = int(y[top].sum())
        lo, hi = wilson(found, k)
        rows.append(dict(ranking=name, budget_pct=100 * budget, reviewed=k, fraud_found=found,
                         precision=found / k, precision_lo=lo, precision_hi=hi,
                         recall=found / total_fraud, lift=(found / k) / base_rate))

out = pd.DataFrame(rows)
out.round(4).to_csv(OUT / "alert_budget.csv", index=False)

lines = [f"# Alert-budget results", "",
         f"Later-period transfers: {n:,}; fraud-labelled: {total_fraud:,} ({100 * base_rate:.2f}%).",
         "Precision = share of reviewed transfers that are fraud-labelled. Recall = share of all fraud-labelled transfers found.",
         "Lift 1.0 = no better than random review.", "",
         "| Review budget | Ranking | Reviewed | Fraud found | Precision (95% interval) | Recall | Lift |",
         "|---|---|---:|---:|---|---:|---:|"]
for r in out.itertuples():
    ci = "" if pd.isna(r.precision_lo) else f" ({100 * r.precision_lo:.1f}% to {100 * r.precision_hi:.1f}%)"
    lines.append(f"| {r.budget_pct:g}% | {r.ranking} | {r.reviewed:,} | {r.fraud_found:,.0f} | {100 * r.precision:.1f}%{ci} | "
                 f"{100 * r.recall:.1f}% | {r.lift:.2f} |")
(OUT / "alert_budget.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
print("\nSaved modeling/outputs/alert_budget.csv and alert_budget.md")
