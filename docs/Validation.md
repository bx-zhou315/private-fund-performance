# Validation notes

These are the checks I run on the 31 March 2026 CalPERS tables and on the cash-flow model.

| Check | Result |
| --- | ---: |
| Fund records (private equity / private debt) | 551 (485 / 66) |
| Recalculated TVPI within 0.05x of CalPERS' multiple | 407 of 407 |
| Largest difference | 0.049975x |
| Records where CalPERS shows "N/M" instead of a multiple | 144 |
| Record with no capital paid in (ratios left blank) | 1 |
| Debt IRRs flagged for review | 6, all 2020 vintage |
| Programme–vintage groups | 33 |
| Funds with a peer quartile (groups of eight or more) | 145 |

## The six flagged IRRs

Each shows a 0.1% IRR next to a multiple of 1.2x–1.6x. Blackstone Real Estate Debt Strategies IV has already paid back 1.03x of the capital called, so its IRR can't be close to zero. CalPERS marks these vintages as "not meaningful" in a footnote, so the 0.1% looks like a placeholder. I keep the published value, flag it, and leave it out of the IRR counts.

## Cash-flow model

| Per $100 committed | Base case | Distributions one year later |
| --- | ---: | ---: |
| XIRR | 14.99% | 12.43% |
| TVPI | 2.11x | 2.11x |
| KS-PME | 1.07x | 0.94x |
| Direct Alpha | 1.26% | −0.99% |
| Lowest point of cumulative cash flow | −71.84 | −78.11 |

The base-case XIRR is almost exactly the 15% growth rate in the model, which is what you would expect: there are no fees, and all value eventually comes back as cash. Delaying distributions keeps the amounts the same but pays each one a year later, so the return falls.

A separate check recalculates XIRR with Newton's method, rebuilds the S&P 500 index levels from annual returns, and confirms that every distribution moved by exactly four quarters. The same figures are rebuilt with Excel formulas in [the XIRR workbook](../outputs/Cash_Flow_XIRR_Check.xlsx).

## Checking the report

On the Portfolio & Vintage page, select 2022: median DPI should be 0.24x for private debt (12 funds) and 0.02x for private equity (32 funds). The Distribution Timing page should show a −2.56 percentage-point change in XIRR.

The report files pass Microsoft's JSON schemas and the semantic model loads in Microsoft Analysis Services. I have not yet opened and refreshed it in Power BI Desktop on Windows.

[GitHub Actions](https://github.com/bx-zhou315/private-fund-performance/actions) reruns all of this on every change: the Python outputs and tests, the PostgreSQL exports compared row by row with Python, and the Power BI model check.
