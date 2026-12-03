"""Tests taken over from the original suite: defaults, flags and the unset default.

The unset default is read from a parameter that was given no default.
"""
import enum
import re
import sys

import pytest

import click
from click import UNPROCESSED
from click.testing import CliRunner

UNSET = click.Option(["--unset-probe"]).default

ENV_NAMES_ARE_CASE_INSENSITIVE = sys.platform == "win32"


@pytest.fixture
def runner():
    return CliRunner()


def object_repr_pattern(cls):
    return re.compile(
        rf"<{re.escape(cls.__module__)}\.{cls.__name__} object at 0x[0-9A-Fa-f]+>"
    )


@pytest.mark.parametrize(
    ("env", "expect"),
    [
        pytest.param({"ArG": "foo"}, "'foo'", id="exact"),
        pytest.param({"ARG": "foo"}, "None", id="upper"),
        pytest.param({"arg": "foo"}, "None", id="lower"),
    ],
)
def test_argument_explicit_envvar_case_sensitivity(runner, env, expect):
    """An argument matches its named envvar exactly, like an option does.

    And loses the distinction on Windows, like an option does.
    """

    @click.command()
    @click.argument("arg", envvar="ArG", required=False)
    def cmd(arg):
        click.echo(repr(arg))

    result = runner.invoke(cmd, [], env=env)
    assert not result.exception
    if ENV_NAMES_ARE_CASE_INSENSITIVE:
        expect = "'foo'"
    assert result.output == f"{expect}\n"


