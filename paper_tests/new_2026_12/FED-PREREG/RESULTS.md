# FED-1: Bitcoin around FOMC (Fed) announcements — RESULTS (New experiment, run Monday Dec 7, 2026)

Pre-registration: PREREGISTRATION.md, sha256 b4d7affe273ee106f783ed622b38eb3d6701b48024a52b2bc7bc238ccadcc8b1 (committed and pushed as 0664cbf before any event return, grid cell or strategy was computed). Rules, grid, split and pass criteria were not changed after seeing results. Paper only. New experiment, not original evidence. No strategy card was added to the live site; data.js and bots.html were not touched.

## Plain-English verdict

**There is no reliable Fed-timing edge for Bitcoin, and no Fed strategy from this test is eligible for SIFT.**

- **The decision day itself is a coin flip.** Across all 112 decisions since 2013, Bitcoin's average move from the day-before close to the decision-day close was -0.02% (median +0.18%; higher 56% of the time).
- **$2,000 bought the day before the Fed and sold on decision day** was worth about $2,000 before costs (average $2,000, median $2,004) and **$1,985 after costs** (0.375% per side). After costs it made money only 38% of the time.
- **Best buy/sell window in the older years:** buy at the decision-day close and sell 30 days later, but only when the Fed did not hike (Family N, offsets 0 / +30). It averaged +16.6% net per window in 2013 to Nov 2023. But random 30-day windows in the same years averaged +14.9%, so most of that is Bitcoin's long-run rise, not the Fed. Its random-date p-value is 0.37 (1.00 after the multiple-testing correction for 136 windows). On the recent ~3-year holdout it averaged **-0.08%** per window (holdout random p 0.85). **It did not hold up out of sample.**
- **The "Fed risk-off" idea (step aside for 30 days after a hike)** is the only hint of a pattern. After hikes, Bitcoin averaged -5.3% over the next 30 days from the day-before close (median -4.8%; lower 76% of the time; 21 hikes). But only 20 hikes are in the in-sample years, the best post-hike cash window had Bonferroni p 1.00 (single-window p 0.10), and the holdout contains just **one** hike (Sept 16, 2026), after which Bitcoin was **up** 7.8% 30 days later. Too few cases, and the one out-of-sample case went the wrong way.
- Every candidate has a full-period max drawdown between -72% and -85%, far past SIFT's 10% limit, and none beats buy-and-hold on the holdout.

**Recommendation for SIFT:** use the Fed calendar as **context only** (for example a note that a decision is coming), not as a trading rule. The top-ranked rule, FED-1 "skip post-hike" (buy at the decision-day close, sell 30 days later, skip hikes), is **research-only**.

## Label, category, why we picked this
- **Label: research-only.** It fails three of the four preregistered eligibility conditions: full-period max drawdown -72.5% (limit -10%); in-sample Bonferroni p 1.00 (needs < 0.05); holdout score -0.08% with holdout random p 0.85 (needs > 0 and < 0.05). It passes only the trade-count test (90 windows).
- **Category:** Macro Event Study / Calendar Strategy.
- **Why we picked this:** Brian asked whether buying $2,000 the day before a Fed announcement and selling on a typical day afterwards could be a SIFT strategy, after public market commentary on X said Bitcoin often rises on Fed hike days but is usually lower a month later. Fed dates are known in advance, so a calendar rule is easy to follow and easy to test honestly. We tested every Fed decision that has Bitcoin price history, with fixed costs, a preregistered grid, a holdout of the most recent ~3 years and a random-date baseline.

## Data
- **Bitcoin prices:** Bitstamp BTC/USD daily candles (public API), UTC days. The daily close is at 00:00 UTC = 7:00 p.m. EST / 8:00 p.m. EDT. Snapshot 2012-12-01 to 2026-12-07 (last completed UTC day). Bitstamp was used instead of Coinbase because Coinbase daily history starts 2015-07-20 (losing 2013 to mid-2015) and Coinbase's 2026-11-13 daily close is stale (it repeats the next day's close, while Bitstamp and Kraken agree). Robustness: re-scoring the chosen windows on Coinbase closes (2015-07-20 onward) gives the same numbers to 2 decimals (coinbase_robustness.csv).
- **Fed decisions:** federalreserve.gov FOMC historical pages, the FOMC calendar page, each meeting's statement, and the Fed's target-range change table. Decision day D = the statement release date (2:00 p.m. ET for scheduled meetings). Frozen list: fomc_decisions.csv.
- **112 decisions, 2013-01-30 to 2026-10-28:** 21 hikes, 11 cuts, 80 holds. Two unscheduled emergency cuts are flagged: 2020-03-03 (-50 bp, Tuesday, statement 10:00 a.m. ET) and 2020-03-15 (-100 bp, Sunday, statement 5:00 p.m. EDT). In-sample: 88 decisions (through 2023-11-01). Holdout: 24 decisions (2023-12-13 to 2026-10-28; 1 hike, 6 cuts, 17 holds). The next decision, 2026-12-09, is not tested.
- Timing: for a Wednesday 2:00 p.m. ET statement, the day -1 close is Tuesday 7:00 p.m. ET and the decision-day close is Wednesday 7:00 p.m. ET, about 5 hours after the statement.
- Costs 0.375% per side. Start $2,000. Cash earns 0. Long-only spot.

## 1. Every Fed decision and what Bitcoin did (measured from the day-before close, gross)
"$2K" columns: value of $2,000 bought at the day -1 close, net of 0.375% per side.

