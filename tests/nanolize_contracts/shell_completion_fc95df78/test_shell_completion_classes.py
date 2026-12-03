"""The completion classes, ``CompletionItem`` and ``split_arg_string``."""

import pytest

from click.core import Command
from click.core import Group
from click.shell_completion import CompletionItem
from click.shell_completion import FishComplete
from click.shell_completion import PowerShellComplete
from click.shell_completion import ShellComplete
from click.shell_completion import split_arg_string


def make_group():
    return Group("cli", commands=[Command("a"), Command("b", help="bee")])


def test_completion_item_defaults():
    item = CompletionItem("value")
    assert item.value == "value"
    assert item.type == "plain"
    assert item.help is None


def test_completion_item_positional_and_keyword_metadata():
    item = CompletionItem("docs", "dir", "A directory.", rank=3, group="paths")
    assert item.value == "docs"
    assert item.type == "dir"
    assert item.help == "A directory."
    assert item.rank == 3
    assert item.group == "paths"

    item = CompletionItem(value="f.txt", type="file", help="")
    assert (item.value, item.type, item.help) == ("f.txt", "file", "")


def test_completion_item_metadata_that_was_not_passed_is_none():
    item = CompletionItem("value", rank=0, empty="", nothing=None)
    # Falsy metadata is given back as it was passed.
    assert item.rank == 0
    assert item.empty == ""
    assert item.nothing is None
    # A name that was never passed gives None instead of an error.
    assert item.missing is None
    assert CompletionItem("value").rank is None


def test_completion_item_keeps_value_of_any_kind():
    assert CompletionItem(5).value == 5
    assert CompletionItem("").value == ""
    assert CompletionItem(("a", 1)).value == ("a", 1)


@pytest.mark.parametrize(
    ("prog_name", "expect"),
    [
        ("cli", "_cli_completion"),
        ("a_b9", "_a_b9_completion"),
        # a dash becomes an underscore
        ("foo-bar", "_foo_bar_completion"),
        ("---", "_____completion"),
        # every other character that is not an ASCII letter, digit or
        # underscore is dropped
        ("foo.bar", "_foobar_completion"),
        ("my prog", "_myprog_completion"),
        ("x/y.py", "_xypy_completion"),
        ("café", "_caf_completion"),
        ("", "__completion"),
    ],
)
def test_func_name(prog_name, expect):
    comp = ShellComplete(Command("cli"), {}, prog_name, "_CLI_COMPLETE")
    assert comp.func_name == expect


def test_source_vars():
    comp = ShellComplete(Command("cli"), {}, "my-tool.py", "_MY_TOOL_COMPLETE")
    assert comp.source_vars() == {
        "complete_func": "_my_toolpy_completion",
        "complete_var": "_MY_TOOL_COMPLETE",
        "prog_name": "my-tool.py",
    }


def test_source_formats_the_template_of_a_subclass():
    class Templated(ShellComplete):
        name = "templated"
        source_template = (
            "func=%(complete_func)s var=%(complete_var)s prog=%(prog_name)s 100%%"
        )

    comp = Templated(Command("cli"), {}, "my-tool", "_MY_TOOL_COMPLETE")
    expect = "func=_my_tool_completion var=_MY_TOOL_COMPLETE prog=my-tool 100%"
    assert comp.source() == expect
    # The same script again: nothing is used up by the first call.
    assert comp.source() == expect


def test_source_uses_source_vars_of_a_subclass():
    class Extra(ShellComplete):
        name = "extra"
        source_template = "%(prog_name)s/%(shell)s"

        def source_vars(self):
            return {**super().source_vars(), "shell": "extra"}

    assert Extra(Command("cli"), {}, "tool", "VAR").source() == "tool/extra"


def test_base_class_leaves_arguments_and_format_to_subclasses():
    comp = ShellComplete(make_group(), {}, "cli", "_CLI_COMPLETE")
    # The base class does everything that needs no shell ...
    assert comp.func_name == "_cli_completion"
    assert [item.value for item in comp.get_completions([], "")] == ["a", "b"]

    # ... and not what a shell's script defines.
    with pytest.raises(NotImplementedError):
        comp.get_completion_args()

    with pytest.raises(NotImplementedError):
        comp.format_completion(CompletionItem("a"))

    with pytest.raises(NotImplementedError):
        comp.complete()

    # A failed call leaves the object usable.
    assert [item.value for item in comp.get_completions([], "b")] == ["b"]


def test_complete_joins_formatted_items_with_newlines():
    class Fixed(ShellComplete):
        name = "fixed"
        source_template = ""
        request = ([], "")

        def get_completion_args(self):
            args, incomplete = self.request
            return list(args), incomplete

        def format_completion(self, item):
            return f"<{item.type}|{item.value}|{item.help}>"

    class Everything(Fixed):
        request = ([], "")

    class OnlyB(Fixed):
        request = ([], "b")

    class Nothing(Fixed):
        request = ([], "zzz")

    class Options(Fixed):
        request = (["b"], "--")

    def complete(cls):
        return cls(make_group(), {}, "cli", "_CLI_COMPLETE").complete()

    assert complete(Everything) == "<plain|a|>\n<plain|b|bee>"
    assert complete(OnlyB) == "<plain|b|bee>"
    # No completion, no line.
    assert complete(Nothing) == ""
    assert complete(Options) == "<plain|--help|Show this message and exit.>"