@pytest.mark.parametrize(
    ("default", "message"),
    [
        # Non-iterables defaults.
        ["Yo", "Error: Invalid value for '[A]...': Value must be an iterable."],
        ["", "Error: Invalid value for '[A]...': Value must be an iterable."],
        [True, "Error: Invalid value for '[A]...': Value must be an iterable."],
        [False, "Error: Invalid value for '[A]...': Value must be an iterable."],
        [12, "Error: Invalid value for '[A]...': Value must be an iterable."],
        [7.9, "Error: Invalid value for '[A]...': Value must be an iterable."],
        # Generator default.
        [(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
        # Unset default.
        [UNSET, "Error: Missing argument 'A...'."],
        # Tuples defaults with wrong length.
        [
            tuple(),
            "Error: Invalid value for '[A]...': Takes 2 values but 0 were given.",
        ],
        [(1,), "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."],
        [
            (1, 2, 3),
            "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
        ],
        # Lists defaults with wrong length.
        [list(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
        [[1], "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."],
        [
            [1, 2, 3],
            "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
        ],
        # Sets defaults with wrong length.
        [set(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
        [
            set([1]),
            "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
        ],
        [
            set([1, 2, 3]),
            "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
        ],
        # Frozensets defaults with wrong length.
        [
            frozenset(),
            "Error: Invalid value for '[A]...': Takes 2 values but 0 were given.",
        ],
        [
            frozenset([1]),
            "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
        ],
        [
            frozenset([1, 2, 3]),
            "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
        ],
        # Dictionaries defaults with wrong length.
        [dict(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
        [
            {1: "a"},
            "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
        ],
        [
            {1: "a", 2: "b", 3: "c"},
            "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
        ],
    ],
)
def test_bad_defaults_for_nargs(runner, default, message):
    """Some defaults are not valid when nargs is set."""

    @click.command()
    @click.argument("a", nargs=2, type=int, default=default)
    def cmd(a):
        click.echo(repr(a))

    result = runner.invoke(cmd, [])
    assert message in result.stderr


@pytest.mark.parametrize(
    ("argument_kwargs", "pass_argv"),
    (
        # there is a large potential parameter space to explore here
        # this is just a very small sample of it
        ({}, ["myvalue"]),
        ({"nargs": -1}, []),
        ({"nargs": -1}, ["myvalue"]),
        ({"default": None}, ["myvalue"]),
        ({"required": False}, []),
        ({"required": False}, ["myvalue"]),
    ),
)
def test_argument_custom_class_can_override_type_cast_value_and_never_sees_unset(
    runner, argument_kwargs, pass_argv
):
    """
    Test that overriding type_cast_value is supported

    In particular, the argument is never passed an UNSET sentinel value.
    """

    class CustomArgument(click.Argument):
        def type_cast_value(self, ctx, value):
            assert value is not UNSET
            return value

    @click.command()
    @click.argument("myarg", **argument_kwargs, cls=CustomArgument)
    def cmd(myarg):
        click.echo("ok")

    result = runner.invoke(cmd, pass_argv)
    assert not result.exception
    assert result.exit_code == 0


@pytest.mark.parametrize(
    ("args", "default", "expect"),
    [
        (["--on"], True, True),
        (["--on"], False, True),
        (["--on"], None, True),
        (["--on"], UNSET, True),
        (["--off"], True, False),
        (["--off"], False, False),
        (["--off"], None, False),
        (["--off"], UNSET, False),
        ([], True, True),
        ([], False, False),
        ([], None, None),
        ([], UNSET, False),
    ],
)
def test_boolean_switch(runner, args, default, expect):
    @click.command()
    @click.option("--on/--off", default=default)
    def cli(on):
        return on

    result = runner.invoke(cli, args, standalone_mode=False)
    assert result.return_value is expect


@pytest.mark.parametrize(
    ("default", "args", "expected"),
    # These test cases are similar to the ones in
    # tests/test_options.py::test_default_dual_option_callback, so keep them in sync.
    (
        # Each option is returning its own flag_value, whatever the default is.
        (True, ["--upper"], "upper"),
        (True, ["--lower"], "lower"),
        (False, ["--upper"], "upper"),
        (False, ["--lower"], "lower"),
        (None, ["--upper"], "upper"),
        (None, ["--lower"], "lower"),
        (UNSET, ["--upper"], "upper"),
        (UNSET, ["--lower"], "lower"),
        # Check that the last option wins when both are specified.
        (True, ["--upper", "--lower"], "lower"),
        (True, ["--lower", "--upper"], "upper"),
        # Check that the default is returned as-is when no option is specified.
        ("upper", [], "upper"),
        ("lower", [], "lower"),
        ("uPPer", [], "uPPer"),
        ("lOwEr", [], "lOwEr"),
        (" ᕕ( ᐛ )ᕗ ", [], " ᕕ( ᐛ )ᕗ "),
        (None, [], None),
        # Default is normalized to None if it is UNSET.
        (UNSET, [], None),
        # Special case: if default=True and flag_value is set, the value returned is the
        # flag_value, not the True Python value itself.
        (True, [], "upper"),
        # Non-string defaults are process as strings by the default Parameter's type.
        (False, [], "False"),
        (42, [], "42"),
        (12.3, [], "12.3"),
    ),
)
def test_flag_value_dual_options(runner, default, args, expected):
    """Check how default is processed when options compete for the same variable name.

    .. hint::
        Similar to ``test_options.py::test_default_dual_option_callback``.

        ``test_defaults.py::test_shared_param_prefers_first_default``
        is a smoke-test complement that exercises both default placements.
    """

    @click.command()
    @click.option("--upper", "case", flag_value="upper", default=default)
    @click.option("--lower", "case", flag_value="lower")
    def cli(case):
        click.echo(repr(case), nl=False)

    result = runner.invoke(cli, args)
    assert result.output == repr(expected)


def test_unset_in_default_map(runner):
    """An ``UNSET`` value in ``default_map`` should be treated as if the key is absent,
    and so fallback to the parameter's own default.
    """

    @click.command(
        context_settings={"default_map": {"port": UNSET}},
    )
    @click.option("--port", default=8000)
    def cli(port):
        click.echo(f"port={port}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output.strip() == "port=8000"


@pytest.mark.parametrize(
    ("multiple", "nargs", "default", "expected"),
    [
        # If multiple values are allowed, defaults should be iterable.
        (True, 1, [], ()),
        (True, 1, (), ()),
        (True, 1, tuple(), ()),
        (True, 1, set(), ()),
        (True, 1, frozenset(), ()),
        (True, 1, {}, ()),
        # Special values.
        (True, 1, None, ()),
        (True, 1, UNSET, ()),
        # Number of values are kept as-is in the default.
        (True, 1, [1], (1,)),
        (True, 1, [1, 2], (1, 2)),
        (True, 1, [1, 2, 3], (1, 2, 3)),
        (True, 1, [1.1, 2.2], (1.1, 2.2)),
        (True, 1, ["1", "2"], ("1", "2")),
        (True, 1, [None, None], (None, None)),
        # Contrary to list or tuples, native Python types not supported by Click are not
        # recognized and are converted to the default format: tuple of strings.
        (True, 1, {1, 2}, ("1", "2")),
        (True, 1, frozenset([1, 2]), ("1", "2")),
        (True, 1, {1: "a", 2: "b"}, ("1", "2")),
        # Multiple values with nargs > 1.
        (True, 2, [], ()),
        (True, 2, (), ()),
        (True, 2, tuple(), ()),
        (True, 2, set(), ()),
        (True, 2, frozenset(), ()),
        (True, 2, {}, ()),
        (True, 2, None, ()),
        (True, 2, UNSET, ()),
        (True, 2, [[1, 2]], ((1, 2),)),
        (True, 2, [[1, 2], [3, 4]], ((1, 2), (3, 4))),
        (True, 2, [[1, 2], [3, 4], [5, 6]], ((1, 2), (3, 4), (5, 6))),
        (True, 2, [[1.1, 2.2], [3.3, 4.4]], ((1.1, 2.2), (3.3, 4.4))),
        (True, 2, [["1", "2"], ["3", "4"]], (("1", "2"), ("3", "4"))),
        (True, 2, [[None, None], [None, None]], ((None, None), (None, None))),
        (True, 2, [[1, 2.2], ["3", None]], ((1, 2.2), (3, None))),
        (True, 2, [[1, 2.2], None], ((1, 2.2), None)),
        # Default of the right length works for non-multiples.
        (False, 2, [1, 2], (1, 2)),
    ],
)
def test_good_defaults_for_multiple(runner, multiple, nargs, default, expected):
    """Comprehensive check of default-value processing for options with
    ``multiple=True`` and/or ``nargs > 1``.

    .. hint::
        An argument-specific equivalent is in
        ``test_arguments.py::test_good_defaults_for_nargs``.

        Smoke tests are in ``test_defaults.py``:
        ``test_multiple_defaults`` (explicit ``type=FLOAT``)
        and ``test_nargs_plus_multiple`` (``nargs=2``).
    """

    @click.command()
    @click.option("-a", multiple=multiple, nargs=nargs, default=default)
    def cmd(a):
        click.echo(repr(a), nl=False)

    result = runner.invoke(cmd)
    assert result.output == repr(expected)


@pytest.mark.parametrize(
    ("param_decl", "option_kwargs", "pass_argv"),
    (
        # there is a large potential parameter space to explore here
        # this is just a very small sample of it
        ("--opt", {}, []),
        ("--opt", {"multiple": True}, []),
        ("--opt", {"is_flag": True}, []),
        ("--opt/--no-opt", {"is_flag": True, "default": None}, []),
        ("--req", {"is_flag": True, "required": True}, ["--req"]),
    ),
)
def test_option_custom_class_can_override_type_cast_value_and_never_sees_unset(
    runner, param_decl, option_kwargs, pass_argv
):
    """
    Test that overriding type_cast_value is supported

    In particular, the option is never passed an UNSET sentinel value.
    """

    class CustomOption(click.Option):
        def type_cast_value(self, ctx, value):
            assert value is not UNSET
            return value

    @click.command()
    @click.option("myparam", param_decl, **option_kwargs, cls=CustomOption)
    def cmd(myparam):
        click.echo("ok")

    result = runner.invoke(cmd, pass_argv)
    assert not result.exception
    assert result.exit_code == 0


@pytest.mark.parametrize(
    ("default", "args", "expected"),
    # These test cases are similar to the ones in
    # tests/test_basic.py::test_flag_value_dual_options, so keep them in sync.
    (
        # Each option is returning its own flag_value, whatever the default is.
        (True, ["--js"], "js"),
        (True, ["--xml"], "xml"),
        (False, ["--js"], "js"),
        (False, ["--xml"], "xml"),
        (None, ["--js"], "js"),
        (None, ["--xml"], "xml"),
        (UNSET, ["--js"], "js"),
        (UNSET, ["--xml"], "xml"),
        # Check that the last option wins when both are specified.
        (True, ["--js", "--xml"], "xml"),
        (True, ["--xml", "--js"], "js"),
        # Check that the default is returned as-is when no option is specified.
        ("js", [], "js"),
        ("xml", [], "xml"),
        ("jS", [], "jS"),
        ("xMl", [], "xMl"),
        (" ᕕ( ᐛ )ᕗ ", [], " ᕕ( ᐛ )ᕗ "),
        (None, [], None),
        # Special case: UNSET is not provided as-is to the callback, but normalized to
        # None.
        (UNSET, [], None),
        # Special case: if default=True and flag_value is set, the value returned is the
        # flag_value, not the True Python value itself.
        (True, [], "js"),
        # Non-string defaults are process as strings by the default Parameter's type.
        (False, [], "False"),
        (42, [], "42"),
        (12.3, [], "12.3"),
    ),
)
def test_default_dual_option_callback(runner, default, args, expected):
    """Check how default is processed by the callback when options compete for the same
    variable name.

    .. hint::
        Similar to ``test_basic.py::test_flag_value_dual_options``.

        ``test_defaults.py::test_shared_param_prefers_first_default``
        is a smoke-test complement that exercises both default placements.
    """

    def my_func(ctx, param, value):
        # Print the value received by the callback as-is, so we can check for it.
        return f"Callback value: {value!r}"

    @click.command()
    @click.option("--js", "fmt", flag_value="js", callback=my_func, default=default)
    @click.option("--xml", "fmt", flag_value="xml", callback=my_func)
    def main(fmt):
        click.secho(fmt, nl=False)

    result = runner.invoke(main, args)
    assert result.output == f"Callback value: {expected!r}"
    assert result.exit_code == 0


class EngineType(enum.Enum):
    OSS = enum.auto()
    PRO = enum.auto()
    MAX = enum.auto()


class Class1:
    pass


class Class2:
    pass


@pytest.mark.parametrize(
    ("opt1_params", "opt2_params", "args", "expected"),
    [
        # Dual options sharing the same variable name, are not competitive, and the
        # flag value is returned as-is. Especially when the type is force to be
        # unprocessed.
        (
            {"flag_value": EngineType.OSS, "type": UNPROCESSED},
            {"flag_value": EngineType.PRO, "type": UNPROCESSED},
            [],
            None,
        ),
        (
            {"flag_value": EngineType.OSS, "type": UNPROCESSED},
            {"flag_value": EngineType.PRO, "type": UNPROCESSED},
            ["--opt1"],
            EngineType.OSS,
        ),
        (
            {"flag_value": EngineType.OSS, "type": UNPROCESSED},
            {"flag_value": EngineType.PRO, "type": UNPROCESSED},
            ["--opt2"],
            EngineType.PRO,
        ),
        # Exotic flag values like classes are passed through unchanged when no explicit
        # type is given (UNPROCESSED is auto-detected).
        (
            {"flag_value": Class1, "default": True},
            {"flag_value": Class2},
            [],
            Class1,
        ),
        (
            {"flag_value": Class1, "default": True},
            {"flag_value": Class2},
            ["--opt1"],
            Class1,
        ),
        (
            {"flag_value": Class1, "default": True},
            {"flag_value": Class2},
            ["--opt2"],
            Class2,
        ),
        # String and None defaults pass through unchanged.
        ({"flag_value": Class1, "default": "True"}, {"flag_value": Class2}, [], "True"),
        ({"flag_value": Class1, "default": None}, {"flag_value": Class2}, [], None),
        # An explicit ``type=UNPROCESSED`` gives the same result.
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": True},
            {"flag_value": Class2, "type": UNPROCESSED},
            [],
            Class1,
        ),
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": True},
            {"flag_value": Class2, "type": UNPROCESSED},
            ["--opt1"],
            Class1,
        ),
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": True},
            {"flag_value": Class2, "type": UNPROCESSED},
            ["--opt2"],
            Class2,
        ),
        # Setting the default to a class, an instance of the class is returned instead
        # of the class itself, because the default is allowed to be callable (and
        # consumed). And this happens whatever the type is.
        (
            {"flag_value": Class1, "default": Class1},
            {"flag_value": Class2},
            [],
            object_repr_pattern(Class1),
        ),
        (
            {"flag_value": Class1, "default": Class2},
            {"flag_value": Class2},
            [],
            object_repr_pattern(Class2),
        ),
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": Class1},
            {"flag_value": Class2, "type": UNPROCESSED},
            [],
            object_repr_pattern(Class1),
        ),
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": Class2},
            {"flag_value": Class2, "type": UNPROCESSED},
            [],
            object_repr_pattern(Class2),
        ),
        # Having the flag value set to integer is automaticcally recognized by Click.
        (
            {"flag_value": 1, "default": True},
            {"flag_value": "1"},
            [],
            1,
        ),
        (
            {"flag_value": 1, "type": int, "default": True},
            {"flag_value": "1", "type": int},
            [],
            1,
        ),
    ],
)
def test_custom_type_flag_value_dual_options(
    runner, opt1_params, opt2_params, args, expected
):
    """Test how flag values are processed with dual options competing for the same
    variable name.
    """

    @click.command()
    @click.option("--opt1", "dual_option", **opt1_params)
    @click.option("--opt2", "dual_option", **opt2_params)
    def cli(dual_option):
        click.echo(repr(dual_option), nl=False)

    result = runner.invoke(cli, args)
    if isinstance(expected, re.Pattern):
        assert re.match(expected, result.output)
    else:
        assert result.output == repr(expected)


@pytest.mark.parametrize(
    ("opt_params", "args", "expected"),
    [
        # Class flag_value with default=True and UNPROCESSED: the class itself is
        # returned, NOT an instance.
        ({"flag_value": Class1, "type": UNPROCESSED, "default": True}, [], Class1),
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": True},
            ["--opt"],
            Class1,
        ),
        # Without explicit UNPROCESSED, the class still passes through unchanged
        # because UNPROCESSED is auto-detected for non-basic flag_value types.
        ({"flag_value": Class1, "default": True}, [], Class1),
        (
            {"flag_value": Class1, "default": True},
            ["--opt"],
            Class1,
        ),
        # Explicit default=Class1 (not via default=True alignment): callable IS invoked,
        # because the user explicitly set a callable as the default.
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": Class1},
            [],
            object_repr_pattern(Class1),
        ),
        # Explicit default=Class2, different from flag_value=Class1.
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": Class2},
            [],
            object_repr_pattern(Class2),
        ),
        # Non-callable flag_value with default=True: resolves to flag_value as usual.
        ({"flag_value": "upper", "default": True}, [], "upper"),
        ({"flag_value": "upper", "default": True}, ["--opt"], "upper"),
    ],
)
def test_callable_flag_value_not_instantiated(runner, opt_params, args, expected):
    """A callable ``flag_value`` like a class, with ``default=True`` should not be
    invoked when resolving the default.
    """

    @click.command()
    @click.option("--opt", "value", **opt_params)
    def cli(value):
        click.echo(repr(value), nl=False)

    result = runner.invoke(cli, args)
    assert result.exit_code == 0
    if isinstance(expected, re.Pattern):
        assert re.match(expected, result.output)
    else:
        assert result.output == repr(expected)


@pytest.mark.parametrize(
    ("opt_params", "expected_default_attr", "expected_get_default"),
    [
        # default=True with callable flag_value: the attribute stays True
        # (not eagerly aligned), but get_default() resolves to the flag_value.
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": True},
            True,
            Class1,
        ),
        # default=True with non-callable flag_value: same lazy resolution.
        (
            {"flag_value": "upper", "default": True},
            True,
            "upper",
        ),
        # Explicit default (not True): attribute and get_default() agree.
        (
            {"flag_value": Class1, "type": UNPROCESSED, "default": "custom"},
            "custom",
            "custom",
        ),
        # No default: attribute and get_default() are both UNSET.
        (
            {"flag_value": Class1, "type": UNPROCESSED},
            UNSET,
            UNSET,
        ),
    ],
)
def test_callable_flag_value_get_default_override(
    runner, opt_params, expected_default_attr, expected_get_default
):
    """The ``default=True`` to ``flag_value`` alignment is resolved lazily in
    ``get_default()`` rather than eagerly in ``__init__``. This means
    ``option.default`` stays as ``True`` while ``get_default()`` returns the
    ``flag_value``.

    A user subclass that reads ``self.default`` directly (bypassing
    ``get_default()``) will see ``True`` instead of the ``flag_value``.
    """

    @click.command()
    @click.option("--opt", "value", **opt_params)
    def cli(value):
        pass

    opt = cli.params[0]

    # The raw attribute reflects what the user wrote.
    assert opt.default is expected_default_attr

    # get_default() resolves the alignment lazily.
    ctx = click.Context(cli)
    assert opt.get_default(ctx, call=True) is expected_get_default


