"""Edges of resolving and formatting completions, one input a function."""

import os

from click.core import Argument
from click.core import Command
from click.core import Group
from click.core import Option
from click.shell_completion import CompletionItem
from click.shell_completion import FishComplete
from click.shell_completion import PowerShellComplete
from click.shell_completion import shell_complete
from click.shell_completion import ShellComplete
from click.shell_completion import split_arg_string
from click.testing import CliRunner
from click.types import Choice
from click.types import File
from click.types import Path


def fields(cli, args, incomplete):
    comp = ShellComplete(cli, {}, cli.name, "_COMP")
    return [[i.value, i.type, i.help] for i in comp.get_completions(args, incomplete)]


def through_environment(cli, shell, words, cword):
    env = {
        f"_{cli.name.upper()}_COMPLETE": f"{shell}_complete",
        "COMP_WORDS": words,
        "COMP_CWORD": cword,
    }
    result = CliRunner().invoke(cli, env=env)
    return [result.exit_code, result.output]


def completion_args(cls, words, cword):
    saved = {name: os.environ.get(name) for name in ("COMP_WORDS", "COMP_CWORD")}
    os.environ.update({"COMP_WORDS": words, "COMP_CWORD": cword})

    try:
        args, incomplete = cls(Command("cli"), {}, "cli", "VAR").get_completion_args()
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ.update({name: value})

    return [args, incomplete]


def make_tool():
    return Group(
        "tool",
        params=[
            Option(["-v", "--verbose"], count=True, help="More output."),
            Option(["--config"], type=Path(dir_okay=False), help="Config file."),
        ],
        commands=[
            Command(
                "build",
                help="Build it.\n\nIn several steps.",
                params=[
                    Option(["--target"], type=Choice(["debug", "release"])),
                    Option(["--jobs", "-j"], type=int, help="Parallel\njobs\tcount."),
                    Option(["--out"], type=Path(file_okay=False)),
                    Option(["--log"], type=File("w")),
                    Argument(["names"], nargs=-1, type=Choice(["core", "docs:api"])),
                ],
            ),
            Command("clean", short_help="Remove: all"),
            Command("x:y", help="Colon: here."),
        ],
    )


def scenario_fields_of_group_commands():
    return fields(make_tool(), [], "")


def scenario_fields_of_group_options():
    return fields(make_tool(), [], "-")


def scenario_fields_of_subcommand_options():
    return fields(make_tool(), ["build"], "-")


def scenario_fields_of_subcommand_options_after_count_option_twice():
    return fields(make_tool(), ["-v", "-v", "build", "--jobs", "2"], "--")


def scenario_fields_of_file_option_value():
    return fields(make_tool(), ["build", "--log"], "out/lo")


def scenario_fields_of_group_path_option_with_equals():
    return fields(make_tool(), [], "--config=etc/")


def scenario_fields_of_int_option_value():
    return fields(make_tool(), ["build", "--jobs"], "")


def scenario_fields_of_variadic_argument_after_options():
    return fields(make_tool(), ["build", "--target", "debug", "core"], "d")


def scenario_fields_after_double_dash_in_subcommand():
    return fields(make_tool(), ["build", "--", "core"], "-")


def scenario_fields_of_choice_option_with_equals_and_value():
    return fields(make_tool(), ["build"], "--target=re")


def scenario_bash_complete_group_commands():
    return through_environment(make_tool(), "bash", "tool ", "1")


def scenario_zsh_complete_group_commands_with_colons():
    return through_environment(make_tool(), "zsh", "tool ", "1")


def scenario_fish_complete_group_commands_with_colons():
    return through_environment(make_tool(), "fish", "tool", "")


def scenario_powershell_complete_group_commands_with_colons():
    return through_environment(make_tool(), "powershell", "tool", "1")


def scenario_zsh_complete_subcommand_options_with_multiline_help():
    return through_environment(make_tool(), "zsh", "tool build --", "2")


def scenario_fish_complete_subcommand_options_with_multiline_help():
    return through_environment(make_tool(), "fish", "tool build --", "--")


def scenario_powershell_complete_subcommand_options_with_multiline_help():
    return through_environment(make_tool(), "powershell", "tool build --", "2")


def scenario_bash_complete_directory_option_value():
    return through_environment(make_tool(), "bash", "tool build --out sr", "3")


def scenario_zsh_complete_variadic_argument_with_colon_choice():
    return through_environment(make_tool(), "zsh", "tool build core d", "3")


def scenario_bash_complete_open_quote_in_words():
    return through_environment(make_tool(), "bash", "tool build 'do", "2")


def scenario_bash_complete_cursor_before_last_word():
    return through_environment(make_tool(), "bash", "tool cl build", "1")


def scenario_unknown_shell_complete_instruction():
    return shell_complete(make_tool(), {}, "tool", "_TOOL_COMPLETE", "tcsh_complete")


def scenario_known_shell_with_unknown_action():
    return shell_complete(make_tool(), {}, "tool", "_TOOL_COMPLETE", "fish_install")


def scenario_fish_args_incomplete_word_also_earlier_in_line():
    return completion_args(FishComplete, "cli b a b", "b")


def scenario_fish_args_incomplete_with_escaped_space():
    return completion_args(FishComplete, "cli a my\\ fi", "my\\ fi")


def scenario_fish_args_option_with_equals():
    return completion_args(FishComplete, "cli --name=va", "--name=va")


def scenario_powershell_args_cursor_on_program_name():
    return completion_args(PowerShellComplete, "cli a b", "0")


def scenario_powershell_args_cursor_in_the_middle():
    return completion_args(PowerShellComplete, "cli a b c d", "2")


def scenario_powershell_args_quoted_program_path():
    return completion_args(PowerShellComplete, "'C:/My Tools/cli.exe' --opt va", "2")


def scenario_fish_format_help_with_only_newlines_and_tabs():
    comp = FishComplete(Command("cli"), {}, "cli", "VAR")
    return comp.format_completion(CompletionItem("v", help="\n\t\n"))


def scenario_fish_format_value_with_tab_and_comma():
    comp = FishComplete(Command("cli"), {}, "cli", "VAR")
    return comp.format_completion(CompletionItem("a\tb,c", type="file", help="h"))


def scenario_powershell_format_help_with_only_line_breaks():
    comp = PowerShellComplete(Command("cli"), {}, "cli", "VAR")
    return comp.format_completion(CompletionItem("v", help="\r\n\n"))


def scenario_powershell_format_custom_type_and_metadata():
    comp = PowerShellComplete(Command("cli"), {}, "cli", "VAR")
    return comp.format_completion(CompletionItem("v", type="custom", rank=1))


def scenario_completion_item_metadata_named_like_fields():
    item = CompletionItem("v", "file", None, values=[1, 2], kind="k", helps="x")
    return [item.value, item.type, item.help, item.values, item.kind, item.helps]


def scenario_split_lone_backslash():
    return split_arg_string("\\")


def scenario_split_adjacent_quotes_of_both_kinds():
    return split_arg_string("a 'b c'\"d e\"f g")


def scenario_split_backslash_inside_single_quotes():
    return split_arg_string("a 'b\\c' 'd\\")


def scenario_split_escaped_quote_outside_quotes():
    return split_arg_string("a \\'b c\\\" d")


def scenario_split_non_ascii_words():
    return split_arg_string("caf\u00e9 \u65e5\u672c 'na\u00efve x")


def scenario_split_open_double_quote_ending_in_backslash():
    return split_arg_string('a "b c\\')
