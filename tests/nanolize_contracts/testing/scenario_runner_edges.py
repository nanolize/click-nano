"""Inputs at the edges of CliRunner, BytesIOCopy and StreamMixer."""

import io
import os
import sys

import click
from click.testing import BytesIOCopy
from click.testing import CliRunner
from click.testing import StreamMixer


def show(result):
    return {
        "exit_code": result.exit_code,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "output": result.output,
        "exception": repr(result.exception),
        "return_value": repr(result.return_value),
    }


def scenario_missing_required_argument():
    @click.command()
    @click.argument("name")
    def cli(name):
        click.echo(name)

    return show(CliRunner().invoke(cli))


def scenario_help_of_group_with_two_commands():
    @click.group()
    def tool():
        """A tool."""

    @tool.command()
    def build():
        """Build it."""

    @tool.command()
    def clean():
        """Clean it."""

    return show(CliRunner().invoke(tool, "--help"))


def scenario_group_invoked_without_arguments():
    @click.group()
    def tool():
        """A tool."""

    @tool.command()
    def build():
        """Build it."""

    return show(CliRunner().invoke(tool))


def scenario_confirm_answered_yes_then_default_on_empty_line():
    @click.command()
    def cli():
        first = click.confirm("Continue?")
        second = click.confirm("Again?", default=True)
        click.echo(f"{first} {second}")

    return show(CliRunner().invoke(cli, input="y\n\n"))


def scenario_confirm_with_abort_answered_no():
    @click.command()
    def cli():
        click.confirm("Continue?", abort=True)
        click.echo("never")

    return show(CliRunner().invoke(cli, input="n\n"))


def scenario_prompt_default_taken_on_empty_line():
    @click.command()
    def cli():
        value = click.prompt("Name", default="nobody")
        click.echo(f"name={value}")

    return show(CliRunner().invoke(cli, input="\n"))


def scenario_prompt_integer_invalid_then_valid():
    @click.command()
    def cli():
        value = click.prompt("Count", type=int)
        click.echo(f"count={value}")

    return show(CliRunner().invoke(cli, input="many\n3\n"))


def scenario_hidden_prompt_with_confirmation():
    @click.command()
    @click.password_option()
    def cli(password):
        click.echo(f"password={password}")

    return show(CliRunner().invoke(cli, input="secret\nsecret\n"))


def scenario_prompt_input_with_crlf_line_endings():
    @click.command()
    def cli():
        first = click.prompt("First")
        second = click.prompt("Second")
        click.echo(repr((first, second)))

    return show(CliRunner().invoke(cli, input=b"one\r\ntwo\r\n"))


def scenario_echo_stdin_lines_iterated_as_text():
    @click.command()
    def cli():
        click.echo(repr(list(sys.stdin)))

    return show(CliRunner(echo_stdin=True).invoke(cli, input="bar\nbaz\n\x04"))


def scenario_echo_stdin_control_byte_inside_a_line():
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.buffer.read()))

    return show(CliRunner(echo_stdin=True).invoke(cli, input="bar\x04baz\n"))


def scenario_echo_stdin_input_of_one_control_byte():
    @click.command()
    def cli():
        click.echo(repr(sys.stdin.buffer.read()))

    return show(CliRunner(echo_stdin=True).invoke(cli, input="\x1a"))


def scenario_echo_stdin_hidden_prompt():
    @click.command()
    def cli():
        value = click.prompt("Secret", hide_input=True)
        click.echo(f"len={len(value)}")

    return show(CliRunner(echo_stdin=True).invoke(cli, input="hunter2\n"))


def scenario_echo_stdin_python_input_function():
    @click.command()
    def cli():
        value = input("Foo: ")
        click.echo(f"foo={value}")

    return show(CliRunner(echo_stdin=True).invoke(cli, input="bar bar\n"))


def scenario_exception_with_non_ascii_message():
    @click.command()
    def cli():
        click.echo("d\xe9but")
        raise LookupError("introuvable: €")

    return show(CliRunner().invoke(cli))


def scenario_exit_with_bytes_code():
    @click.command()
    def cli():
        sys.exit(b"raw")

    return show(CliRunner().invoke(cli))


def scenario_context_exit_with_code_3():
    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo("leaving")
        ctx.exit(3)

    return show(CliRunner().invoke(cli))


def scenario_context_exit_with_code_3_not_standalone():
    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo("leaving")
        ctx.exit(3)

    return show(CliRunner().invoke(cli, standalone_mode=False))


def scenario_keyboard_interrupt_in_command():
    @click.command()
    def cli():
        click.echo("working")
        raise KeyboardInterrupt()

    return show(CliRunner().invoke(cli))


def scenario_abort_not_standalone():
    @click.command()
    def cli():
        raise click.Abort()

    return show(CliRunner().invoke(cli, standalone_mode=False))


def scenario_stderr_character_outside_charset_is_escaped():
    @click.command()
    def cli():
        click.echo("price €5", err=True)

    result = CliRunner(charset="latin-1").invoke(cli)
    return [show(result), result.stderr_bytes, result.output_bytes]


def scenario_charset_utf16_output_bytes():
    @click.command()
    def cli():
        click.echo("hi")

    result = CliRunner(charset="utf-16-le").invoke(cli)
    return [show(result), result.stdout_bytes]


