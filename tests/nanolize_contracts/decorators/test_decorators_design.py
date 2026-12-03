"""Behavior of the decorators that build commands from functions."""
import pytest

import click
from click.decorators import help_option as decorators_help_option
from click.decorators import pass_meta_key
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def test_command_name_is_derived_from_function_name():
    @click.command
    def init_data_command():
        pass

    @click.command()
    def Sync_Now_cmd():
        pass

    @click.command()
    def tools_group():
        pass

    @click.command()
    def tools_grp():
        pass

    @click.command()
    def command():
        pass

    @click.command()
    def run_cmd_cmd():
        pass

    @click.command()
    def plain_name():
        pass

    assert init_data_command.name == "init-data"
    assert Sync_Now_cmd.name == "sync-now"
    assert tools_group.name == "tools"
    assert tools_grp.name == "tools"
    # A lone suffix word is no suffix: there is nothing before it.
    assert command.name == "command"
    # Only one suffix is removed.
    assert run_cmd_cmd.name == "run-cmd"
    assert plain_name.name == "plain-name"


def test_command_explicit_name_is_kept_as_given():
    @click.command("Keep_This_cmd")
    def other():
        pass

    @click.command(name="named")
    def another_command():
        pass

    assert other.name == "Keep_This_cmd"
    assert another_command.name == "named"


def test_command_with_and_without_parentheses_builds_a_command(runner):
    @click.command
    def bare():
        """Bare help."""
        click.echo("bare ran")

    @click.command()
    def called():
        click.echo("called ran")

    assert isinstance(bare, click.Command)
    assert isinstance(called, click.Command)
    assert not isinstance(bare, click.Group)
    assert bare.help == "Bare help."
    assert called.help is None
    assert runner.invoke(bare, []).output == "bare ran\n"
    assert runner.invoke(called, []).output == "called ran\n"


def test_command_help_attribute_overrides_function_documentation(runner):
    @click.command(help="Given help.")
    def cli():
        """Function text."""

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS]\n\n  Given help.\n\nOptions:\n"
        "  --help  Show this message and exit.\n"
    )


def test_command_params_are_in_declaration_order_after_given_params(runner):
    given = click.Option(["--given"])

    @click.command(params=[given])
    @click.option("--first")
    @click.argument("second")
    @click.option("--third")
    def cli(given, first, second, third):
        click.echo(f"{given}|{first}|{second}|{third}")

    assert [p.name for p in cli.params] == ["given", "first", "second", "third"]
    assert isinstance(cli.params[1], click.Option)
    assert isinstance(cli.params[2], click.Argument)
    result = runner.invoke(
        cli, ["--third", "3", "--given", "0", "x", "--first", "1"]
    )
    assert result.output == "0|1|x|3\n"


def test_command_without_decorated_params_has_none():
    @click.command()
    def cli():
        pass

    assert cli.params == []


def test_command_applied_twice_is_refused():
    @click.command()
    def cli():
        pass

    with pytest.raises(TypeError) as info:
        click.command()(cli)
    assert str(info.value) == "Attempted to convert a callback into a command twice."

    with pytest.raises(TypeError):
        click.group()(cli)


def test_command_custom_class_and_forwarded_attributes(runner):
    class Special(click.Command):
        pass

    @click.command("sp", Special, epilog="The end.", short_help="short")
    def one():
        pass

    @click.command(cls=Special, hidden=True)
    def two_cmd():
        pass

    assert isinstance(one, Special)
    assert one.name == "sp"
    assert one.epilog == "The end."
    assert one.short_help == "short"
    assert isinstance(two_cmd, Special)
    assert two_cmd.name == "two"
    assert two_cmd.hidden is True
    assert runner.invoke(one, ["--help"]).output == (
        "Usage: sp [OPTIONS]\n\nOptions:\n"
        "  --help  Show this message and exit.\n\n  The end.\n"
    )


