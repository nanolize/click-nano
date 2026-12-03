"""Joining the names of an option for the first column of a help page."""

import pytest

import click


def help_record(*args, **kwargs):
    ctx = click.Context(click.Command("cli"))
    return click.Option(*args, **kwargs).get_help_record(ctx)


@pytest.mark.parametrize(
    ("decls", "expected"),
    [
        pytest.param(["--verbose"], "--verbose", id="single-name"),
        # Names with a shorter prefix come first, whatever order they are
        # declared in.
        pytest.param(["--verbose", "-v"], "-v, --verbose", id="long-declared-first"),
        pytest.param(["-v", "--verbose"], "-v, --verbose", id="short-declared-first"),
        # Names with prefixes of one length keep their declared order.
        pytest.param(
            ["--zeta", "-z", "--alpha", "-a"],
            "-z, -a, --zeta, --alpha",
            id="declared-order-within-a-prefix-length",
        ),
        pytest.param(["--long", "+p", "-s"], "+p, -s, --long", id="plus-prefix"),
        pytest.param(["-f", "--force", "/F"], "-f, /F, --force", id="slash-prefix"),
    ],
)
def test_names_of_a_flag_are_joined_by_comma_sorted_by_prefix_length(decls, expected):
    assert help_record(decls, is_flag=True) == (expected, "")


def test_metavar_follows_the_joined_names():
    assert help_record(["--name", "-n"], help="Name.") == ("-n, --name TEXT", "Name.")


def test_secondary_names_are_joined_the_same_way():
    assert help_record(["--shout/--no-shout", "-s/-S"], help="Shout.") == (
        "-s, --shout / -S, --no-shout",
        "Shout.",
    )


def test_slash_prefixed_names_are_separated_by_semicolon():
    # A name with the prefix "/" makes "/" ambiguous between the two groups.
    assert help_record(["/debug;/no-debug"], help="Debug.") == (
        "/debug; /no-debug",
        "Debug.",
    )
    assert help_record(["+w/-w"], help="W.") == ("+w / -w", "W.")


def test_joined_names_fill_the_first_column_of_a_definition_list():
    ctx = click.Context(click.Command("cli"))
    options = [
        click.Option(["--verbose", "-v"], is_flag=True, help="Say more."),
        click.Option(["--shout/--no-shout", "-s/-S"], help="Shout or not."),
        click.Option(["/debug;/no-debug"], help="Debug mode."),
    ]
    f = click.HelpFormatter(width=60)
    f.write_dl([option.get_help_record(ctx) for option in options])
    assert f.getvalue() == (
        "-v, --verbose                 Say more.\n"
        "-s, --shout / -S, --no-shout  Shout or not.\n"
        "/debug; /no-debug             Debug mode.\n"
    )
