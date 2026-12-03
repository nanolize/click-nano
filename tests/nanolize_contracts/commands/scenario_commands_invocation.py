"""Inputs to commands, options and arguments; the harness records what each
shows on the original."""

import click
from click.testing import CliRunner


def run(cli, args, **kwargs):
    result = CliRunner().invoke(cli, args, **kwargs)
    return [result.exit_code, result.stdout, result.stderr]


def make_cli(**kwargs):
    def callback(**values):
        click.echo(sorted(values.items()))

    return click.Command("cli", callback=callback, **kwargs)


def scenario_no_parameters_no_arguments():
    return run(make_cli(), [])


def scenario_help_of_command_without_parameters():
    return run(make_cli(help="Say nothing."), ["--help"], terminal_width=80)


def scenario_no_args_is_help_with_empty_args():
    cli = make_cli(no_args_is_help=True, params=[click.Argument(["name"])])
    return run(cli, [], terminal_width=80)


def scenario_help_option_disabled():
    return run(make_cli(add_help_option=False), ["--help"])


def scenario_custom_help_option_names():
    cli = make_cli(context_settings={"help_option_names": ["-h", "--assist"]})
    return run(cli, ["-h"], terminal_width=80)


def scenario_option_given_twice_last_wins():
    cli = make_cli(params=[click.Option(["--name"])])
    return run(cli, ["--name", "a", "--name", "b"])


def scenario_option_with_equals_and_empty_value():
    cli = make_cli(params=[click.Option(["--name"])])
    return run(cli, ["--name="])


def scenario_option_missing_its_value():
    cli = make_cli(params=[click.Option(["--name"])])
    return run(cli, ["--name"])


def scenario_short_options_combined_with_attached_value():
    cli = make_cli(
        params=[
            click.Option(["-a"], is_flag=True),
            click.Option(["-b"], is_flag=True),
            click.Option(["-n"], type=int),
        ]
    )
    return run(cli, ["-abn3"])


def scenario_double_dash_ends_options():
    cli = make_cli(
        params=[click.Option(["--name"]), click.Argument(["rest"], nargs=-1)]
    )
    return run(cli, ["--name", "x", "--", "--name", "y"])


def scenario_option_prefix_abbreviation():
    cli = make_cli(params=[click.Option(["--verbose"], is_flag=True)])
    return run(cli, ["--verb"])


def scenario_misspelled_option_suggestion():
    cli = make_cli(params=[click.Option(["--verbose"], is_flag=True)])
    return run(cli, ["--verbos"])


def scenario_multiple_option_empty_and_filled():
    cli = make_cli(params=[click.Option(["-t"], multiple=True, type=int)])
    return [run(cli, []), run(cli, ["-t", "1", "-t", "2"])]


def scenario_multiple_option_with_nargs_two():
    cli = make_cli(params=[click.Option(["-p"], multiple=True, nargs=2)])
    return run(cli, ["-p", "a", "b", "-p", "c", "d"])


def scenario_count_option_with_default():
    cli = make_cli(params=[click.Option(["-v"], count=True, default=2)])
    return [run(cli, []), run(cli, ["-v"]), run(cli, ["-vvv"])]


def scenario_required_option_missing():
    cli = make_cli(params=[click.Option(["-n", "--num"], required=True, type=int)])
    return run(cli, [])


def scenario_option_envvar_list_first_set_wins():
    cli = make_cli(params=[click.Option(["--name"], envvar=["NZ_ONE", "NZ_TWO"])])
    return [
        run(cli, [], env={"NZ_TWO": "two"}),
        run(cli, [], env={"NZ_ONE": "one", "NZ_TWO": "two"}),
        run(cli, [], env={"NZ_ONE": "", "NZ_TWO": "two"}),
    ]


def scenario_multiple_option_from_envvar_split_on_whitespace():
    cli = make_cli(params=[click.Option(["-t"], multiple=True, envvar="NZ_TAGS")])
    return run(cli, [], env={"NZ_TAGS": "a b  c"})


def scenario_bool_flag_from_envvar_values():
    cli = make_cli(params=[click.Option(["--shout/--no-shout"], envvar="NZ_SHOUT")])
    return [
        run(cli, [], env={"NZ_SHOUT": value})
        for value in ["1", "true", "off", "no", "", "maybe"]
    ]


