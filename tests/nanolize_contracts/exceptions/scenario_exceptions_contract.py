import io

import click
from click.exceptions import Exit
from click.testing import CliRunner


def make_command():
    @click.command("prog")
    @click.option("--count", "-c", type=int)
    @click.argument("names", nargs=-1, required=True)
    def prog(count, names):
        pass

    return prog


def shown(error):
    stream = io.StringIO()
    error.show(file=stream)
    return stream.getvalue()


def scenario_click_exception_multiline_message_shown():
    return shown(click.ClickException("first line\nsecond line"))


def scenario_click_exception_unicode_message_shown():
    return shown(click.ClickException("café ✓"))


def scenario_click_exception_raised_uncaught():
    raise click.ClickException("left uncaught")


def scenario_file_error_surrogate_filename():
    error = click.FileError("\udcff.txt", hint="denied")
    return [error.ui_filename, error.format_message()]


def scenario_file_error_shown_with_default_hint():
    return shown(click.FileError("dir/sub/a.txt"))


def scenario_bad_parameter_hint_with_quote_in_item():
    return click.BadParameter("nope", param_hint=["it's", '"q"']).format_message()


def scenario_bad_parameter_empty_message_with_hint():
    return click.BadParameter("", param_hint="'--x'").format_message()


def scenario_bad_parameter_variadic_argument_param():
    prog = make_command()
    ctx = click.Context(prog, info_name="prog")
    return click.BadParameter("nope", ctx=ctx, param=prog.params[1]).format_message()


def scenario_missing_parameter_variadic_argument_param():
    prog = make_command()
    error = click.MissingParameter(param=prog.params[1])
    return [error.format_message(), str(error)]


def scenario_missing_parameter_choice_argument_single_choice():
    argument = click.Argument(["shade"], type=click.Choice(["red"]))
    error = click.MissingParameter(param=argument)
    return [error.format_message(), str(error)]


def scenario_missing_parameter_empty_string_message():
    error = click.MissingParameter("", param_hint="'--x'", param_type="option")
    return [error.format_message(), str(error)]


def scenario_missing_parameter_shown_with_context():
    prog = make_command()
    ctx = click.Context(prog, info_name="prog")
    return shown(click.MissingParameter("required here", ctx=ctx, param=prog.params[0]))


def scenario_no_such_option_three_close_possibilities():
    names = ["--forms", "--format", "--formal", "--quiet"]
    error = click.NoSuchOption("--form", possibilities=names)
    return [sorted(error.possibilities), error.format_message()]


def scenario_no_such_option_possibilities_from_generator():
    error = click.NoSuchOption("--foo", possibilities=iter(["--food"]))
    return error.format_message()


def scenario_no_such_command_shown_with_group_context():
    group = click.Group("root")
    ctx = click.Context(group, info_name="root")
    error = click.NoSuchCommand("lists", possibilities=["list", "show"], ctx=ctx)
    return shown(error)


def scenario_bad_option_usage_shown_with_context():
    ctx = click.Context(make_command(), info_name="prog")
    return shown(click.BadOptionUsage("--count", "Option needs a value.", ctx))


def scenario_usage_error_shown_with_three_level_command_path():
    top = click.Context(click.Group("top"), info_name="top")
    mid = click.Context(click.Group("mid"), info_name="mid", parent=top)
    leaf = click.Context(make_command(), info_name="leaf", parent=mid)
    return shown(click.UsageError("deep", leaf))


def scenario_usage_error_shown_twice_to_one_stream():
    ctx = click.Context(make_command(), info_name="prog")
    error = click.UsageError("again", ctx)
    stream = io.StringIO()
    error.show(stream)
    error.show(stream)
    return stream.getvalue()


def scenario_usage_error_created_in_color_context_without_ctx():
    styled = click.style("boom", fg="green", bold=True)
    with click.Context(make_command(), color=True):
        error = click.UsageError(styled)
    return shown(error)


def scenario_exit_with_large_and_negative_codes():
    return [Exit(255).exit_code, Exit(-2).exit_code, Exit(code=0).exit_code]


def scenario_group_unknown_command_exit_and_stderr():
    @click.group()
    def cli():
        pass

    @cli.command()
    def status():
        pass

    result = CliRunner().invoke(cli, ["statue"])
    return [result.exit_code, result.stdout, result.stderr]


def scenario_required_option_missing_exit_and_stderr():
    @click.command()
    @click.option("--need", required=True, type=click.Choice(["a", "b"]))
    def cli(need):
        pass

    result = CliRunner().invoke(cli, [])
    return [result.exit_code, result.stdout, result.stderr]


def scenario_click_exception_after_output_exit_and_streams():
    @click.command()
    def cli():
        click.echo("before")
        raise click.ClickException("after output")

    result = CliRunner().invoke(cli, [])
    return [result.exit_code, result.stdout, result.stderr]


def scenario_exit_inside_group_subcommand_exit_and_streams():
    @click.group()
    def cli():
        pass

    @cli.command()
    def stop():
        click.echo("stopping")
        raise Exit(3)

    result = CliRunner().invoke(cli, ["stop"])
    return [result.exit_code, result.stdout, result.stderr]


def scenario_abort_after_output_exit_and_streams():
    @click.command()
    def cli():
        click.echo("working")
        raise click.Abort()

    result = CliRunner().invoke(cli, [])
    return [result.exit_code, result.stdout, result.stderr]
