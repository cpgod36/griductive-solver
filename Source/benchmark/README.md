# Deduction benchmark

Run from `Source/` with the project venv activated:

```bash
python -m benchmark
python -m benchmark --puzzles puzzles --timeout 30 --output benchmark/results/benchmark.csv
```

The runner processes every top-level `*.json` in filename order, with a fresh
`LogicAgent` and `GameEngine` per puzzle. The engine has its own `LogicAgent`
judge. Only the solving agent's SAT calls and `SolverStats` enter the counters.
Every verdict goes through `engine.submit_verdict` via `agent.advance`. At each
step the agent classifies every face-down cell (two SAT calls per cell) and then
submits the first forced one in row-major order.

The output defaults to `benchmark/results/benchmark.csv`. An existing CSV is
replaced; puzzle input files cannot be overwritten. The results directory is
gitignored. Each completed row is flushed before starting the next puzzle.

## CSV columns

| Column | Meaning |
|---|---|
| `path`, `puzzle_name`, `size` | Input file relative to `Source/`, puzzle name and N; name and size are blank if loading fails. |
| `outcome` | `SOLVED`, `STUCK`, `INCONSISTENT`, `ERROR`, or `TIMEOUT`. |
| `kb_scope` | Always `last_encoded_public_kb`. |
| `kb_revealed_cards` | Number of revealed cards in the last successfully encoded public state. |
| `num_primary`, `num_auxiliary`, `num_clauses` | Sizes of that public KB, including units for revealed statuses, excluding temporary SAT assumptions. |
| `sat_calls` | Completed SAT calls recorded by the solving agent. |
| `decisions`, `propagations`, `backtracks` | The agent's cumulative DPLL counters; use the definitions in `deduction/logic/dpll.py`. |
| `deduction_steps` | Accepted verdicts, excluding initially face-up cards. |
| `solver_runtime_seconds` | Sum of DPLL runtimes recorded by the solving agent; excludes the engine judge. |
| `worker_seconds` | Time measured inside the worker: loading, encoding, solving and judge validation, without process start-up. Use this for size comparisons. |
| `runtime_seconds` | Parent-observed elapsed time per puzzle; adds about 0.1 s of worker start-up to `worker_seconds`. |
| `error` | Failure or timeout detail; empty for `SOLVED`, `STUCK` and `INCONSISTENT`. |

For `SOLVED`, the measured KB contains all clues and all revealed statuses.
For `STUCK` and `INCONSISTENT`, it contains only the state reached without
guessing. `STUCK` means every face-down card is UNKNOWN; `INCONSISTENT` means the
public KB is unsatisfiable. `ERROR` covers invalid files, encoding failures,
rejected verdicts, puzzle integrity failures and worker crashes.

## Timeouts and incomplete measurements

Each puzzle runs in a separate Python process. The default timeout is 30 seconds
per puzzle. The parent kills and waits for an overdue worker, then continues to
the next puzzle. Process creation and cleanup may add time beyond this budget.
The subprocess mechanism works on Windows and POSIX without extra dependencies.

The worker publishes a checkpoint after each successful public KB build and a
final record on normal completion or error. A timeout keeps the last complete
checkpoint. Its counters are lower bounds: work since that checkpoint, including
an interrupted SAT call, is not included. `runtime_seconds` still records the
elapsed attempt. Unknown CNF sizes are blank, rather than zero. If a later KB
fails to encode, the previous successful KB's sizes and revealed-card count stay
in the row while completed Agent statistics and accepted-step counts are updated.

Exit codes are `0` if every puzzle is solved, `1` if any puzzle is stuck, fails or
times out, and `2` for invalid arguments or CSV/directory setup errors. Failed and
timed-out puzzles remain in the CSV. Empty or missing input directories are
explicit errors. This benchmark does not run the separate uniqueness checker.

## Repeated measurements, tables and figures

Run the experiment exporter from `Source/` with the same project venv:

```bash
python -m benchmark.report --puzzles puzzles --repeats 10 --timeout 30 --output benchmark/results/2026-11-24
```

Choose a **new output directory** for every experiment. The exporter refuses to
overwrite an existing directory, preserving earlier measurements. It runs the
existing benchmark sequentially with a fresh worker for every puzzle and repeat;
there is no discarded warm-up run. Ten repeats is a measurement choice, not a
course requirement. Matplotlib is already in `requirements.txt`. On a headless
machine it uses the Agg backend; if the default Matplotlib cache is read-only,
set `MPLCONFIGDIR` to a writable temporary directory.

The output contains:

- `run_01.csv`, …: raw rows from each repeat, including every failure/timeout.
- `summary.csv`: one row per puzzle **and outcome**, with the number of matching
  runs, total attempts, counter ranges, and runtime median/min/max in milliseconds.
- `report.md`: Vietnamese methodology, result tables, observations and limitations.
- `runtime.png` / `runtime.svg`: worker time and Agent DPLL time, shown
  separately; bars are medians and whiskers are min–max, not confidence intervals.
- `search.png` / `search.svg`: SAT calls, decisions, propagations and backtracks.
- `encoding.png` / `encoding.svg`: clauses and auxiliary variables in the final public KB.
- `metadata.json`: timestamps, Python/OS/Matplotlib versions, processor identifier,
  repeat/timeout settings, Git HEAD if available, and SHA-256 hashes of the puzzle
  inputs and the actual Python source. Source hashes also cover uncommitted code;
  Git HEAD alone does not identify a modified working tree.

Plots include only `SOLVED` attempts. `STUCK`, `ERROR` and `TIMEOUT` remain in
separate table rows and all raw CSVs; they never enter solved timing medians.
Partial checkpoint metrics retain their limitations described above. A group
with unknown CNF sizes says `unknown`; a changing counter is shown as a range
rather than silently averaged. Every repeat must use the same puzzle paths,
without duplicates. Keep puzzle files and source unchanged during measurement.
If a run is interrupted, already flushed raw rows and the initial metadata remain;
summary tables and charts require all repeats to finish.

Exit codes match the runner: `0` if all attempts solve, `1` if any does not, and
`2` for invalid settings or output errors. Generated files stay under the
gitignored results directory and should not be committed.

The committed corpus contains nine puzzles: four 3×3, three 4×4 and two 5×5.
`worker_seconds` excludes process startup and includes the engine judge;
`solver_runtime_seconds` counts only the solving agent's DPLL work. These are
the timing columns used in summary tables and charts. Parent-observed
`runtime_seconds` remains in raw CSVs but is not used for performance comparisons.
This exporter does not certify puzzle uniqueness; run
`python scripts/check_puzzles.py` for independent puzzle validation.

To demonstrate timeouts without dropping any puzzle from the CSV:

```bash
python -m benchmark --timeout 0.3 --output benchmark/results/timeout-demo.csv
```

This command is expected to return exit code `1` when any puzzle times out.
The 0.3-second limit includes process startup; timeout checkpoint counters and
worker/solver runtimes are lower bounds, not completed measurements. The
number of timeouts can vary by machine and load. The measured results are
discussed in the experiments section of the project report.
