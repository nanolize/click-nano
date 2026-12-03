"""An option's spec, the prefixes a parser collects and the line endings of a
completion script, taken over from tests/test_options.py, tests/test_parser.py
and tests/test_shell_completion.py without the private names they used."""

import contextlib
import io

import pytest

import click
from click.core import Command
from click.core import Group
from click.shell_completion import shell_complete


@pytest.mark.parametrize(
    ("param_decls", "expected_spec", "expected_name"),
    [
        (["-t", "--times"], "--times", "times"),
        (["--times", "-t"], "--times", "times"),
        (["-t"], "-t", "t"),
        (["-t", "--times", "--repeat"], "--times", "times"),
        (["--color/--no-color"], "--color", "color"),
        (["/debug;/no-debug"], "/debug", "debug"),
    ],
)
def test_spec(param_decls, expected_spec, expected_name):
    """The spec is the declaration the name was derived from, so the longest
    prefix wins over declaration order.
    """
    opt = click.Option(param_decls)
    assert opt.spec == expected_spec
    assert opt.name == expected_name
    # The spec without its prefix, normalized, is the name.
    assert opt.spec.lstrip("-/").replace("-", "_").lower() == opt.name


def test_parser_collects_prefixes():
    """The prefixes of the options added to a command's parser are the ones
    the context knows after parsing, beside the default ``-`` and ``--``."""
    cmd = click.Command(
        "test",
        params=[click.Option("+p", is_flag=True), click.Option("!e", is_flag=True)],
    )
    ctx = click.Context(cmd)
    assert getattr(ctx, "_opt_prefixes") == set()  # noqa: B009

    assert cmd.parse_args(ctx, []) == []
    assert getattr(ctx, "_opt_prefixes") == {"-", "--", "+", "!"}  # noqa: B009


def test_source_uses_lf_line_endings():
    stdout = io.BytesIO()
    stream = io.TextIOWrapper(stdout, encoding="utf-8", newline="\r\n")

    cli = Group("cli", commands=[Command("a"), Command("b")])

    with contextlib.redirect_stdout(stream):
        assert shell_complete(cli, {}, "cli", "_CLI_COMPLETE", "zsh_source") == 0

    stream.flush()
    output = stdout.getvalue()
    assert b"\r\n" not in output
    assert b"\n" in output
