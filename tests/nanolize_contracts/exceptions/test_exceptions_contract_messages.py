import pytest

import click
from click.exceptions import Exit


def make_command():
    @click.command("prog")
    @click.option("--count", "-c", type=int)
    @click.argument("name")
    def prog(count, name):
        pass

    return prog


def test_click_exception_message_str_and_exit_code():
    error = click.ClickException("boom")
    assert isinstance(error, Exception)
    assert error.message == "boom"
    assert error.format_message() == "boom"
    assert str(error) == "boom"
    assert error.exit_code == 1


def test_click_exception_empty_message():
    error = click.ClickException("")
    assert error.message == ""
    assert error.format_message() == ""
    assert str(error) == ""


def test_click_exception_requires_message():
    with pytest.raises(TypeError):
        click.ClickException()


def test_click_exception_subclass_overrides_exit_code():
    class Custom(click.ClickException):
        exit_code = 7

    error = Custom("custom")
    assert error.exit_code == 7
    assert error.format_message() == "custom"
    assert click.ClickException("plain").exit_code == 1


@pytest.mark.parametrize(
    "make",
    [
        lambda: click.UsageError("m"),
        lambda: click.BadParameter("m"),
        lambda: click.MissingParameter("m"),
        lambda: click.NoSuchOption("--m"),
        lambda: click.NoSuchCommand("m"),
        lambda: click.BadOptionUsage("--m", "m"),
        lambda: click.BadArgumentUsage("m"),
    ],
)
def test_usage_errors_are_click_exceptions_with_exit_code_2(make):
    error = make()
    assert isinstance(error, click.UsageError)
    assert isinstance(error, click.ClickException)
    assert error.exit_code == 2


def test_parameter_errors_are_bad_parameters():
    assert isinstance(click.MissingParameter("m"), click.BadParameter)
    assert isinstance(click.exceptions.MissingParameter(), click.BadParameter)
    assert isinstance(click.exceptions.BadParameter("m"), click.UsageError)
    assert not isinstance(click.BadParameter("m"), click.MissingParameter)


def test_usage_error_without_context():
    error = click.UsageError("bad use")
    assert error.message == "bad use"
    assert error.format_message() == "bad use"
    assert str(error) == "bad use"
    assert error.ctx is None
    assert error.cmd is None


def test_usage_error_keeps_context_and_command():
    prog = make_command()
    ctx = click.Context(prog, info_name="prog")
    error = click.UsageError("bad use", ctx)
    assert error.ctx == ctx
    assert error.cmd == prog
    assert error.format_message() == "bad use"


def test_bad_parameter_without_hint():
    error = click.BadParameter("nope")
    assert error.format_message() == "Invalid value: nope"
    assert str(error) == "nope"
    assert error.message == "nope"
    assert error.param is None
    assert error.param_hint is None


def test_bad_parameter_string_hint_is_used_verbatim():
    error = click.BadParameter("nope", param_hint="'--x'")
    assert error.format_message() == "Invalid value for '--x': nope"
    error = click.BadParameter("nope", param_hint="HINT")
    assert error.format_message() == "Invalid value for HINT: nope"


@pytest.mark.parametrize(
    ("hint", "expected"),
    [
        (["--x"], "Invalid value for '--x': nope"),
        (["--x", "-x"], "Invalid value for '--x' / '-x': nope"),
        (("a", "b", "c"), "Invalid value for 'a' / 'b' / 'c': nope"),
        ([], "Invalid value for : nope"),
    ],
)
def test_bad_parameter_sequence_hint_is_quoted_and_joined(hint, expected):
    error = click.BadParameter("nope", param_hint=hint)
    assert error.format_message() == expected


def test_bad_parameter_hint_from_param():
    prog = make_command()
    option, argument = prog.params
    error = click.BadParameter("nope", param=option)
    assert error.format_message() == "Invalid value for '--count' / '-c': nope"
    error = click.BadParameter("nope", param=argument)
    assert error.format_message() == "Invalid value for 'NAME': nope"
    assert str(error) == "nope"


