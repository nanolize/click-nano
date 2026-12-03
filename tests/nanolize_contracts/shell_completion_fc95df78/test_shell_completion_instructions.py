"""The completion instruction: ``<shell>_source`` and ``<shell>_complete``.

``shell_complete`` is called directly and through a command that finds the
instruction in its ``_<PROG>_COMPLETE`` environment variable.
"""

import pytest

from click.core import Argument
from click.core import Command
from click.core import Group
from click.core import Option
from click.shell_completion import add_completion_class
from click.shell_completion import CompletionItem
from click.shell_completion import shell_complete
from click.shell_completion import ShellComplete
from click.testing import CliRunner
from click.types import Choice
from click.types import Path

FISH_SOURCE = """\
function _cli_completion;
    set -l response (env _CLI_COMPLETE=fish_complete COMP_WORDS=(commandline -cp) \
COMP_CWORD=(commandline -t) cli);

    for completion in $response;
        set -l metadata (string split "," $completion);

        if test $metadata[1] = "dir";
            __fish_complete_directories $metadata[2];
        else if test $metadata[1] = "file";
            __fish_complete_path $metadata[2];
        else if test $metadata[1] = "plain";
            echo $metadata[2];
        end;
    end;
end;

complete --no-files --command cli --arguments "(_cli_completion)";
"""


def make_group():
    return Group("cli", commands=[Command("a"), Command("b", help="bee")])


@pytest.mark.parametrize(
    "instruction",
    [
        "nosuchshell_source",
        "nosuchshell_complete",
        # a known shell with an action that is neither source nor complete
        "zsh_bogus",
        "zsh_",
        "zsh",
        "zsh_source_extra",
        "zsh_SOURCE",
        # the shell comes first, the action second
        "source_zsh",
        "complete_fish",
        "",
        "_",
    ],
)
def test_unknown_instruction_returns_1_and_prints_nothing(capsys, instruction):
    status = shell_complete(make_group(), {}, "cli", "_CLI_COMPLETE", instruction)
    assert status == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


def test_source_instruction_prints_script_without_added_newline(capsys):
    status = shell_complete(make_group(), {}, "cli", "_CLI_COMPLETE", "fish_source")
    assert status == 0
    captured = capsys.readouterr()
    assert captured.out == FISH_SOURCE
    assert captured.err == ""


def test_source_instruction_uses_prog_name_and_complete_var(capsys):
    status = shell_complete(make_group(), {}, "my-tool", "MY_VAR", "zsh_source")
    assert status == 0
    out = capsys.readouterr().out
    assert out.startswith("#compdef my-tool\n\n_my_tool_completion() {\n")
    assert "MY_VAR=zsh_complete my-tool)}" in out
    assert out.endswith("    compdef _my_tool_completion my-tool\nfi\n")
    assert not out.endswith("\n\n")


def test_complete_instruction_prints_completions_and_newline(capsys, monkeypatch):
    monkeypatch.setenv("COMP_WORDS", "cli ")
    monkeypatch.setenv("COMP_CWORD", "1")
    status = shell_complete(make_group(), {}, "cli", "_CLI_COMPLETE", "zsh_complete")
    assert status == 0
    assert capsys.readouterr().out == "plain\na\n_\nplain\nb\nbee\n"


def test_complete_instruction_without_matches_prints_one_newline(capsys, monkeypatch):
    monkeypatch.setenv("COMP_WORDS", "cli zzz")
    monkeypatch.setenv("COMP_CWORD", "1")
    status = shell_complete(make_group(), {}, "cli", "_CLI_COMPLETE", "bash_complete")
    assert status == 0
    assert capsys.readouterr().out == "\n"


def test_ctx_args_reach_the_context_of_the_completed_command(capsys, monkeypatch):
    def from_obj(ctx, param, incomplete):
        return [word for word in ctx.obj["words"] if word.startswith(incomplete)]

    cli = Command("cli", params=[Argument(["x"], shell_complete=from_obj)])
    monkeypatch.setenv("COMP_WORDS", "cli p")
    monkeypatch.setenv("COMP_CWORD", "1")
    status = shell_complete(
        cli,
        {"obj": {"words": ["pear", "plum", "fig"]}},
        "cli",
        "_CLI_COMPLETE",
        "bash_complete",
    )
    assert status == 0
    assert capsys.readouterr().out == "plain,pear\nplain,plum\n"


