"""The `regops` command (SPEC-011): a Typer application with one module per command, as Laravel's
`app/Console/Commands`. A command parses and checks its options, then calls a plain function in the pipeline, the
agent or the services; the heavy modules are imported only when their command runs.

Usage errors print plain text to stderr and exit with code 2 (Click's own, or `cases.fail`)."""

from __future__ import annotations

import typer

from . import agent, demo, evaluate, investigate, openapi, serve

cli = typer.Typer(
    name="regops",
    help="RegOps AI: did company X correct metric Y for period Z, as known on a date?",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode=None,  # plain Click help and errors: nothing wrapped in panels, easy to grep
    pretty_exceptions_enable=False,  # plain tracebacks: Rich ones can print local values such as settings
)
# Each command's help is its function's docstring.
cli.command()(investigate.investigate)
cli.command()(evaluate.evaluate)
cli.command()(agent.agent)
cli.command()(serve.serve)
cli.command()(openapi.openapi)
cli.command(context_settings={"allow_extra_args": True, "ignore_unknown_options": True})(serve.worker)
cli.add_typer(demo.demo, name="demo")


def main() -> None:
    cli()
