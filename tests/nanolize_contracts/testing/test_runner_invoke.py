"""CliRunner.invoke: arguments, input, environment, width, captured streams,
exit codes and exceptions, as a user of ``click.testing`` sees them."""

import io
import os
import sys

import pytest

import click
from click.testing import CliRunner


def test_invoke_typical_command_fills_every_result_field():
    @click.command()
    @click.option("--count", type=int, default=1)
    @click.argument("name")
    def hello(count, name):
        for _ in range(count):
            click.echo(f"Hello {name}!")

    result = CliRunner().invoke(hello, ["--count", "2", "Ann"])

    assert result.exit_code == 0
    assert result.exception is None
    assert result.return_value is None
    assert result.output == "Hello Ann!\nHello Ann!\n"
    assert result.stdout == "Hello Ann!\nHello Ann!\n"
    assert result.stderr == ""
    assert result.output_bytes == b"Hello Ann!\nHello Ann!\n"
    assert result.stdout_bytes == b"Hello Ann!\nHello Ann!\n"
    assert result.stderr_bytes == b""


def test_invoke_command_without_output_gives_empty_strings():
    @click.command()
    def silent():
        pass

    result = CliRunner().invoke(silent)

    assert result.exit_code == 0
    assert result.exception is None
    assert result.output == ""
    assert result.stdout == ""
    assert result.stderr == ""
    assert result.output_bytes == b""


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (None, "()\n"),
        ("", "()\n"),
        ([], "()\n"),
        ((), "()\n"),
        ("one", "('one',)\n"),
        ("one two", "('one', 'two')\n"),
        ("'one two' three", "('one two', 'three')\n"),
        ('"a \'b\'" c\\ d', "(\"a 'b'\", 'c d')\n"),
        (["one two", "three"], "('one two', 'three')\n"),
        (("x", "y z"), "('x', 'y z')\n"),
    ],
)
def test_invoke_args_as_string_is_split_like_a_shell_line(args, expected):
    @click.command()
    @click.argument("words", nargs=-1)
    def cli(words):
        click.echo(repr(words))

    result = CliRunner().invoke(cli, args)

    assert result.exception is None
    assert result.output == expected


def test_invoke_stdout_stderr_and_their_mix_in_write_order():
    @click.command()
    def cli():
        click.echo("out 1")
        click.echo("err 1", err=True)
        click.echo("out 2")
        click.echo("err 2", err=True)

    result = CliRunner().invoke(cli)

    assert result.stdout == "out 1\nout 2\n"
    assert result.stderr == "err 1\nerr 2\n"
    assert result.output == "out 1\nerr 1\nout 2\nerr 2\n"
    assert result.stdout_bytes == b"out 1\nout 2\n"
    assert result.stderr_bytes == b"err 1\nerr 2\n"
    assert result.output_bytes == b"out 1\nerr 1\nout 2\nerr 2\n"


def test_invoke_text_properties_normalize_crlf_but_bytes_keep_it():
    @click.command()
    def cli():
        click.echo("a\r\nb", nl=False)
        click.echo("c\r\nd", nl=False, err=True)

    result = CliRunner().invoke(cli)

    assert result.stdout_bytes == b"a\r\nb"
    assert result.stderr_bytes == b"c\r\nd"
    assert result.output_bytes == b"a\r\nbc\r\nd"
    assert result.stdout == "a\nb"
    assert result.stderr == "c\nd"
    assert result.output == "a\nbc\nd"


def test_invoke_undecodable_output_bytes_are_replaced_in_text():
    @click.command()
    def cli():
        sys.stdout.buffer.write(b"ok\xff\n")
        sys.stderr.buffer.write(b"\xfe!")

    result = CliRunner().invoke(cli)

    assert result.stdout_bytes == b"ok\xff\n"
    assert result.stdout == "ok�\n"
    assert result.stderr == "�!"
    assert result.output == "ok�\n�!"


