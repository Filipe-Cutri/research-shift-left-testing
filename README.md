# Draft-pr-lab

Replication package for a study on how GitHub Draft Pull Requests affect CI/CD build-minute consumption.

The repository includes a sample project, CI workflow, paired experiment driver, and analysis tools. The study is based on anonymised observations from an industrial setting.

## Experimental design

The experiment compares two PR workflows using the same commit schedule:

| Arm | Behaviour |
|---|---|
| `ctrl` | Runs CI on every PR event |
| `draft` | Skips CI while the PR is a draft and runs it when marked ready for review |

Both arms receive the same pushes and review rounds, producing one comparable pair per task.

The gating rule is implemented in [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Skipped jobs consume no billable minutes.

## Quick start

Requirements: Python 3.10+, Git, GitHub CLI (`gh auth login`), and a GitHub repository with Actions enabled.

Create an empty public repository, push this project to `main`, and enable squash merging in the repository settings. Public repositories avoid consuming private-repository Actions minutes.

```bash
pip install -r requirements-dev.txt -r requirements-analysis.txt

# Run tests and analyse the synthetic demo
python -m pytest -q
python tools/analyze.py --data data/synthetic --out results/synthetic

# Preview the experiment
python tools/lab.py plan --pairs 12 --seed 42

# Validate CI trigger behaviour
python tools/lab.py scenarios
python tools/lab.py verify-scenarios

# Run the paired experiment
python tools/lab.py experiment --pairs 12 --seed 42

# Collect and analyse real data
python tools/lab.py collect --out data/real
python tools/analyze.py --data data/real --out results/real
```

Use `python tools/lab.py --dry-run experiment` to preview commands without executing them.

## Validation and analysis

The functional test plan covers five scenarios:

| ID | Sequence | Executed / skipped |
|---|---|---:|
| S1 | Open ready PR, push | 2 / 0 |
| S2 | Open draft PR, push | 0 / 2 |
| S3 | Open draft, push, mark ready, push | 2 / 2 |
| S4 | Open ready PR, push, convert to draft, mark ready | 3 / 0* |
| S5 | Open ready PR, convert to draft, push, mark ready | 2 / 1 |

* S4 is observational because overlapping events may affect the outcome.

The analysis reports:

- Billable minutes per job, rounded up to the next minute; skipped jobs count as zero.
- Estimated cost using `--price-per-min` (default: USD 0.006).
- Paired differences, bootstrap 95% confidence intervals, and an exact sign-flip permutation test.
- Validity checks for unpaired PRs, unfinished runs, missing job data, and unexpected run counts.

See [docs/METHODOLOGY.md](docs/METHODOLOGY.md) for the experimental design and threats to validity.

## Repository structure

```text
.github/workflows/ci.yml   CI workflow
src/invoice_calc/           Sample project
tests/                      Unit tests
tools/                      Experiment and analysis scripts
data/synthetic/             Synthetic demo data
data/real/                  Collected experiment data
results/                    Analysis outputs
```

## Notes

Synthetic data is for testing only and must not be reported as experimental evidence. The measured savings depend on the scripted commit schedule and review rounds.

## License

MIT
