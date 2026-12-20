# CO5115 Topic 9: draft report

[`report.tex`](report.tex) is the report source. [`evidence.tex`](evidence.tex)
contains the selected benchmark aggregates used in the tables and plots. Build
from the repository root with Tectonic (verified with 0.17.0):

```bash
mkdir -p results/report
tectonic --outdir results/report report/report.tex
```

Open `results/report/report.pdf`. A build needs neither the MovingAI dataset nor
a solver run. Keep the PDF and build outputs out of Git.

## Reproduce the evidence

1. Use a clean checkout of `896dd51` for the original sweep; see the
   [audited results](../docs/verification.md#full-movingai-benchmark) and
   [full reproduction guide](../docs/reproduce.md). The report commit does not
   change the solvers. Commands from the report branch use the same solver code
   and record a different revision. Choose fresh output paths for a new run.
2. Run the full configuration and the [WDG ablation](ablation.json). The
   latter used `22138b2`, one worker, seed 0, 60 s per run, and scenario IDs
   1–25 on `random-32-32-20` at 30 agents and `w=1.05`.

   ```bash
   scripts/download_benchmark.sh
   uv run --locked python scripts/run_benchmark.py \
     --config scripts/configs/full.json --out results/report/sweep/benchmark.csv
   uv run --locked python scripts/run_benchmark.py \
     --config report/ablation.json --out results/report/ablation/ablation.csv
   ```

3. Build the full analysis and regenerate the selected LaTeX rows and series.
   The verified analysis environment uses CPython 3.13.5, Matplotlib 3.11.2,
   NumPy 2.5.5, pandas 3.1.2, and SciPy 1.18.1. The analysis produces the
   per-map, per-weight tables and plots beyond those selected for the report.

   ```bash
   MPLBACKEND=Agg uv run --locked --extra visual \
     --with pandas==3.1.2 --with scipy==1.18.1 \
     python scripts/analyze.py results/report/sweep/benchmark.csv --out results/report/sweep
   uv run --locked --with scipy==1.18.1 python report/evidence.py \
     results/report/sweep/benchmark.csv results/report/ablation/ablation.csv \
     > results/report/evidence.tex
   ```

   To revise the report with a new run, review the generated rows and prose
   before replacing the checked-in excerpt. Runtime and memory are measured
   quantities, not expected to match across machines. The historical full CSV's
   SHA-256 is `978066824f8e632ec13249b176ccb6595862a8dec18c970163ca5af6b9fbda63`.

### Profile the example

Run serially with assertions enabled. The report profiles `solve` only, excluding
scenario loading and solver construction. Paths and costs are checked after
profiling. `print_stats` sorts by exclusive function time; cumulative time can
include child calls.

```bash
uv run --locked python - <<'PY'
import cProfile
from pstats import Stats

from mapf.cbs import CBSSolver
from mapf.ecbs import ECBSSolver
from mapf.instance import load_instance
from mapf.validator import validate_solution

name = "random-32-32-20"
case = load_instance(f"data/maps/{name}.map", f"data/scens/{name}-random-14.scen", 20)
for solver, expected in [(CBSSolver(case), 435), (ECBSSolver(case, 1.2), 436)]:
    profile = cProfile.Profile()
    result = profile.runcall(solver.solve, 60.0)
    check = validate_solution(case, result.paths)
    assert result.stats.solved and check.valid and check.sum_of_costs == expected
    stats = Stats(profile).sort_stats("time")
    stats.print_stats(8)
    for module in ("conflict.py", "low_level_astar.py", "low_level_focal.py"):
        seconds = sum(v[2] for k, v in stats.stats.items() if k[0].endswith("/" + module))
        print(f"{module}: {seconds:.3f} s ({seconds / stats.total_tt:.1%} self time)")
PY
```

## Before submission

- Replace team handles with submission names. Confirm the code, report, and
  video split and contribution percentages with all members.
- Confirm the AI-use declaration and review the claims against the evidence.
- Follow the [presentation guide](../docs/demo.md) for the separate team video.
  Use a file or a no-login link and ensure the grader can open the source.
