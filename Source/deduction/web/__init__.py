"""Flask web interface for Griductive Solver. Owns UI and HTTP API only."""

from .app import create_app

__all__ = ["create_app"]
