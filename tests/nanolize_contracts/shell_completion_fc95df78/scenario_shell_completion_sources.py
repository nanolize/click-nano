"""The completion scripts as the original writes them."""

from click.core import Command
from click.core import Group
from click.shell_completion import FishComplete
from click.shell_completion import PowerShellComplete
from click.shell_completion import ShellComplete
from click.testing import CliRunner


def make_group(name):
    return Group(name, commands=[Command("a"), Command("b", help="bee")])


def source_through_environment(name, variable, shell):
    result = CliRunner().invoke(make_group(name), env={variable: f"{shell}_source"})
    return [result.exit_code, result.stdout]


def scenario_zsh_source_instruction_for_prog_cli():
    return source_through_environment("cli", "_CLI_COMPLETE", "zsh")


def scenario_zsh_source_instruction_for_prog_with_dash():
    return source_through_environment("my-tool", "_MY_TOOL_COMPLETE", "zsh")


def scenario_bash_source_instruction_standard_output_for_prog_cli():
    return source_through_environment("cli", "_CLI_COMPLETE", "bash")


def scenario_fish_source_instruction_for_prog_cli():
    return source_through_environment("cli", "_CLI_COMPLETE", "fish")


def scenario_powershell_source_instruction_for_prog_cli():
    return source_through_environment("cli", "_CLI_COMPLETE", "powershell")


def scenario_fish_source_for_prog_with_dash_and_dot():
    comp = FishComplete(Command("cli"), {}, "my-tool.py", "_MY_TOOL_PY_COMPLETE")
    return comp.source()


def scenario_powershell_source_for_prog_with_dash_and_dot():
    comp = PowerShellComplete(Command("cli"), {}, "my-tool.py", "_MY_TOOL_PY_COMPLETE")
    return comp.source()


def scenario_powershell_source_vars_for_prog_with_dash():
    comp = PowerShellComplete(Command("cli"), {}, "my-tool", "_MY_TOOL_COMPLETE")
    return sorted(comp.source_vars().items())


def scenario_func_name_for_prog_starting_with_digit():
    return ShellComplete(Command("cli"), {}, "9lives", "VAR").func_name


def scenario_func_name_for_prog_with_path_and_mixed_case():
    return ShellComplete(Command("cli"), {}, "./bin/My-Tool_2.exe", "VAR").func_name


def scenario_func_name_for_prog_of_non_ascii_letters_only():
    return ShellComplete(Command("cli"), {}, "\u00fc\u00f1\u00ee", "VAR").func_name


def scenario_source_of_subclass_template_with_repeated_names():
    class Repeated(ShellComplete):
        name = "repeated"
        source_template = (
            "%(prog_name)s %(prog_name)s %(complete_func)s %(complete_var)s %%"
        )

    return Repeated(Command("cli"), {}, "a-b", "_A_B_COMPLETE").source()