| # | Decision date | Day | Decision | Size (bp) | BTC close day -1 | Decision day | +1d | +7d | +30d | +60d | $2K at decision day (net) | $2K at +30d (net) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2013-01-30 | Wed | hold | +0 | $19.35 | +0.5% | +5.7% | +8.1% | +78.5% | +396.9% | $1,995 | $3,544 |
| 2 | 2013-03-20 | Wed | hold | +0 | $59.41 | +8.1% | +21.6% | +50.3% | +98.1% | +95.9% | $2,145 | $3,933 |
| 3 | 2013-05-01 | Wed | hold | +0 | $139.88 | -16.5% | -23.6% | -19.1% | -8.6% | -36.0% | $1,657 | $1,815 |
| 4 | 2013-06-19 | Wed | hold | +0 | $104.50 | +0.7% | -1.8% | -5.5% | -17.2% | -5.0% | $1,999 | $1,643 |
| 5 | 2013-07-31 | Wed | hold | +0 | $96.57 | +1.8% | +0.1% | +0.5% | +29.3% | +31.5% | $2,020 | $2,567 |
| 6 | 2013-09-18 | Wed | hold | +0 | $126.92 | +0.1% | -2.2% | -2.9% | +20.5% | +276.1% | $1,986 | $2,391 |
| 7 | 2013-10-30 | Wed | hold | +0 | $204.69 | -3.5% | -0.6% | +28.6% | +453.0% | +255.7% | $1,916 | $10,978 |
| 8 | 2013-12-18 | Wed | hold | +0 | $673.62 | -22.8% | +1.7% | +0.8% | +18.4% | -7.8% | $1,532 | $2,349 |
| 9 | 2014-01-29 | Wed | hold | +0 | $788.00 | +0.8% | +1.5% | -0.7% | -30.0% | -41.6% | $2,001 | $1,390 |
| 10 | 2014-03-19 | Wed | hold | +0 | $612.00 | -0.1% | -3.9% | -5.0% | -21.1% | -27.0% | $1,982 | $1,567 |
| 11 | 2014-04-30 | Wed | hold | +0 | $448.00 | +0.2% | +2.9% | -1.8% | +38.6% | +33.9% | $1,989 | $2,752 |
| 12 | 2014-06-18 | Wed | hold | +0 | $606.48 | +0.1% | -2.2% | -7.6% | +4.3% | -18.1% | $1,987 | $2,071 |
| 13 | 2014-07-30 | Wed | hold | +0 | $585.95 | -3.8% | -0.7% | -0.8% | -13.1% | -35.9% | $1,910 | $1,725 |
| 14 | 2014-09-17 | Wed | hold | +0 | $462.02 | -2.1% | -8.0% | -8.3% | -17.0% | -15.6% | $1,942 | $1,648 |
| 15 | 2014-10-29 | Wed | hold | +0 | $356.96 | -6.0% | -3.0% | -5.2% | +5.6% | -11.0% | $1,867 | $2,096 |
| 16 | 2014-12-17 | Wed | hold | +0 | $329.05 | -2.1% | -5.0% | -1.8% | -36.8% | -28.4% | $1,942 | $1,255 |
| 17 | 2015-01-28 | Wed | hold | +0 | $263.98 | -10.6% | -10.7% | -14.0% | -4.2% | -8.3% | $1,775 | $1,901 |
| 18 | 2015-03-18 | Wed | hold | +0 | $282.80 | -9.3% | -7.4% | -12.7% | -21.3% | -16.6% | $1,800 | $1,562 |
| 19 | 2015-04-29 | Wed | hold | +0 | $225.16 | +0.1% | +4.9% | +1.5% | +4.8% | +10.4% | $1,988 | $2,081 |
| 20 | 2015-06-17 | Wed | hold | +0 | $250.09 | -0.9% | -0.7% | -4.0% | +11.7% | +2.4% | $1,967 | $2,218 |
| 21 | 2015-07-29 | Wed | hold | +0 | $294.01 | -1.4% | -2.0% | -4.4% | -21.2% | -20.9% | $1,957 | $1,564 |
| 22 | 2015-09-17 | Thu | hold | +0 | $228.34 | +1.7% | +2.1% | +2.4% | +18.3% | +44.9% | $2,018 | $2,348 |
| 23 | 2015-10-28 | Wed | hold | +0 | $295.54 | +3.4% | +6.5% | +38.0% | +20.8% | +42.7% | $2,053 | $2,399 |
| 24 | 2015-12-16 | Wed | hike | +25 | $464.53 | -1.9% | -1.8% | -4.7% | -22.5% | -12.8% | $1,948 | $1,538 |
| 25 | 2016-01-27 | Wed | hold | +0 | $391.77 | +0.8% | -3.1% | -6.0% | +10.3% | +8.4% | $2,001 | $2,189 |
| 26 | 2016-03-16 | Wed | hold | +0 | $415.85 | +0.2% | +0.6% | +0.4% | +3.3% | +10.0% | $1,988 | $2,050 |
| 27 | 2016-04-27 | Wed | hold | +0 | $467.42 | -4.7% | -3.9% | -4.5% | +1.0% | +34.8% | $1,891 | $2,005 |
| 28 | 2016-06-15 | Wed | hold | +0 | $685.25 | +1.4% | +11.9% | -12.2% | -3.0% | -17.0% | $2,013 | $1,925 |
| 29 | 2016-07-27 | Wed | hold | +0 | $651.24 | +0.3% | +0.3% | -13.5% | -11.1% | -8.0% | $1,992 | $1,764 |
| 30 | 2016-09-21 | Wed | hold | +0 | $600.94 | -0.9% | -0.9% | +0.5% | +4.7% | +21.0% | $1,967 | $2,078 |
| 31 | 2016-11-02 | Wed | hold | +0 | $726.60 | +2.1% | -5.7% | -0.7% | +6.0% | +37.3% | $2,027 | $2,104 |
| 32 | 2016-12-14 | Wed | hike | +25 | $775.35 | +0.2% | +0.1% | +7.4% | +6.5% | +29.1% | $1,989 | $2,114 |
| 33 | 2017-02-01 | Wed | hold | +0 | $963.99 | +2.0% | +4.7% | +9.0% | +33.3% | +11.8% | $2,026 | $2,647 |
| 34 | 2017-03-15 | Wed | hike | +25 | $1,246 | +0.9% | -5.9% | -16.7% | -6.1% | +43.2% | $2,003 | $1,865 |
| 35 | 2017-05-03 | Wed | hold | +0 | $1,448 | +3.8% | +6.2% | +22.4% | +71.9% | +73.0% | $2,061 | $3,413 |
| 36 | 2017-06-14 | Wed | hike | +25 | $2,703 | -9.4% | -10.3% | -1.7% | -18.1% | +50.0% | $1,799 | $1,625 |
| 37 | 2017-07-26 | Wed | hold | +0 | $2,565 | -1.6% | +4.0% | +5.4% | +69.8% | +42.9% | $1,954 | $3,371 |
| 38 | 2017-09-20 | Wed | hold | +0 | $3,889 | -0.4% | -7.0% | +8.0% | +53.7% | +106.2% | $1,978 | $3,051 |
| 39 | 2017-11-01 | Wed | hold | +0 | $6,434 | +4.8% | +9.3% | +15.8% | +68.5% | +115.7% | $2,080 | $3,344 |
| 40 | 2017-12-13 | Wed | hike | +25 | $16,650 | -2.4% | -1.5% | -1.1% | -17.2% | -51.5% | $1,937 | $1,643 |
| 41 | 2018-01-31 | Wed | hold | +0 | $9,971 | +1.8% | -9.8% | -23.9% | +10.6% | -31.7% | $2,020 | $2,196 |
| 42 | 2018-03-21 | Wed | hike | +25 | $8,904 | -0.1% | -2.2% | -10.9% | -0.5% | -4.3% | $1,983 | $1,975 |
| 43 | 2018-05-02 | Wed | hold | +0 | $9,067 | +1.7% | +7.3% | +2.7% | -17.1% | -30.0% | $2,019 | $1,645 |
| 44 | 2018-06-13 | Wed | hike | +25 | $6,558 | -3.8% | +1.4% | +3.0% | -5.2% | -3.8% | $1,909 | $1,881 |
| 45 | 2018-08-01 | Wed | hold | +0 | $7,725 | -1.6% | -2.5% | -18.7% | -9.2% | -14.6% | $1,953 | $1,803 |
| 46 | 2018-09-26 | Wed | hike | +25 | $6,429 | +0.5% | +3.9% | +0.4% | -0.4% | -38.7% | $1,995 | $1,978 |
| 47 | 2018-11-08 | Thu | hold | +0 | $6,501 | -1.5% | -2.7% | -14.1% | -47.7% | -38.4% | $1,956 | $1,038 |
| 48 | 2018-12-19 | Wed | hike | +25 | $3,667 | +0.5% | +11.1% | +3.9% | -1.6% | -1.1% | $1,994 | $1,954 |
| 49 | 2019-01-30 | Wed | hold | +0 | $3,390 | +1.4% | +0.7% | -0.8% | +12.3% | +20.8% | $2,012 | $2,229 |
| 50 | 2019-03-20 | Wed | hold | +0 | $3,998 | +0.8% | -0.6% | +0.7% | +32.3% | +105.1% | $2,002 | $2,626 |
| 51 | 2019-05-01 | Wed | hold | +0 | $5,269 | +0.9% | +2.2% | +12.8% | +62.2% | +104.2% | $2,004 | $3,220 |
| 52 | 2019-06-19 | Wed | hold | +0 | $9,079 | +2.2% | +5.0% | +42.3% | +16.0% | +13.7% | $2,029 | $2,304 |
| 53 | 2019-07-31 | Wed | cut | -25 | $9,594 | +5.1% | +8.5% | +24.8% | -0.1% | -16.1% | $2,087 | $1,982 |
| 54 | 2019-09-18 | Wed | cut | -25 | $10,196 | -0.4% | +0.7% | -17.3% | -22.0% | -16.6% | $1,977 | $1,549 |
| 55 | 2019-10-30 | Wed | cut | -25 | $9,427 | -2.8% | -2.9% | -0.9% | -17.8% | -21.6% | $1,929 | $1,633 |
| 56 | 2019-12-11 | Wed | hold | +0 | $7,216 | -0.1% | -0.4% | +1.0% | +13.6% | +41.0% | $1,983 | $2,256 |
| 57 | 2020-01-29 | Wed | hold | +0 | $9,400 | -1.2% | +1.1% | +2.3% | -7.4% | -37.5% | $1,962 | $1,838 |
| 58 | 2020-03-03 | Tue | cut (emergency) | -50 | $8,917 | -1.8% | -1.8% | -11.6% | -23.7% | +0.8% | $1,949 | $1,514 |
| 59 | 2020-03-15 | Sun | cut (emergency) | -100 | $5,169 | +3.4% | -2.6% | +12.4% | +33.1% | +89.5% | $2,052 | $2,642 |
| 60 | 2020-04-29 | Wed | hold | +0 | $7,768 | +13.2% | +11.1% | +17.9% | +21.3% | +17.4% | $2,246 | $2,408 |
| 61 | 2020-06-10 | Wed | hold | +0 | $9,777 | +1.2% | -5.2% | -3.2% | -5.0% | +19.5% | $2,009 | $1,885 |
| 62 | 2020-07-29 | Wed | hold | +0 | $10,939 | +1.6% | +1.6% | +7.5% | +5.5% | -1.4% | $2,016 | $2,093 |
| 63 | 2020-09-16 | Wed | hold | +0 | $10,784 | +1.6% | +1.4% | -5.1% | +5.0% | +48.1% | $2,016 | $2,084 |
| 64 | 2020-11-05 | Thu | hold | +0 | $14,161 | +10.2% | +10.2% | +15.1% | +35.3% | +126.0% | $2,188 | $2,686 |
| 65 | 2020-12-16 | Wed | hold | +0 | $19,435 | +9.9% | +17.4% | +19.6% | +89.1% | +150.4% | $2,182 | $3,754 |
| 66 | 2021-01-27 | Wed | hold | +0 | $32,505 | -6.4% | +3.0% | +16.0% | +42.5% | +71.6% | $1,858 | $2,828 |
| 67 | 2021-03-17 | Wed | hold | +0 | $56,908 | +3.5% | +1.3% | -8.1% | +8.0% | -18.4% | $2,055 | $2,143 |
| 68 | 2021-04-28 | Wed | hold | +0 | $55,091 | -0.3% | -2.7% | +4.4% | -35.2% | -37.0% | $1,978 | $1,286 |
| 69 | 2021-06-16 | Wed | hold | +0 | $40,171 | -4.5% | -5.2% | -16.2% | -21.9% | +17.1% | $1,895 | $1,551 |
| 70 | 2021-07-28 | Wed | hold | +0 | $39,475 | +1.4% | +1.4% | +0.7% | +24.4% | +9.4% | $2,013 | $2,469 |
| 71 | 2021-09-22 | Wed | hold | +0 | $40,597 | +7.4% | +10.6% | +2.3% | +49.5% | +44.5% | $2,131 | $2,968 |
| 72 | 2021-11-03 | Wed | hold | +0 | $63,260 | -0.5% | -2.9% | +2.6% | -15.0% | -25.1% | $1,975 | $1,686 |
| 73 | 2021-12-15 | Wed | hold | +0 | $48,390 | +1.0% | -1.5% | +0.5% | -10.9% | -13.0% | $2,005 | $1,768 |
| 74 | 2022-01-26 | Wed | hold | +0 | $36,976 | -0.4% | +0.6% | -0.1% | +6.1% | +26.7% | $1,977 | $2,106 |
| 75 | 2022-03-16 | Wed | hike | +25 | $39,303 | +4.7% | +4.2% | +9.2% | +3.2% | -20.4% | $2,078 | $2,049 |
| 76 | 2022-05-04 | Wed | hike | +50 | $37,730 | +5.2% | -3.2% | -23.1% | -21.4% | -48.9% | $2,088 | $1,561 |
| 77 | 2022-06-15 | Wed | hike | +75 | $22,097 | +2.1% | -7.8% | -9.7% | -5.7% | +10.1% | $2,026 | $1,872 |
| 78 | 2022-07-27 | Wed | hike | +75 | $21,260 | +8.0% | +12.2% | +7.4% | -4.8% | -11.5% | $2,145 | $1,891 |
| 79 | 2022-09-21 | Wed | hike | +75 | $18,878 | -2.2% | +2.8% | +2.8% | +1.5% | -13.9% | $1,942 | $2,015 |
| 80 | 2022-11-02 | Wed | hike | +75 | $20,480 | -1.6% | -1.3% | -22.5% | -16.5% | -18.9% | $1,953 | $1,657 |
| 81 | 2022-12-14 | Wed | hike | +50 | $17,772 | +0.2% | -2.3% | -5.3% | +12.2% | +22.6% | $1,988 | $2,226 |
| 82 | 2023-02-01 | Wed | hike | +25 | $23,127 | +2.6% | +1.6% | -0.7% | -3.3% | +21.9% | $2,037 | $1,919 |
| 83 | 2023-03-22 | Wed | hike | +25 | $28,192 | -3.1% | +0.5% | +0.6% | -3.3% | -5.1% | $1,924 | $1,919 |
| 84 | 2023-05-03 | Wed | hike | +25 | $28,680 | +1.2% | +0.6% | -3.7% | -5.0% | +6.8% | $2,009 | $1,886 |
| 85 | 2023-06-14 | Wed | hold | +0 | $25,934 | -3.1% | -1.4% | +15.7% | +16.9% | +12.9% | $1,923 | $2,322 |
| 86 | 2023-07-26 | Wed | hike | +25 | $29,224 | +0.4% | -0.0% | -0.2% | -10.9% | -10.2% | $1,994 | $1,769 |
| 87 | 2023-09-20 | Wed | hold | +0 | $27,214 | -0.3% | -2.4% | -3.1% | +9.1% | +37.5% | $1,979 | $2,165 |
| 88 | 2023-11-01 | Wed | hold | +0 | $34,661 | +2.2% | +0.8% | +2.8% | +11.7% | +21.9% | $2,030 | $2,217 |
| 89 | 2023-12-13 | Wed | hold | +0 | $41,458 | +3.5% | +3.8% | +5.3% | +3.2% | +16.5% | $2,054 | $2,048 |
| 90 | 2024-01-31 | Wed | hold | +0 | $42,946 | -0.9% | +0.3% | +3.3% | +45.4% | +66.0% | $1,967 | $2,886 |
| 91 | 2024-03-20 | Wed | hold | +0 | $61,897 | +9.7% | +5.8% | +12.2% | +3.1% | +7.1% | $2,177 | $2,047 |
| 92 | 2024-05-01 | Wed | hold | +0 | $60,632 | -3.9% | -2.5% | +0.9% | +11.3% | +3.4% | $1,907 | $2,209 |
| 93 | 2024-06-12 | Wed | hold | +0 | $67,306 | +1.4% | -0.8% | -3.5% | -14.0% | -12.8% | $2,013 | $1,707 |
| 94 | 2024-07-31 | Wed | hold | +0 | $66,171 | -2.4% | -1.3% | -16.7% | -10.7% | -0.9% | $1,938 | $1,773 |
| 95 | 2024-09-18 | Wed | cut | -50 | $60,316 | +2.4% | +4.3% | +4.7% | +13.4% | +49.0% | $2,032 | $2,252 |
| 96 | 2024-11-07 | Thu | cut | -25 | $75,637 | +0.4% | +1.2% | +15.5% | +32.1% | +35.2% | $1,992 | $2,623 |
| 97 | 2024-12-18 | Wed | cut | -25 | $106,187 | -5.7% | -8.3% | -6.4% | -1.9% | -9.5% | $1,872 | $1,946 |
| 98 | 2025-01-29 | Wed | hold | +0 | $101,292 | +2.4% | +3.4% | -4.6% | -16.8% | -18.7% | $2,033 | $1,652 |
| 99 | 2025-03-19 | Wed | hold | +0 | $82,715 | +5.0% | +1.7% | +5.1% | +2.1% | +28.8% | $2,085 | $2,027 |
| 100 | 2025-05-07 | Wed | hold | +0 | $96,814 | +0.2% | +6.7% | +6.9% | +7.8% | +12.8% | $1,990 | $2,140 |
| 101 | 2025-06-18 | Wed | hold | +0 | $104,584 | +0.3% | +0.1% | +2.7% | +12.8% | +12.3% | $1,991 | $2,240 |
| 102 | 2025-07-30 | Wed | hold | +0 | $117,926 | -0.1% | -1.9% | -2.5% | -8.1% | -4.8% | $1,983 | $1,824 |
| 103 | 2025-09-17 | Wed | cut | -25 | $116,837 | -0.3% | +0.2% | -3.0% | -8.9% | -19.4% | $1,979 | $1,809 |
| 104 | 2025-10-29 | Wed | cut | -25 | $112,925 | -2.6% | -4.1% | -8.0% | -19.5% | -22.2% | $1,934 | $1,598 |
| 105 | 2025-12-10 | Wed | cut | -25 | $92,695 | -0.7% | -0.2% | -7.0% | -2.4% | -24.2% | $1,971 | $1,938 |
| 106 | 2026-01-28 | Wed | hold | +0 | $89,135 | +0.0% | -5.2% | -18.1% | -26.1% | -26.0% | $1,986 | $1,467 |
| 107 | 2026-03-18 | Wed | hold | +0 | $73,928 | -3.6% | -5.4% | -3.5% | +4.3% | +4.7% | $1,913 | $2,070 |
| 108 | 2026-04-29 | Wed | hold | +0 | $76,323 | -0.8% | -0.0% | +6.7% | -3.9% | -22.1% | $1,970 | $1,908 |
| 109 | 2026-06-17 | Wed | hold | +0 | $65,613 | -1.8% | -4.2% | -7.0% | -2.6% | -4.2% | $1,950 | $1,933 |
| 110 | 2026-07-29 | Wed | hold | +0 | $63,851 | +0.1% | +1.4% | +1.2% | +21.9% | +32.3% | $1,986 | $2,420 |
| 111 | 2026-09-16 | Wed | hike | +25 | $75,577 | +0.7% | +1.0% | +11.7% | +7.8% | -13.6% | $2,000 | $2,141 |
| 112 | 2026-10-28 | Wed | hold | +0 | $80,811 | +0.5% | -3.7% | -0.5% | -25.9% | n/a | $1,996 | $1,471 |

