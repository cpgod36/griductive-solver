"""Tests for the Flask web GUI, API routes, error handling, and information boundary."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from deduction.web import create_app

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def client():
    app = create_app(puzzle_dirs=[FIXTURES], secret_key="test-secret")
    app.config["TESTING"] = True
    return app.test_client()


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
    ):
        asset_res = client.get(asset)
        assert asset_res.status_code == 200, f"failed to load {asset}"


def test_puzzle_catalog_contains_no_solutions(client):
    res = client.get("/api/puzzles")
    assert res.status_code == 200
    data = res.get_json()
    assert data["default_id"] == "fixtures/sample_core_3x3.json"
    for item in data["puzzles"]:
        assert set(item.keys()) == {"id", "name", "size", "source"}


def test_initial_state_enforces_information_boundary(client):
    res = client.get("/api/game/state")
    assert res.status_code == 200
    payload = res.get_json()
    state = payload["state"]

    assert state["size"] == 3
    assert state["solved"] is False
    by_cell = {ch["cell"]: ch for ch in state["characters"]}

    # B3 is initially face-up in sample_core_3x3.json.
    assert by_cell["B3"]["status"] == "INNOCENT"
    assert by_cell["B3"]["clue"]["type"] == "EXACTLY"
    assert state["referenced"] == {"B3": ["A1", "A2"]}

    # Every other card must remain hidden with no leaked status or clue.
    for cell, ch in by_cell.items():
        if cell != "B3":
            assert ch["status"] is None
            assert ch["clue"] is None

    # Hidden clue strings from sample_core_3x3.json must not appear anywhere in response text.
    raw_text = res.get_data(as_text=True)
    assert "DIFFERENT" not in raw_text
    assert "NEIGHBORS" not in raw_text


def test_rejected_verdicts_distinguish_not_provable_and_contradicted(client):
    # A1 is forced INNOCENT by B3's clue, so calling CRIMINAL is CONTRADICTED.
    contradicted = client.post("/api/game/verdict", json={"cell": "A1", "status": "CRIMINAL"})
    assert contradicted.status_code == 200
    c_data = contradicted.get_json()
    assert c_data["result"]["outcome"] == "CONTRADICTED"
    assert c_data["result"]["card"] is None

    # C3 is not forced from B3 alone.
    unprovable = client.post("/api/game/verdict", json={"cell": "C3", "status": "CRIMINAL"})
    assert unprovable.status_code == 200
    u_data = unprovable.get_json()
    assert u_data["result"]["outcome"] == "NOT_PROVABLE"
    assert u_data["result"]["card"] is None

    # Neither rejection may leak A1 or C3.
    by_cell = {ch["cell"]: ch for ch in u_data["state"]["characters"]}
    assert by_cell["A1"]["status"] is None
    assert by_cell["C3"]["status"] is None


def test_accepted_verdict_hint_step_and_restart_flow(client):
    hint_res = client.post("/api/game/hint", json={})
    assert hint_res.status_code == 200
    hint_data = hint_res.get_json()
    assert hint_data["found"] is True
    assert hint_data["cell"] == "A1"
    assert hint_data["status"] == "INNOCENT"
    assert "B3" in hint_data["supporting_clues"]

    accept_res = client.post("/api/game/verdict", json={"cell": "A1", "status": "INNOCENT"})
    assert accept_res.status_code == 200
    accept_data = accept_res.get_json()
    assert accept_data["result"]["outcome"] == "ACCEPTED"
    assert accept_data["result"]["card"]["cell"] == "A1"
    assert "A1" in accept_data["state"]["referenced"]

    # Step through the remaining 7 cells without guessing.
    for _ in range(10):
        step_res = client.post("/api/game/step", json={})
        assert step_res.status_code == 200
        step_data = step_res.get_json()
        if step_data["state"]["solved"]:
            break
        assert step_data["stepped"] is True
    assert step_data["state"]["solved"] is True

    restart_res = client.post("/api/game/restart", json={})
    assert restart_res.status_code == 200
    restarted = restart_res.get_json()["state"]
    assert restarted["solved"] is False
    revealed = [ch["cell"] for ch in restarted["characters"] if ch["status"] is not None]
    assert revealed == ["B3"]


def test_core_errors_return_clean_json_without_stack_trace(client):
    bad_cell = client.post("/api/game/verdict", json={"cell": "Z9", "status": "CRIMINAL"})
    assert bad_cell.status_code == 400
    assert bad_cell.get_json()["error_type"] == "InvalidCellError"

    bad_verdict = client.post("/api/game/verdict", json={"cell": "A1", "status": "MAYBE"})
    assert bad_verdict.status_code == 400
    assert bad_verdict.get_json()["error_type"] == "InvalidVerdictError"

    bad_upload = client.post(
        "/api/game/load",
        json={"puzzle_data": {"name": "Broken", "size": 3}},
    )
    assert bad_upload.status_code == 400
    assert bad_upload.get_json()["error_type"] == "PuzzleFormatError"


def test_custom_puzzle_upload_loads_cleanly(client):
    sample = json.loads((FIXTURES / "sample_core_3x3.json").read_text(encoding="utf-8-sig"))
    sample["name"] = "Uploaded Custom 3x3"
    res = client.post("/api/game/load", json={"puzzle_data": sample, "label": "custom.json"})
    assert res.status_code == 200
    data = res.get_json()
    assert data["puzzle_name"] == "Uploaded Custom 3x3"
    assert data["state"]["size"] == 3