@pytest.mark.parametrize(
    ("shell", "env", "expect"),
    [
        ("bash", {"COMP_WORDS": "cli", "COMP_CWORD": "1"}, "plain,a\nplain,b\n"),
        ("bash", {"COMP_WORDS": "cli b", "COMP_CWORD": "1"}, "plain,b\n"),
        ("bash", {"COMP_WORDS": "cli -", "COMP_CWORD": "1"}, "plain,--help\n"),
        ("bash", {"COMP_WORDS": "cli a ", "COMP_CWORD": "2"}, "\n"),
        (
            "zsh",
            {"COMP_WORDS": "cli", "COMP_CWORD": "1"},
            "plain\na\n_\nplain\nb\nbee\n",
        ),
        ("zsh", {"COMP_WORDS": "cli b", "COMP_CWORD": "1"}, "plain\nb\nbee\n"),
        (
            "zsh",
            {"COMP_WORDS": "cli --he", "COMP_CWORD": "1"},
            "plain\n--help\nShow this message and exit.\n",
        ),
        ("fish", {"COMP_WORDS": "cli", "COMP_CWORD": ""}, "plain,a\nplain,b\tbee\n"),
        ("fish", {"COMP_WORDS": "cli b", "COMP_CWORD": "b"}, "plain,b\tbee\n"),
        (
            "fish",
            {"COMP_WORDS": "cli --he", "COMP_CWORD": "--he"},
            "plain,--help\tShow this message and exit.\n",
        ),
        (
            "powershell",
            {"COMP_WORDS": "cli", "COMP_CWORD": "1"},
            "plain\na\n_\nplain\nb\nbee\n",
        ),
        ("powershell", {"COMP_WORDS": "cli b", "COMP_CWORD": "1"}, "plain\nb\nbee\n"),
    ],
)
def test_complete_through_environment_of_a_command(shell, env, expect):
    result = CliRunner().invoke(
        make_group(), env={**env, "_CLI_COMPLETE": f"{shell}_complete"}
    )
    assert result.output == expect
    assert result.exit_code == 0


def test_completion_instruction_replaces_the_run_of_the_command():
    calls = []

    def callback(x):
        calls.append(x)

    cli = Command(
        "cli",
        params=[Argument(["x"], type=Choice(["aa", "ab", "b"]))],
        callback=callback,
    )
    runner = CliRunner()

    # No instruction: the command runs.
    result = runner.invoke(cli, ["aa"])
    assert result.exit_code == 0
    assert calls == ["aa"]

    # An empty instruction is no instruction.
    result = runner.invoke(cli, ["ab"], env={"_CLI_COMPLETE": ""})
    assert result.exit_code == 0
    assert result.output == ""
    assert calls == ["aa", "ab"]

    # With an instruction the completions are printed and the callback is not
    # called, whatever arguments the program was given.
    env = {"_CLI_COMPLETE": "bash_complete", "COMP_WORDS": "cli a", "COMP_CWORD": "1"}
    result = runner.invoke(cli, ["b"], env=env)
    assert result.exit_code == 0
    assert result.output == "plain,aa\nplain,ab\n"
    assert calls == ["aa", "ab"]

    # An instruction that cannot be followed exits with 1 and runs nothing.
    result = runner.invoke(cli, ["b"], env={"_CLI_COMPLETE": "nosuchshell_complete"})
    assert result.exit_code == 1
    assert result.output == ""
    assert calls == ["aa", "ab"]

    # Afterwards the command runs as before.
    result = runner.invoke(cli, ["b"])
    assert result.exit_code == 0
    assert calls == ["aa", "ab", "b"]


