"""Angel signals: which recent early-stage companies can I reach through angels?

Not a prediction of success. The signal is the connection: a company backed by an
angel with a strong track record (angel_map.py), and how close that angel is to me.

    PYTHONPATH=src python scripts/angel_signals.py

Input you keep yourself (gitignored): data/my_network.csv, column `investor`, the
investors you know personally, spelled as in outputs/angel_map.csv. Optional column
`i_know`: when present, only rows with something written in it count.

Path lengths:
    1  I know an angel in the company's round
    2  I know someone who co-invested with that angel (ask for an intro)
    -  no path found in the data

Writes outputs/angel_signals.csv (company-level, gitignored).
"""

from __future__ import annotations

import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from angel_map import EARLY, FIRST_YEAR, RAW, ROOT, deal_outcomes, load  # noqa: E402

RECENT_FROM = pd.Timestamp("2024-04-01")   # after the scored period: no outcome yet


def main() -> None:
    x = load()
    x = x[x["investor"].ne("Undisclosed Investor(s)")].copy()
    x["investor"] = x["investor"].str.split().str.join(" ")   # "Eddy  Shalev" -> "Eddy Shalev"
    amap = pd.read_csv(ROOT / "outputs" / "angel_map.csv")   # run angel_map.py first
    strong = amap[(amap["sub_type"] == "Angel") & (amap["lift_vs_base"] > 1)]
    quality = strong.assign(investor=strong["investor"].str.split().str.join(" ")
                            ).set_index("investor")["shrunk_rate"]

    net_file = ROOT / "data" / "my_network.csv"
    mine = set()
    if net_file.exists():
        net = pd.read_csv(net_file, dtype=str)
        if "i_know" in net.columns:   # template: keep only the rows you marked
            net = net[net["i_know"].fillna("").str.strip().ne("")]
        mine = set(net["investor"].dropna().str.split().str.join(" "))
    unknown = mine - set(x["investor"])
    if unknown:
        print(f"Not found in the data (check spelling): {sorted(unknown)}")

    # Co-investment graph: two investors are linked if they were in the same round.
    co = defaultdict(lambda: defaultdict(int))
    for _, members in x[x["date"].dt.year >= FIRST_YEAR].groupby("deal_id")["investor"]:
        for a, b in combinations(sorted(set(members)), 2):
            co[a][b] += 1
            co[b][a] += 1

    # Recent early rounds whose company has not raised again yet.
    deals = deal_outcomes(x)
    recent = deals[(deals["date"] >= RECENT_FROM) & (deals["progressed"] == 0)]
    j = recent.merge(x[["deal_id", "investor"]].drop_duplicates(), on="deal_id")
    j = j[j["investor"].isin(quality.index)]

    def path(angel: str) -> tuple[int | None, str]:
        if angel in mine:
            return 1, f"me -> {angel}"
        via = sorted(((n, c) for n, c in co[angel].items() if n in mine), key=lambda t: -t[1])
        if via:
            n, c = via[0]
            return 2, f"me -> {n} -> {angel} ({c} shared deals)"
        return None, ""

    startups = pd.read_excel(RAW / "startup.xlsx", dtype=str,
                             usecols=["id", "name", "sector", "homepage"]).set_index("id")
    rows = []
    for (key, deal), g in j.groupby(["company_key", "deal_id"]):
        angels = sorted(g["investor"], key=lambda a: -quality[a])
        paths = [path(a) for a in angels]
        found = [p for p in paths if p[0] is not None]
        best = min(found) if found else (None, "")
        rows.append({
            # Companies missing from the startup table keep their Finder key.
            "company": startups["name"].get(key, key),
            "homepage": startups["homepage"].get(key, ""),
            "sector": startups["sector"].get(key) if pd.notna(startups["sector"].get(key)) else "Unknown",
            "date": g["date"].iloc[0].date(), "round_type": g["round_type"].iloc[0],
            "strong_angels": "; ".join(angels), "n_strong_angels": len(angels),
            "best_angel_rate": round(quality[angels[0]], 3),
            "path_len": best[0], "intro_path": best[1],
        })
    out = (pd.DataFrame(rows)
           .sort_values(["path_len", "n_strong_angels", "best_angel_rate"],
                        ascending=[True, False, False], na_position="last")
           .drop_duplicates("company"))
    out.to_csv(ROOT / "outputs" / "angel_signals.csv", index=False)

    print(f"Strong angels (above base rate): {len(quality)}; your network: {len(mine)}")
    print(f"Recent companies (early round since {RECENT_FROM:%Y-%m}, no next round yet) "
          f"backed by a strong angel: {len(out)}")
    print(f"  reachable directly: {(out['path_len'] == 1).sum()}, "
          f"via one intro: {(out['path_len'] == 2).sum()}")
    print("\nTop 15 -> outputs/angel_signals.csv")
    print(out[["company", "sector", "date", "strong_angels", "path_len"]].head(15).to_string(index=False))


if __name__ == "__main__":
    pd.set_option("display.width", 180)
    main()