## 2. Summary by decision type (gross Bitcoin returns from the day-before close)

| Decision | Meetings | Decision day | +1 day | +7 days | +30 days | +60 days |
|---|---|---|---|---|---|---|
| Cut | 11 | avg -0.3%, median -0.4%, 36% up | avg -0.5%, median -0.2%, 46% up | avg +0.3%, median -3.0%, 36% up | avg -1.6%, median -2.4%, 27% up | avg +4.1%, median -16.1%, 36% up |
| Hike | 21 | avg +0.1%, median +0.4%, 62% up | avg +0.1%, median +0.1%, 52% up | avg -2.6%, median -0.7%, 43% up | avg -5.3%, median -4.8%, 24% up | avg -3.4%, median -5.1%, 33% up |
| Hold | 80 | avg -0.0%, median +0.2%, 58% up | avg +0.3%, median +0.0%, 50% up | avg +1.5%, median +0.5%, 52% up | avg +15.3%, median +5.5%, 64% up | avg +26.4%, median +10.4%, 60% up |
| All | 112 | avg -0.0%, median +0.2%, 56% up | avg +0.2%, median +0.0%, 50% up | avg +0.6%, median -0.2%, 49% up | avg +9.8%, median +2.6%, 53% up | avg +18.6%, median +3.4%, 52% up |