def test_bad_parameter_explicit_hint_wins_over_param():
    prog = make_command()
    ctx = click.Context(prog, info_name="prog")
    option = prog.params[0]
    error = click.BadParameter("nope", ctx, option, "HINT")
    assert error.format_message() == "Invalid value for HINT: nope"
    assert error.param == option
    assert error.param_hint == "HINT"
    assert error.ctx == ctx


def test_exceptions_module_bad_parameter_formats_like_top_level():
    error = click.exceptions.BadParameter("nope", param_hint=["--x", "-x"])
    assert isinstance(error, click.BadParameter)
    assert error.format_message() == "Invalid value for '--x' / '-x': nope"


def test_missing_parameter_defaults():
    error = click.MissingParameter()
    assert error.message == ""
    assert error.param_type is None
    assert error.format_message() == "Missing None."
    assert str(error) == "Missing parameter: None"


@pytest.mark.parametrize(
    ("param_type", "expected"),
    [
        ("argument", "Missing argument."),
        ("option", "Missing option."),
        ("parameter", "Missing parameter."),
        ("flag", "Missing flag."),
    ],
)
def test_missing_parameter_param_type(param_type, expected):
    error = click.MissingParameter(param_type=param_type)
    assert error.param_type == param_type
    assert error.format_message() == expected


def test_missing_parameter_message_is_appended_and_is_str():
    error = click.MissingParameter("need it")
    assert error.format_message() == "Missing None. need it"
    assert str(error) == "need it"
    error = click.MissingParameter("need it", param_hint="'--x'", param_type="option")
    assert error.format_message() == "Missing option '--x'. need it"
    assert str(error) == "need it"


def test_missing_parameter_hints():
    error = click.MissingParameter(param_hint=["--x", "-x"], param_type="option")
    assert error.format_message() == "Missing option '--x' / '-x'."
    error = click.MissingParameter(param_hint="", param_type="option")
    assert error.format_message() == "Missing option."
    assert str(error) == "Missing parameter: None"


def test_missing_parameter_from_param():
    prog = make_command()
    option, argument = prog.params
    error = click.MissingParameter(param=option)
    assert error.format_message() == "Missing option '--count' / '-c'."
    assert str(error) == "Missing parameter: count"
    error = click.MissingParameter(param=argument)
    assert error.format_message() == "Missing argument 'NAME'."
    assert str(error) == "Missing parameter: name"
    error = click.MissingParameter("msg", param=argument)
    assert error.format_message() == "Missing argument 'NAME'. msg"
    assert str(error) == "msg"


def test_missing_parameter_explicit_type_and_hint_win_over_param():
    option = make_command().params[0]
    error = click.MissingParameter(param=option, param_type="argument")
    assert error.format_message() == "Missing argument '--count' / '-c'."
    error = click.MissingParameter(param=option, param_hint="H")
    assert error.format_message() == "Missing option H."
    assert str(error) == "Missing parameter: count"


def test_missing_parameter_adds_choices_of_param_type():
    option = click.Option(["--color"], type=click.Choice(["red", "blue"]))
    error = click.exceptions.MissingParameter(param=option)
    expected = "Missing option '--color'. Choose from:\n\tred,\n\tblue"
    assert error.format_message() == expected
    assert str(error) == "Missing parameter: color"
    error = click.exceptions.MissingParameter("pick", param=option)
    expected = "Missing option '--color'. pick. Choose from:\n\tred,\n\tblue"
    assert error.format_message() == expected
    assert str(error) == "pick"


def test_no_such_option_default_message():
    error = click.NoSuchOption("--foo")
    assert error.option_name == "--foo"
    assert error.possibilities is None
    assert error.message == "No such option '--foo'."
    assert error.format_message() == "No such option '--foo'."
    assert str(error) == "No such option '--foo'."


