"""Inputs to the command-building decorators; what each shows is recorded."""
import click
from click.decorators import pass_meta_key
from click.testing import CliRunner


def shown(result):
    exception = result.exception
    return {
        "stdout": result.stdout,
        "stderr": result.stderr,
        "exit_code": result.exit_code,
        "exception": None if exception is None else type(exception).__name__,
    }


def scenario_command_name_from_upper_case_function_with_grp_suffix():
    @click.command()
    def Load_ALL_Data_grp():
        pass

    return Load_ALL_Data_grp.name


def scenario_command_name_from_function_named_only_cmd():
    @click.command()
    def cmd():
        pass

    return cmd.name


def scenario_command_help_page_with_option_argument_and_docstring():
    @click.command(epilog="See also.")
    @click.option("-c", "--count", type=int, default=2, show_default=True)
    @click.argument("names", nargs=-1)
    def greet_command(count, names):
        """Greet every name."""

    return shown(CliRunner().invoke(greet_command, ["--help"]))


def scenario_command_decorator_on_existing_command():
    @click.command()
    def cli():
        pass

    return click.command()(cli)


def scenario_group_help_page_lists_subcommands():
    @click.group()
    def tools_group():
        """Tools."""

    @tools_group.command()
    def b_cmd():
        """Second."""

    @tools_group.command("a")
    def first():
        """First."""

    return shown(CliRunner().invoke(tools_group, ["--help"]))


def scenario_group_invoked_without_subcommand():
    @click.group()
    def cli():
        click.echo("never")

    @cli.command()
    def sub():
        pass

    return shown(CliRunner().invoke(cli, []))


def scenario_argument_with_two_names():
    return click.argument("a", "b")(lambda a: None)


def scenario_option_without_declarations():
    return click.option()(lambda: None)


def scenario_pass_context_called_outside_any_context():
    @click.pass_context
    def helper(ctx):
        return "never"

    return helper()


def scenario_pass_obj_in_nested_group_without_object():
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.pass_obj
    def sub(obj):
        click.echo(repr(obj))

    return shown(CliRunner().invoke(cli, ["sub"]))


def scenario_make_pass_decorator_ensure_dict_called_twice():
    pass_state = click.make_pass_decorator(dict, ensure=True)

    @pass_state
    def bump(state):
        state["n"] = state.get("n", 0) + 1
        return state["n"]

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo([bump(), bump(), ctx.obj])

    return shown(CliRunner().invoke(cli, []))


def scenario_make_pass_decorator_missing_object_message():
    @click.command()
    @click.make_pass_decorator(list)
    def cli(items):
        pass

    return str(CliRunner().invoke(cli, []).exception)


def scenario_pass_meta_key_generated_description_for_key_with_quote():
    return pass_meta_key("it's").__doc__


def scenario_pass_meta_key_outside_any_context():
    @pass_meta_key("k")
    def helper(value):
        return value

    return helper()


def scenario_confirmation_option_invalid_then_yes():
    @click.command()
    @click.confirmation_option()
    def drop():
        click.echo("dropped")

    return shown(CliRunner().invoke(drop, [], input="maybe\nyes\n"))


def scenario_confirmation_option_end_of_input():
    @click.command()
    @click.confirmation_option(prompt="Sure?")
    def drop():
        click.echo("dropped")

    return shown(CliRunner().invoke(drop, [], input=""))


def scenario_password_option_empty_input_then_value():
    @click.command()
    @click.password_option()
    def cli(password):
        click.echo(password)

    return shown(CliRunner().invoke(cli, [], input="\npw\npw\n"))


def scenario_password_option_help_page_with_help_text():
    @click.command()
    @click.password_option("--token", help="API token.")
    def cli(token):
        pass

    return shown(CliRunner().invoke(cli, ["--help"]))


def scenario_version_option_empty_version_string():
    @click.command()
    @click.version_option("")
    def cli():
        pass

    return shown(CliRunner().invoke(cli, ["--version"], prog_name="tool"))


def scenario_version_option_message_with_unknown_key():
    @click.command()
    @click.version_option("1.0", message="%(name)s")
    def cli():
        pass

    return shown(CliRunner().invoke(cli, ["--version"]))


def scenario_version_option_given_twice_on_command_line():
    @click.command()
    @click.version_option("1.0", prog_name="p")
    def cli():
        click.echo("body")

    return shown(CliRunner().invoke(cli, ["--version", "--version"]))


def scenario_version_option_unknown_package_with_dotted_name():
    @click.command()
    @click.version_option(package_name="no_such_pkg_zz.sub")
    def cli():
        pass

    return str(CliRunner().invoke(cli, ["--version"]).exception)


def scenario_version_option_before_help_option_on_command_line():
    @click.command()
    @click.version_option("3.1")
    def cli():
        pass

    return shown(CliRunner().invoke(cli, ["--version", "--help"], prog_name="t"))


def scenario_custom_version_callback_gives_empty_text():
    @click.command()
    @click.custom_version_option(lambda ctx: "")
    def cli():
        click.echo("body")

    return shown(CliRunner().invoke(cli, ["--version"]))


def scenario_custom_version_callback_fails_with_usage_error():
    def render(ctx):
        raise click.UsageError("no version here", ctx)

    @click.command()
    @click.custom_version_option(render)
    def cli():
        pass

    return shown(CliRunner().invoke(cli, ["--version"], prog_name="tool"))


def scenario_help_option_on_group_subcommand():
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.help_option("-q")
    @click.argument("req")
    def sub(req):
        """Sub help."""

    return shown(CliRunner().invoke(cli, ["sub", "-q"], prog_name="root"))


def scenario_help_option_hidden():
    @click.command()
    @click.help_option("--assist", hidden=True)
    def cli():
        pass

    return [
        shown(CliRunner().invoke(cli, ["--assist"])),
        [p.name for p in cli.params],
    ]