@pytest.mark.parametrize(
    ("shell", "start", "marker"),
    [
        (
            "zsh",
            "#compdef cli\n\n_cli_completion() {\n",
            "_CLI_COMPLETE=zsh_complete cli)}",
        ),
        (
            "fish",
            "function _cli_completion;\n",
            "(env _CLI_COMPLETE=fish_complete COMP_WORDS=(commandline -cp) ",
        ),
        (
            "powershell",
            "Register-ArgumentCompleter -Native -CommandName cli -ScriptBlock {\n",
            "    $env:_CLI_COMPLETE = 'powershell_complete'\n",
        ),
    ],
)
def test_source_through_environment_of_a_command(shell, start, marker):
    result = CliRunner().invoke(make_group(), env={"_CLI_COMPLETE": f"{shell}_source"})
    assert result.exit_code == 0
    assert result.output.startswith(start)
    assert marker in result.output
    # The script is written as it is: it ends with its own last line.
    assert result.output.endswith("\n")
    assert not result.output.endswith("\n\n")


def test_bash_source_script_on_standard_output():
    # The Bash class may write a note about the installed Bash to standard
    # error; the script itself goes to standard output.
    result = CliRunner().invoke(make_group(), env={"_CLI_COMPLETE": "bash_source"})
    assert result.exit_code == 0
    assert result.stdout.startswith("_cli_completion() {\n    local IFS=$'\\n'\n")
    assert " COMP_CWORD=$COMP_CWORD _CLI_COMPLETE=bash_complete $1)\n" in result.stdout
    assert result.stdout.endswith(
        "_cli_completion_setup() {\n"
        "    complete -o nosort -F _cli_completion cli\n"
        "}\n"
        "\n"
        "_cli_completion_setup;\n"
    )


def test_registered_shell_handles_source_and_complete_instructions():
    @add_completion_class
    class PipeComplete(ShellComplete):
        name = "nanopipe"
        source_template = "%(complete_func)s|%(complete_var)s|%(prog_name)s|nanopipe"

        def get_completion_args(self):
            return ["sub"], "--"

        def format_completion(self, item):
            return f"{item.value}|{item.type}|{item.help}"

    cli = Group(
        "cli",
        commands=[
            Command(
                "sub",
                params=[
                    Option(["--name"], help="A name."),
                    Option(["--where"], type=Choice(["x"])),
                ],
            )
        ],
    )
    runner = CliRunner()

    result = runner.invoke(cli, env={"_CLI_COMPLETE": "nanopipe_source"})
    assert result.exit_code == 0
    assert result.output == "_cli_completion|_CLI_COMPLETE|cli|nanopipe"

    result = runner.invoke(cli, env={"_CLI_COMPLETE": "nanopipe_complete"})
    assert result.exit_code == 0
    assert result.output == (
        "--name|plain|A name.\n"
        "--where|plain|None\n"
        "--help|plain|Show this message and exit.\n"
    )

    # Only the two actions exist for a registered shell too.
    result = runner.invoke(cli, env={"_CLI_COMPLETE": "nanopipe_other"})
    assert result.exit_code == 1
    assert result.output == ""


def test_name_argument_takes_the_place_of_the_class_name(capsys):
    class Named(ShellComplete):
        name = "nanoclassname"
        source_template = "named source for %(prog_name)s"

    returned = add_completion_class(Named, name="nanogivenname")
    assert returned == Named

    cli = Command("cli")
    assert shell_complete(cli, {}, "prog", "VAR", "nanogivenname_source") == 0
    assert capsys.readouterr().out == "named source for prog"
    assert shell_complete(cli, {}, "prog", "VAR", "nanoclassname_source") == 1
    assert capsys.readouterr().out == ""


def test_registering_a_name_again_replaces_its_class(capsys):
    class First(ShellComplete):
        name = "nanotwice"
        source_template = "first"

    class Second(ShellComplete):
        name = "nanotwice"
        source_template = "second"

    cli = Command("cli")
    add_completion_class(First)
    assert shell_complete(cli, {}, "cli", "VAR", "nanotwice_source") == 0
    assert capsys.readouterr().out == "first"

    add_completion_class(Second)
    assert shell_complete(cli, {}, "cli", "VAR", "nanotwice_source") == 0
    assert capsys.readouterr().out == "second"

    # Registered under another name as well, the first class answers there.
    add_completion_class(First, name="nanoonce")
    assert shell_complete(cli, {}, "cli", "VAR", "nanoonce_source") == 0
    assert capsys.readouterr().out == "first"
    assert shell_complete(cli, {}, "cli", "VAR", "nanotwice_source") == 0
    assert capsys.readouterr().out == "second"


