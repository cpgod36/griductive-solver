# Griductive Solver — Source

No-guess grid-deduction game solved with propositional logic, automatic CNF encoding, and a hand-written DPLL SAT solver.

## Setup

Run all commands from `Source/`:

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

## Run the Web GUI

```bash
python main.py
```

Then open <http://127.0.0.1:5000> in your browser. Optional flags: `--host`, `--port`, `--debug`.

## Run Tests

```bash
python -m pytest tests
```

## Custom Graphic Assets

Original occupation icons live in `deduction/web/static/assets/icons/occupations.svg`. Custom character portraits or occupation illustrations can be placed under `deduction/web/static/assets/portraits/` and mapped in `deduction/web/static/js/portraits.js` without changing game or solver code.