def test_group_with_and_without_parentheses_builds_a_group(runner):
    @click.group
    def tools_group():
        """Tools."""

    @click.group("named", invoke_without_command=True)
    def other():
        click.echo("group ran")

    class Special(click.Group):
        pass

    @click.group(cls=Special)
    def third_grp():
        pass

    @tools_group.command()
    def show_cmd():
        click.echo("shown")

    assert isinstance(tools_group, click.Group)
    assert tools_group.name == "tools"
    assert tools_group.help == "Tools."
    assert other.name == "named"
    assert isinstance(third_grp, Special)
    assert third_grp.name == "third"
    assert runner.invoke(other, []).output == "group ran\n"
    assert runner.invoke(tools_group, ["show"]).output == "shown\n"
    assert tools_group.list_commands(click.Context(tools_group)) == ["show"]


def test_option_and_argument_on_a_finished_command_are_appended(runner):
    @click.command()
    @click.option("--a")
    def cli(**kwargs):
        click.echo(sorted(kwargs.items()))

    returned = click.option("--b", default="B")(cli)
    returned = click.argument("c")(returned)

    assert isinstance(returned, click.Command)
    assert [p.name for p in cli.params] == ["a", "b", "c"]
    result = runner.invoke(cli, ["--a", "1", "x"])
    assert result.output == "[('a', '1'), ('b', 'B'), ('c', 'x')]\n"


def test_option_and_argument_return_the_function_and_forward_attributes(runner):
    def body(count, name):
        return (count, name)

    decorated = click.argument("name", nargs=2)(body)
    decorated = click.option("-c", "--count", type=int, default=3)(decorated)
    # Still a plain function before command() is applied.
    assert not isinstance(decorated, click.Command)
    assert decorated(1, "n") == (1, "n")

    cli = click.command()(decorated)
    assert [p.name for p in cli.params] == ["count", "name"]
    assert cli.params[0].opts == ["-c", "--count"]
    assert cli.params[1].nargs == 2
    result = runner.invoke(cli, ["a", "b"], standalone_mode=False)
    assert result.return_value == (3, ("a", "b"))


def test_option_and_argument_custom_classes():
    class MyOption(click.Option):
        pass

    class MyArgument(click.Argument):
        pass

    @click.command()
    @click.option("--o", cls=MyOption)
    @click.argument("a", cls=MyArgument)
    @click.option("--p")
    def cli(o, a, p):
        pass

    assert isinstance(cli.params[0], MyOption)
    assert isinstance(cli.params[1], MyArgument)
    assert isinstance(cli.params[2], click.Option)
    assert not isinstance(cli.params[2], MyOption)


def test_option_rejects_unknown_attribute():
    with pytest.raises(TypeError):
        click.option("--x", no_such_attribute=1)(lambda x: None)


def test_pass_context_passes_current_context_first(runner):
    @click.command()
    @click.option("--n", default=2)
    @click.pass_context
    def cli(ctx, n):
        """Doc."""
        click.echo(f"{isinstance(ctx, click.Context)} {ctx.info_name} {n}")
        click.echo(ctx.command.name)

    result = runner.invoke(cli, ["--n", "5"], prog_name="tool")
    assert result.output == "True tool 5\ncli\n"
    assert cli.help == "Doc."


def test_pass_context_keeps_function_name_and_fails_without_context():
    @click.pass_context
    def helper(ctx, value):
        return (ctx.info_name, value)

    assert helper.__name__ == "helper"
    with pytest.raises(RuntimeError):
        helper(1)

    cmd = click.Command("probe")
    with click.Context(cmd, info_name="probe"):
        assert helper(7) == ("probe", 7)
        assert helper(value=8) == ("probe", 8)


