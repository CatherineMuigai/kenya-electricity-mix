"""Build the annual data, brief and offline dashboard for Kenya's power mix."""

import argparse
import csv
import io
import json
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from source import (
    DATA_DIR, DEMAND, DOMESTIC, FUELS, IMPORTS, LICENSE, PAGE, ROOT,
    Reading, read_snapshot,
)


@dataclass(frozen=True)
class YearMix:
    year: int
    domestic: Decimal
    demand: Decimal
    net_imports: Decimal
    renewables: Decimal
    fuels: dict[str, Decimal]

    @property
    def renewable_share(self) -> Decimal:
        return percent(self.renewables, self.domestic)

    @property
    def net_import_share(self) -> Decimal:
        return percent(self.net_imports, self.demand)

    @property
    def supply_residual(self) -> Decimal:
        return self.demand - self.domestic - self.net_imports

    @property
    def fuels_residual(self) -> Decimal:
        return self.domestic - sum(self.fuels.values())


def percent(numerator: Decimal, denominator: Decimal) -> Decimal:
    return numerator / denominator * 100


def annual_mix(data: dict[int, dict[str, Reading]]) -> dict[int, YearMix]:
    return {
        year: YearMix(
            year,
            row[DOMESTIC].twh,
            row[DEMAND].twh,
            row[IMPORTS].twh,
            row["Renewables"].twh,
            {fuel: row[fuel].twh for fuel in FUELS},
        )
        for year, row in data.items()
    }


def fuel_changes(start: YearMix, end: YearMix) -> list[tuple[str, Decimal]]:
    changes = [(fuel, end.fuels[fuel] - start.fuels[fuel]) for fuel in FUELS]
    return sorted(changes, key=lambda pair: (-pair[1], pair[0]))


