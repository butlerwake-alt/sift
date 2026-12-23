# SIFT Momentum Shield V1 — historical results

These figures come from the frozen run on Dec 22, 2026. They are historical backtests, not forward results. Parameters were not changed after seeing them. Paper only.

Preregistration sha256: `ad971064758d8722dea256e018c0fb69113b129de7d17a9e675362bfc19166a0`

Data: Yahoo Finance adjusted daily OHLC. Bitcoin series: BTC-USD. Last completed common session used: 2026-12-21, because the BTC-USD bar for 2026-12-22 was not yet available.

## Primary window (proxy)

Longest reliable full-universe window: **2015-10-01 to 2026-12-21**.

The defensive leg uses **BIL before SGOV exists, then SGOV**. That BIL splice is a proxy.

| | Momentum Shield | SPY buy-and-hold | QQQ buy-and-hold |
|---|---:|---:|---:|
| Ending balance | $20,196.76 | $45,667.24 | $72,041.58 |
| Total return | +102.07% | +356.90% | +618.98% |
| Annualized return | +6.47% | +14.50% | +19.22% |
| Max drawdown | −10.19% | −33.72% | −35.12% |
| Sharpe | 1.32 | 0.85 | 0.90 |
| Worst year | 2018, −6.09% | 2022, −18.18% | 2022, −32.58% |

Trades: 184. Fees paid: $182.64. The book halted on the 2018-12-24 close at −10.19% and sold risk assets at the 2018-12-26 open. After that halt the path stays paused. The realized loss exceeded 10% because the fill is the next open.

## In-sample and out-of-sample

In-sample, 2015-10-01 to 2019-12-31: ending $16,676.31, annualized +12.80%, max drawdown −10.19%, Sharpe 1.58. The halt occurred inside this window.

Continuous path from 2020-01-02 to 2026-12-21: ending $20,196.76, annualized +2.78%, max drawdown −0.21%. This slice is the already-halted book earning defensive yield. Its Sharpe is not a live-strategy Sharpe.

Fresh $10,000 start on 2020-01-02, same frozen rules: ending $11,307.98, total return +12.69%, annualized +1.73%, max drawdown −10.59%, Sharpe 0.73, worst year 2020 −6.58%, 20 trades, halted on 2020-03-12. Same window SPY ended at $24,927.20 and QQQ at $32,916.14.

## Live-instrument window

SGOV window, no BIL splice: **2020-06-01 to 2026-12-21**. Ending $15,120.74, total return +49.74%, annualized +6.35%, max drawdown −10.00%, Sharpe 1.02, worst year 2022 −5.03%, 218 trades. Halted on 2022-04-27. Same window SPY ended at $26,407.36 and QQQ at $30,294.30.

## Walk-forward calendar years (primary continuous path)

2015 +0.98% (partial year from Oct 1), 2016 +7.97%, 2017 +59.71%, 2018 −6.09%, 2019 +2.03%, 2020 +0.40%, 2021 −0.10%, 2022 +1.40%, 2023 +4.94%, 2024 +5.19%, 2025 +4.15%, 2026 +3.57% through Dec 21. Years after the 2018 halt are defensive-asset returns.

## Sensitivity

Neighbor cells were scored and left unused. The frozen 6/12, 10-month, 30%/10% rule stayed in place. Examples from the saved sensitivity file: 5/12 lookbacks annualized +5.88%; max 4 names +6.73%; Bitcoin cap 15% +8.52% with max drawdown −11.67%; halt at 12% +11.04% with max drawdown −11.97%. Those alternatives were not adopted.

## Forward book

Forward start remains **2026-12-23**. On Dec 22, 2026 the book was opened at **$10,000**, status **Awaiting first mark**, market mode **Defensive**. The Nov 30, 2026 month-end signal selected no risk asset: QQQ, SPY, GLD, VEA and BTC each failed the dual-momentum or trend gate. Copy trading is disabled.