def test_invoke_charset_encodes_input_and_output():
    @click.command()
    def cli():
        data = sys.stdin.buffer.read()
        click.echo(repr(data))
        click.echo(data.decode("latin-1"), nl=False)

    latin = CliRunner(charset="latin-1").invoke(cli, input="\xe9t\xe9\n")
    assert latin.exception is None
    assert latin.stdout_bytes == b"b'\\xe9t\\xe9\\n'\n\xe9t\xe9\n"
    assert latin.output == "b'\\xe9t\\xe9\\n'\n\xe9t\xe9\n"

    utf8 = CliRunner().invoke(cli, input="\xe9t\xe9\n")
    assert utf8.exception is None
    assert utf8.stdout_bytes == (
        b"b'\\xc3\\xa9t\\xc3\\xa9\\n'\n" b"\xc3\x83\xc2\xa9t\xc3\x83\xc2\xa9\n"
    )


def test_invoke_input_as_text_bytes_and_none():
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.read()))

    runner = CliRunner()

    assert runner.invoke(cli, input="line 1\nline 2").output == "'line 1\\nline 2'\n"
    assert runner.invoke(cli, input=b"raw \xc3\xa9\n").output == "'raw \xe9\\n'\n"
    assert runner.invoke(cli, input="").output == "''\n"
    assert runner.invoke(cli, input=None).output == "''\n"
    # The input of an earlier call is not left for a later one.
    assert runner.invoke(cli, input="first").output == "'first'\n"
    assert runner.invoke(cli).output == "''\n"


def test_invoke_input_as_binary_stream_and_as_text_file(tmp_path):
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.read()))

    runner = CliRunner()

    result = runner.invoke(cli, input=io.BytesIO(b"from stream\n"))
    assert result.exception is None
    assert result.output == "'from stream\\n'\n"

    path = tmp_path / "input.txt"
    path.write_bytes(b"from file\n")
    with open(path, encoding="utf-8", newline="") as text_file:
        result = runner.invoke(cli, input=text_file)
    assert result.exception is None
    assert result.output == "'from file\\n'\n"


def test_invoke_input_stream_without_binary_reader_is_refused():
    @click.command()
    def cli():
        click.echo("never")

    stdin_before = sys.stdin
    with pytest.raises(TypeError) as excinfo:
        CliRunner().invoke(cli, input=io.StringIO("text only"))

    assert str(excinfo.value) == "Could not find binary reader for input stream."
    assert sys.stdin == stdin_before


def test_invoke_stream_names_and_modes_inside_command():
    @click.command()
    def cli():
        click.echo(f"{sys.stdin.name} {sys.stdin.mode}")
        click.echo(f"{sys.stdout.name} {sys.stdout.mode}")
        click.echo(f"{sys.stderr.name} {sys.stderr.mode}")

    result = CliRunner().invoke(cli)

    assert result.output == "<stdin> r\n<stdout> w\n<stderr> w\n"


def test_invoke_echo_stdin_copies_what_is_read_to_stdout():
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.read()))

    echoing = CliRunner(echo_stdin=True).invoke(cli, input="a\nb\n")
    assert echoing.exception is None
    assert echoing.stdout == "a\nb\n'a\\nb\\n'\n"
    assert echoing.output == "a\nb\n'a\\nb\\n'\n"
    assert echoing.stderr == ""

    plain = CliRunner(echo_stdin=False).invoke(cli, input="a\nb\n")
    assert plain.output == "'a\\nb\\n'\n"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ("bar\n\x04", "bar\n^D\n'bar\\n'\n"),
        ("bar\n\x1a", "bar\n^Z\n'bar\\n'\n"),
        ("bar\n", "bar\n'bar\\n'\n"),
    ],
)
def test_invoke_echo_stdin_shows_control_bytes_in_caret_form(data, expected):
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.read()))

    result = CliRunner(echo_stdin=True).invoke(cli, input=data)

    assert result.exception is None
    assert result.output == expected


def test_invoke_echo_stdin_does_not_echo_a_prompt_answer_twice():
    @click.command()
    def cli():
        value = click.prompt("Name")
        click.echo(f"got {value}")

    echoing = CliRunner(echo_stdin=True).invoke(cli, input="Ann\n")
    plain = CliRunner().invoke(cli, input="Ann\n")

    assert echoing.output == "Name: Ann\ngot Ann\n"
    assert plain.output == "Name: Ann\ngot Ann\n"


