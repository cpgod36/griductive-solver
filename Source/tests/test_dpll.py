"""DPLL contract, search behavior, and independent truth-table checks."""

from itertools import product
from random import Random

import pytest

from deduction.core import CNF, SatSolver, SatStatus
from deduction.logic.dpll import DpllSolver


def satisfies(clauses, model):
    return all(any(model[abs(lit)] == (lit > 0) for lit in clause) for clause in clauses)


@pytest.mark.parametrize(
    "cnf, expected",
    [
        (CNF(0, 0, ()), SatStatus.SAT),
        (CNF(0, 0, ((),)), SatStatus.UNSAT),
        (CNF(3, 2, ()), SatStatus.SAT),
        (CNF(1, 0, ((1,), (-1,))), SatStatus.UNSAT),
        (CNF(3, 0, ((1,), (-1, 2), (-2, 3))), SatStatus.SAT),
        (CNF(3, 0, ((1,), (-1, 2), (-2, 3), (-3,))), SatStatus.UNSAT),
        (CNF(2, 0, ((1, 2), (-1, 2), (1, -2), (-1, -2))), SatStatus.UNSAT),
        (CNF(1, 1, ((1, 2), (-1, -2))), SatStatus.SAT),
        (CNF(2, 0, ((1, 1), (-1, 2, 2))), SatStatus.SAT),
        (CNF(2, 0, ((1, -1), (2, -2))), SatStatus.SAT),
    ],
)
def test_solves_hand_checked_formulas(cnf, expected):
    solver = DpllSolver()
    assert isinstance(solver, SatSolver)
    result = solver.solve(cnf)
    assert result.status is expected
    assert result.stats.runtime_seconds >= 0
    if result.is_sat:
        assert set(result.model) == set(range(1, cnf.num_vars + 1))
        assert all(type(value) is bool for value in result.model.values())
        assert satisfies(cnf.clauses, result.model)
    else:
        assert result.model is None


def test_unit_chain_needs_no_decisions():
    result = DpllSolver().solve(CNF(3, 0, ((1,), (-1, 2), (-2, 3))))
    assert result.model == {1: True, 2: True, 3: True}
    assert result.stats.decisions == 0
    assert result.stats.propagations == 3
    assert result.stats.backtracks == 0


def test_failed_true_branch_is_undone_before_trying_false():
    result = DpllSolver().solve(CNF(2, 0, ((-1, 2), (-1, -2))))
    assert result.model == {1: False, 2: False}
    assert result.stats.decisions == 2
    assert result.stats.propagations == 1
    assert result.stats.backtracks == 1


def test_both_branches_can_fail():
    cnf = CNF(2, 0, ((1, 2), (-1, 2), (1, -2), (-1, -2)))
    result = DpllSolver().solve(cnf)
    assert result.status is SatStatus.UNSAT
    assert result.stats.decisions == 2
    assert result.stats.propagations == 2
    assert result.stats.backtracks == 2


def test_assumptions_are_temporary_and_stats_reset_each_call():
    solver = DpllSolver()
    cnf = CNF(1, 1, ((-1, 2),))
    assumptions = [1, 1]
    result = solver.solve(cnf, assumptions)
    assert result.model == {1: True, 2: True}
    assert result.stats.propagations == 2
    assert solver.solve(cnf, (1, -2)).status is SatStatus.UNSAT
    assert solver.solve(cnf, (1, -1)).status is SatStatus.UNSAT
    assert cnf.clauses == ((-1, 2),)
    assert assumptions == [1, 1]
    empty = solver.solve(CNF(2, 0, ()))
    assert empty.model == {1: False, 2: False}
    assert (empty.stats.decisions, empty.stats.propagations, empty.stats.backtracks) == (0, 0, 0)
    assert result.model == {1: True, 2: True}


@pytest.mark.parametrize("literal", [0, 3, -3, True, 1.5, "1", None])
def test_invalid_assumptions_are_rejected(literal):
    with pytest.raises(ValueError):
        DpllSolver().solve(CNF(1, 1, ()), (literal,))


def test_smallest_variable_and_true_first_are_reproducible():
    cnf = CNF(3, 0, ((3, 2), (1, 2)))
    results = [DpllSolver().solve(cnf) for _ in range(3)]
    for result in results:
        assert result.model == {1: True, 2: True, 3: False}
        assert result.stats.decisions == 2
        assert result.stats.propagations == 0
        assert result.stats.backtracks == 0