def test_instruction_is_split_at_its_first_underscore(capsys):
    class Under(ShellComplete):
        name = "nano_under"
        source_template = "under"

    add_completion_class(Under)
    cli = Command("cli")
    # "nano_under_source" asks the shell "nano" for the action "under_source".
    assert shell_complete(cli, {}, "cli", "VAR", "nano_under_source") == 1
    assert capsys.readouterr().out == ""

    add_completion_class(Under, name="nanounder")
    assert shell_complete(cli, {}, "cli", "VAR", "nanounder_source") == 0
    assert capsys.readouterr().out == "under"


def test_registered_shell_formats_items_of_custom_callback(capsys):
    def suggest(ctx, param, incomplete):
        return [
            CompletionItem("alpha", help="first letter", rank=1),
            CompletionItem("docs", type="dir"),
        ]

    @add_completion_class
    class RankComplete(ShellComplete):
        name = "nanorank"
        source_template = "unused"

        def get_completion_args(self):
            return [], ""

        def format_completion(self, item):
            return f"{item.type}:{item.value}:{item.help}:{item.rank}"

    cli = Command("cli", params=[Argument(["x"], shell_complete=suggest)])
    assert shell_complete(cli, {}, "cli", "VAR", "nanorank_complete") == 0
    out = capsys.readouterr().out
    assert out == "plain:alpha:first letter:1\ndir:docs:None:None\n"


@pytest.mark.parametrize(
    ("env", "expect"),
    [
        (
            {"COMP_WORDS": "cli", "COMP_CWORD": "1"},
            "plain\na\n_\nplain\nc\\:d\ncee:dee\nplain\nc:e\n_\n",
        ),
        (
            {"COMP_WORDS": "cli c:", "COMP_CWORD": "1"},
            "plain\nc\\:d\ncee:dee\nplain\nc:e\n_\n",
        ),
        ({"COMP_WORDS": "cli c:e", "COMP_CWORD": "1"}, "plain\nc:e\n_\n"),
    ],
)
def test_zsh_escapes_colon_only_in_value_of_item_with_help(env, expect):
    # Zsh splits value and description at a colon, so the colon of a value is
    # escaped where a description follows, and nowhere else.
    cli = Group(
        "cli",
        commands=[
            Command("a"),
            Command("c:d", help="cee:dee"),
            Command("c:e"),
        ],
    )
    result = CliRunner().invoke(cli, env={**env, "_CLI_COMPLETE": "zsh_complete"})
    assert result.output == expect
    assert result.exit_code == 0


def test_path_types_are_left_to_the_shell():
    # For files and directories the item names the kind and repeats the word;
    # the shell's script lists the matching paths itself.
    cli = Command(
        "cli",
        params=[
            Option(["-f"], type=Path()),
            Option(["-d"], type=Path(file_okay=False)),
        ],
    )
    runner = CliRunner()

    def complete(shell, words, cword):
        env = {
            "_CLI_COMPLETE": f"{shell}_complete",
            "COMP_WORDS": words,
            "COMP_CWORD": cword,
        }
        result = runner.invoke(cli, env=env)
        assert result.exit_code == 0
        return result.output

    assert complete("bash", "cli -f ab", "2") == "file,ab\n"
    assert complete("bash", "cli -d ab", "2") == "dir,ab\n"
    assert complete("zsh", "cli -f ab", "2") == "file\nab\n_\n"
    assert complete("zsh", "cli -d ab", "2") == "dir\nab\n_\n"
    assert complete("fish", "cli -f ab", "ab") == "file,ab\n"
    assert complete("fish", "cli -d ab", "ab") == "dir,ab\n"
    assert complete("powershell", "cli -f ab", "2") == "file\nab\n_\n"
    assert complete("powershell", "cli -d ab", "2") == "dir\nab\n_\n"
    # An empty word is repeated as an empty value.
    assert complete("bash", "cli -d ", "2") == "dir,\n"
    assert complete("fish", "cli -d", "") == "dir,\n"