@pytest.mark.parametrize(
    ("words", "cword", "expect"),
    [
        # the word under the cursor is taken out of the complete arguments
        ("cli a b", "b", (["a"], "b")),
        # nothing under the cursor: every word after the program is complete
        ("cli a b", "", (["a", "b"], "")),
        ("cli", "", ([], "")),
        ("", "", ([], "")),
        # an open quote is ignored, in both variables
        ('cli a "b', '"b', (["a"], "b")),
        ("cli a 'b c", "'b c", (["a"], "b c")),
        # only the last word is taken out, and only when it is the same
        ("cli a a", "a", (["a"], "a")),
        ("cli a", "x", (["a"], "x")),
        # of several words under the cursor the first counts
        ("cli a b", "b c", (["a"], "b")),
        # the program's name is never an argument
        ("cli", "cli", ([], "cli")),
        ("cli --opt=va", "--opt=va", ([], "--opt=va")),
    ],
)
def test_fish_get_completion_args(monkeypatch, words, cword, expect):
    monkeypatch.setenv("COMP_WORDS", words)
    monkeypatch.setenv("COMP_CWORD", cword)
    comp = FishComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    assert comp.get_completion_args() == expect


@pytest.mark.parametrize(
    ("words", "cword", "expect"),
    [
        ("cli a b", "1", ([], "a")),
        ("cli a b", "2", (["a"], "b")),
        # the cursor is behind the last word: nothing is incomplete
        ("cli a b", "3", (["a", "b"], "")),
        ("cli a b", "9", (["a", "b"], "")),
        ("cli", "1", ([], "")),
        ("", "0", ([], "")),
        ("cli 'my dir' \"b c", "2", (["my dir"], "b c")),
        ("cli a\\ b c\\", "2", (["a b"], "c")),
    ],
)
def test_powershell_get_completion_args(monkeypatch, words, cword, expect):
    monkeypatch.setenv("COMP_WORDS", words)
    monkeypatch.setenv("COMP_CWORD", cword)
    comp = PowerShellComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    assert comp.get_completion_args() == expect


def test_powershell_cursor_index_must_be_a_number(monkeypatch):
    monkeypatch.setenv("COMP_WORDS", "cli a")
    comp = PowerShellComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")

    monkeypatch.setenv("COMP_CWORD", "a")
    with pytest.raises(ValueError):
        comp.get_completion_args()

    # Fish gives the word itself there, so the same value is accepted.
    fish = FishComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    assert fish.get_completion_args() == ([], "a")

    monkeypatch.setenv("COMP_CWORD", "1")
    assert comp.get_completion_args() == ([], "a")


def test_completion_args_follow_the_environment_between_calls(monkeypatch):
    fish = FishComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    powershell = PowerShellComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")

    monkeypatch.setenv("COMP_WORDS", "cli one tw")
    monkeypatch.setenv("COMP_CWORD", "tw")
    assert fish.get_completion_args() == (["one"], "tw")
    monkeypatch.setenv("COMP_CWORD", "2")
    assert powershell.get_completion_args() == (["one"], "tw")

    monkeypatch.setenv("COMP_WORDS", "cli one two th")
    monkeypatch.setenv("COMP_CWORD", "th")
    assert fish.get_completion_args() == (["one", "two"], "th")
    monkeypatch.setenv("COMP_CWORD", "3")
    assert powershell.get_completion_args() == (["one", "two"], "th")


@pytest.mark.parametrize(
    ("item_args", "expect"),
    [
        ({"value": "a"}, "plain,a"),
        ({"value": "a", "help": None}, "plain,a"),
        # empty help is no help: no tab is written
        ({"value": "a", "help": ""}, "plain,a"),
        ({"value": "a", "help": "An a."}, "plain,a\tAn a."),
        ({"value": "docs", "type": "dir"}, "dir,docs"),
        ({"value": "f.txt", "type": "file", "help": "A file."}, "file,f.txt\tA file."),
        # a newline is written as backslash and n, a tab as a space
        ({"value": "a", "help": "x\ty\nz"}, "plain,a\tx y\\nz"),
        ({"value": "a", "help": "x\r\ny"}, "plain,a\tx\r\\ny"),
        # only the help is changed
        ({"value": "a,b:c", "help": "h,i:j"}, "plain,a,b:c\th,i:j"),
        ({"value": ""}, "plain,"),
    ],
)
def test_fish_format_completion(item_args, expect):
    comp = FishComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    assert comp.format_completion(CompletionItem(**item_args)) == expect


