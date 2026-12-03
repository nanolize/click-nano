"""Commands, groups, contexts and parameters through the public interface."""

import pytest

import click
from click.core import ParameterSource
from click.core import iter_params_for_processing
from click.testing import CliRunner


@pytest.fixture()
def runner():
    return CliRunner()


def make_cli():
    def callback(name, count, verbose, tag):
        return (name, count, verbose, tag)

    return click.Command(
        "cli",
        callback=callback,
        params=[
            click.Argument(["name"]),
            click.Option(["-c", "--count"], type=int, default=1),
            click.Option(["-v", "--verbose"], count=True),
            click.Option(["-t", "--tag"], multiple=True),
        ],
    )


def test_main_without_standalone_mode_returns_the_callback_value():
    cli = make_cli()

    assert cli.main(["bob"], standalone_mode=False) == ("bob", 1, 0, ())
    assert cli.main(
        ["-vv", "-t", "a", "--count", "3", "-t", "b", "bob", "-v"],
        standalone_mode=False,
    ) == ("bob", 3, 3, ("a", "b"))


def test_main_without_standalone_mode_raises_usage_errors():
    cli = make_cli()

    with pytest.raises(click.MissingParameter) as missing:
        cli.main([], standalone_mode=False)
    assert missing.value.format_message() == "Missing argument 'NAME'."

    with pytest.raises(click.NoSuchOption) as unknown:
        cli.main(["bob", "--nope"], standalone_mode=False)
    assert unknown.value.format_message() == "No such option '--nope'."

    with pytest.raises(click.BadParameter) as bad:
        cli.main(["bob", "-c", "x"], standalone_mode=False)
    assert bad.value.format_message() == (
        "Invalid value for '-c' / '--count': 'x' is not a valid integer."
    )

    with pytest.raises(click.UsageError) as extra:
        cli.main(["bob", "tim"], standalone_mode=False)
    assert extra.value.format_message() == "Got unexpected extra argument (tim)"


def test_main_in_standalone_mode_exits_with_the_status(runner):
    cli = make_cli()

    result = runner.invoke(cli, ["bob"])
    assert result.exit_code == 0
    assert result.output == ""

    result = runner.invoke(cli, [])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS] NAME\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Missing argument 'NAME'.\n"
    )


def test_usage_and_help_text():
    cli = click.Command(
        "cli",
        params=[
            click.Argument(["src"], nargs=-1),
            click.Argument(["dst"]),
            click.Option(["-n", "--num"], type=int, default=2, show_default=True),
            click.Option(["--shout/--no-shout"], help="Be loud."),
        ],
        help="Copy things.",
        epilog="The end.",
    )
    ctx = click.Context(cli, info_name="cp", terminal_width=80)

    assert cli.collect_usage_pieces(ctx) == ["[OPTIONS]", "[SRC]...", "DST"]
    assert cli.get_usage(ctx) == "Usage: cp [OPTIONS] [SRC]... DST"
    assert ctx.get_usage() == "Usage: cp [OPTIONS] [SRC]... DST"
    assert cli.get_help_option_names(ctx) == ["--help"]
    assert cli.get_help(ctx) == (
        "Usage: cp [OPTIONS] [SRC]... DST\n"
        "\n"
        "  Copy things.\n"
        "\n"
        "Options:\n"
        "  -n, --num INTEGER     [default: 2]\n"
        "  --shout / --no-shout  Be loud.\n"
        "  --help                Show this message and exit.\n"
        "\n"
        "  The end."
    )
    assert ctx.get_help() == cli.get_help(ctx)


def test_short_help_is_cut_at_the_limit():
    cli = click.Command("cli", help="One two three four five six. Second sentence.")

    assert cli.get_short_help_str() == "One two three four five six."
    assert cli.get_short_help_str(limit=20) == "One two three..."
    assert click.Command("cli").get_short_help_str() == ""
    assert click.Command("cli", short_help="Short.").get_short_help_str(5) == "Short."


def test_command_and_parameter_repr():
    assert repr(click.Command("cli")) == "<Command cli>"
    assert repr(click.Group("grp")) == "<Group grp>"
    assert repr(click.Option(["--name"])) == "<Option name>"
    assert repr(click.Argument(["name"])) == "<Argument name>"