def test_pass_obj_passes_context_object(runner):
    @click.group()
    @click.pass_context
    def cli(ctx):
        ctx.obj = {"key": "from-group"}

    @cli.command()
    @click.argument("word")
    @click.pass_obj
    def show(obj, word):
        click.echo(f"{obj['key']} {word}")

    assert runner.invoke(cli, ["show", "w"]).output == "from-group w\n"

    @click.command()
    @click.pass_obj
    def alone(obj):
        click.echo(repr(obj))

    assert runner.invoke(alone, []).output == "None\n"
    assert runner.invoke(alone, [], obj=[1, 2]).output == "[1, 2]\n"


class Repo:
    def __init__(self, home="default-home"):
        self.home = home


def test_make_pass_decorator_finds_object_of_type_in_parent_context(runner):
    pass_repo = click.make_pass_decorator(Repo)

    @click.group()
    @click.pass_context
    def cli(ctx):
        ctx.obj = Repo("group-home")

    @cli.group()
    @click.pass_context
    def nested(ctx):
        ctx.obj = "not a repo"

    @nested.command()
    @click.option("--suffix", default="!")
    @pass_repo
    def show(repo, suffix):
        click.echo(repo.home + suffix)

    assert show.callback.__name__ == "show"
    result = runner.invoke(cli, ["nested", "show", "--suffix", "?"])
    assert result.output == "group-home?\n"
    assert result.exit_code == 0


def test_make_pass_decorator_without_object_raises_and_ensure_creates(runner):
    @click.command()
    @click.make_pass_decorator(Repo)
    def missing(repo):
        click.echo(repo.home)

    result = runner.invoke(missing, [])
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == (
        "Managed to invoke callback without a context object of type 'Repo'"
        " existing."
    )
    assert result.exit_code == 1
    # An object of another type does not count.
    result = runner.invoke(missing, [], obj="text")
    assert isinstance(result.exception, RuntimeError)

    @click.command()
    @click.make_pass_decorator(Repo, ensure=True)
    @click.pass_context
    def ensured(ctx, repo):
        click.echo(f"{repo.home} {isinstance(ctx.obj, Repo)} {ctx.obj.home}")

    assert runner.invoke(ensured, []).output == "default-home True default-home\n"
    result = runner.invoke(ensured, [], obj=Repo("given"))
    assert result.output == "given True given\n"


def test_pass_meta_key_passes_value_and_describes_itself(runner):
    pass_value = pass_meta_key("my.key")

    @click.command()
    @click.option("--n", default=1)
    @click.pass_context
    def cli(ctx, n):
        ctx.meta["my.key"] = "stored"
        show(n)

    @pass_value
    def show(value, n):
        click.echo(f"{value} {n}")

    assert show.__name__ == "show"
    assert runner.invoke(cli, ["--n", "4"]).output == "stored 4\n"
    assert pass_value.__doc__ == (
        "Decorator that passes the 'my.key' key from :attr:`click.Context.meta`"
        " as the first argument to the decorated function."
    )
    described = pass_meta_key("my.key", doc_description="the stored thing")
    assert described.__doc__ == (
        "Decorator that passes the stored thing as the first argument to the"
        " decorated function."
    )


def test_pass_meta_key_missing_key_raises_key_error(runner):
    @click.command()
    @pass_meta_key("absent")
    def cli(value):
        click.echo("never")

    result = runner.invoke(cli, [])
    assert isinstance(result.exception, KeyError)
    assert result.exception.args == ("absent",)
    assert result.output == ""


def test_confirmation_option_flag_prompt_and_abort(runner):
    @click.command()
    @click.confirmation_option()
    def drop():
        click.echo("dropped")

    assert [p.name for p in drop.params] == ["yes"]
    assert drop.params[0].expose_value is False

    result = runner.invoke(drop, ["--yes"])
    assert (result.output, result.exit_code) == ("dropped\n", 0)

    result = runner.invoke(drop, [], input="y\n")
    assert result.output == "Do you want to continue? [y/N]: y\ndropped\n"
    assert result.exit_code == 0

    for declined in ("n\n", "\n"):
        result = runner.invoke(drop, [], input=declined)
        assert result.stdout == "Do you want to continue? [y/N]: " + declined
        assert result.stderr == "Aborted!\n"
        assert result.exit_code == 1

    assert runner.invoke(drop, ["--help"]).output == (
        "Usage: drop [OPTIONS]\n\nOptions:\n"
        "  --yes   Confirm the action without prompting.\n"
        "  --help  Show this message and exit.\n"
    )