def scenario_flag_value_options_sharing_a_name():
    cli = make_cli(
        params=[
            click.Option(["--upper", "case"], flag_value="upper", default=True),
            click.Option(["--lower", "case"], flag_value="lower"),
        ]
    )
    return [run(cli, []), run(cli, ["--lower"]), run(cli, ["--lower", "--upper"])]


def scenario_prompt_for_missing_option():
    cli = make_cli(params=[click.Option(["--name"], prompt=True)])
    return [run(cli, [], input="bob\n"), run(cli, ["--name", "tim"], input="bob\n")]


def scenario_prompt_with_default_and_empty_input():
    cli = make_cli(params=[click.Option(["--name"], prompt="Your name", default="x")])
    return run(cli, [], input="\n")


def scenario_prompt_with_confirmation_mismatch_then_match():
    cli = make_cli(
        params=[click.Option(["--pw"], prompt=True, confirmation_prompt=True)]
    )
    return run(cli, [], input="a\nb\nc\nc\n")


def scenario_prompt_aborted_at_end_of_input():
    cli = make_cli(params=[click.Option(["--name"], prompt=True)])
    return run(cli, [], input="")


def scenario_optional_prompt_value_flag_without_value():
    cli = make_cli(
        params=[click.Option(["--name"], prompt=True, prompt_required=False)]
    )
    return [
        run(cli, [], input="bob\n"),
        run(cli, ["--name"], input="bob\n"),
        run(cli, ["--name", "tim"], input="bob\n"),
    ]


def scenario_argument_nargs_minus_one_before_fixed_argument():
    cli = make_cli(
        params=[click.Argument(["src"], nargs=-1), click.Argument(["dst"])]
    )
    return [run(cli, ["a"]), run(cli, ["a", "b", "c"]), run(cli, [])]


def scenario_argument_nargs_two_given_one():
    cli = make_cli(params=[click.Argument(["pair"], nargs=2)])
    return run(cli, ["a"])


def scenario_argument_with_default_and_envvar():
    cli = make_cli(params=[click.Argument(["name"], default="d", envvar="NZ_NAME")])
    return [run(cli, []), run(cli, [], env={"NZ_NAME": "e"}), run(cli, ["c"])]


def scenario_argument_type_conversion_failure():
    cli = make_cli(params=[click.Argument(["num"], type=int)])
    return run(cli, ["x"])


def scenario_callback_raising_bad_parameter():
    def check(ctx, param, value):
        if value < 0:
            raise click.BadParameter("must not be negative")
        return value

    cli = make_cli(params=[click.Option(["--num"], type=int, callback=check)])
    return [run(cli, ["--num", "-1"]), run(cli, ["--num", "1"])]


def scenario_eager_option_exits_before_required_argument():
    def stop(ctx, param, value):
        if value:
            click.echo("stopped")
            ctx.exit(4)

    cli = make_cli(
        params=[
            click.Argument(["name"]),
            click.Option(["--stop"], is_flag=True, is_eager=True, callback=stop),
        ]
    )
    return [run(cli, ["--stop"]), run(cli, [])]


def scenario_deprecated_command_help_and_run():
    cli = make_cli(deprecated="Use other instead.", help="Do it.")
    return [run(cli, ["--help"], terminal_width=80), run(cli, [])]


def scenario_deprecated_option_in_help():
    cli = make_cli(params=[click.Option(["--old"], deprecated=True, help="Old one.")])
    return run(cli, ["--help"], terminal_width=80)


def scenario_deprecated_required_option_is_refused():
    click.Option(["--old"], deprecated=True, required=True)


def scenario_option_without_declarations():
    click.Option([])


def scenario_argument_with_two_declarations():
    click.Argument(["a", "b"])


def scenario_count_option_with_multiple():
    click.Option(["-v"], count=True, multiple=True)


def scenario_nargs_minus_one_option():
    click.Option(["--x"], nargs=-1)


def scenario_secondary_flag_on_non_boolean_option():
    click.Option(["--a/--b"], type=int, is_flag=False)


def scenario_show_default_variants_in_help():
    cli = make_cli(
        params=[
            click.Option(["--a"], default=1, show_default=True),
            click.Option(["--b"], default="x", show_default="computed"),
            click.Option(["--c/--no-c"], default=True, show_default=True),
            click.Option(["--d"], multiple=True, default=["p", "q"], show_default=True),
            click.Option(["--e"], default=5),
            click.Option(["--f"], type=click.IntRange(1, 9), help="Ranged."),
        ],
    )
    return run(cli, ["--help"], terminal_width=80)


