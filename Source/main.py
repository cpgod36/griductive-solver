"""Application entry point for the Griductive Solver web interface."""

from __future__ import annotations

import argparse

from deduction.web import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Griductive Solver web GUI.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5000, help="Port number to listen on (default: 5000)")
    parser.add_argument("--debug", action="store_true", help="Enable Flask debug reloader")
    args = parser.parse_args()

    app = create_app()
    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