@pytest.mark.parametrize(
    ("opts", "args", "expected"),
    [
        # Non-boolean feature switch group: classic --upper/--lower pattern. The option
        # with ``default=True`` acts as the default via the substitution rule for
        # non-boolean ``flag_value``.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": True}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            "upper",
            id="string-default-true-substitutes-to-flag-value",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": True}),
                ("--lower", {"flag_value": "lower"}),
            ],
            ["--upper"],
            "upper",
            id="string-default-true-cmdline-positive",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": True}),
                ("--lower", {"flag_value": "lower"}),
            ],
            ["--lower"],
            "lower",
            id="string-default-true-cmdline-overrides",
        ),
        # Explicit literal string default beats sibling's absent default.
        # Confirms the explicit-beats-absent rule applies regardless of type.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": "lower"}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            "lower",
            id="string-explicit-default-wins-over-absent",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper"}),
                ("--lower", {"flag_value": "lower", "default": "upper"}),
            ],
            [],
            "upper",
            id="string-explicit-default-wins-from-second-position",
        ),
        # Empty string as ``flag_value``: still a legal value, including
        # under the ``default=True`` substitution rule.
        pytest.param(
            [
                ("--empty", {"flag_value": "", "default": True}),
                ("--filled", {"flag_value": "filled"}),
            ],
            [],
            "",
            id="empty-string-flag-value-default-true",
        ),
        pytest.param(
            [
                ("--empty", {"flag_value": "", "default": True}),
                ("--filled", {"flag_value": "filled"}),
            ],
            ["--empty"],
            "",
            id="empty-string-flag-value-cmdline",
        ),
        # Empty string as ``default``: explicit empty string beats
        # the sibling's absent default.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": ""}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            "",
            id="empty-string-explicit-default",
        ),
        # ``flag_value=None`` is a legal flag value: when the option is
        # activated, the function receives ``None``.
        pytest.param(
            [
                ("--none", {"flag_value": None, "default": "fallback"}),
                ("--other", {"flag_value": "other"}),
            ],
            [],
            "fallback",
            id="none-flag-value-default-fallback",
        ),
        pytest.param(
            [
                ("--none", {"flag_value": None, "default": "fallback"}),
                ("--other", {"flag_value": "other"}),
            ],
            ["--none"],
            None,
            id="none-flag-value-cmdline-passes-none",
        ),
        pytest.param(
            [
                ("--none", {"flag_value": None, "default": "fallback"}),
                ("--other", {"flag_value": "other"}),
            ],
            ["--other"],
            "other",
            id="none-flag-value-cmdline-passes-other",
        ),
        # Explicit ``default=None`` is a real value (not absence) and
        # must beat a sibling's absent default. Three-state pattern for
        # non-boolean flag groups.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": None}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            None,
            id="explicit-default-none-three-state",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": None}),
                ("--lower", {"flag_value": "lower"}),
            ],
            ["--upper"],
            "upper",
            id="explicit-default-none-cmdline-upper",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": None}),
                ("--lower", {"flag_value": "lower"}),
            ],
            ["--lower"],
            "lower",
            id="explicit-default-none-cmdline-lower",
        ),
        # Passing ``default=UNSET`` explicitly is the same as not passing
        # ``default`` at all, so the sibling's explicit default wins.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": UNSET}),
                ("--lower", {"flag_value": "lower", "default": "lower"}),
            ],
            [],
            "lower",
            id="unset-default-equivalent-to-absent",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": UNSET}),
                ("--lower", {"flag_value": "lower", "default": "lower"}),
            ],
            ["--upper"],
            "upper",
            id="unset-default-cmdline-still-works",
        ),
        # Neither option has a default: the slot resolves to ``None``
        # because non-boolean flags do not auto-derive a default.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper"}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            None,
            id="non-boolean-no-defaults-resolves-to-none",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper"}),
                ("--lower", {"flag_value": "lower"}),
            ],
            ["--upper"],
            "upper",
            id="non-boolean-no-defaults-cmdline-still-works",
        ),
        # Three-flag string group: explicit default wins from any
        # position in the decorator stack.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper"}),
                ("--mixed", {"flag_value": "MiXeD", "default": "MiXeD"}),
                ("--lower", {"flag_value": "lower"}),
            ],
            [],
            "MiXeD",
            id="three-flags-explicit-default-in-middle",
        ),
        pytest.param(
            [
                ("--upper", {"flag_value": "upper"}),
                ("--lower", {"flag_value": "lower"}),
                ("--default-choice", {"flag_value": "chosen", "default": True}),
            ],
            [],
            "chosen",
            id="three-flags-default-true-substitution-last",
        ),
        # Both options have explicit defaults: last-wins, so the option
        # declared last keeps the slot, regardless of value type.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": "first"}),
                ("--lower", {"flag_value": "lower", "default": "second"}),
            ],
            [],
            "second",
            id="both-explicit-defaults-string-last-wins",
        ),
        # Mixed boolean and non-boolean ``flag_value`` in the same group is allowed.
        # Both options here carry an explicit default, so last-wins picks the option
        # declared last regardless of value type. The boolean ``default=False`` passes
        # through literally, like the string default.
        pytest.param(
            [
                ("--bool-flag", {"flag_value": True, "default": False}),
                ("--str-flag", {"flag_value": "named", "default": "explicit"}),
            ],
            [],
            "explicit",
            id="mixed-bool-and-string-last-wins",
        ),
        pytest.param(
            [
                ("--str-flag", {"flag_value": "named", "default": "explicit"}),
                ("--bool-flag", {"flag_value": True, "default": False}),
            ],
            [],
            False,
            id="mixed-bool-and-string-last-wins-swapped",
        ),
        # Empty string default coexisting with ``default=True``
        # substitution: ``default=""`` is explicit, ``default=True`` is also
        # explicit (and substitutes to the option's ``flag_value``). Last-wins
        # picks the option declared last.
        pytest.param(
            [
                ("--upper", {"flag_value": "upper", "default": True}),
                ("--blank", {"flag_value": "blank", "default": ""}),
            ],
            [],
            "",
            id="default-true-vs-empty-string-last-wins",
        ),
        pytest.param(
            [
                ("--blank", {"flag_value": "blank", "default": ""}),
                ("--upper", {"flag_value": "upper", "default": True}),
            ],
            [],
            "upper",
            id="default-true-vs-empty-string-last-wins-swapped",
        ),
    ],
)
def test_flag_group_competition_non_boolean(runner, opts, args, expected):
    """Same arbitration rules as :func:`test_bool_flag_group_competition`,
    but for feature-switch groups with non-boolean ``flag_value``.
    """

    @click.command()
    def cli(case):
        click.echo(repr(case), nl=False)

    for opt_name, opt_kwargs in opts:
        cli = click.option(opt_name, "case", **opt_kwargs)(cli)

    result = runner.invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert result.output == repr(expected)


