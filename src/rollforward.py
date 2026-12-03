"""Roll each fund forward from one CalPERS snapshot to the next and flag records to review.

For a fund present in both snapshots:
    closing NAV = opening NAV + new paid-in capital - new distributions + value change
CalPERS publishes cumulative paid-in capital and distributions, so neither should fall
between snapshots. Falls, changed commitments or vintages, unchanged amounts for a fund
that still holds NAV, and funds that appear or disappear are flagged, not corrected.

Usage:
    python src/rollforward.py data/snapshots/2025-09-30 data
"""
import argparse
import json
import re
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from analyse import DATE, MONEY, ROOT, SCHEMA

TOLERANCE = 1  # US$; amounts are published in whole dollars
NEAR_MATCH = 0.9  # name similarity needed to pair funds with the same programme and vintage


def load(folder):
    rows = pd.read_csv(Path(folder) / "source_rows.tsv", sep="\t", names=SCHEMA, dtype=str,
                       keep_default_na=False, quoting=3, encoding="utf-8")
    for column in MONEY:
        raw = rows[column]
        valid = raw.str.fullmatch(r"\$-?(?:\d{1,3}(?:,\d{3})+|\d+)")
        if (~valid & ~raw.isin(["", "N/M", "N/A", "—", "-"])).any():
            raise ValueError(f"Unrecognised amount format in {column} ({folder})")
        rows[column] = pd.to_numeric(raw.where(valid).str.replace(r"[$,]", "", regex=True))
    rows["vintage"] = rows["vintage"].astype(int)
    rows["nav"] = rows["distributions_plus_nav"] - rows["distributions"]
    # Names are matched without case, spacing or accent differences (the source shows
    # some accented letters as '?').
    rows["match_name"] = (rows["fund"].str.normalize("NFKD").str.encode("ascii", "replace")
                          .str.decode("ascii").str.lower().str.split().str.join(" "))
    duplicated = rows.duplicated(["program", "match_name"], keep=False)
    rows.loc[duplicated, "match_name"] += " | " + rows.loc[duplicated, "vintage"].astype(str)
    if rows.duplicated(["program", "match_name"]).any():
        raise ValueError(f"Fund names are not unique in {folder}")
    return rows


def as_of(folder):
    """Snapshot date from its manifest; data/ holds the main 31 March 2026 snapshot."""
    manifest = Path(folder) / "manifest.json"
    if manifest.exists():
        return json.loads(manifest.read_text())["as_of"]
    if Path(folder).resolve() == (ROOT / "data").resolve():
        return DATE
    raise ValueError(f"No manifest.json in {folder}")


def compact(name):
    return re.sub(r"[^a-z0-9]", "", name)


def pair_near_matches(opening, closing):
    """Second pass: pair unmatched funds with the same programme and vintage whose names
    differ only by a garbled character or punctuation (e.g. 'Cooperatief' / 'Co?peratief')."""
    unmatched_open = opening[~opening["match_name"].isin(closing["match_name"])]
    unmatched_close = closing[~closing["match_name"].isin(opening["match_name"])]
    renamed = {}
    for row in unmatched_close.itertuples():
        candidates = unmatched_open[unmatched_open["program"].eq(row.program)
                                    & unmatched_open["vintage"].eq(row.vintage)]
        scores = {c.match_name: SequenceMatcher(None, compact(c.match_name), compact(row.match_name)).ratio()
                  for c in candidates.itertuples() if c.match_name not in renamed.values()}
        if scores and max(scores.values()) >= NEAR_MATCH:
            renamed[row.match_name] = max(scores, key=scores.get)
    closing = closing.copy()
    closing["matched_by"] = closing["match_name"].map(lambda n: "near match" if n in renamed else "name")
    closing["match_name"] = closing["match_name"].replace(renamed)
    return closing