def test_confirmation_option_custom_declarations_and_prompt(runner):
    @click.command()
    @click.confirmation_option("-f", "--force", prompt="Really?", help="Force it.")
    def drop():
        click.echo("dropped")

    assert runner.invoke(drop, ["-f"]).output == "dropped\n"
    assert runner.invoke(drop, ["--force"]).output == "dropped\n"
    result = runner.invoke(drop, [], input="n\n")
    assert result.stdout == "Really? [y/N]: n\n"
    assert result.exit_code == 1
    result = runner.invoke(drop, ["--yes"])
    assert result.exit_code == 2
    assert "No such option '--yes'." in result.output
    assert "  -f, --force  Force it.\n" in runner.invoke(drop, ["--help"]).output


def test_password_option_prompts_twice_without_echo(runner):
    @click.command()
    @click.password_option()
    def cli(password):
        click.echo(f"pw={password}")

    result = runner.invoke(cli, [], input="s3\ns3\n")
    assert result.output == "Password: \nRepeat for confirmation: \npw=s3\n"
    assert result.exit_code == 0

    assert runner.invoke(cli, ["--password", "x"]).output == "pw=x\n"

    result = runner.invoke(cli, [], input="a\nb\nc\nc\n")
    assert result.output == (
        "Password: \nRepeat for confirmation: \n"
        "Error: The two entered values do not match.\n"
        "Password: \nRepeat for confirmation: \npw=c\n"
    )


def test_password_option_custom_declarations_and_overrides(runner):
    @click.command()
    @click.password_option("--secret", "-s", confirmation_prompt=False)
    def cli(secret):
        click.echo(f"secret={secret}")

    result = runner.invoke(cli, [], input="one\n")
    assert result.output == "Secret: \nsecret=one\n"
    assert runner.invoke(cli, ["-s", "two"]).output == "secret=two\n"
    assert runner.invoke(cli, ["--password", "x"]).exit_code == 2


def test_version_option_prints_message_and_exits_before_body(runner):
    @click.command()
    @click.version_option("1.2.3")
    @click.argument("req")
    def cli(req):
        click.echo("body")

    result = runner.invoke(cli, ["--version"], prog_name="tool")
    assert (result.output, result.exit_code) == ("tool, version 1.2.3\n", 0)
    # Eager: the missing argument is not reported.
    assert result.stderr == ""
    assert runner.invoke(cli, ["x"]).output == "body\n"
    assert runner.invoke(cli, [], prog_name="tool").exit_code == 2
    assert runner.invoke(cli, ["--help"], prog_name="tool").output == (
        "Usage: tool [OPTIONS] REQ\n\nOptions:\n"
        "  --version  Show the version and exit.\n"
        "  --help     Show this message and exit.\n"
    )
    assert [p.name for p in cli.params] == ["version", "req"]
    assert cli.params[0].is_eager is True
    assert cli.params[0].expose_value is False


def test_version_option_custom_declarations_names_and_message(runner):
    @click.command()
    @click.version_option(
        "2.0",
        "-V",
        "--ver",
        prog_name="prog",
        package_name="pkg",
        message="%(prog)s|%(package)s|%(version)s",
    )
    def cli():
        click.echo("body")

    assert runner.invoke(cli, ["-V"]).output == "prog|pkg|2.0\n"
    assert runner.invoke(cli, ["--ver"]).output == "prog|pkg|2.0\n"
    assert runner.invoke(cli, []).output == "body\n"
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 2
    assert "No such option '--version'." in result.output