def annual_csv(years: dict[int, YearMix]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([
        "year", "domestic_twh", "demand_twh", "net_import_twh", "renewable_twh",
        "renewable_share_of_domestic_pct", "net_import_share_of_demand_pct",
        "demand_balance_residual_twh", "fuel_balance_residual_twh",
        *[fuel.lower().replace(" ", "_") + "_twh" for fuel in FUELS],
    ])
    for row in years.values():
        writer.writerow([
            row.year, row.domestic, row.demand, row.net_imports, row.renewables,
            f"{row.renewable_share:.3f}", f"{row.net_import_share:.3f}", row.supply_residual,
            row.fuels_residual, *row.fuels.values(),
        ])
    return buffer.getvalue()


def render_brief(
    start: YearMix, end: YearMix, manifest: dict,
    residuals: list[tuple[int, str, Decimal]],
) -> str:
    demand_change = end.demand - start.demand
    domestic_change = end.domestic - start.domestic
    import_change = end.net_imports - start.net_imports
    balance_change = end.supply_residual - start.supply_residual
    domestic_pct = percent(domestic_change, demand_change) if demand_change else None
    import_pct = percent(import_change, demand_change) if demand_change else None
    shares = (
        f"Domestic generation accounted for **{domestic_pct:.1f}%** of the change in implied demand "
        f"and net imports for **{import_pct:.1f}%**."
        if demand_change
        else "Implied demand was unchanged across the two calendar years."
    )
    changes = fuel_changes(start, end)
    lines = [
        f"# Kenya electricity mix | {start.year} to {end.year}",
        "",
        f"In {end.year}, Kenya generated **{end.domestic:.3f} TWh** domestically. "
        f"Renewables supplied **{end.renewable_share:.1f}%** of that generation. "
        f"Net imports were **{end.net_imports:.3f} TWh**, or **{end.net_import_share:.1f}%** "
        f"of Ember's **{end.demand:.3f} TWh** of implied demand.",
        "",
        "## How the demand balance changed",
        "",
        "| Component | Change (TWh) |",
        "| --- | ---: |",
        f"| Domestic generation | {domestic_change:+.3f} |",
        f"| Net imports | {import_change:+.3f} |",
        f"| Change in display residual | {balance_change:+.3f} |",
        f"| **Implied demand** | **{demand_change:+.3f}** |",
        "",
        shares,
        "",
        "## Domestic generation by source",
        "",
        f"| Source | {start.year} (TWh) | {end.year} (TWh) | Change (TWh) |",
        "| --- | ---: | ---: | ---: |",
    ]
    for fuel, delta in changes:
        lines.append(f"| {fuel} | {start.fuels[fuel]:.3f} | {end.fuels[fuel]:.3f} | {delta:+.3f} |")
    lines += [
        f"| Total minus displayed source sum | {start.fuels_residual:+.3f} | "
        f"{end.fuels_residual:+.3f} | {end.fuels_residual - start.fuels_residual:+.3f} |",
        "",
        f"Renewables changed by **{end.renewables - start.renewables:+.3f} TWh** and their "
        f"share of domestic generation changed by **{end.renewable_share - start.renewable_share:+.1f} "
        "percentage points**. A share can fall while the volume grows when other sources grow faster.",
        "",
        "## Data checks",
        "",
        f"Checked {manifest['snapshot_rows']} source observations over "
        f"{manifest['first_year']} to {manifest['last_year']}. The snapshot fingerprint, coverage, "
        "source groups, balances and published shares passed.",
        "",
    ]
    if residuals:
        lines += [
            "Nonzero balance gaps within display rounding:",
            "",
            *[f"- {year} · {label} minus components · {residual:+.3f} TWh" for year, label, residual in residuals],
            "",
        ]
    lines += [
        "Source: Ember, Yearly Electricity Data, Kenya subset. "
        f"Dataset page dated {manifest['release_date_on_dataset_page']}, retrieved {manifest['retrieved_on']}. "
        f"[Ember dataset]({PAGE}) · [CC BY 4.0]({LICENSE})",
        "",
        "All years are calendar years. Generation shares use domestic generation. "
        "The net-import share uses implied demand. These annual measures describe energy volumes. "
        "Assess reliability, loads and capacity with more granular operating data.",
        "",
    ]
    return "\n".join(lines)


def dashboard(years: dict[int, YearMix], start: int, end: int, manifest: dict) -> str:
    def millitwh(value: Decimal) -> int:
        return int(value * 1000)

    payload = {
        "from": start,
        "to": end,
        "release": manifest["release_date_on_dataset_page"],
        "fuels": FUELS,
        "years": [
            {
                "year": row.year,
                "domestic": millitwh(row.domestic),
                "demand": millitwh(row.demand),
                "imports": millitwh(row.net_imports),
                "renewableShare": float(row.renewable_share),
                "importShare": float(row.net_import_share),
                "fuels": [millitwh(row.fuels[fuel]) for fuel in FUELS],
            }
            for row in years.values()
        ],
    }
    template = (ROOT / "dashboard-template.html").read_text(encoding="utf-8")
    dashboard_data = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("%%SNAPSHOT%%", dashboard_data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports")
    parser.add_argument("--from-year", type=int)
    parser.add_argument("--to-year", type=int)
    parser.add_argument("--check", action="store_true", help="verify the snapshot without writing reports")
    args = parser.parse_args()
    try:
        readings, manifest, residuals = read_snapshot(args.snapshot_dir)
        years = annual_mix(readings)
        end = max(years) if args.to_year is None else args.to_year
        start = max(min(years), end - 5) if args.from_year is None else args.from_year
        if start not in years or end not in years or start >= end:
            raise ValueError(f"choose two available years in ascending order ({min(years)} to {max(years)})")
        print(
            f"Verified {manifest['snapshot_rows']} Kenya source rows from {min(years)} to {max(years)}. "
            f"{len(residuals)} nonzero balance gaps fit display rounding."
        )
        if not args.check:
            outputs = {
                "annual.csv": annual_csv(years),
                "brief.md": render_brief(years[start], years[end], manifest, residuals),
                "dashboard.html": dashboard(years, start, end, manifest),
            }
            args.output_dir.mkdir(parents=True, exist_ok=True)
            for filename, content in outputs.items():
                (args.output_dir / filename).write_text(content, encoding="utf-8", newline="\n")
            print(f"Generated the {start} to {end} comparison in {args.output_dir}")
    except (OSError, ValueError, csv.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