Reading it: hikes tend to be followed by weakness. From the day-before close, Bitcoin was lower 30 days later after 16 of 21 hikes (average -5.3%, median -4.8%). Holds (no change) were followed by gains on average (+15.3% at 30 days), but that mostly reflects the bull years when the Fed was on hold. Cuts are mixed and few (11). On the decision day itself, all three types average within half a percent of zero.

## 3. Summary by year (gross, average from the day-before close)

| Year | Meetings (hike/cut/hold) | Decision day avg | +7 days avg | +30 days avg | +30 days % up | +60 days avg |
|---|---|---|---|---|---|---|
| 2013 | 8 (0/0/8) | -4.0% | +7.6% | +84.0% | 75% | +125.9% |
| 2014 | 8 (0/0/8) | -1.6% | -3.9% | -8.7% | 38% | -18.0% |
| 2015 | 8 (1/0/7) | -2.4% | +0.3% | -1.7% | 50% | +5.2% |
| 2016 | 8 (1/0/7) | -0.1% | -3.6% | +2.2% | 75% | +14.4% |
| 2017 | 8 (3/0/5) | -0.3% | +5.1% | +32.0% | 62% | +48.9% |
| 2018 | 8 (4/0/4) | -0.3% | -7.2% | -8.9% | 12% | -20.3% |
| 2019 | 8 (0/3/5) | +0.9% | +7.8% | +12.1% | 62% | +28.8% |
| 2020 | 9 (0/2/7) | +4.2% | +6.1% | +17.0% | 67% | +45.9% |
| 2021 | 8 (0/0/8) | +0.2% | +0.3% | +5.2% | 50% | +6.1% |
| 2022 | 8 (7/0/1) | +2.0% | -5.2% | -3.2% | 50% | -6.8% |
| 2023 | 8 (4/0/4) | +0.4% | +2.1% | +2.3% | 50% | +12.8% |
| 2024 | 8 (0/3/5) | +0.1% | +1.2% | +9.8% | 62% | +17.2% |
| 2025 | 8 (0/3/5) | +0.5% | -1.3% | -4.1% | 38% | -4.4% |
| 2026 | 7 (1/0/6) | -0.7% | -1.4% | -3.5% | 43% | -4.8% |

