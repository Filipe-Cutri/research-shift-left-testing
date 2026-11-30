import csv
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "data/raw/defects4j/eligibility.csv"
OUTPUT = ROOT / "data/raw/defects4j/baseline.csv"
LOGS = ROOT / "data/raw/defects4j/baseline-logs"
WORK = Path.home() / "defects4j-baseline"

LOGS.mkdir(parents=True, exist_ok=True)
WORK.mkdir(parents=True, exist_ok=True)

fields = [
    "project", "bug_id", "trigger_test", "status",
    "checkout_s", "compile_s", "test_s",
    "failing_tests", "test_exit_code"
]

completed = set()
if OUTPUT.exists():
    with OUTPUT.open(newline="") as f:
        for r in csv.DictReader(f):
            if r["status"] == "COMPLETED":
                completed.add((r["project"], r["bug_id"]))

def run(cmd, log):
    start = time.monotonic()
    p = subprocess.run(
        cmd, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True
    )
    log.write_text(p.stdout)
    return p.returncode, time.monotonic() - start, p.stdout

with INPUT.open(newline="") as f:
    defects = list(csv.DictReader(f))

with OUTPUT.open("a", newline="") as out:
    writer = csv.DictWriter(out, fieldnames=fields)
    if OUTPUT.stat().st_size == 0:
        writer.writeheader()

    for r in defects:
        if r["eligibility"] != "ELIGIBLE":
            continue

        project, bug = r["project"], r["bug_id"]
        if (project, bug) in completed:
            continue

        workspace = WORK / f"{project}-{bug}b"
        prefix = LOGS / f"{project}-{bug}"
        result = {k: "" for k in fields}
        result.update(
            project=project,
            bug_id=bug,
            trigger_test=r["trigger_test"],
            status="ERROR"
        )

        print(f"Baseline: {project}-{bug}", flush=True)

        try:
            shutil.rmtree(workspace, ignore_errors=True)

            rc, t, _ = run(
                ["defects4j", "checkout", "-p", project,
                 "-v", f"{bug}b", "-w", str(workspace)],
                Path(str(prefix) + "-checkout.log")
            )
            result["checkout_s"] = round(t, 3)
            if rc != 0:
                result["status"] = "CHECKOUT_ERROR"
                continue

            rc, t, _ = run(
                ["defects4j", "compile", "-w", str(workspace)],
                Path(str(prefix) + "-compile.log")
            )
            result["compile_s"] = round(t, 3)
            if rc != 0:
                result["status"] = "COMPILE_ERROR"
                continue

            triggers = re.split(r"[\s,]+", r["trigger_test"].strip())
            total_time = 0
            total_failures = 0
            valid = True
            codes = []

            for i, trigger in enumerate(filter(None, triggers)):
                rc, t, output = run(
                    ["defects4j", "test", "-w", str(workspace),
                     "-t", trigger],
                    Path(str(prefix) + f"-test-{i}.log")
                )
                total_time += t
                codes.append(str(rc))
                match = re.search(r"Failing tests:\s*(\d+)", output)
                if not match:
                    valid = False
                else:
                    total_failures += int(match.group(1))

            result["test_s"] = round(total_time, 3)
            result["test_exit_code"] = ";".join(codes)
            if valid:
                result["failing_tests"] = total_failures
                result["status"] = "COMPLETED"
            else:
                result["status"] = "TEST_ERROR"

        finally:
            writer.writerow(result)
            out.flush()
            shutil.rmtree(workspace, ignore_errors=True)

print("Baseline finalizado.")