def test_invoke_prompt_without_input_aborts():
    @click.command()
    def cli():
        click.prompt("Name")
        click.echo("never")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.exception.code == 1
    assert result.stdout == "Name: "
    assert result.stderr == "Aborted!\n"


def test_invoke_env_of_runner_and_of_call_are_layered_and_restored(monkeypatch):
    monkeypatch.setenv("NANOLIZE_OUTER", "outer")
    monkeypatch.delenv("NANOLIZE_A", raising=False)
    monkeypatch.delenv("NANOLIZE_B", raising=False)
    monkeypatch.delenv("NANOLIZE_C", raising=False)
    names = ("NANOLIZE_A", "NANOLIZE_B", "NANOLIZE_C", "NANOLIZE_OUTER")

    @click.command()
    def cli():
        click.echo("|".join(str(os.environ.get(name)) for name in names))

    runner = CliRunner(env={"NANOLIZE_A": "runner", "NANOLIZE_B": "runner"})

    result = runner.invoke(cli)
    assert result.output == "runner|runner|None|outer\n"

    result = runner.invoke(cli, env={"NANOLIZE_B": "call", "NANOLIZE_C": "call"})
    assert result.output == "runner|call|call|outer\n"

    # A value of None takes the variable away for the call.
    result = runner.invoke(cli, env={"NANOLIZE_A": None, "NANOLIZE_OUTER": None})
    assert result.output == "None|runner|None|None\n"

    result = runner.invoke(cli, env={"NANOLIZE_OUTER": "changed"})
    assert result.output == "runner|runner|None|changed\n"

    # The overrides of one call do not stay for the next, nor in the process.
    result = runner.invoke(cli)
    assert result.output == "runner|runner|None|outer\n"
    assert [os.environ.get(name) for name in names] == [None, None, None, "outer"]


def test_invoke_env_is_restored_when_the_command_fails(monkeypatch):
    monkeypatch.delenv("NANOLIZE_FAIL", raising=False)

    @click.command()
    def cli():
        raise RuntimeError(os.environ["NANOLIZE_FAIL"])

    runner = CliRunner()

    result = runner.invoke(cli, env={"NANOLIZE_FAIL": "seen"})
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == "seen"
    assert "NANOLIZE_FAIL" not in os.environ

    with pytest.raises(RuntimeError, match="^seen$"):
        runner.invoke(cli, env={"NANOLIZE_FAIL": "seen"}, catch_exceptions=False)
    assert "NANOLIZE_FAIL" not in os.environ


def test_invoke_extra_keyword_arguments_reach_main(monkeypatch):
    monkeypatch.delenv("NANOLIZE_APP_NAME", raising=False)

    @click.command()
    @click.option("--name", default="nobody")
    def cli(name):
        click.echo(name)
        return name.upper()

    runner = CliRunner()

    result = runner.invoke(
        cli, env={"NANOLIZE_APP_NAME": "envvar"}, auto_envvar_prefix="NANOLIZE_APP"
    )
    assert result.output == "envvar\n"

    result = runner.invoke(cli, env={"NANOLIZE_APP_NAME": "envvar"})
    assert result.output == "nobody\n"
    assert result.return_value is None

    result = runner.invoke(cli, ["--name", "ann"], standalone_mode=False)
    assert result.output == "ann\n"
    assert result.return_value == "ANN"
    assert result.exit_code == 0
    assert result.exception is None


def test_invoke_program_name_defaults_to_command_name_or_root():
    @click.command()
    def greet():
        pass

    unnamed = click.Command(None, callback=lambda: None)
    runner = CliRunner()

    assert runner.invoke(greet, ["--help"]).output == (
        "Usage: greet [OPTIONS]\n\nOptions:\n  --help  Show this message and exit.\n"
    )
    assert runner.invoke(unnamed, ["--help"]).output == (
        "Usage: root [OPTIONS]\n\nOptions:\n  --help  Show this message and exit.\n"
    )
    assert runner.invoke(greet, ["--help"], prog_name="other tool").output == (
        "Usage: other tool [OPTIONS]\n\nOptions:\n"
        "  --help  Show this message and exit.\n"
    )