2026 has 7 decisions; the Oct 28, 2026 decision has no +60-day outcome yet.

## 4. The public-commentary claim, checked on our data
The commentary said Bitcoin closed higher on 9 of the Fed's last 12 hike days but was lower a month later in 8 of them. **Our data matches:** of the last 12 hikes (2022-03-16 to 2026-09-16), Bitcoin was higher on the decision day 9 times and lower 30 days later 8 times (measured from the day-before close).
For the 2022-23 hikes (11), the commentary gave +1.6% on hike day, -4.1% after a week, -4.9% after 30 days and -6.1% after 60 days. **Our data matches:** +1.6% on hike day, -4.1% after a week, -4.9% after 30 days, -6.1% after 60 days.
For the Sept 16, 2026 hike, the commentary said Bitcoin peaked at $86.6K on Sept 21 and was down 13.6% 60 days later. Our Bitstamp data: highest daily close after the statement $86,587 on Sept 21, 2026; +60 days from the day-before close -13.6%. Matches.
So the pattern in the commentary is real in the hike sample, but 21 hikes (and one in the holdout) are too few to build a rule on, and the random-date and holdout tests below do not confirm a tradable edge.

## 5. $2,000 bought at the day-before close: what it becomes (net of costs)

| Sell at | Avg value gross | Avg value net | Median value net | Share profitable (net) |
|---|---|---|---|---|
| Decision-day close | $2,000 | $1,985 | $1,989 | 38% |
| Day +1 close | $2,005 | $1,990 | $1,985 | 39% |
| Day +7 close | $2,013 | $1,998 | $1,982 | 42% |
| Day +30 close | $2,196 | $2,179 | $2,037 | 53% |
| Day +60 close | $2,372 | $2,354 | $2,052 | 51% |