def test_version_option_uses_root_command_name_in_a_group(runner):
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.version_option("0.1", message="%(prog)s %(version)s")
    def sub():
        click.echo("body")

    result = runner.invoke(cli, ["sub", "--version"], prog_name="root")
    assert result.output == "root 0.1\n"


def test_version_option_unknown_package_raises_runtime_error(runner):
    @click.command()
    @click.version_option(package_name="no-such-dist-zz-0")
    def cli():
        click.echo("body")

    result = runner.invoke(cli, ["--version"])
    assert isinstance(result.exception, RuntimeError)
    assert str(result.exception) == (
        "'no-such-dist-zz-0' is not installed. Try passing 'package_name' instead."
    )
    assert result.output == ""
    # The version is only looked up when the option is used.
    assert runner.invoke(cli, []).output == "body\n"


def test_version_option_is_silent_during_resilient_parsing():
    @click.command()
    @click.version_option("1.0")
    @click.custom_version_option(lambda ctx: "custom", "--custom")
    @click.help_option("--assist")
    def cli():
        pass

    ctx = cli.make_context(
        "cli", ["--version", "--custom", "--assist"], resilient_parsing=True
    )
    assert ctx.params == {}
    assert ctx.args == []


def test_custom_version_option_prints_callback_result(runner):
    seen = []

    def render(ctx):
        seen.append(isinstance(ctx, click.Context))
        return f"{ctx.info_name} built by {ctx.command.name}"

    @click.command()
    @click.custom_version_option(render)
    @click.argument("req")
    def cli(req):
        click.echo("body")

    result = runner.invoke(cli, ["--version"], prog_name="tool")
    assert (result.output, result.exit_code) == ("tool built by cli\n", 0)
    assert seen == [True]
    assert runner.invoke(cli, ["x"]).output == "body\n"
    assert seen == [True]
    assert "  --version  Show the version and exit.\n" in runner.invoke(
        cli, ["--help"]
    ).output


def test_custom_version_option_custom_declarations_and_help(runner):
    @click.command()
    @click.custom_version_option(lambda ctx: "v9", "-V", "--about", help="About.")
    def cli():
        click.echo("body")

    assert runner.invoke(cli, ["-V"]).output == "v9\n"
    assert runner.invoke(cli, ["--about"]).output == "v9\n"
    assert runner.invoke(cli, ["--version"]).exit_code == 2
    assert "  -V, --about  About.\n" in runner.invoke(cli, ["--help"]).output


@pytest.mark.parametrize("make", [click.help_option, decorators_help_option])
def test_help_option_custom_declarations_print_help_and_exit(runner, make):
    @click.command()
    @make("-h", "--assist")
    @click.option("--n", default=1, help="Count.")
    @click.argument("req")
    def cli(n, req):
        """Do it."""
        click.echo("ran")

    expected = (
        "Usage: cli [OPTIONS] REQ\n\n  Do it.\n\nOptions:\n"
        "  -h, --assist  Show this message and exit.\n"
        "  --n INTEGER   Count.\n"
        "  --help        Show this message and exit.\n"
    )
    for flag in ("-h", "--assist", "--help"):
        result = runner.invoke(cli, [flag])
        assert (result.output, result.exit_code) == (expected, 0)
    assert runner.invoke(cli, ["x"]).output == "ran\n"


@pytest.mark.parametrize("make", [click.help_option, decorators_help_option])
def test_help_option_default_declaration_and_custom_help_text(runner, make):
    @click.command()
    @make(help="Explain.")
    def cli():
        click.echo("ran")

    result = runner.invoke(cli, ["--help"])
    assert result.output == "Usage: cli [OPTIONS]\n\nOptions:\n  --help  Explain.\n"
    assert result.exit_code == 0
    assert [p.name for p in cli.params] == ["help"]
    assert cli.params[0].is_eager is True
    assert cli.params[0].expose_value is False
    assert runner.invoke(cli, []).output == "ran\n"