def test_get_default_prog_name():
    @click.command()
    def greet():
        pass

    @click.command("explicit-name")
    def other():
        pass

    runner = CliRunner()

    assert runner.get_default_prog_name(greet) == "greet"
    assert runner.get_default_prog_name(other) == "explicit-name"
    assert runner.get_default_prog_name(click.Command(None)) == "root"
    assert runner.get_default_prog_name(click.Command("")) == "root"
    assert runner.get_default_prog_name(click.Group("tools")) == "tools"


def test_invoke_exception_is_caught_by_default_and_kept_in_result():
    @click.command()
    def cli():
        click.echo("before")
        click.echo("warning", err=True)
        raise ValueError("boom")

    result = CliRunner().invoke(cli)

    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "boom"
    assert result.return_value is None
    assert result.stdout == "before\n"
    assert result.stderr == "warning\n"
    assert result.output == "before\nwarning\n"

    exc_type, exc_value, exc_traceback = result.exc_info
    assert issubclass(exc_type, ValueError)
    assert isinstance(exc_value, ValueError)
    assert str(exc_value) == "boom"
    assert exc_traceback is not None


def test_invoke_catch_exceptions_of_call_overrides_the_runner():
    @click.command()
    def cli():
        raise ValueError("boom")

    catching = CliRunner()
    raising = CliRunner(catch_exceptions=False)

    with pytest.raises(ValueError, match="^boom$"):
        catching.invoke(cli, catch_exceptions=False)

    with pytest.raises(ValueError, match="^boom$"):
        raising.invoke(cli)

    with pytest.raises(ValueError, match="^boom$"):
        raising.invoke(cli, catch_exceptions=None)

    result = raising.invoke(cli, catch_exceptions=True)
    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)

    result = catching.invoke(cli, catch_exceptions=None)
    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)


def test_invoke_streams_are_put_back_after_an_exception_that_is_not_caught():
    @click.command()
    def cli():
        raise ValueError("boom")

    before = (sys.stdin, sys.stdout, sys.stderr)

    with pytest.raises(ValueError):
        CliRunner().invoke(cli, catch_exceptions=False)

    assert (sys.stdin, sys.stdout, sys.stderr) == before


@pytest.mark.parametrize(
    ("code", "exit_code", "has_exception", "output"),
    [
        (None, 0, False, "start\n"),
        (0, 0, False, "start\n"),
        (1, 1, True, "start\n"),
        (2, 2, True, "start\n"),
        (255, 255, True, "start\n"),
        (-1, -1, True, "start\n"),
        ("fatal", 1, True, "start\nfatal\n"),
        ("", 1, True, "start\n\n"),
        (2.5, 1, True, "start\n2.5\n"),
        (("a", 1), 1, True, "start\n('a', 1)\n"),
    ],
)
def test_invoke_system_exit_codes(code, exit_code, has_exception, output):
    @click.command()
    def cli():
        click.echo("start")
        sys.exit(code)

    # SystemExit never leaves invoke(), whatever catch_exceptions says.
    result = CliRunner().invoke(cli, catch_exceptions=False)

    assert result.exit_code == exit_code
    assert result.stdout == output
    assert result.stderr == ""
    if has_exception:
        assert isinstance(result.exception, SystemExit)
        assert result.exception.code == code
    else:
        assert result.exception is None


def test_invoke_usage_error_exits_with_2_on_stderr():
    @click.command()
    @click.option("--count", type=int)
    def cli(count):
        click.echo("never")

    result = CliRunner().invoke(cli, ["--count", "many"])

    assert result.exit_code == 2
    assert isinstance(result.exception, SystemExit)
    assert result.exception.code == 2
    assert result.stdout == ""
    assert result.stderr == (
        "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"
        "Error: Invalid value for '--count': 'many' is not a valid integer.\n"
    )
    assert result.output == result.stderr


def test_invoke_click_exception_and_abort_exit_with_1():
    @click.command()
    @click.option("--abort", is_flag=True)
    def cli(abort):
        click.echo("working")
        if abort:
            raise click.Abort()
        raise click.ClickException("it failed")

    runner = CliRunner()

    failed = runner.invoke(cli)
    assert failed.exit_code == 1
    assert isinstance(failed.exception, SystemExit)
    assert failed.stdout == "working\n"
    assert failed.stderr == "Error: it failed\n"
    assert failed.output == "working\nError: it failed\n"

    aborted = runner.invoke(cli, ["--abort"])
    assert aborted.exit_code == 1
    assert isinstance(aborted.exception, SystemExit)
    assert aborted.stdout == "working\n"
    assert aborted.stderr == "Aborted!\n"


