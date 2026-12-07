"""Create a reproducibly corrupted copy. Never modifies the source CSV."""
from pathlib import Path
import argparse
import pandas as pd
import numpy as np

SEED = 42  # Replace with the exact Day 6 seed if it differs.
ERROR_RATE = 0.03  # 3% of source rows receive at least one corruption.
CUSTOM_DAMAGE = "whitespace"  # Individual damage type: add whitespace to status.

def corrupt(source: Path, destination: Path, seed: int = SEED) -> dict:
    original = pd.read_csv(source, dtype="string")
    out = original.copy()
    rng = np.random.default_rng(seed)
    count = max(1, int(len(out) * ERROR_RATE))
    chosen = rng.choice(out.index.to_numpy(), size=count, replace=False)
    buckets = np.array_split(chosen, 5)

    # Five reproducible error classes, distributed across selected rows.
    for i in buckets[0]:
        out.loc[i, "quantity"] = ""
    for i in buckets[1]:
        out.loc[i, "date"] = "31/31/2099"
    for i in buckets[2]:
        out.loc[i, "price"] = "-10.50"
    for i in buckets[3]:
        out.loc[i, "status"] = "pending!!!"
    for i in buckets[4]:
        # Duplicate a stable sale_id; other fields remain unchanged.
        if i > 0:
            out.loc[i, "sale_id"] = out.loc[i - 1, "sale_id"]

    # Individual condition: whitespace pollution in status values.
    # Rule: trim surrounding whitespace, then normalize case before validation.
    extra = rng.choice(out.index.to_numpy(), size=max(1, len(out)//100), replace=False)
    out.loc[extra, "status"] = out.loc[extra, "status"].astype("string").map(
        lambda x: f"  {x.upper()}  " if pd.notna(x) else x
    )

    destination.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(destination, index=False)
    return {"source_rows": len(original), "corrupted_rows_target": count,
            "seed": seed, "output": str(destination)}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="data/sales_100k.csv")
    parser.add_argument("--output", default="data/sales_corrupted.csv")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    print(corrupt(Path(args.source), Path(args.output), args.seed))