By decision type and split (net):

| Sell at | All 112 | Hikes (21) | Cuts (11) | Holds (80) | In-sample (88) | Holdout (24) |
|---|---|---|---|---|---|---|
| Decision-day close | avg $1,985, median $1,989, 38% profit | avg $1,988, median $1,994, 33% profit | avg $1,979, median $1,977, 27% profit | avg $1,985, median $1,989, 41% profit | avg $1,984, median $1,989, 42% profit | avg $1,988, median $1,986, 25% profit |
| Day +1 close | avg $1,990, median $1,985, 39% profit | avg $1,988, median $1,986, 38% profit | avg $1,976, median $1,982, 27% profit | avg $1,992, median $1,985, 41% profit | avg $1,993, median $1,985, 40% profit | avg $1,979, median $1,986, 38% profit |
| Day +7 close | avg $1,998, median $1,982, 42% profit | avg $1,934, median $1,971, 33% profit | avg $1,991, median $1,926, 36% profit | avg $2,015, median $1,995, 45% profit | avg $2,002, median $1,982, 40% profit | avg $1,981, median $1,989, 50% profit |
| Day +30 close | avg $2,179, median $2,037, 53% profit | avg $1,880, median $1,891, 24% profit | avg $1,953, median $1,938, 27% profit | avg $2,289, median $2,095, 64% profit | avg $2,227, median $2,049, 53% profit | avg $2,005, median $1,987, 50% profit |
| Day +60 close | avg $2,354, median $2,052, 51% profit | avg $1,918, median $1,884, 33% profit | avg $2,066, median $1,665, 27% profit | avg $2,510, median $2,192, 59% profit | avg $2,430, median $2,136, 52% profit | avg $2,063, median $1,968, 48% profit |

Unconditional comparison (every day since 2013-01-25, not just Fed days): Bitcoin's average forward return was +0.24% over 1 day (median +0.12%), +1.70% over 7 days (median +0.56%), +8.59% over 30 days (median +2.66%), +19.63% over 60 days (median +6.05%). Fed windows look like ordinary Bitcoin windows of the same length.

## 6. Buy/sell grid: which day to buy and sell around the announcement
Family L (long only around every meeting), entry offsets -5..0, exit offsets 0..+30.

**In-sample (2013 to Nov 2023), average net return per window**

