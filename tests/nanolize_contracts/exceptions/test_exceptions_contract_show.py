import io

import pytest

import click
from click.exceptions import Exit
from click.testing import CliRunner

USAGE = "Usage: prog [OPTIONS] NAME\n"
HINT = "Try 'prog --help' for help.\n"


def with_usage(message):
    return f"{USAGE}{HINT}\nError: {message}\n"


def make_command():
    @click.command("prog")
    @click.option("--count", "-c", type=int)
    @click.argument("name")
    def prog(count, name):
        pass

    return prog


def shown(error):
    stream = io.StringIO()
    result = error.show(file=stream)
    assert result is None
    return stream.getvalue()


def test_click_exception_show_writes_error_line_to_file():
    assert shown(click.ClickException("boom")) == "Error: boom\n"
    assert shown(click.ClickException("")) == "Error: \n"


def test_click_exception_show_defaults_to_stderr(capsys):
    click.ClickException("boom").show()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Error: boom\n"


def test_click_exception_show_twice_writes_twice():
    error = click.exceptions.ClickException("boom")
    stream = io.StringIO()
    error.show(stream)
    error.show(stream)
    assert stream.getvalue() == "Error: boom\nError: boom\n"


def test_show_uses_format_message_of_subclass():
    error = click.FileError("a.txt", "denied")
    assert shown(error) == "Error: Could not open file 'a.txt': denied\n"

    class Shouting(click.ClickException):
        def format_message(self):
            return self.message.upper()

    assert shown(Shouting("boom")) == "Error: BOOM\n"


def test_usage_error_show_without_context_has_no_usage():
    assert shown(click.UsageError("bad use")) == "Error: bad use\n"
    assert shown(click.BadParameter("nope")) == "Error: Invalid value: nope\n"
    error = click.MissingParameter(param_type="option")
    assert shown(error) == "Error: Missing option.\n"
    assert shown(click.BadOptionUsage("--foo", "takes 2")) == "Error: takes 2\n"


def test_usage_error_show_defaults_to_stderr(capsys):
    ctx = click.Context(make_command(), info_name="prog")
    click.UsageError("bad use", ctx).show()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == with_usage("bad use")


def test_usage_error_show_with_context_prints_usage_and_help_hint():
    ctx = click.Context(make_command(), info_name="prog")
    assert shown(click.UsageError("bad use", ctx)) == with_usage("bad use")


def test_usage_error_show_uses_full_command_path():
    parent = click.Context(click.Group("root"), info_name="root")
    ctx = click.Context(make_command(), info_name="prog", parent=parent)
    usage = "Usage: root prog [OPTIONS] NAME\n"
    hint = "Try 'root prog --help' for help.\n"
    assert shown(click.UsageError("x", ctx)) == f"{usage}{hint}\nError: x\n"


def test_usage_error_show_hint_names_longest_help_option():
    names = ["-h", "--help"]
    ctx = click.Context(make_command(), info_name="prog", help_option_names=names)
    assert shown(click.UsageError("x", ctx)) == with_usage("x")
    ctx = click.Context(make_command(), info_name="prog", help_option_names=["-h"])
    hint = "Try 'prog -h' for help.\n"
    assert shown(click.UsageError("x", ctx)) == f"{USAGE}{hint}\nError: x\n"


def test_usage_error_show_without_help_option_has_no_hint():
    ctx = click.Context(make_command(), info_name="prog", help_option_names=[])
    assert shown(click.UsageError("x", ctx)) == f"{USAGE}\nError: x\n"
    bare = click.Command("bare", add_help_option=False)
    ctx = click.Context(bare, info_name="bare")
    assert shown(click.UsageError("x", ctx)) == "Usage: bare [OPTIONS]\n\nError: x\n"


def test_usage_error_subclasses_show_formatted_message_after_usage():
    prog = make_command()
    ctx = click.Context(prog, info_name="prog")
    option = prog.params[0]
    error = click.BadParameter("nope", ctx=ctx, param=option)
    assert shown(error) == with_usage("Invalid value for '--count' / '-c': nope")
    error = click.MissingParameter(ctx=ctx, param=option)
    assert shown(error) == with_usage("Missing option '--count' / '-c'.")
    error = click.NoSuchOption("--counts", possibilities=["--count"], ctx=ctx)
    message = "No such option '--counts'. Did you mean '--count'?"
    assert shown(error) == with_usage(message)


