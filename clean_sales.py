"""Deterministic, auditable CSV cleaning pipeline."""
from pathlib import Path
import argparse
import hashlib
import json
import pandas as pd

ALLOWED_STATUSES = {"paid", "returned", "cancelled"}
REQUIRED = ["sale_id", "date", "quantity", "price", "status"]

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def clean_file(source: Path, output_dir: Path) -> dict:
    # Read as strings so malformed values are never silently coerced to zero.
    raw = pd.read_csv(source, dtype="string")
    raw.columns = raw.columns.str.strip().str.lower()
    missing_columns = sorted(set(REQUIRED) - set(raw.columns))
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    work = raw[REQUIRED].copy()
    work.insert(0, "source_row", range(2, len(work) + 2))  # CSV line number
    # Normalize text explicitly.
    for col in ["sale_id", "date", "quantity", "price", "status"]:
        work[col] = work[col].astype("string").str.strip()
    work["status"] = work["status"].str.lower()
    # Comma decimal separator is supported; other malformed numbers stay NaN.
    work["price_normalized"] = work["price"].str.replace(",", ".", regex=False)
    work["sale_id_num"] = pd.to_numeric(work["sale_id"], errors="coerce")
    work["quantity_num"] = pd.to_numeric(work["quantity"], errors="coerce")
    work["price_num"] = pd.to_numeric(work["price_normalized"], errors="coerce")
    work["date_parsed"] = pd.to_datetime(work["date"], errors="coerce")

    reasons = [[] for _ in range(len(work))]
    checks = [
        ("missing_sale_id", work["sale_id"].isna() | work["sale_id"].eq("")),
        ("invalid_sale_id", work["sale_id"].notna() & work["sale_id"].ne("") & work["sale_id_num"].isna()),
        ("missing_date", work["date"].isna() | work["date"].eq("")),
        ("invalid_date", work["date"].notna() & work["date"].ne("") & work["date_parsed"].isna()),
        ("missing_quantity", work["quantity"].isna() | work["quantity"].eq("")),
        ("invalid_quantity", work["quantity"].notna() & work["quantity"].ne("") & work["quantity_num"].isna()),
        ("non_positive_quantity", work["quantity_num"].notna() & work["quantity_num"].le(0)),
        ("missing_price", work["price"].isna() | work["price"].eq("")),
        ("invalid_price", work["price"].notna() & work["price"].ne("") & work["price_num"].isna()),
        ("negative_price", work["price_num"].notna() & work["price_num"].lt(0)),
        ("invalid_status", ~work["status"].isin(ALLOWED_STATUSES)),
    ]
    for reason, mask in checks:
        for idx in work.index[mask.fillna(False)]:
            reasons[idx].append(reason)

    work["reasons"] = [";".join(x) for x in reasons]
    invalid_mask = work["reasons"].ne("")
    # Duplicates are assessed only after validity checks and only by stable sale_id.
    duplicate_mask = (~invalid_mask) & work["sale_id_num"].duplicated(keep="first")
    clean_mask = (~invalid_mask) & (~duplicate_mask)

    work["outcome"] = "clean"
    work.loc[invalid_mask, "outcome"] = "quarantine"
    work.loc[duplicate_mask, "outcome"] = "duplicate"
    work.loc[duplicate_mask, "reasons"] = "duplicate_sale_id"

    output_dir.mkdir(parents=True, exist_ok=True)
    # Canonical clean schema and stable types/order.
    clean = work.loc[clean_mask, ["sale_id_num", "date_parsed", "quantity_num", "price_num", "status"]].copy()
    clean.columns = ["sale_id", "date", "quantity", "price", "status"]
    clean["sale_id"] = clean["sale_id"].astype("int64")
    clean["quantity"] = clean["quantity"].astype("int64")
    clean["price"] = clean["price"].astype("float64")
    clean["date"] = clean["date"].dt.strftime("%Y-%m-%d")
    clean = clean.sort_values("sale_id", kind="stable").reset_index(drop=True)

    quarantine = work.loc[invalid_mask, REQUIRED + ["reasons", "source_row"]].copy()
    duplicates = work.loc[duplicate_mask, REQUIRED + ["reasons", "source_row"]].copy()
    audit = work[["source_row", "sale_id", "outcome", "reasons"]].copy()

    clean.to_csv(output_dir / "sales.csv", index=False)
    quarantine.to_csv(output_dir / "quarantine.csv", index=False)
    duplicates.to_csv(output_dir / "duplicates.csv", index=False)
    audit.to_csv(output_dir / "row_audit.csv", index=False)

    reason_counts = {}
    for reason, _ in checks:
        reason_counts[reason] = int(sum(reason in row for row in reasons))
    reason_counts["duplicate_sale_id"] = int(duplicate_mask.sum())
    report = {
        "input": int(len(work)),
        "clean": int(clean_mask.sum()),
        "duplicates": int(duplicate_mask.sum()),
        "quarantine": int(invalid_mask.sum()),
        "rejected_share": round(float((duplicate_mask.sum() + invalid_mask.sum()) / max(1, len(work))), 6),
        "reason_counts": reason_counts,
        "balance_check": bool(len(work) == clean_mask.sum() + duplicate_mask.sum() + invalid_mask.sum()),
        "source_sha256": sha256(source),
        "source_file": source.name,
        "notes": {
            "duplicate_rule": "Only otherwise-valid rows are deduplicated by sale_id; first occurrence is retained.",
            "custom_damage_rule": "Surrounding whitespace and case in status are normalized before validation.",
            "money_rule": "Comma decimal separator is converted to dot; invalid numbers are quarantined, never replaced with zero."
        }
    }
    (output_dir / "cleaning_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="data/sales_corrupted.csv")
    parser.add_argument("--output-dir", default="data/clean")
    args = parser.parse_args()
    print(json.dumps(clean_file(Path(args.source), Path(args.output_dir)), indent=2))
