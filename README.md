# CalPERS private markets performance review

Private equity funds report two kinds of value: cash that has actually been paid back to investors, and the manager's valuation of companies that have not been sold yet. I wanted to see how much of each sits in a real LP portfolio, and how far the published numbers can be trusted.

CalPERS is one of the few large LPs that publishes fund-level results, so I used its 31 March 2026 tables: 485 private equity and 66 private debt fund records. I recalculated every fund's multiples in PostgreSQL and Python, built a three-page Power BI report, and later added a check that compares each new CalPERS release with the previous one.

## What I found

- **Most of the value is still on paper.** Across the private equity programme, TVPI is 1.52x but DPI is 0.60x, so about $120bn is still unrealised NAV.
- **Debt pays back earlier.** For the 2022 vintage, median DPI is 0.24x for private debt (12 funds) and 0.02x for private equity (32 funds). By 2020 the two are level, at 0.47x and 0.46x.
- **Advent GPE IX is close to its peers on TVPI, but mostly unrealised.** It is at 1.49x against a 1.53x median for 22 comparable 2019 funds, and only 27% of its value has come back as cash. My [due diligence slides](outputs/Manager_Due_Diligence.pptx) focus on what that remaining NAV depends on.
- **Timing matters even when the multiple does not change.** In a simple fund model, delaying every distribution by a year leaves TVPI at 2.11x but cuts XIRR from 14.99% to 12.43%, and the fund goes from beating the S&P 500 (PME 1.07x) to trailing it (0.94x).
- **Venture funds have the biggest paper gains and the same lack of cash.** For 2022–2026 vintages, the 25 venture funds have a median TVPI of 1.35x against 1.17x for 222 other private equity funds. Median DPI is zero in both groups, and 14 of the 25 venture funds have not paid anything back yet.

## The report

| Page | What to look at |
| --- | --- |
| Portfolio & Vintage | Filter by programme and vintage to compare median DPI and TVPI. |
| Manager Due Diligence | Advent's private equity funds and Ares' direct lending funds next to same-vintage peers. |
| Distribution Timing | The base case against the same cash flows with distributions one year later. |

The quickest way to look around is to download [CalPERS-preview.html](powerbi/CalPERS-preview.html) and open it in a browser. The Power BI project itself is [CalPERS.pbip](powerbi/CalPERS.pbip): open it in Power BI Desktop on Windows with the Report and SemanticModel folders beside it, then select **Home → Refresh**.

## How I checked the numbers

CalPERS publishes cash in, cash out, cash out plus remaining value, net IRR and an "investment multiple", which is its name for TVPI. It does not publish DPI or NAV, so I calculate them. Before relying on that, I recalculated TVPI from the cash columns and compared it with CalPERS' own multiple: all 407 funds that have one match within 0.05x, which is the most that rounding to one decimal can explain. The other 144 are young funds where CalPERS shows "N/M" instead of a multiple.

Every number is calculated twice, once in [SQL](sql/calpers_snapshot.sql) and once in Python, and the build stops if the two disagree. Funds are ranked only against the same programme and vintage, and I only show a quartile when at least eight funds are in the group. Vintage here is CalPERS' definition: the year of its first cash flow.

Six 2020 private debt funds show a 0.1% IRR next to multiples of 1.2x–1.6x. One of them has already paid back more than it called, so a near-zero IRR can't be right. CalPERS' footnote says figures for 2020 and later vintages are not yet meaningful, so I kept the published values and flagged them instead of changing them. More detail is in [the validation notes](docs/Validation.md).

## Comparing two CalPERS releases

When a new release comes out, the useful question is what changed. [`src/rollforward.py`](src/rollforward.py) matches every fund in the 30 September 2025 release (which I recovered from the Internet Archive) to the 31 March 2026 one and splits the change in NAV into new capital called, new distributions and value change. The NAV bridge closes for both programmes. 144 of 565 fund records were flagged, and a few patterns stood out:

