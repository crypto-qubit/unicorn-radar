# Unicorn Radar

New Israeli tech companies, straight from the Companies Registrar, before their first round.

- **Feed** (`site/`): a static site. Every day a GitHub Action pulls the newest private
  companies from the public registrar dataset on data.gov.il, scores how "tech" each name
  looks with a transparent rule (`src/unicorn_radar/registrar.py`), and redeploys.
- **Research** (`src/unicorn_radar/data.py`, `model.py`, `scripts/train*.py`): a logistic GLM on
  Finder (Startup Nation Central) data asking whether a company that raised Pre-Seed/Seed/SAFE
  raises again within 24 months. On future years, using only early-stage signals, it separates poorly. The signals that do
  predict (investors, accelerators, grants, round size) are someone else's selection, which is
  why the product starts from registration instead. Coefficients: `reports/coefficients_history.csv`.

## Run locally

```bash
PYTHONPATH=src python3 scripts/build_feed.py      # stdlib only
python3 -m http.server 8765 --directory site
```

The research scripts need `pip install -r requirements.txt` and the licensed Finder export in
`data/raw/` (not in the repo).

## Data and privacy

- Registrar: only company number, names, incorporation date, type, status and city are kept.
  No addresses, no personal names.
- Finder: only aggregate statistics and model coefficients are published. No company rows.

## Adding a pick

Edit `site/data/picks.json`:

```json
[{
  "name": "Example Labs",
  "one_liner": "What they build, in one line",
  "incorporated": "2026-12-15",
  "why": "Why this team, why now",
  "facts": ["Verified fact, with source"],
  "claims": ["What the company says about itself"],
  "how_i_got_there": "How I found and reached them",
  "founders": [{
    "name": "Founder Name", "role": "CEO", "url": "https://www.linkedin.com/in/...",
    "signals": [
      {"type": "serial", "detail": "Previous company"},
      {"type": "tech_unit", "detail": "8200 / Mamram / other tech unit"},
      {"type": "cyber"},
      {"type": "ex_vc", "detail": "Fund name"},
      {"type": "ex_mnc", "detail": "Company name"}
    ]
  }]
}]
```

Founder `signals` follow the thesis: serial founder (any company), an IDF tech unit (8200, Mamram or similar), cyber background, worked at a VC
(likely to raise from that fund), left a multinational to found. Leave `signals` out until the
background has been checked: the site then shows "background not checked yet".