@pytest.mark.parametrize(
    ("default_a", "default_b", "args", "expected"),
    [
        # ``default=UNSET`` and an absent ``default`` keyword must produce
        # identical behavior. Both options here are bare boolean flags, so
        # both auto-derive ``False`` and last-wins applies (``--a`` is
        # processed last); the value is ``False`` either way.
        (UNSET, UNSET, [], False),
        # ``default=UNSET`` on one side, explicit on the other: the explicit
        # one wins regardless of decorator order.
        (UNSET, True, [], True),
        (True, UNSET, [], True),
        (UNSET, False, [], False),
        (False, UNSET, [], False),
        # ``default=None`` is a real value, distinct from ``UNSET``, and
        # remains explicit even when the sibling carries an explicit
        # boolean default (3-state).
        (None, UNSET, [], None),
        (UNSET, None, [], None),
        # Explicit ``None`` competing with explicit boolean. The decorator
        # order in this test puts ``--a`` last in ``params``, so the value
        # carried by ``default_a`` wins these "both explicit" ties under
        # last-wins.
        (None, True, [], None),
        (True, None, [], True),
    ],
)
def test_flag_group_unset_vs_none_vs_explicit(
    runner, default_a, default_b, args, expected
):
    """``UNSET`` as an explicit ``default`` must be indistinguishable from
    omitting ``default`` entirely, while ``None`` is a real explicit value.
    """
    a_kwargs = {"flag_value": True}
    if default_a is not UNSET:
        a_kwargs["default"] = default_a
    elif default_a is UNSET:
        # Pass UNSET explicitly to verify it's treated as absent. Skip when
        # the test wants the absent-keyword case (matches default behavior
        # because ``Parameter.__init__`` defaults ``default`` to ``UNSET``).
        a_kwargs["default"] = UNSET

    b_kwargs = {"flag_value": False}
    if default_b is not UNSET:
        b_kwargs["default"] = default_b
    elif default_b is UNSET:
        b_kwargs["default"] = UNSET

    @click.command()
    @click.option("--b", "state", **b_kwargs)
    @click.option("--a", "state", **a_kwargs)
    def cli(state):
        click.echo(repr(state), nl=False)

    result = runner.invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert result.output == repr(expected)


