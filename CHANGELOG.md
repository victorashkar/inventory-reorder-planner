# Changelog

## [Unreleased]

### Added
- Real sales sample: 20 products of the UCI Online Retail II data set (CC BY 4.0), loadable with
  `python -m stockplan retail` or the "Load the real sales sample" button; supplier, costs and
  delivery times in it are assumed. `scripts/fetch_online_retail.py` downloads and rebuilds it.
  See docs/DATA.md.
- `python -m stockplan results`: forecast error and bias on the hidden last 240 days of the
  real sales sample, the same days a year earlier, and every policy replayed over them. The
  README has a Results section with its numbers and what the data cannot show.
- README: a Problem section, screenshots of the Plan, item, Replay and Service cost pages on the
  real sales sample (taken with headless Chrome by `scripts/screenshots.py`), and an
  Architecture section with a diagram of the running app next to the one of the code.
- `stockplan --version` prints the version.
