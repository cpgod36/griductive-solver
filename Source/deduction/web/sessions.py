"""Server-side puzzle catalog and per-session ``GameEngine`` store."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Callable
from uuid import uuid4

from deduction.core import GameEngine, Puzzle, VerdictJudge, load_puzzle, parse_puzzle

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


def default_puzzle_dirs() -> tuple[Path, ...]:
    """Return puzzle search directories ordered from official puzzles to fixtures."""
    source_root = Path(__file__).resolve().parents[2]
    return (
        source_root / "puzzles",
        source_root / "tests" / "fixtures",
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

    # Prefer core-compatible puzzles first so the initial load works out of the box.
    entries.sort(key=lambda item: (0 if item.source == "puzzles" else 1, "core" not in item.id, item.id))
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

    def catalog(self) -> list[PuzzleSummary]:
        return discover_puzzles(self._puzzle_dirs)

    def default_puzzle_id(self) -> str | None:
        items = self.catalog()
        return items[0].id if items else None

    def get_or_create(self, session_id: str | None) -> GameSession:
        if session_id and session_id in self._sessions:
            return self._sessions[session_id]

        sid = session_id or uuid4().hex
        default_id = self.default_puzzle_id()
        if default_id is None:
            raise FileNotFoundError("no puzzle files found in puzzles/ or tests/fixtures/")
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
        self._sessions[session_id] = game_session
        return game_session
