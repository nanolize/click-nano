"""Inputs to groups, chained groups and contexts; the harness records what
each shows on the original."""

import click
from click.testing import CliRunner


def run(cli, args, **kwargs):
    result = CliRunner().invoke(cli, args, **kwargs)
    return [result.exit_code, result.stdout, result.stderr]


def make_group(**kwargs):
    def callback(**values):
        ctx = click.get_current_context()
        click.echo(f"group {sorted(values.items())} {ctx.invoked_subcommand}")

    group = click.Group("grp", callback=callback, **kwargs)
    group.add_command(
        click.Command(
            "sync",
            callback=lambda force: click.echo(f"sync {force}"),
            params=[click.Option(["--force"], is_flag=True)],
            help="Synchronize the things. More words here.",
        )
    )
    group.add_command(
        click.Command("init", callback=lambda: click.echo("init"), short_help="Start.")
    )
    group.add_command(
        click.Command("secret", callback=lambda: click.echo("secret"), hidden=True)
    )
    return group


def scenario_group_without_arguments_shows_help_and_exits_two():
    return run(make_group(), [], terminal_width=80)


def scenario_group_help_lists_visible_commands():
    return run(make_group(help="Manage."), ["--help"], terminal_width=80)


def scenario_group_runs_subcommand_with_its_option():
    return run(make_group(), ["sync", "--force"])


def scenario_group_runs_hidden_subcommand():
    return run(make_group(), ["secret"])


def scenario_group_unknown_subcommand_with_close_match():
    return run(make_group(), ["sinc"])


def scenario_group_option_after_subcommand_is_refused():
    group = make_group(params=[click.Option(["--debug"], is_flag=True)])
    return [run(group, ["--debug", "init"]), run(group, ["init", "--debug"])]


def scenario_group_invoke_without_command():
    group = make_group(invoke_without_command=True)
    return [run(group, []), run(group, ["init"])]


def scenario_group_no_args_is_help_false_without_command():
    return run(make_group(no_args_is_help=False), [])


def scenario_subcommand_help_shows_full_command_path():
    return run(make_group(), ["sync", "--help"], terminal_width=80)


def scenario_custom_subcommand_metavar_in_usage():
    group = make_group(subcommand_metavar="ACTION")
    return group.get_usage(click.Context(group, info_name="grp"))


def scenario_chain_group_runs_each_subcommand():
    return run(make_group(chain=True), ["init", "sync", "--force", "init"])


def scenario_chain_group_help_usage_line():
    return run(make_group(chain=True), ["--help"], terminal_width=80)


def scenario_chain_group_with_optional_argument_is_refused():
    click.Group("grp", chain=True, params=[click.Argument(["x"], required=False)])


def scenario_chain_group_refuses_group_as_subcommand():
    group = click.Group("grp", chain=True)
    group.add_command(click.Group("inner"))


def scenario_chain_with_nargs_minus_one_subcommand_takes_the_rest():
    group = click.Group("grp", chain=True)
    group.add_command(
        click.Command(
            "all",
            callback=lambda items: click.echo(f"all {items}"),
            params=[click.Argument(["items"], nargs=-1)],
        )
    )
    group.add_command(click.Command("end", callback=lambda: click.echo("end")))
    return run(group, ["end", "all", "a", "end"])


def scenario_result_callback_receives_group_parameters():
    group = click.Group(
        "grp",
        chain=True,
        params=[click.Option(["--times"], type=int, default=2)],
        callback=lambda times: None,
    )
    group.add_command(click.Command("a", callback=lambda: "a"))
    group.add_command(click.Command("b", callback=lambda: "b"))

    @group.result_callback()
    def finish(values, times):
        return values * times

    return group.main(["b", "a"], standalone_mode=False)


def scenario_add_command_without_a_name():
    click.Group("grp").add_command(click.Command(None))


def scenario_group_built_from_a_sequence_of_commands():
    group = click.Group("grp", commands=[click.Command("b"), click.Command("a")])
    ctx = click.Context(group)
    return [group.list_commands(ctx), sorted(group.commands)]


def scenario_group_command_and_group_decorators():
    top = click.Group("top")

    @top.command()
    def first_thing():
        return "first"

    @top.command("renamed", help="Explicit help.")
    def second():
        return "second"

    @top.group()
    def nested():
        return None

    @nested.command
    def leaf():
        return "leaf"

    ctx = click.Context(top)
    return [
        top.list_commands(ctx),
        first_thing.name,
        second.help,
        nested.list_commands(ctx),
        top.main(["nested", "leaf"], standalone_mode=False),
        top.main(["first-thing"], standalone_mode=False),
    ]


def scenario_resolve_command_with_token_normalization():
    group = make_group(context_settings={"token_normalize_func": str.lower})
    ctx = click.Context(group, token_normalize_func=str.lower)
    name, cmd, rest = group.resolve_command(ctx, ["INIT", "x"])
    return [name, cmd.name, rest]


def scenario_resolve_command_unknown_name():
    group = make_group()
    group.resolve_command(click.Context(group, info_name="grp"), ["zzz"])


