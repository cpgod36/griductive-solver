import pytest

from deduction.core import CNF, SatResult, SatSolver, SatStatus, SolverStats


def test_cnf_counts():
    cnf = CNF(num_primary=2, num_auxiliary=1, clauses=((1, -2), (3,)))
    assert cnf.num_vars == 3
    assert cnf.num_clauses == 2


def test_empty_clause_is_allowed():
    assert CNF(1, 0, ((),)).num_clauses == 1


@pytest.mark.parametrize("clause", [(0,), (3,), (-3,)])
def test_literals_must_be_in_range(clause):
    with pytest.raises(ValueError):
        CNF(2, 0, (clause,))


def test_negative_variable_count_is_rejected():
    with pytest.raises(ValueError):
        CNF(-1, 0, ())


def test_sat_needs_a_model():
    with pytest.raises(ValueError):
        SatResult(SatStatus.SAT, None)


def test_unsat_must_not_have_a_model():
    with pytest.raises(ValueError):
        SatResult(SatStatus.UNSAT, {1: True})


def test_is_sat():
    assert SatResult(SatStatus.SAT, {1: True}).is_sat
    assert not SatResult(SatStatus.UNSAT, None).is_sat


def test_stats_add_up():
    total = SolverStats(1, 2, 3, 0.5) + SolverStats(10, 20, 30, 1.5)
    assert total == SolverStats(11, 22, 33, 2.0)


def test_solver_protocol():
    class Solver:
        def solve(self, cnf, assumptions=()):
            return SatResult(SatStatus.UNSAT, None)

    assert isinstance(Solver(), SatSolver)