| Buy at close of | sell +0 | sell +1 | sell +2 | sell +3 | sell +5 | sell +7 | sell +10 | sell +14 | sell +21 | sell +30 |
|---|---|---|---|---|---|---|---|---|---|---|
| day -5 | +0.58% | +1.09% | +0.96% | +1.16% | +0.94% | +1.73% | +3.08% | +5.46% | +10.32% | +14.10% |
| day -4 | +0.56% | +1.08% | +0.95% | +1.17% | +0.95% | +1.70% | +3.10% | +5.50% | +10.38% | +14.26% |
| day -3 | +0.28% | +0.75% | +0.66% | +0.88% | +0.75% | +1.44% | +2.28% | +4.61% | +9.36% | +12.82% |
| day -2 | -0.27% | +0.23% | +0.10% | +0.27% | +0.12% | +0.80% | +1.84% | +4.13% | +8.78% | +12.19% |
| day -1 | -0.82% | -0.36% | -0.50% | -0.30% | -0.49% | +0.11% | +1.24% | +3.20% | +7.72% | +11.12% |
| day +0 | n/a | -0.23% | -0.41% | -0.20% | -0.36% | +0.21% | +1.33% | +3.28% | +7.79% | +11.27% |

**Holdout (Dec 2023 to Oct 2026), average net return per window**

| Buy at close of | sell +0 | sell +1 | sell +2 | sell +3 | sell +5 | sell +7 | sell +10 | sell +14 | sell +21 | sell +30 |
|---|---|---|---|---|---|---|---|---|---|---|
| day -5 | -1.02% | -1.49% | -1.78% | -1.82% | -1.17% | -1.35% | -1.61% | -0.73% | -0.92% | +0.06% |
| day -4 | -0.68% | -1.15% | -1.46% | -1.49% | -0.81% | -1.00% | -1.25% | -0.38% | -0.56% | +0.38% |
| day -3 | -0.93% | -1.40% | -1.69% | -1.73% | -1.06% | -1.25% | -1.50% | -0.61% | -0.81% | +0.12% |
| day -2 | -1.01% | -1.46% | -1.78% | -1.82% | -1.16% | -1.34% | -1.58% | -0.73% | -0.93% | -0.04% |
| day -1 | -0.58% | -1.06% | -1.37% | -1.42% | -0.75% | -0.95% | -1.20% | -0.40% | -0.54% | +0.27% |
| day +0 | n/a | -1.22% | -1.50% | -1.56% | -0.95% | -1.14% | -1.40% | -0.55% | -0.70% | +0.18% |

In-sample, the best L window is buy 4 days before, sell 30 days after (+14.3% net per window), but random 34-day windows averaged +17.3%, so it is worse than chance (p 0.74). On the holdout the same window averaged +0.4%. Windows that sell on the decision day or within a week are small in-sample (from -0.8% to +1.7% net per window) and negative in every cell on the holdout (from -0.7% to -1.8%). Buying a few days early and selling on or just after decision day does not pay after costs.

## 7. All four strategy families: best in-sample window, and how it did on the holdout

| Family | Best window (in-sample) | In-sample trades | In-sample avg net per window | Random-date median | Random p | Bonferroni p (x136) | Holdout trades | Holdout avg net | Holdout random p | Full-period $2K -> | Full max DD | Holdout $2K -> | Holdout max DD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L event long | offsets -4 / +30 | 86 | +14.26% | +17.29% | 0.736 | 1.00 | 24 | +0.38% | 0.853 | $297,384 | -80.2% | $1,515 | -58.2% |
| C Fed cash window | offsets -1 / +7 | 88 | -0.06% | -1.97% | 0.067 | 1.00 | 24 | +0.13% | 0.092 | $2,489,359 | -80.6% | $2,031 | -57.2% |
| H post-hike risk-off | offsets +0 / +30 | 20 | +6.58% | +0.69% | 0.097 | 1.00 | 1 | -7.28% | 0.725 | $16,304,910 | -84.9% | $1,982 | -68.0% |
| N skip post-hike | offsets +0 / +30 | 67 | +16.64% | +14.94% | 0.365 | 1.00 | 23 | -0.08% | 0.845 | $421,473 | -72.5% | $1,420 | -60.3% |
| BTC buy-and-hold | always long | - | - | - | - | - | - | - | - | $5,400,864 | -84.9% | $2,137 | -65.5% |

Score = average net return per window. For the cash families (C, H) the score is how much stepping aside saved versus staying in Bitcoin, net of the sell and rebuy fees. Random p = share of 2,000 random-date draws (same years, at least 10 days from real decisions) with a score at least as high.

- Overall winner by the preregistered rule (highest in-sample score): **Family N, offsets 0 / +30** (long from the decision-day close to +30 days, only after non-hike decisions).
- Deflated Sharpe Ratio of the winner's in-sample daily returns (N = 136 trials): 0.29 (daily Sharpe 0.060 versus the multiple-testing threshold 0.069). Not significant.
- No variant has a Bonferroni-adjusted p below 0.05. The smallest single-window in-sample p is 0.002 (H, cash from day 0 to +10 after hikes; Bonferroni 0.27), and on the holdout that window's one hike went the other way (-10.5%).

## 8. The strategies as whole portfolios (start $2,000)