def scenario_show_default_from_context_settings():
    cli = make_cli(
        params=[click.Option(["--a"], default=1)],
        context_settings={"show_default": True},
    )
    return run(cli, ["--help"], terminal_width=80)


def scenario_ignore_unknown_options_and_extra_args():
    def callback(name):
        ctx = click.get_current_context()
        click.echo([name, ctx.args])

    cli = click.Command(
        "cli",
        callback=callback,
        params=[click.Option(["--name"])],
        context_settings={"ignore_unknown_options": True, "allow_extra_args": True},
    )
    return run(cli, ["--other", "x", "--name", "n", "y"])


def scenario_interspersed_args_disabled():
    cli = make_cli(
        params=[click.Option(["--name"]), click.Argument(["rest"], nargs=-1)],
        context_settings={"allow_interspersed_args": False},
    )
    return run(cli, ["a", "--name", "n"])


def scenario_token_normalize_func_lowercases():
    cli = make_cli(
        params=[click.Option(["--name"])],
        context_settings={"token_normalize_func": str.lower},
    )
    return run(cli, ["--NAME", "x"])


def scenario_callback_raises_click_exception():
    def callback():
        raise click.ClickException("it broke")

    return run(click.Command("cli", callback=callback), [])


def scenario_callback_calls_abort():
    def callback():
        click.get_current_context().abort()

    return run(click.Command("cli", callback=callback), [])


def scenario_callback_exits_with_code_seven():
    def callback():
        click.get_current_context().exit(7)

    return run(click.Command("cli", callback=callback), [])


def scenario_main_non_standalone_exit_code_is_returned():
    def callback():
        click.get_current_context().exit(7)

    return click.Command("cli", callback=callback).main([], standalone_mode=False)


def scenario_command_called_with_python_arguments():
    cli = click.Command(
        "cli", callback=lambda name: ("got", name), params=[click.Argument(["name"])]
    )
    return cli(["bob"], standalone_mode=False)


def scenario_make_context_then_invoke():
    cli = click.Command(
        "cli",
        callback=lambda name, n: (name, n),
        params=[click.Argument(["name"]), click.Option(["-n"], type=int, default=4)],
    )
    ctx = cli.make_context("prog", ["bob"])
    with ctx:
        value = cli.invoke(ctx)
    return [ctx.info_name, ctx.params, ctx.args, value]


def scenario_make_context_with_resilient_parsing_and_missing_argument():
    cli = click.Command("cli", params=[click.Argument(["name"], type=int)])
    ctx = cli.make_context("prog", ["--nope", "x"], resilient_parsing=True)
    return [ctx.params, ctx.args]


def scenario_info_dict_of_command_with_flag_and_argument():
    cli = click.Command(
        "cli",
        params=[
            click.Option(["--shout/--no-shout"], default=False, help="Loud."),
            click.Argument(["names"], nargs=-1, envvar="NZ_NAMES"),
        ],
        help="Greet.",
        epilog="Bye.",
        short_help="Hi.",
        hidden=True,
    )
    return click.Context(cli, info_name="prog").to_info_dict()


def scenario_type_cast_value_with_nargs_and_multiple():
    ctx = click.Context(click.Command("cli"))
    pair = click.Option(["-p"], nargs=2, type=int)
    many = click.Option(["-m"], multiple=True, type=int)
    return [
        pair.type_cast_value(ctx, ["1", "2"]),
        many.type_cast_value(ctx, ["1", "2", "3"]),
        many.type_cast_value(ctx, []),
        click.Option(["-x"], type=float).type_cast_value(ctx, "1.5"),
        click.Option(["-x"]).type_cast_value(ctx, None),
    ]


def scenario_type_cast_value_wrong_number_of_values():
    ctx = click.Context(click.Command("cli"))
    click.Option(["-p"], nargs=2, type=int).type_cast_value(ctx, ["1"])


def scenario_value_is_missing_for_each_kind_of_value():
    plain = click.Option(["-x"])
    many = click.Option(["-m"], multiple=True)
    unset = click.Option(["-u"]).default
    return [
        plain.value_is_missing(unset),
        plain.value_is_missing(None),
        plain.value_is_missing(""),
        plain.value_is_missing(()),
        many.value_is_missing(()),
        many.value_is_missing(("a",)),
    ]