def test_parameter_sources():
    seen = {}

    def callback(**kwargs):
        ctx = click.get_current_context()
        for name in kwargs:
            seen[name] = ctx.get_parameter_source(name)
        seen["missing"] = ctx.get_parameter_source("missing")
        return kwargs

    cli = click.Command(
        "cli",
        callback=callback,
        params=[
            click.Option(["--a"], default="da"),
            click.Option(["--b"], default="db"),
            click.Option(["--c"], default="dc", envvar="NANOLIZE_COMMANDS_C"),
            click.Option(["--d"], default="dd"),
        ],
    )
    runner = CliRunner(env={"NANOLIZE_COMMANDS_C": "ec"})

    with runner.isolation():
        value = cli.main(
            ["--b", "cb"], standalone_mode=False, default_map={"d": "md"}
        )

    assert value == {"a": "da", "b": "cb", "c": "ec", "d": "md"}
    assert seen == {
        "a": ParameterSource.DEFAULT,
        "b": ParameterSource.COMMANDLINE,
        "c": ParameterSource.ENVIRONMENT,
        "d": ParameterSource.DEFAULT_MAP,
        "missing": None,
    }
    assert click.ParameterSource.COMMANDLINE.name == "COMMANDLINE"
    assert isinstance(ParameterSource.DEFAULT, int)


def test_set_parameter_source_is_read_back():
    ctx = click.Context(click.Command("cli"))

    assert ctx.get_parameter_source("x") is None
    ctx.set_parameter_source("x", ParameterSource.PROMPT)
    assert ctx.get_parameter_source("x") == ParameterSource.PROMPT
    ctx.set_parameter_source("x", ParameterSource.ENVIRONMENT)
    assert ctx.get_parameter_source("x") == ParameterSource.ENVIRONMENT


def test_auto_envvar_prefix_names_the_variable(runner):
    def show(my_opt):
        click.echo(f"opt={my_opt}")

    sub = click.Command(
        "sub", callback=show, params=[click.Option(["--my-opt"], default="none")]
    )
    top = click.Command(
        "top", callback=show, params=[click.Option(["--my-opt"], default="none")]
    )
    group = click.Group("grp", commands=[sub])

    result = runner.invoke(top, [], auto_envvar_prefix="APP", env={"APP_MY_OPT": "x"})
    assert result.output == "opt=x\n"

    result = runner.invoke(top, [], env={"APP_MY_OPT": "x"})
    assert result.output == "opt=none\n"

    result = runner.invoke(
        group,
        ["sub"],
        auto_envvar_prefix="APP",
        env={"APP_SUB_MY_OPT": "y", "APP_MY_OPT": "x"},
    )
    assert result.output == "opt=y\n"

    result = runner.invoke(
        top, ["--my-opt", "cli"], auto_envvar_prefix="APP", env={"APP_MY_OPT": "x"}
    )
    assert result.output == "opt=cli\n"


def test_current_context_stack():
    assert click.get_current_context(silent=True) is None

    with pytest.raises(RuntimeError):
        click.get_current_context()

    outer = click.Context(click.Command("outer"))
    inner = click.Context(click.Command("inner"), parent=outer, info_name="inner")

    with outer:
        assert click.get_current_context() == outer
        with inner.scope():
            assert click.get_current_context() == inner
            assert click.get_current_context().info_name == "inner"
        assert click.get_current_context() == outer

    assert click.get_current_context(silent=True) is None


def test_close_callbacks_run_once_in_reverse_order():
    calls = []
    ctx = click.Context(click.Command("cli"))
    ctx.call_on_close(lambda: calls.append("first"))
    ctx.call_on_close(lambda: calls.append("second"))

    with ctx.scope(cleanup=False):
        pass
    assert calls == []

    assert getattr(ctx, "_depth") == 0  # noqa: B009
    with ctx:
        assert getattr(ctx, "_depth") == 1  # noqa: B009
        with ctx:
            assert getattr(ctx, "_depth") == 2  # noqa: B009
        assert getattr(ctx, "_depth") == 1  # noqa: B009
        assert calls == []
    assert getattr(ctx, "_depth") == 0  # noqa: B009
    assert calls == ["second", "first"]

    ctx.close()
    assert calls == ["second", "first"]

    ctx.call_on_close(lambda: calls.append("third"))
    ctx.close()
    assert calls == ["second", "first", "third"]


def test_with_resource_is_left_when_the_context_closes():
    events = []

    class Resource:
        def __enter__(self):
            events.append("enter")
            return "value"

        def __exit__(self, exc_type, exc_value, tb):
            events.append("exit")

    ctx = click.Context(click.Command("cli"))

    with ctx:
        assert ctx.with_resource(Resource()) == "value"
        assert events == ["enter"]

    assert events == ["enter", "exit"]