def scenario_group_parse_args_keeps_subcommand_arguments():
    group = make_group(params=[click.Option(["--debug"], is_flag=True)])
    ctx = click.Context(group, info_name="grp")
    rest = group.parse_args(ctx, ["--debug", "sync", "--force"])
    return [rest, ctx.params, ctx.args]


def scenario_command_collection_help_and_precedence():
    one = click.Group("one", commands=[click.Command("a", help="From one.")])
    two = click.Group(
        "two",
        commands=[click.Command("a", help="From two."), click.Command("b")],
    )
    both = click.CommandCollection("both", sources=[one, two], help="Merged.")
    return run(both, ["--help"], terminal_width=80)


def scenario_group_shell_complete_prefix():
    group = make_group()
    ctx = click.Context(group, info_name="grp")
    return [
        [(item.value, item.help) for item in group.shell_complete(ctx, "s")],
        [(item.value, item.help) for item in group.shell_complete(ctx, "")],
        [(item.value, item.help) for item in group.shell_complete(ctx, "-")],
    ]


def scenario_command_shell_complete_options_skips_hidden_and_used():
    cli = click.Command(
        "cli",
        params=[
            click.Option(["-a", "--alpha"], help="A."),
            click.Option(["--beta"], hidden=True),
            click.Option(["--gamma/--no-gamma"]),
        ],
    )
    ctx = click.Context(cli, info_name="cli")
    return [(item.value, item.help) for item in cli.shell_complete(ctx, "--")]


def scenario_context_inherits_settings_from_parent():
    parent = click.Context(
        click.Group("grp"),
        info_name="grp",
        terminal_width=60,
        max_content_width=70,
        color=True,
        show_default=True,
        help_option_names=["-h"],
        auto_envvar_prefix="APP",
        default_map={"sub": {"name": "mapped"}},
        obj="thing",
    )
    child = click.Context(click.Command("sub"), parent=parent, info_name="sub")
    return [
        child.terminal_width,
        child.max_content_width,
        child.color,
        child.show_default,
        child.help_option_names,
        child.auto_envvar_prefix,
        child.default_map,
        child.obj,
        child.command_path,
        child.lookup_default("name"),
    ]


def scenario_context_defaults_without_parent():
    ctx = click.Context(click.Command("cli"))
    return [
        ctx.info_name,
        ctx.command_path,
        ctx.params,
        ctx.args,
        ctx.obj,
        ctx.auto_envvar_prefix,
        ctx.default_map,
        ctx.invoked_subcommand,
        ctx.terminal_width,
        ctx.max_content_width,
        ctx.allow_extra_args,
        ctx.allow_interspersed_args,
        ctx.ignore_unknown_options,
        ctx.help_option_names,
        ctx.resilient_parsing,
        ctx.color,
        ctx.show_default,
        ctx.meta,
    ]


def scenario_auto_envvar_prefix_with_dash_is_normalized():
    ctx = click.Context(click.Command("cli"), auto_envvar_prefix="my-app")
    return ctx.auto_envvar_prefix


def scenario_get_current_context_outside_any_command():
    click.get_current_context()


def scenario_fail_inside_callback_shows_usage_error():
    def callback():
        click.get_current_context().fail("nothing to do")

    return run(click.Command("cli", callback=callback), [])


def scenario_close_callback_order_after_main():
    events = []

    def callback():
        ctx = click.get_current_context()
        ctx.call_on_close(lambda: events.append("one"))
        ctx.call_on_close(lambda: events.append("two"))
        events.append("body")

    click.Command("cli", callback=callback).main([], standalone_mode=False)
    return events


def scenario_forward_and_invoke_other_command_from_callback():
    def target(count):
        click.echo(f"target {count}")

    other = click.Command(
        "other", callback=target, params=[click.Option(["--count"], default=1)]
    )

    def callback(count):
        ctx = click.get_current_context()
        ctx.forward(other)
        ctx.invoke(other, count=42)
        ctx.invoke(other)

    cli = click.Command(
        "cli", callback=callback, params=[click.Option(["--count"], default=7)]
    )
    return run(cli, [])


def scenario_make_formatter_uses_context_widths():
    ctx = click.Context(click.Command("cli"), terminal_width=60, max_content_width=40)
    formatter = ctx.make_formatter()
    return [formatter.width, formatter.getvalue()]


def scenario_format_help_parts_written_to_a_formatter():
    cli = click.Command(
        "cli",
        params=[click.Argument(["name"], help="Who."), click.Option(["--n"])],
        help="First paragraph.\n\nSecond paragraph.\f\nHidden part.",
        epilog="Epilog here.",
    )
    ctx = click.Context(cli, info_name="cli", terminal_width=80)
    parts = []
    for write in (
        cli.format_usage,
        cli.format_help_text,
        cli.format_arguments,
        cli.format_options,
        cli.format_epilog,
        cli.format_help,
    ):
        formatter = ctx.make_formatter()
        write(ctx, formatter)
        parts.append(formatter.getvalue())
    return parts


def scenario_default_map_for_nested_subcommand():
    group = make_group()
    return run(group, ["sync"], default_map={"sync": {"force": True}})