def test_click_exception_show_strips_styles_without_color():
    styled = click.style("boom", fg="red")
    assert styled == "\x1b[31mboom\x1b[0m"
    assert shown(click.ClickException(styled)) == "Error: boom\n"


def test_click_exception_show_keeps_color_setting_of_active_context():
    styled = click.style("boom", fg="red")
    with click.Context(make_command(), color=True):
        colored = click.ClickException(styled)
    with click.Context(make_command(), color=False):
        plain = click.ClickException(styled)
    assert shown(colored) == "Error: \x1b[31mboom\x1b[0m\n"
    assert shown(plain) == "Error: boom\n"


def test_usage_error_show_takes_color_from_its_context():
    styled = click.style("boom", fg="red")
    ctx = click.Context(make_command(), info_name="prog", color=True)
    assert shown(click.UsageError(styled, ctx)) == with_usage(styled)
    ctx = click.Context(make_command(), info_name="prog")
    assert shown(click.UsageError(styled, ctx)) == with_usage("boom")


def test_command_exits_with_click_exception_exit_code():
    @click.command()
    def cli():
        raise click.ClickException("went wrong")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: went wrong\n"


def test_command_exits_with_custom_exit_code():
    class Custom(click.ClickException):
        exit_code = 7

    @click.command()
    def cli():
        raise Custom("custom")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 7
    assert result.stderr == "Error: custom\n"


def test_command_exits_with_2_and_usage_for_usage_error():
    @click.command()
    def cli():
        raise click.UsageError("misuse")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.stdout == ""
    usage = "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n"
    assert result.stderr == f"{usage}\nError: misuse\n"


def test_command_shows_file_error_and_bad_parameter():
    @click.command()
    @click.option("--bad", is_flag=True)
    def cli(bad):
        if bad:
            raise click.BadParameter("bad", param_hint="'thing'")
        raise click.FileError("x.txt", "nope")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1
    assert result.stderr == "Error: Could not open file 'x.txt': nope\n"
    result = CliRunner().invoke(cli, ["--bad"])
    assert result.exit_code == 2
    usage = "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n"
    assert result.stderr == f"{usage}\nError: Invalid value for 'thing': bad\n"


def test_command_abort_prints_aborted_and_exits_with_1():
    @click.command()
    def cli():
        raise click.Abort()

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Aborted!\n"


@pytest.mark.parametrize("code", [0, 5])
def test_command_exit_uses_code_and_prints_nothing(code):
    @click.command()
    def cli():
        raise Exit(code)

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == code
    assert result.output == ""


def test_parser_errors_are_reported_with_exit_code_2():
    runner = CliRunner()
    prog = make_command()
    result = runner.invoke(prog, ["--counts", "1", "x"])
    assert result.exit_code == 2
    message = "No such option '--counts'. Did you mean '--count'?"
    assert result.stderr == with_usage(message)
    result = runner.invoke(prog, [])
    assert result.exit_code == 2
    assert result.stderr == with_usage("Missing argument 'NAME'.")
    result = runner.invoke(prog, ["--count", "x", "n"])
    assert result.exit_code == 2
    message = "Invalid value for '--count' / '-c': 'x' is not a valid integer."
    assert result.stderr == with_usage(message)


def test_exceptions_propagate_without_standalone_mode():
    @click.command()
    @click.argument("kind")
    def cli(kind):
        if kind == "click":
            raise click.ClickException("went wrong")
        if kind == "usage":
            raise click.UsageError("misuse")
        if kind == "abort":
            raise click.Abort()
        raise Exit(5)

    with pytest.raises(click.ClickException) as info:
        cli.main(["click"], standalone_mode=False)
    assert info.value.format_message() == "went wrong"
    assert info.value.exit_code == 1
    with pytest.raises(click.UsageError) as info:
        cli.main(["usage"], standalone_mode=False)
    assert info.value.format_message() == "misuse"
    assert info.value.exit_code == 2
    with pytest.raises(click.Abort):
        cli.main(["abort"], standalone_mode=False)
    assert cli.main(["exit"], standalone_mode=False) == 5


def test_context_helpers_raise_the_exceptions():
    ctx = click.Context(make_command(), info_name="prog")
    with pytest.raises(click.UsageError) as info:
        ctx.fail("failed")
    assert info.value.format_message() == "failed"
    assert info.value.ctx == ctx
    assert shown(info.value) == with_usage("failed")
    with pytest.raises(Exit) as exit_info:
        ctx.exit(4)
    assert exit_info.value.exit_code == 4
    with pytest.raises(click.Abort):
        ctx.abort()
