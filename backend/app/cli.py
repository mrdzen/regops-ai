"""The `regops` command (SPEC-005): one entry point with a subcommand per tool.

Each subcommand hands its remaining arguments unchanged to that tool's own `main`, so every flag works as before.
Modules are imported only when their subcommand runs."""

import sys
from collections.abc import Callable


def _investigate(argv: list[str]) -> None:
    from .pipeline.investigate import main

    main(argv)


def _evaluate(argv: list[str]) -> None:
    from .pipeline.evaluate import main

    main(argv)


def _agent(argv: list[str]) -> None:
    from .agent.run import main

    main(argv)


def _serve(argv: list[str]) -> None:
    import argparse

    import uvicorn

    ap = argparse.ArgumentParser(prog="regops serve")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--reload", action="store_true", help="restart on code changes (development)")
    a = ap.parse_args(argv)
    uvicorn.run("app.api.main:create_app", factory=True, host=a.host, port=a.port, reload=a.reload)


COMMANDS: dict[str, tuple[Callable[[list[str]], None], str]] = {
    "investigate": (_investigate, "strategy A: the deterministic pipeline (offline replay or live SEC)"),
    "evaluate": (_evaluate, "score results against golden answers (the only reader of golden files)"),
    "agent": (_agent, "strategy C: the LangGraph agent"),
    "serve": (_serve, "the HTTP API (uvicorn)"),
}


def usage() -> str:
    width = max(map(len, COMMANDS))
    rows = "\n".join(f"  {name:<{width}}  {text}" for name, (_, text) in COMMANDS.items())
    return f"usage: regops <command> [options]\n\ncommands:\n{rows}\n\n'regops <command> --help' shows its options."


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help"):
        print(usage())
        return
    if args[0] not in COMMANDS:
        print(f"regops: unknown command {args[0]!r}\n\n{usage()}", file=sys.stderr)
        raise SystemExit(2)
    COMMANDS[args[0]][0](args[1:])


if __name__ == "__main__":
    main()