def test_no_such_option_one_close_possibility():
    error = click.NoSuchOption("--foo", possibilities=["--food", "--bar"])
    assert error.possibilities == ["--food"]
    assert error.format_message() == "No such option '--foo'. Did you mean '--food'?"
    assert str(error) == "No such option '--foo'."


def test_no_such_option_several_close_possibilities_are_sorted():
    error = click.NoSuchOption("--foo", possibilities=["--foot", "--food", "--bar"])
    assert sorted(error.possibilities) == ["--food", "--foot"]
    expected = "No such option '--foo'. (Did you mean one of: '--food', '--foot'?)"
    assert error.format_message() == expected


@pytest.mark.parametrize("possibilities", [[], ["--zzz"]])
def test_no_such_option_without_close_possibility(possibilities):
    error = click.NoSuchOption("--foo", possibilities=possibilities)
    assert not error.possibilities
    assert error.format_message() == "No such option '--foo'."


def test_no_such_option_custom_message_keeps_suggestion():
    error = click.NoSuchOption("--foo", "custom", ["--food"])
    assert error.message == "custom"
    assert error.format_message() == "custom Did you mean '--food'?"
    assert str(error) == "custom"


def test_no_such_command_default_message():
    error = click.NoSuchCommand("foo")
    assert error.command_name == "foo"
    assert error.possibilities is None
    assert error.format_message() == "No such command 'foo'."
    assert str(error) == "No such command 'foo'."


def test_no_such_command_possibilities():
    error = click.NoSuchCommand("init", possibilities=["inits", "zzz"])
    assert error.possibilities == ["inits"]
    assert error.format_message() == "No such command 'init'. Did you mean 'inits'?"
    error = click.NoSuchCommand("list", possibilities=["lists", "lisp", "zzz"])
    assert sorted(error.possibilities) == ["lisp", "lists"]
    expected = "No such command 'list'. (Did you mean one of: 'lisp', 'lists'?)"
    assert error.format_message() == expected
    error = click.NoSuchCommand("init", "custom", ["zzz"])
    assert error.format_message() == "custom"


def test_bad_option_usage_keeps_option_name():
    error = click.BadOptionUsage("--foo", "takes 2 values")
    assert error.option_name == "--foo"
    assert error.message == "takes 2 values"
    assert error.format_message() == "takes 2 values"
    assert error.ctx is None


def test_bad_argument_usage_message():
    ctx = click.Context(make_command(), info_name="prog")
    error = click.BadArgumentUsage("too many", ctx)
    assert error.format_message() == "too many"
    assert str(error) == "too many"
    assert error.ctx == ctx


def test_file_error_default_hint():
    error = click.FileError("a.txt")
    assert isinstance(error, click.ClickException)
    assert not isinstance(error, click.UsageError)
    assert error.exit_code == 1
    assert error.filename == "a.txt"
    assert error.ui_filename == "a.txt"
    assert error.message == "unknown error"
    assert str(error) == "unknown error"
    assert error.format_message() == "Could not open file 'a.txt': unknown error"


def test_file_error_with_hint():
    error = click.FileError("dir/a.txt", hint="denied")
    assert error.format_message() == "Could not open file 'dir/a.txt': denied"
    assert str(error) == "denied"
    error = click.FileError("a.txt", hint="")
    assert error.format_message() == "Could not open file 'a.txt': "


def test_file_error_requires_filename():
    with pytest.raises(TypeError):
        click.FileError()


def test_exit_code_defaults_to_zero():
    assert Exit().exit_code == 0
    assert Exit(3).exit_code == 3
    assert Exit(code=-1).exit_code == -1
    assert isinstance(Exit(3), RuntimeError)
    assert not isinstance(Exit(3), click.ClickException)


def test_abort_is_runtime_error_not_click_exception():
    error = click.Abort()
    assert isinstance(error, RuntimeError)
    assert not isinstance(error, click.ClickException)