def test_every_two_variable_formula_matches_brute_force_under_assumptions():
    # Every distinct non-tautological clause, including the empty clause.
    clauses = [
        tuple(sign * var for var, sign in enumerate(signs, 1) if sign)
        for signs in product((-1, 0, 1), repeat=2)
    ]
    solver = DpllSolver()
    models = [dict(enumerate(bits, 1)) for bits in product((False, True), repeat=2)]
    for included in product((False, True), repeat=len(clauses)):
        cnf = CNF(1, 1, tuple(c for c, use in zip(clauses, included) if use))
        for assumptions in [(), (1,), (-1,), (2,), (-2,), (1, -2), (1, -1)]:
            combined = cnf.clauses + tuple((lit,) for lit in assumptions)
            expected = any(satisfies(combined, model) for model in models)
            result = solver.solve(cnf, assumptions)
            assert result.is_sat == expected, (cnf, assumptions)
            if result.is_sat:
                assert set(result.model) == {1, 2}
                assert satisfies(combined, result.model)


def test_larger_formulas_match_independent_truth_tables():
    rng = Random(24120103)
    solver = DpllSolver()
    models = [dict(enumerate(bits, 1)) for bits in product((False, True), repeat=4)]
    for _ in range(300):
        clauses = tuple(
            tuple(rng.choice((-1, 1)) * rng.randint(1, 4) for _ in range(rng.randint(1, 4)))
            for _ in range(rng.randint(1, 16))
        )
        assumptions = tuple(rng.choice((-1, 1)) * rng.randint(1, 4) for _ in range(2))
        combined = clauses + tuple((literal,) for literal in assumptions)
        result = solver.solve(CNF(2, 2, clauses), assumptions)
        assert result.is_sat == any(satisfies(combined, model) for model in models)
        if result.is_sat:
            assert set(result.model) == {1, 2, 3, 4}
            assert satisfies(combined, result.model)


def test_encoder_knowledge_base_and_entailment_by_unsat():
    from deduction.core import (
        CountClue, CountKind, PublicState, RevealedCard, RowRegion, Status,
    )
    from deduction.logic.encoder import build_knowledge_base

    # A1 is innocent and exactly one criminal is in row 1, so B1 is forced.
    state = PublicState(
        2, (),
        (RevealedCard("A1", Status.INNOCENT, CountClue(CountKind.EXACTLY, 1, RowRegion(1))),),
    )
    cnf = build_knowledge_base(state)
    solver = DpllSolver()
    assert solver.solve(cnf).is_sat
    assert solver.solve(cnf, (-2,)).status is SatStatus.UNSAT
    assert solver.solve(cnf, (2,)).is_sat
    # The unrevealed second row remains unconstrained.
    assert solver.solve(cnf, (3,)).is_sat
    assert solver.solve(cnf, (-3,)).is_sat


@pytest.mark.parametrize(
    "cnf, assumptions, expected_model, expected_counts",
    [
        (CNF(3, 0, ((1,), (-1, 2), (-2, 3))), (),
         {1: True, 2: True, 3: True}, (0, 3, 0)),
        (CNF(2, 0, ((-1, 2), (-1, -2))), (),
         {1: False, 2: False}, (2, 1, 1)),
        (CNF(2, 0, ((1, 2), (-1, 2), (1, -2), (-1, -2))), (),
         None, (2, 2, 2)),
        (CNF(3, 0, ((-1, 2, 3), (-1, 2, -3), (-1, -2, 3), (-1, -2, -3))), (),
         {1: False, 2: False, 3: False}, (4, 2, 2)),
        (CNF(1, 1, ((-1, 2),)), (1, -1), None, (0, 1, 0)),
    ],
)
def test_results_and_counts_match_previous_stack_solver(
    cnf, assumptions, expected_model, expected_counts
):
    # Baselines captured before replacing the explicit stack with recursion.
    # Runtime is intentionally excluded because wall time varies between calls.
    result = DpllSolver().solve(cnf, assumptions)
    assert result.status is (SatStatus.SAT if expected_model is not None else SatStatus.UNSAT)
    assert result.model == expected_model
    stats = result.stats
    assert (stats.decisions, stats.propagations, stats.backtracks) == expected_counts