def roll(opening, closing):
    keys = ["program", "match_name"]
    closing = pair_near_matches(opening, closing)
    merged = opening.merge(closing, on=keys, how="outer", suffixes=("_open", "_close"), indicator=True)
    merged["status"] = merged["_merge"].map(
        {"both": "in both", "left_only": "dropped", "right_only": "new"}).astype(str)
    merged["fund"] = merged["fund_close"].fillna(merged["fund_open"])
    both = merged["status"].eq("in both")
    merged["new_paid_in"] = merged["paid_in_close"] - merged["paid_in_open"]
    merged["new_distributions"] = merged["distributions_close"] - merged["distributions_open"]
    merged["value_change"] = (merged["nav_close"] - merged["nav_open"]
                              - merged["new_paid_in"] + merged["new_distributions"])
    commitment_change = merged["commitment_close"] / merged["commitment_open"] - 1
    # Funds still listed under the old name in one snapshot and a new name in the other:
    # same programme and vintage, one dropped and one new. Flagged for a person to confirm.
    dropped, new = merged[merged["status"].eq("dropped")], merged[merged["status"].eq("new")]
    vintage_pairs = set(zip(dropped["program"], dropped["vintage_open"])) & set(zip(new["program"], new["vintage_close"]))
    vintage_of = merged["vintage_close"].fillna(merged["vintage_open"])
    checks = {
        "paid_in_fell": both & merged["new_paid_in"].lt(-TOLERANCE),
        "distributions_fell": both & merged["new_distributions"].lt(-TOLERANCE),
        # Small moves are typical of non-dollar funds translated at a new exchange rate.
        "commitment_small_change": both & commitment_change.abs().gt(0) & commitment_change.abs().le(.05)
        & (merged["commitment_close"] - merged["commitment_open"]).abs().gt(TOLERANCE),
        "commitment_large_change": both & commitment_change.abs().gt(.05),
        # A cut commitment, a jump in distributions and a fall in NAV together look like
        # part of the LP interest being sold.
        "possible_partial_sale": both & commitment_change.le(-.10) & merged["new_distributions"].gt(0)
        & merged["nav_close"].lt(merged["nav_open"]),
        "vintage_changed": both & merged["vintage_open"].ne(merged["vintage_close"]),
        "no_movement_with_nav": both & merged["nav_close"].gt(0)
        & (merged["paid_in_close"] - merged["paid_in_open"]).abs().le(TOLERANCE)
        & (merged["distributions_close"] - merged["distributions_open"]).abs().le(TOLERANCE)
        & (merged["distributions_plus_nav_close"] - merged["distributions_plus_nav_open"]).abs().le(TOLERANCE),
        "dropped_with_nav": merged["status"].eq("dropped") & merged["nav_open"].gt(0),
        "possible_rename": merged["status"].isin(["dropped", "new"])
        & pd.Series(list(zip(merged["program"], vintage_of)), index=merged.index).isin(vintage_pairs),
        "near_name_match": both & merged["matched_by"].eq("near match"),
    }
    for name, mask in checks.items():
        merged[name] = mask
    merged["review"] = merged[list(checks)].any(axis=1)
    columns = ["program", "fund", "status", "vintage_open", "vintage_close", "commitment_open",
               "commitment_close", "paid_in_open", "paid_in_close", "distributions_open",
               "distributions_close", "nav_open", "nav_close", "new_paid_in", "new_distributions",
               "value_change", *checks, "review"]
    return merged[columns].sort_values(["program", "review", "fund"], ascending=[True, False, True]), list(checks)


def bridge(table):
    rows = []
    for program, group in table.groupby("program"):
        both = group[group["status"].eq("in both")]
        new, dropped = group[group["status"].eq("new")], group[group["status"].eq("dropped")]
        opening = group["nav_open"].sum()
        closing = group["nav_close"].sum()
        parts = {
            "opening_nav": opening,
            "new_paid_in_existing_funds": both["new_paid_in"].sum(),
            "new_distributions_existing_funds": -both["new_distributions"].sum(),
            "value_change_existing_funds": both["value_change"].sum(),
            "nav_of_new_funds": new["nav_close"].sum(),
            "nav_of_dropped_funds": -dropped["nav_open"].sum(),
        }
        if abs(sum(parts.values()) - closing) > TOLERANCE * len(group):
            raise ValueError(f"NAV bridge does not close for {program}")
        rows.append({"program": program, **parts, "closing_nav": closing})
    return pd.DataFrame(rows)


def run(opening_folder, closing_folder, out=ROOT / "outputs"):
    opening, closing = load(opening_folder), load(closing_folder)
    dates = [as_of(f) for f in (opening_folder, closing_folder)]
    table, checks = roll(opening, closing)
    nav_bridge = bridge(table)
    stem = f"rollforward_{dates[0]}_to_{dates[1]}"
    table.to_csv(Path(out) / f"{stem}.csv", index=False, float_format="%.0f")
    nav_bridge.to_csv(Path(out) / f"{stem}_nav_bridge.csv", index=False, float_format="%.0f")
    summary = {
        "opening": dates[0], "closing": dates[1],
        "funds": table["status"].value_counts().to_dict(),
        "flags": {name: int(table[name].sum()) for name in checks},
        "funds_to_review": int(table["review"].sum()),
    }
    (Path(out) / f"{stem}_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    print(nav_bridge.to_string(index=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Roll fund records forward between two snapshots")
    parser.add_argument("opening")
    parser.add_argument("closing")
    args = parser.parse_args()
    run(args.opening, args.closing)
