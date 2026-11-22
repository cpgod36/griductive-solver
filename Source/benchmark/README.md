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