def test_objects_and_paths_of_nested_contexts():
    class Config:
        pass

    root = click.Context(click.Group("root"), info_name="root", obj={"k": 1})
    mid = click.Context(click.Group("mid"), parent=root, info_name="mid")
    leaf = click.Context(click.Command("leaf"), parent=mid, info_name="leaf")

    assert leaf.command_path == "root mid leaf"
    assert mid.command_path == "root mid"
    assert root.command_path == "root"
    assert leaf.find_root() == root
    assert root.find_root() == root
    assert leaf.obj == {"k": 1}
    assert leaf.find_object(dict) == {"k": 1}
    assert leaf.find_object(Config) is None

    made = leaf.ensure_object(Config)
    assert isinstance(made, Config)
    assert leaf.obj == made
    assert leaf.ensure_object(Config) == made
    assert mid.find_object(Config) is None

    root.meta["shared"] = "yes"
    assert leaf.meta == {"shared": "yes"}


def test_lookup_default_reads_the_default_map():
    ctx = click.Context(
        click.Command("cli"), default_map={"plain": 1, "lazy": lambda: "made"}
    )

    assert ctx.lookup_default("plain") == 1
    assert ctx.lookup_default("lazy") == "made"
    assert ctx.lookup_default("lazy", call=False)() == "made"
    assert ctx.lookup_default("absent") is None
    assert click.Context(click.Command("cli")).lookup_default("plain") is None


def test_exit_fail_and_abort():
    ctx = click.Context(click.Command("cli"))

    with pytest.raises(click.exceptions.Exit) as exited:
        ctx.exit(3)
    assert exited.value.exit_code == 3

    with pytest.raises(click.exceptions.Exit) as exited:
        ctx.exit()
    assert exited.value.exit_code == 0

    with pytest.raises(click.UsageError) as failed:
        ctx.fail("went wrong")
    assert failed.value.format_message() == "went wrong"
    assert failed.value.ctx == ctx

    with pytest.raises(click.Abort):
        ctx.abort()


def test_invoke_and_forward():
    def target(a, b=5):
        return (a, b)

    other = click.Command(
        "other",
        callback=target,
        params=[click.Option(["--a"], default=1), click.Option(["--b"], default=5)],
    )
    cli = click.Command("cli", params=[click.Option(["--a"], type=int)])
    ctx = cli.make_context("cli", ["--a", "10"])
    assert ctx.params == {"a": 10}

    assert ctx.invoke(target, 7) == (7, 5)
    assert ctx.invoke(target, a=1, b=2) == (1, 2)
    assert ctx.invoke(other) == (1, 5)
    assert ctx.invoke(other, b=9) == (1, 9)
    assert ctx.forward(other) == (10, 5)
    assert ctx.forward(other, b=3) == (10, 3)


