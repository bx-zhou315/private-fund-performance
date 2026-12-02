"""Download a CalPERS fund performance table and save it in the snapshot format.

Usage:
    python src/fetch_calpers.py                      # live pages
    python src/fetch_calpers.py --archive 20260818   # Internet Archive capture near a date
    python src/fetch_calpers.py --out data/snapshots

Each run writes <out>/<as-of date>/source_rows.tsv with the same columns as
data/source_rows.tsv, plus a manifest recording where and when the table came from.
"""
import argparse
import gzip
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/"
PAGES = {
    "private_equity": BASE + "pep-fund-performance-print",
    "private_debt": BASE + "private-debt-performance/printfunds",
}
HEADER = ["Fund", "Vintage Year", "Capital Committed", "Cash In", "Cash Out",
          "Cash Out & Remaining Value", "Net IRR", "Investment Multiple"]
AS_OF = re.compile(r"[Aa]s\s+of\s+([A-Z][a-z]+\s+\d{1,2},\s+\d{4})")


class TableParser(HTMLParser):
    """Collect table cells as text, turning <sup>n</sup> footnotes into ' [n]'."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.row, self.cell = [], None, None
        self.in_sup, self.text = False, []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []
        elif tag == "sup" and self.cell is not None:
            self.in_sup = True
            self.cell.append(" [")

    def handle_endtag(self, tag):
        if tag == "sup" and self.in_sup:
            self.in_sup = False
            self.cell.append("]")
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()).replace("[ ", "[").replace(" ]", "]"))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)


def get(url, attempts=3):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research script)"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read()
                # Internet Archive "id_" captures keep the original gzip encoding.
                if body[:2] == b"\x1f\x8b":
                    body = gzip.decompress(body)
                return body.decode("utf-8", errors="replace")
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(5 * (attempt + 1))


def parse(html):
    parser = TableParser()
    parser.feed(html)
    found = AS_OF.search(" ".join(parser.text))
    if not found:
        raise ValueError("No 'as of' date found on the page")
    as_of = datetime.strptime(" ".join(found.group(1).split()), "%B %d, %Y").date().isoformat()
    body = [row for row in parser.rows if row != HEADER]
    if any(len(row) != len(HEADER) for row in body):
        raise ValueError("A table row does not have eight columns")
    if not body or any(not re.fullmatch(r"\d{4}", row[1]) for row in body):
        raise ValueError("Unexpected table layout: vintage years are missing")
    return as_of, body


def fetch(archive=None):
    snapshots = {}
    for program, url in PAGES.items():
        source = f"https://web.archive.org/web/{archive}id_/{url}" if archive else url
        as_of, rows = parse(get(source))
        snapshots[program] = {"as_of": as_of, "rows": rows, "url": source}
    dates = {item["as_of"] for item in snapshots.values()}
    if len(dates) != 1:
        raise ValueError(f"Programmes report different dates: {dates}")
    return dates.pop(), snapshots


def write(as_of, snapshots, out):
    folder = Path(out) / as_of
    folder.mkdir(parents=True, exist_ok=True)
    lines = []
    for program, item in snapshots.items():
        for number, row in enumerate(item["rows"], start=1):
            lines.append("\t".join([program, str(number), *row]))
    (folder / "source_rows.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = {
        "as_of": as_of,
        "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": {program: len(item["rows"]) for program, item in snapshots.items()},
        "sources": {program: item["url"] for program, item in snapshots.items()},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return folder, manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--archive", help="Internet Archive timestamp, e.g. 20260818")
    parser.add_argument("--out", default=str(ROOT / "data/snapshots"))
    args = parser.parse_args(argv)
    as_of, snapshots = fetch(args.archive)
    folder, manifest = write(as_of, snapshots, args.out)
    print(json.dumps({**manifest, "folder": str(folder)}, indent=2))
    return as_of


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
