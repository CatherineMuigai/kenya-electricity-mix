"""Read the Kenya slice of Ember's published annual electricity data."""

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SNAPSHOT = "kenya_ember.csv"
MANIFEST = "source.json"
COUNTRY = "KEN"
PAGE = "https://ember-energy.org/data/yearly-electricity-data/"
DOWNLOAD = "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv"
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
FIRST_YEAR = 2000

YEAR = "Year"
CODE = "ISO 3 code"
NAME = "Area"
TYPE = "Area type"
LABEL = "Electricity source"
AGGREGATE = "Is aggregated source"
TWH = "Generation (TWh)"
SHARE = "Share of generation (%)"
FIELDS = (NAME, CODE, YEAR, TYPE, LABEL, AGGREGATE, TWH, SHARE)

RENEWABLES = ("Solar", "Wind", "Hydro", "Bioenergy", "Other renewables")
FOSSIL = ("Coal", "Gas", "Other fossil")
FUELS = RENEWABLES + ("Nuclear",) + FOSSIL
DOMESTIC = "Total generation"
IMPORTS = "Net imports"
DEMAND = "Demand"
TOTALS = {
    "Wind and solar": ("Wind", "Solar"),
    "Hydro, bioenergy and other renewables": ("Hydro", "Bioenergy", "Other renewables"),
    "Renewables": RENEWABLES,
    "Clean": RENEWABLES + ("Nuclear",),
    "Fossil": FOSSIL,
    DOMESTIC: FUELS,
}
EXPECTED = FUELS + (IMPORTS, DEMAND, *TOTALS)
LABEL_ORDER = {name: index for index, name in enumerate(EXPECTED)}
HALF_TWH = Decimal("0.0005")
HALF_SHARE = Decimal("0.0005")
ZERO = Decimal(0)


@dataclass(frozen=True)
class Reading:
    year: int
    source: str
    twh: Decimal
    share: Decimal


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def decimal_measure(value: str, name: str) -> Decimal:
    if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]{1,3})?", value):
        raise ValueError(f"{name} requires a published value with up to three decimals")
    return Decimal(value)