def test_group_dispatch(runner):
    group = click.Group("grp")
    group.add_command(click.Command("zeta", callback=lambda: click.echo("zeta ran")))
    group.add_command(
        click.Command("alpha", callback=lambda: click.echo("alpha ran")), name="first"
    )
    ctx = click.Context(group, info_name="grp")

    assert group.list_commands(ctx) == ["first", "zeta"]
    assert group.get_command(ctx, "first").name == "alpha"
    assert group.get_command(ctx, "alpha") is None
    assert group.collect_usage_pieces(ctx) == ["[OPTIONS]", "COMMAND [ARGS]..."]

    name, cmd, rest = group.resolve_command(ctx, ["zeta", "x", "y"])
    assert (name, cmd.name, rest) == ("zeta", "zeta", ["x", "y"])

    assert runner.invoke(group, ["first"]).output == "alpha ran\n"
    assert runner.invoke(group, ["zeta"]).output == "zeta ran\n"

    result = runner.invoke(group, ["nope"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: grp [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'grp --help' for help.\n"
        "\n"
        "Error: No such command 'nope'.\n"
    )

    result = runner.invoke(group, [])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: grp [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  first\n"
        "  zeta\n"
    )


def test_group_without_command_and_result_callback():
    group = click.Group(
        "grp", invoke_without_command=True, callback=lambda: "group value"
    )
    group.add_command(click.Command("one", callback=lambda: 1))

    @group.result_callback()
    def double(value):
        return [value, value]

    assert group.main([], standalone_mode=False) == ["group value", "group value"]
    assert group.main(["one"], standalone_mode=False) == [1, 1]

    @group.result_callback()
    def wrap(value):
        return {"wrapped": value}

    assert group.main(["one"], standalone_mode=False) == {"wrapped": [1, 1]}

    @group.result_callback(replace=True)
    def only(value):
        return ("only", value)

    assert group.main(["one"], standalone_mode=False) == ("only", 1)


def test_chained_group_collects_the_results():
    group = click.Group("grp", chain=True, result_callback=lambda values: values)
    group.add_command(
        click.Command(
            "add", callback=lambda n: ("add", n), params=[click.Argument(["n"])]
        )
    )
    group.add_command(click.Command("end", callback=lambda: "end"))
    ctx = click.Context(group, info_name="grp")

    assert group.collect_usage_pieces(ctx) == [
        "[OPTIONS]",
        "COMMAND1 [ARGS]... [COMMAND2 [ARGS]...]...",
    ]
    assert group.main(["add", "1", "end", "add", "2"], standalone_mode=False) == [
        ("add", "1"),
        "end",
        ("add", "2"),
    ]
    assert group.main(["end"], standalone_mode=False) == ["end"]


def test_command_collection_merges_its_sources(runner):
    one = click.Group("one", commands=[click.Command("a", callback=lambda: 1)])
    two = click.Group(
        "two",
        commands=[
            click.Command("a", callback=lambda: 2),
            click.Command("b", callback=lambda: 3),
        ],
    )
    both = click.CommandCollection("both", sources=[one, two])
    ctx = click.Context(both, info_name="both")

    assert both.list_commands(ctx) == ["a", "b"]
    assert both.main(["a"], standalone_mode=False) == 1
    assert both.main(["b"], standalone_mode=False) == 3
    assert both.get_command(ctx, "c") is None


def test_eager_parameters_are_processed_first():
    a = click.Option(["--a"])
    b = click.Option(["--b"], is_eager=True)
    c = click.Argument(["c"])
    d = click.Option(["--d"], is_eager=True)

    assert iter_params_for_processing([], [a, b, c, d]) == [b, d, a, c]
    assert iter_params_for_processing([c, d, a], [a, b, c, d]) == [d, b, c, a]
    assert iter_params_for_processing([], []) == []


def test_option_flags_and_values(runner):
    def show(**kwargs):
        click.echo(sorted(kwargs.items()))

    cli = click.Command(
        "cli",
        callback=show,
        params=[
            click.Option(["--shout/--no-shout"], default=None),
            click.Option(["--upper", "case"], flag_value="upper"),
            click.Option(["--lower", "case"], flag_value="lower"),
            click.Option(["--point"], nargs=2, type=int),
            click.Option(["-v"], count=True),
        ],
    )

    result = runner.invoke(cli, [])
    assert result.output == (
        "[('case', None), ('point', None), ('shout', None), ('v', 0)]\n"
    )

    result = runner.invoke(cli, ["--no-shout", "--lower", "--point", "1", "2", "-vvv"])
    assert result.output == (
        "[('case', 'lower'), ('point', (1, 2)), ('shout', False), ('v', 3)]\n"
    )

    result = runner.invoke(cli, ["--point", "1"])
    assert result.exit_code == 2
    assert "Error: Option '--point' requires 2 arguments." in result.output

    shout = cli.params[0]
    assert shout.is_flag is True
    assert shout.is_bool_flag is True
    assert shout.opts == ["--shout"]
    assert shout.secondary_opts == ["--no-shout"]
    assert cli.params[1].is_bool_flag is False
    assert cli.params[1].flag_value == "upper"
    assert cli.params[3].is_flag is False


def test_option_callback_and_eagerness(runner):
    order = []

    def record(ctx, param, value):
        order.append(param.name)
        return value.upper() if isinstance(value, str) else value

    cli = click.Command(
        "cli",
        callback=lambda **kwargs: click.echo(sorted(kwargs.items())),
        params=[
            click.Option(["--late"], callback=record, default="l"),
            click.Option(["--early"], callback=record, default="e", is_eager=True),
            click.Option(["--hidden"], callback=record, expose_value=False),
        ],
    )

    result = runner.invoke(cli, ["--late", "x"])
    assert result.output == "[('early', 'E'), ('late', 'X')]\n"
    assert order == ["early", "late", "hidden"]


def test_argument_metavar_and_usage_pieces():
    ctx = click.Context(click.Command("cli"))
    plain = click.Argument(["name"])
    optional = click.Argument(["name"], required=False)
    many = click.Argument(["files"], nargs=-1)
    pair = click.Argument(["pair"], nargs=2, metavar="X Y")

    assert plain.make_metavar(ctx) == "NAME"
    assert optional.make_metavar(ctx) == "[NAME]"
    assert many.make_metavar(ctx) == "[FILES]..."
    assert pair.make_metavar(ctx) == "X Y"
    assert many.get_usage_pieces(ctx) == ["[FILES]..."]
    assert plain.get_error_hint(ctx) == "'NAME'"
    assert plain.spec == "NAME"
    assert plain.required is True
    assert many.required is False
    assert click.Option(["-n", "--num"]).get_error_hint(ctx) == "'-n' / '--num'"
    assert click.Option(["-n", "--num"]).get_usage_pieces(ctx) == []


def test_option_help_record_and_info_dict():
    ctx = click.Context(click.Command("cli"))
    option = click.Option(
        ["-n", "--num"],
        type=int,
        default=3,
        show_default=True,
        envvar="NUM",
        show_envvar=True,
        help="How many.",
        required=True,
    )

    assert option.get_help_spec(ctx) == "-n, --num INTEGER"
    assert option.get_help_record(ctx) == (
        "-n, --num INTEGER",
        "How many.  [env var: NUM; default: 3; required]",
    )
    assert option.get_help_extra(ctx) == {
        "envvars": ("NUM",),
        "default": "3",
        "required": "required",
    }
    assert click.Option(["--gone"], hidden=True).get_help_record(ctx) is None
    assert option.get_default(ctx) == 3
    assert click.Option(["--lazy"], default=lambda: "made").get_default(ctx) == "made"
    assert option.to_info_dict() == {
        "name": "num",
        "param_type_name": "option",
        "opts": ["-n", "--num"],
        "secondary_opts": [],
        "type": {"param_type": "Int", "name": "integer"},
        "required": True,
        "nargs": 1,
        "multiple": False,
        "default": 3,
        "envvar": "NUM",
        "help": "How many.",
        "prompt": None,
        "is_flag": False,
        "flag_value": None,
        "count": False,
        "hidden": False,
    }


def test_command_info_dict():
    cli = click.Command("cli", params=[click.Argument(["name"])], help="Do it.")
    group = click.Group("grp", commands=[cli], chain=True)
    ctx = click.Context(group, info_name="grp")
    info = group.to_info_dict(ctx)

    assert sorted(info) == [
        "chain",
        "commands",
        "deprecated",
        "epilog",
        "help",
        "hidden",
        "name",
        "params",
        "short_help",
    ]
    assert info["name"] == "grp"
    assert info["chain"] is True
    assert sorted(info["commands"]) == ["cli"]
    assert info["commands"]["cli"]["help"] == "Do it."
    assert info["commands"]["cli"]["params"][0] == {
        "name": "name",
        "param_type_name": "argument",
        "opts": ["name"],
        "secondary_opts": [],
        "type": {"param_type": "String", "name": "text"},
        "required": True,
        "nargs": 1,
        "multiple": False,
        "default": None,
        "envvar": None,
        "help": None,
    }
    assert ctx.to_info_dict()["info_name"] == "grp"
    assert ctx.to_info_dict()["command"] == info


def test_deprecated_option_and_command_notices(runner):
    cli = click.Command(
        "cli",
        callback=lambda old: click.echo(f"old={old}"),
        params=[click.Option(["--old"], deprecated="use --new", default="d")],
        deprecated=True,
        help="Do it.",
    )

    result = runner.invoke(cli, ["--old", "x"])
    assert result.exit_code == 0
    assert result.stdout == "old=x\n"
    assert result.stderr == (
        "DeprecationWarning: The option '--old' is deprecated. use --new\n"
        "DeprecationWarning: The command 'cli' is deprecated.\n"
    )

    result = runner.invoke(cli, [])
    assert result.stdout == "old=d\n"
    assert result.stderr == "DeprecationWarning: The command 'cli' is deprecated.\n"


def test_version_attribute_is_deprecated():
    with pytest.warns(DeprecationWarning, match="__version__"):
        value = click.__version__

    assert isinstance(value, str)
    assert value.startswith("8.6.0.dev")
