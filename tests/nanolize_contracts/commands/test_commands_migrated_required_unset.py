"""Required parameters and the UNSET sentinel, taken over from
tests/test_arguments.py, tests/test_options.py and
tests/test_utils/test_sentinel.py. The sentinel is reached the way a user
reaches it: as the default of a parameter that was given none."""

import copy
import pickle

import pytest

import click

UNSET_MARK = "<the UNSET sentinel>"


def unset():
    return click.Option(["--unset-probe"]).default


@pytest.mark.parametrize(
    ("value", "expect_missing", "processed_value"),
    [
        # Unspecified type of the argument fallback to string, so everything is
        # processed the click.STRING type.
        ("", False, ""),
        ("  ", False, "  "),
        ("foo", False, "foo"),
        ("12", False, "12"),
        (12, False, "12"),
        (12.1, False, "12.1"),
        (list(), False, "[]"),
        (tuple(), False, "()"),
        (set(), False, "set()"),
        (frozenset(), False, "frozenset()"),
        (dict(), False, "{}"),
        # None is a value that is allowed to be processed by a required argument
        # because at this stage, the process_value method happens after the default is
        # applied.
        (None, False, None),
        # An UNSET required argument will raise MissingParameter.
        (UNSET_MARK, True, None),
    ],
)
def test_required_argument(value, expect_missing, processed_value):
    """Test how a required argument is processing the provided values."""
    if value == UNSET_MARK:
        value = unset()

    ctx = click.Context(click.Command(""))
    argument = click.Argument(["a"], required=True)

    if expect_missing:
        with pytest.raises(click.MissingParameter) as excinfo:
            argument.process_value(ctx, value)
        assert str(excinfo.value) == "Missing parameter: a"

    else:
        value = argument.process_value(ctx, value)
        assert value == processed_value


@pytest.mark.parametrize(
    ("value", "expect_missing", "processed_value"),
    [
        (UNSET_MARK, True, None),
        (None, False, None),
        # Default type of the argument is str, so everything is processed as strings.
        ("", False, ""),
        ("  ", False, "  "),
        ("foo", False, "foo"),
        ("12", False, "12"),
        (12, False, "12"),
        (12.1, False, "12.1"),
        (list(), False, "[]"),
        (tuple(), False, "()"),
        (set(), False, "set()"),
        (frozenset(), False, "frozenset()"),
        (dict(), False, "{}"),
    ],
)
def test_required_option(value, expect_missing, processed_value):
    if value == UNSET_MARK:
        value = unset()

    ctx = click.Context(click.Command(""))
    argument = click.Option(["-a"], required=True)

    if expect_missing:
        with pytest.raises(click.MissingParameter) as excinfo:
            argument.process_value(ctx, value)
        assert str(excinfo.value) == "Missing parameter: a"

    else:
        value = argument.process_value(ctx, value)
        assert value == processed_value


@pytest.mark.parametrize(
    "duplicate",
    (
        copy.copy,
        copy.deepcopy,
        lambda value: pickle.loads(pickle.dumps(value)),
    ),
    ids=("copy", "deepcopy", "pickle"),
)
def test_parameter_duplication(duplicate):
    """Every ``Parameter`` holds ``UNSET`` in ``default`` unless one is given."""
    sentinel = unset()
    option = click.Option(["--name"])
    assert option.default is sentinel

    duplicated = duplicate(option)
    assert duplicated.default is sentinel
    assert duplicated.name == "name"
