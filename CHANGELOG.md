# Changelog

All notable changes to this project are written here. Versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- README sections "What I learned" and "Next steps", drawn from the measured results, with a
  test that every result they quote appears in the README Results or docs/RESULTS.md.

### Fixed
- A budget of `nan` on the orders page or `stockplan orders --budget` postponed every order
  without a word; a budget that is not a finite number is now refused with a message.

## [1.0.0] - 2026-12-03

The first release. It plans when to reorder each item and how much, from CSV files of sales,
deliveries and stock, and tests the rules by replaying past months.

### Added
- Loading of items, sales, deliveries, stock, open orders, supplier delivery costs and price
  breaks from CSV files into SQLite, with checks that name the wrong row and replace nothing.
- Demand on stockout days filled in before forecasting; ABC and XYZ classes and a demand
  pattern (smooth, erratic, intermittent, lumpy) for each item.
- Nine forecast methods (moving average, last week, smoothing, weekday smoothing, damped
  trend, two for intermittent demand, last year, and an average of three), backtested on each
  item's own history over its lead time so the method with the lowest error can be chosen.
- Seven reorder policies: days of cover, demand spread, forecast error, fill rate, cost
  balance, resampled past demand and weekly review. Safety stock, reorder point and order
  size (EOQ, rounded to pack size and minimum order, limited by shelf life, with quantity
  discounts) are shown step by step for any item.
- Today's orders, most urgent first, with open orders and their due dates, items added to a
  supplier's order when they are nearly due, and a fit to a budget; CSV downloads.
- Dead, slow and spoiling stock, and the money held above what the policy would keep.
- A day-by-day replay of past months that re-plans from simulated sales and compares the
  policies on stockouts, fill rate, cycle service, holding cost and lost sales, with random
  delivery times; and a table of what each service level costs.
- Web pages (Flask) for the plan, one item, orders, slow stock, replay, service cost, data
  upload and settings, with charts drawn on the server and long replays run in the background.
- A command line with the same planning code and no dependency outside the standard library.
- A synthetic sample (`stockplan generate`) and a real sales sample: 20 products of the UCI
  Online Retail II data set (CC BY 4.0), with assumed supplier, costs and delivery times
  (`stockplan retail`, docs/DATA.md).
- `stockplan results`, which measures forecast error and every policy on the hidden last 240
  days of the real sales, and `benchmark.py` for the synthetic data. The README reports both.
- README with a Problem section, screenshots of the running app, an Architecture section and
  the limits; docs/HOW_IT_WORKS.md, a worked example checked by a test, and a roadmap.
- `stockplan --version` prints the version.
- A CI status badge at the top of the README.
- GitHub Actions CI on every push and pull request: unit tests on Python 3.9 and 3.13, every
  command on both samples, a smoke test of each web page and a quick benchmark.