| What I saw | Funds | My reading |
| --- | ---: | --- |
| Commitment cut by 10% or more, distributions up, NAV down | 10 | Looks like CalPERS sold part of these stakes. Together they paid out $2.35bn and had a −$176m value change, about 3% of their opening NAV. CalPERS has said it used secondary sales to cut its 2019–21 buyout exposure. |
| Trident VI–IX disappear, Stone Point Fund VI–IX appear with the same vintages | 8 | Probably the same funds under a new name, but I have not merged them until I can confirm it |
| Cumulative paid-in capital went down | 12 | Five are euro or sterling funds, and their dollar figures move with exchange rates |
| Small commitment changes (5% or less) | 59 | Mostly non-dollar funds converted at a new exchange rate |
| Fund gone while it still held NAV | 14 | Exit, sale or rename |
| Same fund, but one release shows an accented letter as '?' | 4 | Matched by name similarity |

[Fund-level table](outputs/rollforward_2025-09-30_to_2026-03-31.csv) · [NAV bridge](outputs/rollforward_2025-09-30_to_2026-03-31_nav_bridge.csv)

## Monthly refresh

[A scheduled GitHub Actions job](.github/workflows/calpers-refresh.yml) downloads both CalPERS tables on the 3rd of each month. If the date hasn't changed, it checks that every field still matches the saved copy. When a new release appears, it runs the comparison above and opens an issue listing the funds to look at, so I only review the exceptions.

## Venture and growth funds

CalPERS doesn't say which strategy each fund follows, so I labelled 46 venture and growth funds myself by manager and fund name, six of them European. The labels are in [one file](data/strategy_labels.csv) so they're easy to check or change. [Comparison by vintage](outputs/venture_vs_pe.csv) · [labelled funds](outputs/venture_funds.csv)

## The cash-flow model

The timing page uses a [Takahashi–Alexander](https://allocatortraining.com/wp-content/uploads/2023/06/Illiquid-Alternative-Asset-Fund-Modeling-Takahashi-Alexander.pdf) model, the approach Yale's endowment published for planning private fund cash flows. Per $100 committed, capital is called mostly in the first four years, NAV grows 15% a year, and a rising share of NAV is paid out each year until the fund is fully distributed in year 10. The cash flows are made up to show how timing works; they are not Advent's. I also rebuilt the returns with Excel formulas in [an XIRR workbook](outputs/Cash_Flow_XIRR_Check.xlsx).

## Using AI

I used ChatGPT and Claude to help write the code, and tested the results against the source data. I also tried using AI to extract a fund table into CSV: all 40 fields in a five-row sample matched the source. AI can copy a number wrongly without saying so, which is why [the prompt](workflow/extract_fund_table.md) comes with [a script that checks every field](src/check_pilot.py).

## What it can't tell you

This is one investor's portfolio, so the medians describe CalPERS' funds, not the whole market, and each vintage mixes buyout, growth, venture and other strategies. Without dated cash flows for each fund, I can check multiples but not recalculate IRRs.

## Run it yourself

With Python 3.10+ and PostgreSQL:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/analyse.py
python src/cashflows.py
python src/venture.py
python src/rollforward.py data/snapshots/2025-09-30 data
python -m unittest discover -s tests

mkdir -p powerbi/.build
psql -X -d postgres -f sql/calpers_snapshot.sql
python powerbi/build_project.py --check-sql
```

| File | Contents |
| --- | --- |
| [Source table](data/source_rows.tsv) | CalPERS' 31 March 2026 tables |
| [Fund metrics](outputs/fund_metrics.csv) | Paid-in capital, distributions, NAV, flags and peer ranks for each fund |
| [Vintage summary](outputs/vintage_summary.csv) | Fund counts, medians and quartiles by programme and vintage |

## Sources

- [CalPERS private equity fund performance](https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/pep-fund-performance-print)
- [CalPERS private debt fund performance](https://www.calpers.ca.gov/investments/about-investment-office/investment-organization/private-debt-performance/printfunds)
- [CalPERS 2025-26 private equity annual programme review](https://www.calpers.ca.gov/documents/2025-26-pe-annual-program-review/download)
- [Takahashi and Alexander, Illiquid Alternative Asset Fund Modeling](https://allocatortraining.com/wp-content/uploads/2023/06/Illiquid-Alternative-Asset-Fund-Modeling-Takahashi-Alexander.pdf)
- [Gredil, Griffiths and Stucke, The Direct Alpha Method](https://www.sciencedirect.com/science/article/pii/S0929119923000093)
- [S&P 500 annual total returns](https://www.slickcharts.com/sp500/returns)
