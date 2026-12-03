"""Checks for the page parser, the roll-forward and the strategy labels."""
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from analyse import add_metrics, load_source
from fetch_calpers import HEADER, parse
from rollforward import bridge, load, roll
from venture import label

ROW = ("<tr><td> Example Fund, L.P. </td><td>2024</td><td>$600,000,000</td><td>$243,895,444</td>"
       "<td>$0</td><td>$360,546,696</td><td>N/M <sup>1</sup> </td><td>1.5x <sup>1</sup></td></tr>")
HEAD = "<tr>" + "".join(f"<th>{h.replace('&', '&amp;')}</th>" for h in HEADER) + "</tr>"


def frame(**changes):
    base = {"program": ["private_equity"] * 2, "match_name": ["a", "b"], "fund": ["A", "B"],
            "vintage": [2020, 2021], "commitment": [100, 100], "paid_in": [80, 50],
            "distributions": [20, 0], "distributions_plus_nav": [120, 60]}
    base.update(changes)
    rows = pd.DataFrame(base)
    rows["nav"] = rows["distributions_plus_nav"] - rows["distributions"]
    return rows


class ParserTests(unittest.TestCase):
    def test_footnotes_and_date(self):
        html = f"<p>performance as of September 30, 2025.</p><table>{HEAD}{ROW}{HEAD}</table>"
        as_of, rows = parse(html)
        self.assertEqual(as_of, "2025-09-30")
        self.assertEqual(rows, [["Example Fund, L.P.", "2024", "$600,000,000", "$243,895,444", "$0",
                                 "$360,546,696", "N/M [1]", "1.5x [1]"]])

    def test_layout_change_is_rejected(self):
        with self.assertRaises(ValueError):
            parse("<p>as of March 31, 2026</p><table><tr><td>Fund only</td></tr></table>")


class RollForwardTests(unittest.TestCase):
    def test_nav_bridge_and_flags(self):
        opening = frame()
        closing = frame(paid_in=[90, 45], distributions=[30, 0], distributions_plus_nav=[135, 58])
        table, _ = roll(opening, closing)
        fund_a = table.set_index("fund").loc["A"]
        # 100 opening NAV + 10 called - 10 distributed + 5 value change = 105 closing NAV
        self.assertEqual((fund_a.new_paid_in, fund_a.new_distributions, fund_a.value_change), (10, 10, 5))
        self.assertTrue(table.set_index("fund").loc["B", "paid_in_fell"])
        result = bridge(table).iloc[0]
        self.assertEqual(result.opening_nav + result.new_paid_in_existing_funds
                         + result.new_distributions_existing_funds + result.value_change_existing_funds,
                         result.closing_nav)

    def test_new_and_dropped_funds(self):
        closing = frame(match_name=["a", "c"], fund=["A", "C"])
        table, _ = roll(frame(), closing)
        self.assertEqual(sorted(table["status"]), ["dropped", "in both", "new"])
        self.assertTrue(table.set_index("fund").loc["B", "dropped_with_nav"])

    def test_near_match_and_partial_sale(self):
        opening = frame(fund=["Fund Cooperatief U.A.", "B"], match_name=["fund cooperatief u.a.", "b"],
                        commitment=[100, 100])
        closing = frame(fund=["Fund Co?peratief U.A.", "B"], match_name=["fund co?peratief u.a.", "b"],
                        commitment=[100, 50], distributions=[20, 40], distributions_plus_nav=[120, 45])
        table, _ = roll(opening, closing)
        self.assertEqual(table["status"].tolist().count("in both"), 2)
        self.assertTrue(table.set_index("fund").loc["Fund Co?peratief U.A.", "near_name_match"])
        sold = table.set_index("fund").loc["B"]
        self.assertTrue(sold.possible_partial_sale)
        self.assertEqual(sold.value_change, -55 + 40)


    def test_saved_snapshots(self):
        root = Path(__file__).resolve().parents[1]
        table, _ = roll(load(root / "data/snapshots/2025-09-30"), load(root / "data"))
        self.assertEqual(int(table["review"].sum()), 144)
        self.assertEqual(int(table["possible_partial_sale"].sum()), 10)
        self.assertEqual(len(bridge(table)), 2)  # bridge() raises if a programme does not close


class LabelTests(unittest.TestCase):
    def test_longest_prefix_wins(self):
        funds = label(add_metrics(load_source())).set_index("fund")
        self.assertEqual(funds.loc["Thrive Capital Partners IX, L.P.", "strategy_group"], "venture")
        self.assertEqual(funds.loc["Thrive Capital Partners IX Growth, L.P.", "strategy_group"], "growth")
        self.assertEqual(funds.loc["Balderton Capital IX, S.L.P.", "region"], "Europe")


if __name__ == "__main__":
    unittest.main()
