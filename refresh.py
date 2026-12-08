"""Build a reviewable Kenya snapshot from a saved Ember global CSV."""

import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

from source import MANIFEST, SNAPSHOT, build_snapshot


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path, help="Ember global annual CSV downloaded from the dataset page")
    parser.add_argument("candidate", type=Path, help="new output folder for review")
    parser.add_argument("--release", type=date.fromisoformat, required=True, help="release page date (YYYY-MM-DD)")
    parser.add_argument("--retrieved", type=date.fromisoformat, required=True, help="download date (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        snapshot, manifest = build_snapshot(args.upstream.read_bytes(), args.release, args.retrieved)
        args.candidate.mkdir(parents=True, exist_ok=False)
        (args.candidate / SNAPSHOT).write_bytes(snapshot)
        (args.candidate / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    except (OSError, ValueError, csv.Error) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"{manifest['snapshot_rows']} Kenya rows saved to {args.candidate}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
