"""Flask application factory and JSON API for the Griductive Solver web GUI."""

from __future__ import annotations

from pathlib import Path
from secrets import token_hex
from typing import Any
from uuid import uuid4

from flask import Flask, jsonify, render_template, request, session
from werkzeug.exceptions import HTTPException

from deduction.core.errors import CoreError

from .judge import find_hint, find_next_forced
from .sessions import GameSession, JudgeFactory, SessionStore


def create_app(
    puzzle_dirs: tuple[Path, ...] | list[Path] | None = None,
    judge_factory: JudgeFactory | None = None,
    secret_key: str | None = None,
) -> Flask:
    """Create and configure the Flask web application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )
    app.config["SECRET_KEY"] = secret_key or token_hex(24)

    store = SessionStore(puzzle_dirs=puzzle_dirs, judge_factory=judge_factory)
    app.extensions["session_store"] = store

    def _session_id() -> str:
        header_sid = request.headers.get("X-Session-Id")
        if header_sid:
            return header_sid
        sid = session.get("sid")
        if not isinstance(sid, str) or not sid:
            sid = uuid4().hex
            session["sid"] = sid
        return sid

    def _current_game() -> GameSession:
        return store.get_or_create(_session_id())

    def _state_payload(game_session: GameSession) -> dict[str, Any]:
        return {
            "puzzle_id": game_session.puzzle_id,
            "puzzle_name": game_session.puzzle_name,
            "state": game_session.engine.public_state().to_dict(),
        }

    def _json_body() -> dict[str, Any]:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        return payload

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/puzzles")
    def list_puzzles():
        items = store.catalog()
        return jsonify(
            {
                "puzzles": [item.to_dict() for item in items],
                "default_id": items[0].id if items else None,
            }
        )

    @app.get("/api/game/state")
    def game_state():
        return jsonify(_state_payload(_current_game()))

    @app.post("/api/game/load")
    def load_game():
        body = _json_body()
        sid = _session_id()
        if "puzzle_data" in body:
            label = str(body.get("label") or "custom.json")
            game_session = store.load_from_data(sid, body["puzzle_data"], label=label)
        elif isinstance(body.get("puzzle_id"), str) and body["puzzle_id"]:
            game_session = store.load_by_id(sid, body["puzzle_id"])
        else:
            raise ValueError("provide either 'puzzle_id' or 'puzzle_data'")
        return jsonify(_state_payload(game_session))

    @app.post("/api/game/verdict")
    def submit_verdict():
        body = _json_body()
        cell = body.get("cell")
        status = body.get("status")
        game_session = _current_game()
        result = game_session.engine.submit_verdict(cell, status)  # type: ignore[arg-type]
        return jsonify(
            {
                "result": result.to_dict(),
                "puzzle_id": game_session.puzzle_id,
                "puzzle_name": game_session.puzzle_name,
                "state": game_session.engine.public_state().to_dict(),
            }
        )

    @app.post("/api/game/restart")
    def restart_game():
        game_session = _current_game()
        game_session.engine.restart()
        return jsonify(_state_payload(game_session))

    @app.post("/api/game/hint")
    def hint():
        game_session = _current_game()
        suggestion = find_hint(game_session.engine.public_state(), game_session.hint_judge)
        if suggestion is None:
            return jsonify(
                {
                    "found": False,
                    "reason": "No forced verdict is provable from the current public clues.",
                }
            )
        return jsonify(suggestion.to_dict())

    @app.post("/api/game/step")
    def step_solve():
        game_session = _current_game()
        forced = find_next_forced(game_session.engine.public_state(), game_session.hint_judge)
        if forced is None:
            return jsonify(
                {
                    "stepped": False,
                    "reason": "No forced verdict is provable from the current public clues.",
                    "state": game_session.engine.public_state().to_dict(),
                }
            )
        cell, status = forced
        result = game_session.engine.submit_verdict(cell, status)
        return jsonify(
            {
                "stepped": True,
                "cell": cell,
                "result": result.to_dict(),
                "state": game_session.engine.public_state().to_dict(),
            }
        )

    @app.errorhandler(CoreError)
    def handle_core_error(error: CoreError):
        return jsonify({"error": str(error), "error_type": type(error).__name__}), 400

    @app.errorhandler(ValueError)
    def handle_value_error(error: ValueError):
        return jsonify({"error": str(error), "error_type": "ValueError"}), 400

    @app.errorhandler(FileNotFoundError)
    def handle_not_found(error: FileNotFoundError):
        return jsonify({"error": str(error), "error_type": "FileNotFoundError"}), 404

    @app.errorhandler(NotImplementedError)
    def handle_not_implemented(error: NotImplementedError):
        return jsonify({"error": str(error), "error_type": "NotImplementedError"}), 501

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        if request.path.startswith("/api/"):
            return jsonify({"error": error.description, "error_type": error.name}), error.code
        return error

    return app
