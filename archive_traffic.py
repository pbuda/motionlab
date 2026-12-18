"""Keep a private daily archive of the rolling GitHub repository traffic reports."""
import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile

REPO = "pbuda/motionlab"
SOURCES = ("views", "clones", "popular/paths", "popular/referrers")


def fetch(gh, endpoint):
    proc = subprocess.run([gh, "api", "--hostname", "github.com",
                           f"repos/{REPO}/traffic/{endpoint}"],
                          check=True, stdout=subprocess.PIPE, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(proc.stdout)


def save(path, write):
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                       dir=path.parent, delete=False)
    try:
        with temp:
            write(temp)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def archive(folder, gh, now):
    folder = folder.resolve()
    if any((p / ".git").exists() for p in (folder, *folder.parents)):
        raise ValueError("Choose a private directory outside Git")
    reports = {key: fetch(gh, key) for key in SOURCES}
    for key in SOURCES:
        if not isinstance(reports[key] if "/" in key else reports[key][key], list):
            raise ValueError("Unexpected report for " + key)
    folder.mkdir(parents=True, exist_ok=True)
    snapshot = folder / (now.date().isoformat() + ".json")
    data = dict(repository=REPO, captured_utc=now.isoformat(), reports=reports)
    columns = ["day_utc", "views", "unique_visitors", "clones", "unique_cloners"]
    table = folder / "daily.csv"
    days = {}
    if table.exists():
        with table.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != columns:
                raise ValueError("Unexpected columns in daily.csv")
            days = {row["day_utc"]: row for row in reader}
    for key, unique in (("views", "unique_visitors"), ("clones", "unique_cloners")):
        for item in reports[key][key]:
            day = datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")).date().isoformat()
            row = days.setdefault(day, {"day_utc": day})
            row[key], row[unique] = int(item["count"]), int(item["uniques"])

    def write_csv(stream):
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(days[day] for day in sorted(days))

    save(snapshot, lambda f: json.dump(data, f, indent=2))
    save(table, write_csv)
    return snapshot


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--gh", default="gh")
    args = cli.parse_args()
    archive(args.folder, args.gh, datetime.now(timezone.utc))
