"""Guards the project's dependency rules by inspecting import statements."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parent.parent / "deduction"
SECRET_NAMES = {"puzzle", "Puzzle", "Character", "load_puzzle", "parse_puzzle"}


def imports_of(path: Path) -> list[tuple[str, set[str]]]:
    """Return ``(absolute module, imported names)`` for each import in a file."""
    parts = list(path.relative_to(PACKAGE.parent).with_suffix("").parts)
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [(alias.name, set()) for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = parts[: len(parts) - node.level] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            found.append((module, {alias.name for alias in node.names}))
    return found


def python_files(subpackage: str) -> list[Path]:
    return sorted((PACKAGE / subpackage).rglob("*.py"))


def is_within(module: str, package: str) -> bool:
    return module == package or module.startswith(package + ".")


@pytest.mark.parametrize("path", python_files("core") + python_files("logic"), ids=lambda p: p.stem)
def test_core_and_logic_do_not_depend_on_the_web_layer(path):
    for module, _ in imports_of(path):
        assert not is_within(module, "flask"), f"{path.name} imports {module}"
        assert not is_within(module, "deduction.web"), f"{path.name} imports {module}"


@pytest.mark.parametrize("path", python_files("core"), ids=lambda p: p.stem)
def test_core_does_not_depend_on_logic(path):
    for module, _ in imports_of(path):
        assert not is_within(module, "deduction.logic"), f"{path.name} imports {module}"


@pytest.mark.parametrize("path", python_files("logic"), ids=lambda p: p.stem)
def test_logic_cannot_reach_the_hidden_puzzle(path):
    for module, names in imports_of(path):
        assert not is_within(module, "deduction.core.puzzle"), f"{path.name} imports {module}"
        if is_within(module, "deduction.core"):
            assert not names & SECRET_NAMES, f"{path.name} imports {names & SECRET_NAMES}"


@pytest.mark.parametrize("path", python_files("logic") + python_files("web"), ids=lambda p: p.stem)
def test_engine_secrets_are_not_read_from_outside(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            assert node.attr != "_puzzle", f"{path.name}:{node.lineno} reads engine._puzzle"


# The main algorithms must be written by hand (project requirement, spec section 4).
FORBIDDEN_LIBRARIES = {
    "pysat", "pycosat", "z3", "sympy", "aima", "networkx", "ortools", "pyeda",
    "pulp", "cvxpy", "satispy", "pycryptosat", "dd",
}
# Numeric libraries are fine for charts in benchmark/, not inside the algorithms.
FORBIDDEN_IN_ALGORITHMS = FORBIDDEN_LIBRARIES | {"numpy", "scipy"}
ALL_SOURCE_FILES = sorted(
    path
    for folder in ("deduction", "benchmark", "scripts")
    for path in (PACKAGE.parent / folder).rglob("*.py")
)


@pytest.mark.parametrize(
    "path", ALL_SOURCE_FILES, ids=lambda p: str(p.relative_to(PACKAGE.parent)).replace("\\", "/")
)
def test_no_solver_or_logic_library_is_imported(path):
    in_algorithms = PACKAGE in path.parents
    forbidden = FORBIDDEN_IN_ALGORITHMS if in_algorithms else FORBIDDEN_LIBRARIES
    for module, _ in imports_of(path):
        assert module.split(".")[0] not in forbidden, f"{path.name} imports {module}"


@pytest.mark.parametrize("path", python_files("core") + python_files("logic"), ids=lambda p: p.stem)
def test_core_and_logic_do_not_depend_on_web_frameworks(path):
    for module, _ in imports_of(path):
        assert module.split(".")[0] not in {"werkzeug", "jinja2"}, f"{path.name} imports {module}"
