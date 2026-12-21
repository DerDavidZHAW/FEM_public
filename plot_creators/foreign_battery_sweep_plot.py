"""Swiss battery investment across NTC levels for different degrees of foreign battery expansion.

Creates the two-panel sweep figure of the NTC/battery paper (2035 left, 2050 right). Each line is one
alpha: the neighbors (AT01, DE01, FR01, IT01) may add batteries up to alpha times what they build in
the free-expansion run at NTC 100%. alpha = 0 is the primary scenario (Swiss batteries only, *_inv_CHbat),
alpha = 1 the free-expansion sensitivity (*_inv_EUbat), and 0 < alpha < 1 the sweep runs
(*_inv_EUbat_aXXX, battery_investment_limit_MW_additional_nodes).

The investment is a first-stage decision and identical in all weather years, so it is read from the
first weather year in gen_max.csv of each scenario folder.

Usage (from the repository root):
    poetry run python plot_creators/foreign_battery_sweep_plot.py
    poetry run python plot_creators/foreign_battery_sweep_plot.py --alphas 0 0.25 0.5 0.75 1 \
        --base-dir output/20260820 --sweep-dir output --out output/Battery_Investments_foreign_sweep
"""
import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

YEARS = ["2035", "2050"]
NEIGHBOR_PLANTS = ["AT01_battery", "DE01_battery", "FR01_battery", "IT01_battery"]
SWISS_PLANT = "CH00_battery"


def parse_args():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--base-dir", default="output/20260820",
                   help="Folder with the alpha = 0 (*_inv_CHbat) and alpha = 1 (*_inv_EUbat) runs.")
    p.add_argument("--sweep-dir", default="output",
                   help="Folder with the sweep runs (*_inv_EUbat_aXXX).")
    p.add_argument("--alphas", nargs="+", type=float, default=[0, 0.25, 0.5, 0.75, 1],
                   help="Alpha values to plot (each needs runs for both target years).")
    p.add_argument("--out", default="output/Battery_Investments_foreign_sweep",
                   help="Output path without extension; a .pdf and a .png are written.")
    return p.parse_args()


def read_capacities(folder: Path) -> dict:
    """Return {plant: MW} for the Swiss and neighbor battery candidates of one scenario folder."""
    df = pd.read_csv(folder / "gen_max.csv")
    first_wy = df["Scenarios"].iloc[0]
    df = df[(df["Scenarios"] == first_wy) & df["P_gen"].isin([SWISS_PLANT] + NEIGHBOR_PLANTS)]
    return dict(zip(df["P_gen"], df["value"]))


def collect(base_dir: Path, sweep_dir: Path) -> pd.DataFrame:
    rows = []
    patterns = [
        (base_dir, re.compile(r"^(\d{4})_(\d{3})_inv_CHbat$"), lambda m: 0.0),
        (base_dir, re.compile(r"^(\d{4})_(\d{3})_inv_EUbat$"), lambda m: 1.0),
        (sweep_dir, re.compile(r"^(\d{4})_(\d{3})_inv_EUbat_a(\d{3})$"), lambda m: int(m.group(3)) / 100),
    ]
    for folder, pattern, alpha_of in patterns:
        for d in sorted(folder.iterdir()):
            m = pattern.match(d.name)
            if not m or not (d / "gen_max.csv").is_file():
                continue
            cap = read_capacities(d)
            rows.append({
                "year": m.group(1),
                "ntc": int(m.group(2)),
                "alpha": alpha_of(m),
                "swiss_GW": cap.get(SWISS_PLANT, 0.0) / 1000,
                "foreign_add_GW": sum(cap.get(p, 0.0) for p in NEIGHBOR_PLANTS) / 1000,
                "scenario": d.name,
            })
    if not rows:
        raise SystemExit(f"No scenario folders found in {base_dir} or {sweep_dir}.")
    return pd.DataFrame(rows).sort_values(["year", "alpha", "ntc"])


def main():
    args = parse_args()
    data = collect(Path(args.base_dir), Path(args.sweep_dir))
    alphas = sorted(args.alphas)

    cmap = plt.get_cmap("viridis")
    colors = {a: cmap(0.9 * i / max(len(alphas) - 1, 1)) for i, a in enumerate(alphas)}

    fig, axes = plt.subplots(1, 2, figsize=(11, 5.2), sharey=True)
    for ax, year in zip(axes, YEARS):
        for a in alphas:
            sub = data[(data["year"] == year) & (abs(data["alpha"] - a) < 1e-9)]
            if sub.empty:
                print(f"Warning: no runs for {year}, alpha = {a}")
                continue
            # foreign additions of this alpha, read at NTC 100% (the reference of the caps)
            ref = sub[sub["ntc"] == 100]
            add = ref["foreign_add_GW"].iloc[0] if not ref.empty else sub["foreign_add_GW"].max()
            if a == 0:
                label = r"$\alpha$ = 0, TYNDP fleets (primary)"
            elif a == 1:
                label = rf"$\alpha$ = 1, free expansion (+{add:.0f} GW)"
            else:
                label = rf"$\alpha$ = {a:g} (+{add:.0f} GW)"
            ax.plot(sub["ntc"], sub["swiss_GW"], marker="o", ms=4, lw=1.8,
                    color=colors[a], label=label)
        ax.set_title(year)
        ax.set_xlabel("Swiss NTC (% of baseline)")
        ax.set_xticks(range(30, 101, 10))
        ax.set_xlim(27, 103)
        ax.grid(alpha=0.3)
        # legend below each panel: the foreign additions per alpha differ between the target years
        ax.legend(fontsize=8, title="Neighbors' additional batteries", title_fontsize=8, frameon=False,
                  loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    axes[0].set_ylabel("Swiss battery power capacity (GW)")
    axes[0].set_ylim(bottom=0)
    fig.tight_layout()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out.with_suffix(".pdf"))
    fig.savefig(out.with_suffix(".png"), dpi=200)
    data.to_csv(out.with_suffix(".csv"), index=False)
    print(f"Saved {out.with_suffix('.pdf')}, .png and .csv (all runs found: {len(data)})")


if __name__ == "__main__":
    main()