def test_invoke_without_standalone_mode_keeps_the_click_exception():
    @click.command()
    def cli():
        raise click.ClickException("it failed")

    result = CliRunner().invoke(cli, standalone_mode=False)

    assert result.exit_code == 1
    assert isinstance(result.exception, click.ClickException)
    assert result.exception.message == "it failed"
    assert result.output == ""

    with pytest.raises(click.ClickException, match="^it failed$"):
        CliRunner().invoke(cli, standalone_mode=False, catch_exceptions=False)


def test_invoke_color_argument_decides_whether_styles_are_kept():
    @click.command()
    def cli():
        click.secho("red", fg="red")
        click.secho("bold", bold=True, err=True)

    runner = CliRunner()

    plain = runner.invoke(cli)
    assert plain.stdout == "red\n"
    assert plain.stderr == "bold\n"

    colored = runner.invoke(cli, color=True)
    assert colored.stdout == "\x1b[31mred\x1b[0m\n"
    assert colored.stderr == "\x1b[1mbold\x1b[0m\n"

    # color=True of one call does not stay for the next.
    assert runner.invoke(cli).output == "red\nbold\n"


HELP_TEXT = (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi"
    " omicron pi rho sigma tau."
)


def test_invoke_help_is_wrapped_at_80_columns():
    @click.command(help=HELP_TEXT)
    @click.option("--text", help="word " * 30)
    def cli(text):
        pass

    result = CliRunner().invoke(cli, ["--help"], env={"COLUMNS": "200"})

    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "  alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi\n"
        "  omicron pi rho sigma tau.\n"
        "\n"
        "Options:\n"
        "  --text TEXT  word word word word word word word word word word word word"
        " word\n"
        "               word word word word word word word word word word word word"
        " word\n"
        "               word word word word\n"
        "  --help       Show this message and exit.\n"
    )
    assert max(len(line) for line in result.output.splitlines()) == 79


def test_invoke_terminal_width_given_in_context_settings():
    @click.command(help=HELP_TEXT)
    def cli():
        pass

    runner = CliRunner()

    narrow = runner.invoke(cli, ["--help"], context_settings={"terminal_width": 40})
    assert narrow.output == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "  alpha beta gamma delta epsilon zeta\n"
        "  eta theta iota kappa lambda mu nu xi\n"
        "  omicron pi rho sigma tau.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )

    # The width of one call is not kept: the next one is back at 80 columns.
    default = runner.invoke(cli, ["--help"])
    assert default.output == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "  alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi\n"
        "  omicron pi rho sigma tau.\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
    )


def test_invoke_group_dispatches_to_subcommand_with_its_arguments():
    @click.group()
    @click.option("--verbose", is_flag=True)
    @click.pass_context
    def tool(ctx, verbose):
        ctx.obj = verbose

    @tool.command()
    @click.argument("target")
    @click.pass_obj
    def build(verbose, target):
        click.echo(f"build {target} verbose={verbose}")

    runner = CliRunner()

    assert runner.invoke(tool, "--verbose build app").output == (
        "build app verbose=True\n"
    )
    assert runner.invoke(tool, ["build", "lib"]).output == "build lib verbose=False\n"

    missing = runner.invoke(tool, ["deploy"])
    assert missing.exit_code == 2
    assert missing.stdout == ""
    assert missing.stderr == (
        "Usage: tool [OPTIONS] COMMAND [ARGS]...\nTry 'tool --help' for help.\n\n"
        "Error: No such command 'deploy'.\n"
    )


def test_runner_rejects_unknown_capture_mode():
    with pytest.raises(ValueError) as excinfo:
        CliRunner(capture="tee")

    assert str(excinfo.value) == (
        "capture='tee' is not valid. Choose from 'sys' or 'fd'."
    )

    # The default mode is accepted when it is named.
    result = CliRunner(capture="sys").invoke(
        click.Command("cli", callback=lambda: click.echo("ok"))
    )
    assert result.output == "ok\n"
