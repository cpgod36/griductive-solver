"""Server-side puzzle catalog and per-session ``GameEngine`` store."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import threading
from typing import Callable
from uuid import uuid4

from deduction.core import (
    CoreError,
    GameEngine,
    Puzzle,
    PuzzleFormatError,
    VerdictJudge,
    load_puzzle,
    parse_puzzle,
)
from deduction.logic.encoder import encode_clue, validate_clue
from deduction.logic.evaluator import evaluate_clue

from .judge import create_default_judge

JudgeFactory = Callable[[], VerdictJudge]


@dataclass(frozen=True)
class PuzzleSummary:
    """Public puzzle metadata safe to send to the browser."""

    id: str
    name: str
    size: int
    source: str
    path: Path

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "size": self.size,
            "source": self.source,
        }


@dataclass
class GameSession:
    """Server-owned state for one active browser session."""

    session_id: str
    puzzle_id: str
    puzzle_name: str
    engine: GameEngine
    hint_judge: VerdictJudge
    # Held by every request that reads and then changes this game.
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


def default_puzzle_dirs() -> tuple[Path, ...]:
    """Return the puzzle directory shown in the GUI. Test fixtures are not listed."""
    source_root = Path(__file__).resolve().parents[2]
    return (source_root / "puzzles",)


# Total CNF size allowed for one uploaded puzzle. The committed puzzles stay
# below 2,500 clauses; a larger KB would make every web request slow.
MAX_PUZZLE_CLAUSES = 20_000


def check_puzzle_consistency(puzzle: Puzzle) -> None:
    """Reject a puzzle whose clues are invalid, false for its own stated statuses or too large.

    Run when a puzzle is loaded, so a bad upload fails at once with a clear
    message instead of mid-game, where the error could hint at a hidden status.
    """
    board = puzzle.board
    solution = {character.cell: character.status for character in puzzle.characters}
    total_clauses = 0
    for character in puzzle.characters:
        try:
            validate_clue(character.clue, board)
            total_clauses += encode_clue(character.clue, board).num_clauses
        except CoreError as error:
            raise PuzzleFormatError(f"clue of {character.cell}: {error}") from None
        if total_clauses > MAX_PUZZLE_CLAUSES:
            raise PuzzleFormatError(
                f"puzzle clues need more than {MAX_PUZZLE_CLAUSES} CNF clauses in total; "
                "use smaller regions"
            )
        if not evaluate_clue(character.clue, board, solution):
            raise PuzzleFormatError(
                f"clue of {character.cell} is false for the statuses stated in the puzzle"
            )


def discover_puzzles(puzzle_dirs: tuple[Path, ...] | list[Path] | None = None) -> list[PuzzleSummary]:
    """List valid puzzle JSON files without exposing hidden statuses or clues."""
    dirs = tuple(puzzle_dirs) if puzzle_dirs is not None else default_puzzle_dirs()
    entries: list[PuzzleSummary] = []
    seen_ids: set[str] = set()

    for directory in dirs:
        if not directory.is_dir():
            continue
        source_label = "puzzles" if directory.name == "puzzles" else directory.name
        for path in sorted(directory.glob("*.json")):
            puzzle_id = f"{source_label}/{path.name}"
            if puzzle_id in seen_ids:
                continue
            try:
                raw = json.loads(path.read_text(encoding="utf-8-sig"))
                if not isinstance(raw, dict):
                    continue
                name = str(raw["name"])
                size = int(raw["size"])
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                continue
            seen_ids.add(puzzle_id)
            entries.append(
                PuzzleSummary(
                    id=puzzle_id,
                    name=name,
                    size=size,
                    source=source_label,
                    path=path,
                )
            )

    entries.sort(key=lambda item: (0 if item.source == "puzzles" else 1, item.id))
    return entries


class SessionStore:
    """In-memory store mapping session ids to isolated ``GameEngine`` instances."""

    def __init__(
        self,
        puzzle_dirs: tuple[Path, ...] | list[Path] | None = None,
        judge_factory: JudgeFactory | None = None,
    ) -> None:
        self._puzzle_dirs = tuple(puzzle_dirs) if puzzle_dirs is not None else default_puzzle_dirs()
        self._judge_factory: JudgeFactory = (
            judge_factory if judge_factory is not None else create_default_judge
        )
        self._sessions: dict[str, GameSession] = {}
        self._sessions_lock = threading.Lock()

    def catalog(self) -> list[PuzzleSummary]:
        return discover_puzzles(self._puzzle_dirs)

    def default_puzzle_id(self) -> str | None:
        items = self.catalog()
        return items[0].id if items else None

    def get_or_create(self, session_id: str | None) -> GameSession:
        with self._sessions_lock:
            if session_id and session_id in self._sessions:
                return self._sessions[session_id]

        sid = session_id or uuid4().hex
        default_id = self.default_puzzle_id()
        if default_id is None:
            raise FileNotFoundError("no puzzle files found in the puzzle directory")
        return self.load_by_id(sid, default_id)

    def load_by_id(self, session_id: str, puzzle_id: str) -> GameSession:
        for item in self.catalog():
            if item.id == puzzle_id:
                puzzle = load_puzzle(item.path)
                return self._start_session(session_id, puzzle_id, puzzle)
        raise FileNotFoundError(f"unknown puzzle id: {puzzle_id!r}")

    def load_from_data(self, session_id: str, data: object, label: str = "custom") -> GameSession:
        puzzle = parse_puzzle(data)
        return self._start_session(session_id, label, puzzle)

    def _start_session(self, session_id: str, puzzle_id: str, puzzle: Puzzle) -> GameSession:
        check_puzzle_consistency(puzzle)
        # Engine and hint use separate judge instances so stats/calls never mix.
        engine = GameEngine(puzzle, self._judge_factory())
        hint_judge = self._judge_factory()
        game_session = GameSession(
            session_id=session_id,
            puzzle_id=puzzle_id,
            puzzle_name=puzzle.name,
            engine=engine,
            hint_judge=hint_judge,
        )
        with self._sessions_lock:
            self._sessions[session_id] = game_session
        return game_session