def extract_kenya(raw: bytes) -> list[dict[str, str]]:
    """Keep source values and headers for just the columns used downstream."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or set(FIELDS) - set(fields):
        raise ValueError("the Ember download is missing expected columns or has duplicate headers")
    rows = []
    for line in reader:
        if None in line or None in line.values():
            raise ValueError(f"upstream CSV line {reader.line_num} has the wrong number of fields")
        if line[CODE] == COUNTRY:
            rows.append({field: line[field] for field in FIELDS})
    return rows


def normalize(rows: list[dict[str, str]]) -> dict[int, dict[str, Reading]]:
    values: dict[int, dict[str, Reading]] = {}
    for row in rows:
        year_text, label = row[YEAR], row[LABEL]
        try:
            if row[NAME] != "Kenya" or row[CODE] != COUNTRY or row[TYPE] != "Country or economy":
                raise ValueError("expected a Kenya country observation")
            if not re.fullmatch(r"[0-9]{4}", year_text):
                raise ValueError("year must have four digits")
            if label not in EXPECTED:
                raise ValueError("unexpected source label")
            aggregate_flag = "True" if label in (*TOTALS, DEMAND) else "False"
            if row[AGGREGATE] != aggregate_flag:
                raise ValueError(f"expected aggregate flag {aggregate_flag}")
            year = int(year_text)
            records = values.setdefault(year, {})
            if label in records:
                raise ValueError("duplicate year and source")
            twh = decimal_measure(row[TWH], TWH)
            share = decimal_measure(row[SHARE], SHARE)
            if label != IMPORTS and (twh < 0 or share < 0):
                raise ValueError("only net imports can be negative")
            records[label] = Reading(year, label, twh, share)
        except ValueError as error:
            raise ValueError(f"{year_text} / {label}: {error}") from error

    years = sorted(values)
    if not years:
        raise ValueError("no Kenya observations")
    if years[0] != FIRST_YEAR:
        raise ValueError(f"expected the historical series to start at {FIRST_YEAR}")
    for previous, current in zip(years, years[1:]):
        if current != previous + 1:
            raise ValueError(f"missing calendar year {previous + 1}")
    for year, observations in values.items():
        missing = set(EXPECTED) - observations.keys()
        if missing:
            raise ValueError(f"{year} is missing {', '.join(sorted(missing))}")
        if observations[DOMESTIC].twh <= 0 or observations[DEMAND].twh <= 0:
            raise ValueError(f"{year} national generation and demand must be positive")
    return {year: values[year] for year in years}


def check_balances(values: dict[int, dict[str, Reading]]) -> list[tuple[int, str, Decimal]]:
    """Fail on inconsistent balances and record nonzero display residuals."""
    residuals = []
    balances = {**TOTALS, DEMAND: (DOMESTIC, IMPORTS)}
    for year, rows in values.items():
        for total, parts in balances.items():
            residual = rows[total].twh - sum(rows[source].twh for source in parts)
            if abs(residual) > HALF_TWH * (len(parts) + 1):
                raise ValueError(f"{year} / {total}: {residual:+.3f} TWh balance gap exceeds rounding")
            if residual:
                residuals.append((year, total, residual))

        domestic = rows[DOMESTIC].twh
        for row in rows.values():
            candidates = [
                (row.twh + change) / (domestic + denominator_change) * 100
                for change in (-HALF_TWH, HALF_TWH)
                for denominator_change in (-HALF_TWH, HALF_TWH)
            ]
            if not min(candidates) - HALF_SHARE <= row.share <= max(candidates) + HALF_SHARE:
                raise ValueError(f"{year} / {row.source}: published share disagrees with displayed TWh")
    return residuals


def snapshot_bytes(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda row: (int(row[YEAR]), LABEL_ORDER[row[LABEL]])))
    return buffer.getvalue().encode("utf-8")


def build_snapshot(raw: bytes, release: date, retrieved: date) -> tuple[bytes, dict]:
    if retrieved < release:
        raise ValueError("the retrieval date precedes the release date")
    rows = extract_kenya(raw)
    values = normalize(rows)
    check_balances(values)
    snapshot = snapshot_bytes(rows)
    manifest = {
        "publisher": "Ember",
        "dataset": "Yearly Electricity Data",
        "dataset_url": PAGE,
        "download_url": DOWNLOAD,
        "license": "CC BY 4.0",
        "license_url": LICENSE,
        "release_date_on_dataset_page": release.isoformat(),
        "retrieved_on": retrieved.isoformat(),
        "country_iso3": COUNTRY,
        "upstream_sha256": sha256(raw),
        "snapshot_sha256": sha256(snapshot),
        "snapshot_rows": len(rows),
        "first_year": min(values),
        "last_year": max(values),
        "changes": "Filtered to KEN, selected eight columns and sorted by year and source.",
    }
    return snapshot, manifest


def read_snapshot(
    folder: Path = DATA_DIR,
) -> tuple[dict[int, dict[str, Reading]], dict, list[tuple[int, str, Decimal]]]:
    snapshot = (folder / SNAPSHOT).read_bytes()
    manifest = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("source manifest must be a JSON object")
    if manifest.get("snapshot_sha256") != sha256(snapshot):
        raise ValueError("snapshot SHA-256 differs from source.json; rebuild from the upstream CSV")
    if (
        manifest.get("country_iso3") != COUNTRY
        or manifest.get("download_url") != DOWNLOAD
        or manifest.get("dataset_url") != PAGE
        or manifest.get("license_url") != LICENSE
    ):
        raise ValueError("source manifest does not identify the Ember Kenya extract")
    try:
        release = date.fromisoformat(manifest["release_date_on_dataset_page"])
        retrieved = date.fromisoformat(manifest["retrieved_on"])
    except (TypeError, KeyError, ValueError) as error:
        raise ValueError("source manifest needs the release and retrieval dates in YYYY-MM-DD") from error
    if retrieved < release or not re.fullmatch(r"[a-f0-9]{64}", str(manifest.get("upstream_sha256"))):
        raise ValueError("source manifest has inconsistent dates or an invalid upstream fingerprint")
    rows = extract_kenya(snapshot)
    values = normalize(rows)
    if (min(values), max(values), len(rows)) != (
        manifest.get("first_year"), manifest.get("last_year"), manifest.get("snapshot_rows")
    ):
        raise ValueError("snapshot coverage differs from source.json")
    return values, manifest, check_balances(values)
