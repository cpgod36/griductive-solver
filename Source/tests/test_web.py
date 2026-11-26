"""Tests for the Flask web GUI, API routes, error handling, and information boundary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import main as web_main
from deduction.core import Classification, Status
from deduction.web import create_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def app():
    application = create_app(puzzle_dirs=[FIXTURES], secret_key="test-secret")
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def test_main_module_configures_flask_server(monkeypatch):
    captured: dict[str, object] = {}

    class DummyApp:
        def run(self, host: str, port: int, debug: bool) -> None:
            captured["host"] = host
            captured["port"] = port
            captured["debug"] = debug

    monkeypatch.setattr(web_main, "create_app", lambda: DummyApp())
    monkeypatch.setattr("sys.argv", ["main.py", "--host", "0.0.0.0", "--port", "5050", "--debug"])

    web_main.main()
    assert captured == {"host": "0.0.0.0", "port": 5050, "debug": True}


def test_index_and_static_assets_serve_without_secrets(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Griductive Solver" in html
    assert "CRIMINAL" not in html

    for asset in (
        "/static/css/theme.css",
        "/static/css/cards.css",
        "/static/js/portraits.js",
        "/static/js/clue_renderer.js",
        "/static/js/app.js",
        "/static/assets/icons/occupations.svg",
        "/static/assets/portraits/layers/body/body_apron.svg",
        "/static/assets/portraits/layers/face/face_male.svg",
        "/static/assets/portraits/layers/face/face_female.svg",
        "/static/assets/portraits/layers/beard/beard_mustache.svg",
        "/static/assets/portraits/layers/hair/hair_f_bun.svg",
        "/static/assets/portraits/layers/headgear/head_chef_hat.svg",
        "/static/assets/portraits/layers/tool/tool_culinary.svg",
    ):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200, f"failed to load {asset}"


def test_puzzle_catalog_contains_no_solutions(client):
    res = client.get("/api/puzzles")
    assert res.status_code == 200
    data = res.get_json()
    assert data["default_id"] == "fixtures/sample_3x3.json"
    ids = [item["id"] for item in data["puzzles"]]
    assert "fixtures/sample_3x3.json" in ids
    assert "fixtures/sample_core_3x3.json" in ids
    for item in data["puzzles"]:
        assert set(item.keys()) == {"id", "name", "size", "source"}


def test_default_app_lists_every_official_puzzle_and_no_test_fixture():
    default_app = create_app(secret_key="test-secret")
    default_app.config["TESTING"] = True
    test_client = default_app.test_client()

    catalog = test_client.get("/api/puzzles").get_json()
    ids = [item["id"] for item in catalog["puzzles"]]
    official = sorted(f"puzzles/{p.name}" for p in (Path(__file__).parent.parent / "puzzles").glob("*.json"))
    assert catalog["default_id"].startswith("puzzles/")
    assert sorted(ids) == official
    assert not any(item_id.startswith("fixtures/") for item_id in ids)

    loaded = test_client.post("/api/game/load", json={"puzzle_id": "puzzles/puzzle_5x5_01.json"})
    assert loaded.status_code == 200
    assert loaded.get_json()["state"]["size"] == 5


def test_initial_state_enforces_information_boundary_on_sample_3x3(client):
    res = client.get("/api/game/state")
    assert res.status_code == 200
    payload = res.get_json()
    state = payload["state"]

    assert payload["puzzle_id"] == "fixtures/sample_3x3.json"
    assert state["size"] == 3
    assert state["solved"] is False
    assert len(state["characters"]) == 9
    by_cell = {ch["cell"]: ch for ch in state["characters"]}

    # Every character always carries public identity fields (cell, name, occupation).
    for ch in state["characters"]:
        assert ch["cell"]
        assert ch["name"]
        assert ch["occupation"]

    # Only B2 is initially face-up in sample_3x3.json.
    assert by_cell["B2"]["status"] == "INNOCENT"
    assert by_cell["B2"]["clue"] == {
        "type": "EXACTLY",
        "k": 0,
        "region": {"type": "CELLS", "cells": ["A1", "C1"]},
    }
    assert state["referenced"] == {"B2": ["A1", "C1"]}

    # Every other card must remain face-down with no leaked status or clue.
    for cell, ch in by_cell.items():
        if cell != "B2":
            assert ch["status"] is None
            assert ch["clue"] is None

    # Hidden clue types from sample_3x3.json must not appear anywhere in response text.
    raw_text = res.get_data(as_text=True)
    for hidden_type in ("PARITY", "COMPARE", "DIFFERENT", "AT_LEAST", "AT_MOST", "FACT", "SAME"):
        assert hidden_type not in raw_text


def test_rejected_verdicts_distinguish_not_provable_and_contradicted(client):
    # A1 is forced INNOCENT by B2's clue in sample_3x3.json, so CRIMINAL is CONTRADICTED.
    contradicted = client.post("/api/game/verdict", json={"cell": "A1", "status": "CRIMINAL"})
    assert contradicted.status_code == 200
    c_data = contradicted.get_json()
    assert c_data["result"] == {"outcome": "CONTRADICTED", "card": None}

    # C3 is not forced from B2 alone.
    unprovable = client.post("/api/game/verdict", json={"cell": "C3", "status": "CRIMINAL"})
    assert unprovable.status_code == 200
    u_data = unprovable.get_json()
    assert u_data["result"] == {"outcome": "NOT_PROVABLE", "card": None}

    # Neither rejection may leak A1 or C3.
    by_cell = {ch["cell"]: ch for ch in u_data["state"]["characters"]}
    assert by_cell["A1"]["status"] is None
    assert by_cell["C3"]["status"] is None


def test_accepted_verdict_hint_step_and_restart_flow_on_sample_3x3(client):
    hint_res = client.post("/api/game/hint", json={})
    assert hint_res.status_code == 200
    hint_data = hint_res.get_json()
    assert hint_data == {
        "found": True,
        "cell": "A1",
        "status": "INNOCENT",
        "supporting_clues": ["B2"],
    }

    accept_res = client.post("/api/game/verdict", json={"cell": "A1", "status": "INNOCENT"})
    assert accept_res.status_code == 200
    accept_data = accept_res.get_json()
    assert accept_data["result"]["outcome"] == "ACCEPTED"
    assert accept_data["result"]["card"]["cell"] == "A1"
    assert accept_data["result"]["card"]["status"] == "INNOCENT"
    assert "A1" in accept_data["state"]["referenced"]

    # Step through the remaining 7 cells of sample_3x3.json (including PARITY & COMPARE) without guessing.
    for _ in range(10):
        step_res = client.post("/api/game/step", json={})
        assert step_res.status_code == 200
        step_data = step_res.get_json()
        assert step_data["stepped"] is True
        assert step_data["result"]["outcome"] == "ACCEPTED"
        if step_data["state"]["solved"]:
            break
    assert step_data["state"]["solved"] is True

    restart_res = client.post("/api/game/restart", json={})
    assert restart_res.status_code == 200
    restarted = restart_res.get_json()["state"]
    assert restarted["solved"] is False
    revealed = [ch["cell"] for ch in restarted["characters"] if ch["status"] is not None]
    assert revealed == ["B2"]


def test_each_session_keeps_isolated_game_engine(app):
    client_a = app.test_client()
    client_b = app.test_client()

    state_a = client_a.get("/api/game/state").get_json()["state"]
    state_b = client_b.get("/api/game/state").get_json()["state"]
    assert state_a == state_b

    # Mutate session A only.
    res_a = client_a.post("/api/game/verdict", json={"cell": "A1", "status": "INNOCENT"})
    assert res_a.status_code == 200
    assert res_a.get_json()["result"]["outcome"] == "ACCEPTED"

    # Session B must still have A1 face-down.
    after_b = client_b.get("/api/game/state").get_json()["state"]
    by_cell_b = {ch["cell"]: ch for ch in after_b["characters"]}
    assert by_cell_b["A1"]["status"] is None

    # Switching puzzle via X-Session-Id header must also stay isolated per session.
    loaded_c = client_b.post(
        "/api/game/load",
        headers={"X-Session-Id": "session-c"},
        json={"puzzle_id": "fixtures/sample_core_3x3.json"},
    )
    assert loaded_c.status_code == 200
    assert loaded_c.get_json()["puzzle_id"] == "fixtures/sample_core_3x3.json"
    still_b = client_b.get("/api/game/state").get_json()
    assert still_b["puzzle_id"] == "fixtures/sample_3x3.json"


def test_core_errors_return_clean_json_without_stack_trace(client):
    bad_cell = client.post("/api/game/verdict", json={"cell": "Z9", "status": "CRIMINAL"})
    assert bad_cell.status_code == 400
    assert bad_cell.get_json()["error_type"] == "InvalidCellError"
    assert "Traceback" not in bad_cell.get_data(as_text=True)

    bad_verdict = client.post("/api/game/verdict", json={"cell": "A1", "status": "MAYBE"})
    assert bad_verdict.status_code == 400
    assert bad_verdict.get_json()["error_type"] == "InvalidVerdictError"
    assert "Traceback" not in bad_verdict.get_data(as_text=True)

    bad_upload = client.post(
        "/api/game/load",
        json={"puzzle_data": {"name": "Broken", "size": 3}},
    )
    assert bad_upload.status_code == 400
    assert bad_upload.get_json()["error_type"] == "PuzzleFormatError"
    assert "Traceback" not in bad_upload.get_data(as_text=True)

    missing_route = client.get("/api/game/does-not-exist")
    assert missing_route.status_code == 404
    assert missing_route.is_json
    assert "Traceback" not in missing_route.get_data(as_text=True)


def test_puzzle_integrity_error_is_caught_without_stack_trace():
    class WrongJudge:
        def classify(self, state, cell):
            # A1 is INNOCENT in sample_3x3.json; claiming CRIMINAL triggers PuzzleIntegrityError.
            return Classification.CRIMINAL

    broken_app = create_app(
        puzzle_dirs=[FIXTURES],
        judge_factory=WrongJudge,
        secret_key="test-secret",
    )
    broken_app.config["TESTING"] = True
    broken_client = broken_app.test_client()

    res = broken_client.post(
        "/api/game/verdict",
        json={"cell": "A1", "status": Status.CRIMINAL.value},
    )
    assert res.status_code == 400
    data = res.get_json()
    assert data["error_type"] == "PuzzleIntegrityError"
    assert "Traceback" not in res.get_data(as_text=True)


def test_custom_puzzle_upload_loads_cleanly(client):
    sample = json.loads((FIXTURES / "sample_core_3x3.json").read_text(encoding="utf-8-sig"))
    sample["name"] = "Uploaded Custom 3x3"
    res = client.post("/api/game/load", json={"puzzle_data": sample, "label": "custom.json"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["puzzle_name"] == "Uploaded Custom 3x3"
    assert data["state"]["size"] == 3


def test_session_header_is_ignored_outside_testing():
    production_app = create_app(puzzle_dirs=[FIXTURES], secret_key="test-secret")
    assert not production_app.testing
    owner = production_app.test_client()
    owner.post("/api/game/load", json={"puzzle_id": "fixtures/sample_3x3.json"})

    production_app.test_client().get("/api/game/state", headers={"X-Session-Id": "victim"})

    # Outside testing the header neither selects nor creates a session under that name.
    assert "victim" not in production_app.extensions["session_store"]._sessions


def test_upload_with_oversized_total_cnf_is_rejected(client):
    cells = [f"{column}{row}" for row in range(1, 6) for column in "ABCDE"]
    criminals = set(cells[:4])
    characters = [
        {
            "cell": cell,
            "name": f"Name{index:02d}",
            "occupation": "Clerk",
            "status": "CRIMINAL" if cell in criminals else "INNOCENT",
            "clue": {"type": "EXACTLY", "k": 4, "region": {"type": "CELLS", "cells": cells}},
        }
        for index, cell in enumerate(cells)
    ]
    data = {"name": "Heavy", "size": 5, "initial": ["A1"], "characters": characters}
    res = client.post("/api/game/load", json={"puzzle_data": data})
    assert res.status_code == 400
    assert "CNF clauses in total" in res.get_json()["error"]
