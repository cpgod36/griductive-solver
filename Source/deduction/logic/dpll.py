"""Hand-written, deterministic DPLL over the shared DIMACS CNF contract.

Statistics are local to each solve call:
* decisions: each attempted branching assignment (both polarities count).
* propagations: each new assignment forced by a unit clause, including
  assumptions; duplicate units and completion of unused variables do not count.
* backtracks: each search branch closed by a propagation conflict. A conflict
  at the root counts as zero because no branching assignment is abandoned.
* runtime_seconds: elapsed wall time for the entire solve, in seconds.

Search uses recursive branching and backtracking, with at most one decision
per variable along each path.
"""

from time import perf_counter
from typing import Sequence

from deduction.core.cnf import CNF, Clause, Literal, SatResult, SatStatus, SolverStats


class DpllSolver:
    """Choose the smallest remaining variable and try True before False."""

    def solve(self, cnf: CNF, assumptions: Sequence[Literal] = ()) -> SatResult:
        """Return a complete model or UNSAT without changing the inputs.

        Unconstrained variables are completed with False. Assumptions must be
        nonzero integer literals within the CNF's declared variable range.
        """
        started = perf_counter()
        assumptions = tuple(assumptions)
        for literal in assumptions:
            if type(literal) is not int or not 1 <= abs(literal) <= cnf.num_vars:
                raise ValueError(f"assumption {literal!r} is outside 1..{cnf.num_vars}")

        # Duplicate literals must not hide units; tautologies impose no constraint.
        clauses = tuple(
            tuple(dict.fromkeys(clause))
            for clause in cnf.clauses
            if not any(-literal in clause for literal in clause)
        ) + tuple((literal,) for literal in assumptions)
        decisions = propagations = backtracks = 0

        def search(
            clauses: tuple[Clause, ...],
            assignment: dict[int, bool],
            decision: Literal | None = None,
        ) -> dict[int, bool] | None:
            nonlocal decisions, propagations, backtracks
            if decision is not None:
                assignment[abs(decision)] = decision > 0
                decisions += 1

            remaining, forced = _propagate(clauses, assignment)
            propagations += forced
            if remaining is None:
                if decision is not None:
                    backtracks += 1
                return None
            if not remaining:
                return assignment

            variable = min(abs(literal) for clause in remaining for literal in clause)
            for literal in (variable, -variable):
                # Each recursive branch owns its assignments, including forced ones.
                result = search(remaining, assignment.copy(), literal)
                if result is not None:
                    return result
            return None

        model = search(clauses, {})
        if model is not None:
            model = {var: model.get(var, False) for var in range(1, cnf.num_vars + 1)}
        stats = SolverStats(decisions, propagations, backtracks, perf_counter() - started)
        return SatResult(SatStatus.SAT if model is not None else SatStatus.UNSAT, model, stats)


def _propagate(
    clauses: tuple[Clause, ...], assignment: dict[int, bool]
) -> tuple[tuple[Clause, ...] | None, int]:
    """Simplify to a unit-propagation fixed point; None denotes a conflict."""
    propagations = 0
    while True:
        remaining = []
        for clause in clauses:
            if any(assignment.get(abs(literal)) == (literal > 0) for literal in clause):
                continue
            reduced = tuple(literal for literal in clause if abs(literal) not in assignment)
            if not reduced:
                return None, propagations
            remaining.append(reduced)
        clauses = tuple(remaining)

        unit = next((clause[0] for clause in clauses if len(clause) == 1), None)
        if unit is None:
            return clauses, propagations
        assignment[abs(unit)] = unit > 0
        propagations += 1