@pytest.mark.parametrize(
    ("item_args", "expect"),
    [
        ({"value": "a"}, "plain\na\n_"),
        ({"value": "a", "help": None}, "plain\na\n_"),
        # empty help is no help: the placeholder is written
        ({"value": "a", "help": ""}, "plain\na\n_"),
        ({"value": "a", "help": "An a."}, "plain\na\nAn a."),
        ({"value": "docs", "type": "dir"}, "dir\ndocs\n_"),
        ({"value": "f.txt", "type": "file", "help": "A file."}, "file\nf.txt\nA file."),
        # a line feed and a carriage return each become one space, a tab stays
        ({"value": "a", "help": "x\ty\nz"}, "plain\na\nx\ty z"),
        ({"value": "a", "help": "x\ry\r\nz"}, "plain\na\nx y  z"),
        # a colon is not escaped, in the value or in the help
        ({"value": "a:b", "help": "x:y"}, "plain\na:b\nx:y"),
        ({"value": "a:b"}, "plain\na:b\n_"),
        ({"value": "a", "help": "_"}, "plain\na\n_"),
    ],
)
def test_powershell_format_completion(item_args, expect):
    comp = PowerShellComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE")
    assert comp.format_completion(CompletionItem(**item_args)) == expect


def test_fish_complete_reads_environment_and_formats(monkeypatch):
    comp = FishComplete(make_group(), {}, "cli", "_CLI_COMPLETE")

    monkeypatch.setenv("COMP_WORDS", "cli")
    monkeypatch.setenv("COMP_CWORD", "")
    assert comp.complete() == "plain,a\nplain,b\tbee"

    monkeypatch.setenv("COMP_WORDS", "cli b")
    monkeypatch.setenv("COMP_CWORD", "b")
    assert comp.complete() == "plain,b\tbee"

    monkeypatch.setenv("COMP_WORDS", "cli q")
    monkeypatch.setenv("COMP_CWORD", "q")
    assert comp.complete() == ""


def test_powershell_complete_reads_environment_and_formats(monkeypatch):
    comp = PowerShellComplete(make_group(), {}, "cli", "_CLI_COMPLETE")

    monkeypatch.setenv("COMP_WORDS", "cli")
    monkeypatch.setenv("COMP_CWORD", "1")
    assert comp.complete() == "plain\na\n_\nplain\nb\nbee"

    monkeypatch.setenv("COMP_WORDS", "cli b")
    assert comp.complete() == "plain\nb\nbee"

    monkeypatch.setenv("COMP_WORDS", "cli a -")
    monkeypatch.setenv("COMP_CWORD", "2")
    assert comp.complete() == "plain\n--help\nShow this message and exit."

    monkeypatch.setenv("COMP_WORDS", "cli q")
    monkeypatch.setenv("COMP_CWORD", "1")
    assert comp.complete() == ""


def test_fish_and_powershell_sources_name_program_function_and_variable():
    fish = FishComplete(Command("cli"), {}, "my-tool", "_MY_TOOL_COMPLETE")
    source = fish.source()
    assert source.startswith(
        "function _my_tool_completion;\n"
        "    set -l response (env _MY_TOOL_COMPLETE=fish_complete "
        "COMP_WORDS=(commandline -cp) COMP_CWORD=(commandline -t) my-tool);\n"
    )
    assert source.endswith(
        "end;\n"
        "\n"
        "complete --no-files --command my-tool --arguments "
        '"(_my_tool_completion)";\n'
    )

    powershell = PowerShellComplete(Command("cli"), {}, "my-tool", "_MY_TOOL_COMPLETE")
    source = powershell.source()
    assert source.startswith(
        "Register-ArgumentCompleter -Native -CommandName my-tool -ScriptBlock {\n"
        "    param($wordToComplete, $commandAst, $cursorPosition)\n"
        "\n"
        "    $prev_complete = $env:_MY_TOOL_COMPLETE\n"
    )
    assert "    $env:_MY_TOOL_COMPLETE = 'powershell_complete'\n" in source
    assert "        $response = & my-tool 2>$null\n" in source
    assert "        $env:_MY_TOOL_COMPLETE = $prev_complete\n" in source
    assert source.endswith("        }\n    }\n}\n")
    # PowerShell's script calls the program itself and defines no function.
    assert "_my_tool_completion" not in source


@pytest.mark.parametrize(
    ("value", "expect"),
    [
        ("", []),
        ("   ", []),
        ("cli", ["cli"]),
        # any run of whitespace separates
        ("  a\tb\nc ", ["a", "b", "c"]),
        # a hash is an ordinary character
        ("a #b", ["a", "#b"]),
        ("a#b c", ["a#b", "c"]),
        # quotes: closed, open, empty, and joined to what follows
        ('a "b c" d', ["a", "b c", "d"]),
        ('a "b c', ["a", "b c"]),
        ("a ''", ["a", ""]),
        ("a 'b'c", ["a", "bc"]),
        # an open quote with nothing in it gives an empty word
        ('a "', ["a", ""]),
        # escapes inside double quotes and a lone backslash at the end
        ('a "b\\"c" d\\', ["a", 'b"c', "d"]),
        ("a\\", ["a"]),
        ("--opt=va lue", ["--opt=va", "lue"]),
    ],
)
def test_split_arg_string(value, expect):
    assert split_arg_string(value) == expect
