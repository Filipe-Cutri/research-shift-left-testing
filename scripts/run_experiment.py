import argparse
import csv
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data/processed/sample_30.csv"
OUT = ROOT / "data/raw/experiment"
WORK = Path.home() / "defects4j-experiment"
PMD = ROOT / "tools/pmd-bin-7.19.0/bin/pmd"
SPOTBUGS = ROOT / "tools/spotbugs-4.10.5/bin/spotbugs"
CSV = OUT / "runs.csv"

FIELDS = [
    "project", "bug_id", "version", "repetition", "scenario",
    "status", "pmd_s", "compile_s", "spotbugs_s", "test_s",
    "total_s", "failing_tests", "error"
]

parser = argparse.ArgumentParser()
parser.add_argument("--limit", type=int, default=0,
                    help="Número máximo de pares novos nesta execução")
args = parser.parse_args()

OUT.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)

with SAMPLE.open(newline="") as f:
    defects = list(csv.DictReader(f))

if len(defects) != 30:
    raise RuntimeError(f"Esperados 30 defeitos; encontrados {len(defects)}")

done = set()
if CSV.exists():
    with CSV.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["status"] == "COMPLETED":
                done.add((r["project"], r["bug_id"], r["version"],
                          r["repetition"], r["scenario"]))

def run(cmd, log):
    start = time.monotonic()
    p = subprocess.run(
        cmd, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True
    )
    log.write_text(p.stdout)
    return p.returncode, time.monotonic() - start, p.stdout

def export(ws, prop):
    p = subprocess.run(
        ["defects4j", "export", "-w", str(ws), "-p", prop],
        capture_output=True, text=True, check=True
    )
    return ws / p.stdout.strip()

def save(row):
    new = not CSV.exists()
    with CSV.open("a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
        f.flush()
        os.fsync(f.fileno())

def execute(d, version, rep, scenario):
    project, bug = d["project"], d["bug_id"]
    ws = WORK / f"{project}-{bug}-{version}"
    folder = OUT / project / bug / version / f"rep-{rep:02d}" / scenario
    folder.mkdir(parents=True, exist_ok=True)

    row = dict.fromkeys(FIELDS, "")
    row.update(project=project, bug_id=bug, version=version,
               repetition=rep, scenario=scenario, status="ERROR",
               pmd_s=0, compile_s=0, spotbugs_s=0, test_s=0,
               total_s=0)

    print(f"{project}-{bug}{version} rep={rep} {scenario}", flush=True)
    shutil.rmtree(ws, ignore_errors=True)
    start = None

    try:
        rc, _, _ = run(
            ["defects4j", "checkout", "-p", project,
             "-v", f"{bug}{version}", "-w", str(ws)],
            folder / "checkout.log"
        )
        if rc != 0:
            raise RuntimeError("Checkout falhou")

        src = export(ws, "dir.src.classes")
        classes = export(ws, "dir.bin.classes")
        start = time.monotonic()

        if scenario == "shiftleft":
            rc, t, _ = run(
                [str(PMD), "check", "-d", str(src),
                 "-R", "category/java/errorprone.xml",
                 "-f", "xml", "-r", str(folder / "pmd.xml")],
                folder / "pmd.log"
            )
            row["pmd_s"] = round(t, 3)
            if rc not in (0, 4):
                raise RuntimeError("PMD falhou")

        rc, t, _ = run(
            ["defects4j", "compile", "-w", str(ws)],
            folder / "compile.log"
        )
        row["compile_s"] = round(t, 3)
        if rc != 0:
            raise RuntimeError("Compilação falhou")

        if scenario == "shiftleft":
            rc, t, _ = run(
                [str(SPOTBUGS), "-textui", "-effort:max", "-low",
                 "-xml:withMessages", "-output",
                 str(folder / "spotbugs.xml"), str(classes)],
                folder / "spotbugs.log"
            )
            row["spotbugs_s"] = round(t, 3)
            if rc not in (0, 1):
                raise RuntimeError("SpotBugs falhou")

        triggers = re.split(r"[\s,;]+", d["trigger_test"].strip())
        failures = 0
        test_time = 0

        for i, trigger in enumerate(filter(None, triggers)):
            _, t, output = run(
                ["defects4j", "test", "-w", str(ws), "-t", trigger],
                folder / f"test-{i}.log"
            )
            test_time += t
            match = re.search(r"Failing tests:\s*\*?(\d+)", output)
            if not match:
                raise RuntimeError("Resultado de teste não reconhecido")
            failures += int(match.group(1))

        row["test_s"] = round(test_time, 3)
        row["failing_tests"] = failures

        if version == "b" and failures == 0:
            raise RuntimeError("Buggy sem falha de referência")
        if version == "f" and failures != 0:
            raise RuntimeError("Fixed com falha de referência")

        row["status"] = "COMPLETED"

    except Exception as e:
        row["error"] = str(e)
        print(f"ERRO: {e}", flush=True)

    finally:
        if start is not None:
            row["total_s"] = round(time.monotonic() - start, 3)
        save(row)
        shutil.rmtree(ws, ignore_errors=True)

    return row["status"] == "COMPLETED"

pairs = 0

for d in defects:
    for rep in range(1, 11):
        for version in ("b", "f"):
            order = (
                ("baseline", "shiftleft") if rep % 2
                else ("shiftleft", "baseline")
            )

            keys = [
                (d["project"], d["bug_id"], version, str(rep), s)
                for s in order
            ]
            if all(k in done for k in keys):
                continue

            for scenario, key in zip(order, keys):
                if key in done:
                    continue
                if not execute(d, version, rep, scenario):
                    raise SystemExit(
                        "Coleta interrompida. Consulte runs.csv e os logs."
                    )
                done.add(key)

            pairs += 1
            if args.limit and pairs >= args.limit:
                print(f"Limite de {args.limit} par(es) atingido.")
                raise SystemExit(0)

print(f"Coleta concluída: {len(done)} execuções válidas.")
