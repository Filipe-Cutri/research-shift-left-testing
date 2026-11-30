import csv
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median

base = Path("data/raw/experiment")
out = Path("data/processed")
out.mkdir(parents=True, exist_ok=True)

with open(out / "sample_30.csv") as f:
    sample = list(csv.DictReader(f))

rows = []

for item in sample:
    project = item["project"]
    bug = item["bug_id"]

    for version in ("b", "f"):
        for rep in range(1, 11):
            folder = base / project / bug / version / f"rep-{rep:02d}" / "shiftleft"

            pmd = ET.parse(folder / "pmd.xml").getroot()
            spot = ET.parse(folder / "spotbugs.xml").getroot()

            rows.append({
                "project": project,
                "bug_id": bug,
                "version": version,
                "rep": rep,
                "pmd_alerts": len(pmd.findall(".//{*}violation")),
                "spotbugs_alerts": len(spot.findall(".//{*}BugInstance"))
            })

with open(out / "alert_counts.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print(f"Relatórios processados: {len(rows)}")

for project in ("Lang", "Jsoup", "Gson"):
    print(f"\n=== {project} ===")

    for version in ("b", "f"):
        subset = [
            r for r in rows
            if r["project"] == project and r["version"] == version
        ]

        for tool in ("pmd_alerts", "spotbugs_alerts"):
            values = [r[tool] for r in subset]
            print(
                f"{version} | {tool} | "
                f"mediana={median(values):.1f} | "
                f"mín={min(values)} | máx={max(values)}"
            )

print("\nArquivo: data/processed/alert_counts.csv")