@pytest.mark.parametrize(
    ("env", "default_map", "args", "expected"),
    [
        # ``auto_envvar_prefix`` produces an ``ENVIRONMENT`` source through a
        # different code path than an explicit ``envvar=`` keyword. It still
        # must beat any sibling default and be beaten by command-line input.
        pytest.param(
            {"AUTO_ENABLE_XYZ": "1"},
            None,
            [],
            True,
            id="auto-envvar-prefix-beats-default",
        ),
        pytest.param(
            {"AUTO_ENABLE_XYZ": "1"},
            None,
            ["--without-xyz"],
            False,
            id="auto-envvar-prefix-loses-to-cmdline",
        ),
        # ``Sentinel.UNSET`` in ``default_map`` must be skipped: the lookup falls
        # through to the parameter default. Inside a feature switch group, the explicit
        # ``default=True`` on ``--with-xyz`` then wins over the sibling's
        # auto-``False``.
        pytest.param(
            {},
            {"enable_xyz": UNSET},
            [],
            True,
            id="unset-default-map-falls-through-to-explicit-default",
        ),
        pytest.param(
            {},
            {"enable_xyz": False},
            [],
            False,
            id="real-default-map-beats-explicit-default",
        ),
    ],
)
def test_flag_group_competition_envvar_prefix_and_unset_default_map(
    runner, monkeypatch, env, default_map, args, expected
):
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    @click.command()
    @click.option("--without-xyz", "enable_xyz", flag_value=False)
    @click.option("--with-xyz", "enable_xyz", flag_value=True, default=True)
    def cli(enable_xyz):
        click.echo(repr(enable_xyz), nl=False)

    invoke_kwargs = {"auto_envvar_prefix": "AUTO"}
    if default_map is not None:
        invoke_kwargs["default_map"] = default_map

    result = runner.invoke(cli, args, **invoke_kwargs)
    assert result.exit_code == 0, result.output
    assert result.output == repr(expected)
