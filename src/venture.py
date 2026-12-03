"""Compare venture and growth funds with the rest of CalPERS' private equity sample.

CalPERS does not publish a strategy for each fund, so data/strategy_labels.csv labels
funds by manager and fund name (longest matching prefix wins). Funds without a label
are grouped as "other private equity" (mostly buyout). The labels are a judgement
and are kept in a file so they can be reviewed and changed.
"""
import json

import pandas as pd

from analyse import ROOT, add_metrics, load_source

BANDS = [(1990, 2017, "2017 and earlier"), (2018, 2021, "2018–2021"), (2022, 2026, "2022–2026")]


def label(funds):
    labels = pd.read_csv(ROOT / "data/strategy_labels.csv")
    labels = labels.assign(length=labels["fund_prefix"].str.len()).sort_values("length", ascending=False)
    funds = funds.copy()
    funds[["label_manager", "strategy_group", "region"]] = None
    for row in labels.itertuples():
        mask = funds["fund"].str.startswith(row.fund_prefix) & funds["strategy_group"].isna()
        funds.loc[mask, ["label_manager", "strategy_group", "region"]] = [row.manager, row.strategy, row.region]
    unused = [p for p in labels["fund_prefix"] if not funds["fund"].str.startswith(p).any()]
    if unused:
        raise ValueError(f"Labels that match no fund: {unused}")
    pe = funds["program"].eq("private_equity")
    funds.loc[pe & funds["strategy_group"].isna(), "strategy_group"] = "other private equity"
    funds.loc[~pe, "strategy_group"] = "private debt"
    return funds


def band(vintage):
    for start, end, name in BANDS:
        if start <= vintage <= end:
            return name
    raise ValueError(f"Vintage outside bands: {vintage}")


def summarise(funds):
    sample = funds[funds["program"].eq("private_equity") & funds["tvpi"].notna()].copy()
    sample["vintage_band"] = sample["vintage"].map(band)
    table = sample.groupby(["vintage_band", "strategy_group"]).agg(
        funds=("fund", "size"),
        median_dpi=("dpi", "median"),
        median_tvpi=("tvpi", "median"),
        median_realised_share=("realised_share", "median"),
        funds_with_no_distributions=("distributions", lambda s: int(s.eq(0).sum())),
        paid_in_usd=("paid_in", "sum"),
    ).reset_index()
    order = {name: i for i, (_, _, name) in enumerate(BANDS)}
    return table.sort_values(["vintage_band", "strategy_group"], key=lambda s: s.map(order).fillna(s)
                             if s.name == "vintage_band" else s)


def run():
    funds = label(add_metrics(load_source()))
    table = summarise(funds)
    out = ROOT / "outputs"
    table.to_csv(out / "venture_vs_pe.csv", index=False, float_format="%.4f")
    labelled = funds[funds["strategy_group"].isin(["venture", "growth"])]
    labelled[["fund", "vintage", "label_manager", "strategy_group", "region", "paid_in",
              "distributions", "nav", "dpi", "tvpi", "early_life_flag"]].sort_values(
        ["strategy_group", "vintage", "fund"]).to_csv(out / "venture_funds.csv", index=False,
                                                       float_format="%.4f")
    print(table.to_string(index=False))
    print(json.dumps(labelled.groupby("strategy_group").size().to_dict()))


if __name__ == "__main__":
    run()
