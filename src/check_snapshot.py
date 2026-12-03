"""Decide what a freshly downloaded CalPERS snapshot means for the project.

- Same date as a saved snapshot: the new download must match it row for row. A
  mismatch means CalPERS restated figures or changed the page layout.
- A later date: roll every fund forward from the latest saved snapshot and report the
  flags, so the new quarter can be reviewed before it replaces the saved data.

Writes a Markdown summary to the path in $SUMMARY (default: stdout only) and prints
'status=same|new' for GitHub Actions.
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd

from analyse import DATE, ROOT, SCHEMA
from rollforward import run as roll_forward


def saved_snapshots():
    snapshots = {DATE: ROOT / "data"}
    for manifest in (ROOT / "data/snapshots").glob("*/manifest.json"):
        snapshots[json.loads(manifest.read_text())["as_of"]] = manifest.parent
    return dict(sorted(snapshots.items()))


def read(folder):
    rows = pd.read_csv(Path(folder) / "source_rows.tsv", sep="\t", names=SCHEMA, dtype=str,
                       keep_default_na=False, quoting=3, encoding="utf-8")
    # The saved snapshot shows some accented letters as '?'; compare on plain ASCII.
    rows["fund"] = rows["fund"].str.normalize("NFKD").str.encode("ascii", "replace").str.decode("ascii")
    return rows


def main(folder):
    folder = Path(folder)
    as_of = json.loads((folder / "manifest.json").read_text())["as_of"]
    saved = saved_snapshots()
    lines = [f"Downloaded CalPERS snapshot dated **{as_of}**."]
    if as_of in saved:
        new, old = read(folder), read(saved[as_of])
        differences = new.compare(old, result_names=("download", "saved")) if new.shape == old.shape else None
        if differences is None or not differences.empty:
            detail = "row counts differ" if differences is None else f"{len(differences)} rows differ"
            lines.append(f"It does not match the saved copy ({detail}). Review before relying on the data.")
            report(lines)
            raise SystemExit(1)
        lines.append(f"It matches the saved copy: {len(new)} records, every field identical.")
        status = "same"
    elif as_of > max(saved):
        latest = max(saved)
        summary = roll_forward(saved[latest], folder, out=folder)
        lines += [
            f"This is newer than the latest saved snapshot ({latest}).",
            "",
            f"- Funds: {summary['funds']}",
            f"- Flags: {summary['flags']}",
            f"- Funds to review: {summary['funds_to_review']}",
            "",
            "The roll-forward table and NAV bridge are in the workflow artifact.",
        ]
        status = "new"
    else:
        lines.append(f"This is older than the saved snapshots ({', '.join(saved)}); it can be added "
                     "under data/snapshots/ for roll-forward checks.")
        status = "older"
    report(lines)
    print(f"status={status}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as handle:
            handle.write(f"status={status}\nas_of={as_of}\n")


def report(lines):
    text = "\n".join(lines) + "\n"
    print(text)
    if os.environ.get("SUMMARY"):
        Path(os.environ["SUMMARY"]).write_text(text)


if __name__ == "__main__":
    main(sys.argv[1])