def scenario_print_without_flush_is_collected():
    @click.command()
    def cli():
        print("to stdout", end="")
        print("to stderr", end="", file=sys.stderr)

    return show(CliRunner().invoke(cli))


def scenario_args_string_with_unclosed_quote():
    @click.command()
    @click.argument("words", nargs=-1)
    def cli(words):
        click.echo(repr(words))

    return show(CliRunner().invoke(cli, "one 'two"))


def scenario_args_string_with_option_and_quoted_value():
    @click.command()
    @click.option("--name")
    @click.argument("rest", nargs=-1)
    def cli(name, rest):
        click.echo(repr((name, rest)))

    return show(CliRunner().invoke(cli, "--name 'Ann Lee' -- --not-an-option \"\""))


def scenario_invoke_inside_invoke():
    @click.command()
    def inner():
        click.echo("inner out")
        click.echo("inner err", err=True)

    @click.command()
    def outer():
        click.echo("outer before")
        result = CliRunner().invoke(inner)
        click.echo(f"inner gave {result.output!r}")

    return show(CliRunner().invoke(outer))


def scenario_same_runner_after_failed_call():
    @click.command()
    @click.option("--fail", is_flag=True)
    def cli(fail):
        click.echo("start")
        if fail:
            raise OSError(5, "broken")
        click.echo("end")

    runner = CliRunner()
    return [
        show(runner.invoke(cli, ["--fail"])),
        show(runner.invoke(cli)),
        show(runner.invoke(cli, ["--fail"])),
    ]


def scenario_env_none_for_variable_that_is_not_set():
    @click.command()
    def cli():
        click.echo(repr(os.environ.get("NANOLIZE_NEVER_SET_VARIABLE")))

    result = CliRunner().invoke(cli, env={"NANOLIZE_NEVER_SET_VARIABLE": None})
    return [show(result), os.environ.get("NANOLIZE_NEVER_SET_VARIABLE")]


def scenario_option_from_environment_given_to_runner():
    @click.command()
    @click.option("--name", envvar="NANOLIZE_SCENARIO_NAME", default="nobody")
    def cli(name):
        click.echo(name)

    runner = CliRunner(env={"NANOLIZE_SCENARIO_NAME": "from runner"})
    return [
        show(runner.invoke(cli)),
        show(runner.invoke(cli, env={"NANOLIZE_SCENARIO_NAME": "from call"})),
        show(runner.invoke(cli, env={"NANOLIZE_SCENARIO_NAME": None})),
    ]


def scenario_colored_error_output_with_color_true():
    @click.command()
    def cli():
        click.secho("warn", fg="yellow", bold=True, err=True)
        click.echo(click.style("ok", fg="green"))

    runner = CliRunner()
    return [show(runner.invoke(cli, color=True)), show(runner.invoke(cli))]


def scenario_help_with_terminal_width_30_in_context_settings():
    @click.command()
    @click.option("--name", help="The name of the person who is greeted by it.")
    def cli(name):
        """Greets a person by name, several times if that is asked for."""

    return show(
        CliRunner().invoke(cli, ["--help"], context_settings={"terminal_width": 30})
    )


def scenario_capture_mode_none():
    return CliRunner(capture=None)


def scenario_make_env_overrides_on_runner_env():
    runner = CliRunner(env={"B": "runner", "A": "runner", "GONE": None})
    made = runner.make_env({"C": "call", "B": None})
    return sorted(made.items(), key=lambda item: item[0])


def scenario_default_prog_name_of_group_and_unnamed_command():
    runner = CliRunner()
    return [
        runner.get_default_prog_name(click.Group("tools")),
        runner.get_default_prog_name(click.Command(None)),
    ]


def scenario_isolation_inside_isolation():
    outer_runner = CliRunner()
    inner_runner = CliRunner()

    with outer_runner.isolation(input="outer input") as outer:
        click.echo("outer 1")
        with inner_runner.isolation(input="inner input") as inner:
            click.echo("inner")
            inner_read = sys.stdin.read()
        click.echo("outer 2")
        outer_read = sys.stdin.read()

    return [
        [stream.getvalue() for stream in outer],
        [stream.getvalue() for stream in inner],
        inner_read,
        outer_read,
    ]


def scenario_bytesiocopy_write_after_target_closed():
    target = io.BytesIO()
    copier = BytesIOCopy(copy_to=target)
    copier.write(b"kept")
    target.close()

    try:
        copier.write(b"lost")
    except ValueError as error:
        return [type(error).__name__, copier.getvalue(), copier.closed]

    return ["no error", copier.getvalue(), copier.closed]


def scenario_streammixer_stdout_closed_then_stderr_written():
    mixer = StreamMixer()
    mixer.stdout.write(b"out")
    mixer.stdout.close()
    mixer.stderr.write(b"err")
    mixer.stderr.flush()

    return [
        mixer.stdout.closed,
        mixer.stderr.closed,
        mixer.output.closed,
        mixer.stderr.getvalue(),
        mixer.output.getvalue(),
    ]


def scenario_streammixer_seek_on_stdout_does_not_move_output():
    mixer = StreamMixer()
    mixer.stdout.write(b"abcdef")
    mixer.stdout.seek(0)
    mixer.stdout.write(b"XY")
    mixer.stderr.write(b"!")

    return [
        mixer.stdout.getvalue(),
        mixer.stderr.getvalue(),
        mixer.output.getvalue(),
    ]