| Strategy | Period | Windows | Avg net per window | Win rate | $2K becomes | CAGR | Max DD | Sharpe | Exposure | Buy-and-hold $2K becomes | Buy-and-hold max DD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| FED-1 skip post-hike (N, 0/+30) = overall winner | full | 90 | +12.36% | 59% | $421,473 | +47.1% | -72.5% | 0.95 | 54% | $5,400,864 | -84.9% |
| FED-1 skip post-hike (N, 0/+30) = overall winner | in-sample | 67 | +16.64% | 66% | $593,557 | +68.9% | -72.5% | 1.14 | 51% | $5,034,566 | -84.9% |
| FED-1 skip post-hike (N, 0/+30) = overall winner | holdout | 23 | -0.08% | 39% | $1,420 | -10.8% | -60.3% | -0.11 | 63% | $2,137 | -65.5% |
| Event long, all meetings (L, -4/+30) | full | 110 | +11.23% | 54% | $297,384 | +43.4% | -80.2% | 0.88 | 75% | $5,400,864 | -84.9% |
| Event long, all meetings (L, -4/+30) | in-sample | 86 | +14.26% | 56% | $392,705 | +62.6% | -80.2% | 1.04 | 75% | $5,034,566 | -84.9% |
| Event long, all meetings (L, -4/+30) | holdout | 24 | +0.38% | 46% | $1,515 | -8.9% | -58.2% | -0.02 | 74% | $2,137 | -65.5% |
| Fed cash window, all meetings (C, -1/+7) | full | 112 | -0.02% | 46% | $2,489,359 | +67.2% | -80.6% | 1.09 | 82% | $5,400,864 | -84.9% |
| Fed cash window, all meetings (C, -1/+7) | in-sample | 88 | -0.06% | 46% | $2,442,230 | +92.3% | -80.6% | 1.25 | 82% | $5,034,566 | -84.9% |
| Fed cash window, all meetings (C, -1/+7) | holdout | 24 | +0.13% | 46% | $2,031 | +0.5% | -57.2% | 0.23 | 82% | $2,137 | -65.5% |
| Post-hike risk-off (H, 0/+30) | full | 21 | +5.92% | 71% | $16,304,910 | +91.5% | -84.9% | 1.26 | 88% | $5,400,864 | -84.9% |
| Post-hike risk-off (H, 0/+30) | in-sample | 20 | +6.58% | 75% | $16,392,269 | +129.2% | -84.9% | 1.46 | 85% | $5,034,566 | -84.9% |
| Post-hike risk-off (H, 0/+30) | holdout | 1 | -7.28% | 0% | $1,982 | -0.3% | -68.0% | 0.24 | 97% | $2,137 | -65.5% |
| Brian's literal: buy day -1, sell decision day (L, -1/0) | full | 112 | -0.77% | 38% | $747 | -6.8% | -70.8% | -0.48 | 2% | $5,400,864 | -84.9% |
| Brian's literal: buy day -1, sell decision day (L, -1/0) | in-sample | 88 | -0.82% | 42% | $869 | -7.4% | -70.8% | -0.48 | 2% | $5,034,566 | -84.9% |
| Brian's literal: buy day -1, sell decision day (L, -1/0) | holdout | 24 | -0.58% | 25% | $1,719 | -4.9% | -21.9% | -0.54 | 2% | $2,137 | -65.5% |

Periods: full = 2013-01-25 to 2026-12-07; in-sample portfolio = 2013-01-25 to 2023-12-08; holdout portfolio = 2023-12-08 to 2026-12-07. Win rate = share of windows with a positive net result (for C/H, a window where stepping aside beat staying in).

## 9. Eligibility and recommendation
- **FED-1 skip post-hike (N, 0/+30): research-only.** Max drawdown -72.5% full period (-60.3% holdout); Bonferroni p 1.00; holdout average -0.08% per window, holdout $2,000 -> $1,420 versus buy-and-hold $2,137.
- **Post-hike risk-off (H, 0/+30): research-only.** It beat buy-and-hold over the full period ($16.3M vs $5.4M): stepping aside for 30 days after a hike helped after 15 of 21 hikes, most after the Dec 2015 (+26%), Dec 2017 (+17%), May 2022 (+33%) and Nov 2022 (+17%) hikes, while the 2018 hikes barely mattered. But max drawdown is -84.9% (same as buy-and-hold), Bonferroni p 1.00, and the holdout has one hike, which went the wrong way ($1,982 vs $2,137). Worth watching as more hikes happen, not acting on.
- **Event long (L) and Fed cash window (C): research-only.** Neither beats random dates after correction or buy-and-hold out of sample; drawdowns -80%.
- **Brian's literal trade (buy day -1 close, sell decision-day close): research-only.** -$0.77% average net per meeting; $2,000 -> $747 if repeated at every meeting since 2013.

## Caveats
- Daily closes only. Intraday moves around the 2:00 p.m. ET statement are not visible; the decision-day close is about 5 hours after the statement.
- Small samples by type: 21 hikes, 11 cuts; the holdout has 1 hike. Overlapping windows: the two March 2020 emergency cuts are 12 days apart and their 30-day windows are merged into one.
- Bitcoin's history is dominated by a few huge bull runs (2013, 2017, 2020-21), so average long-window returns are skewed up; medians are lower.
- The decision type (hike/cut/hold) is known only at the statement, so rules that depend on it can only act from the decision-day close. Markets also price in expected decisions beforehand; this test does not separate surprises from expected moves.
- Cash earns 0 in this test. No leverage, no volatility sizing.

## Files in this folder
- PREREGISTRATION.md and PREREGISTRATION.sha256: the frozen preregistration (sha256 b4d7affe..., commit 0664cbf) and the hashes of the frozen input files.
- fomc_decisions.csv: the 112 Fed decisions with hike/cut/hold tag, size, scheduled/emergency flag, split and statement link (built by build_fomc_list.py).
- btc_usd_daily_bitstamp.csv (primary prices) and btc_usd_daily_coinbase.csv (robustness).
- event_table.csv: one row per decision with BTC returns and $2K values at each horizon.
- summary_by_decision_type.csv, summary_by_decision_type_and_split.csv, summary_by_year.csv, usd2k_day_before_by_type.csv: summary tables.
- grid_results.csv: all 136 windows with in-sample and holdout scores, random-date p-values and portfolio stats.
- chosen_strategies_portfolios.csv: portfolio stats of the chosen windows versus buy-and-hold.
- coinbase_robustness.csv, extra_checks.json, summary.json: robustness and extra checks (commentary claim, unconditional returns, deflated Sharpe).
- fed_backtest.py and fed_extra.py: the code that produced these files.
