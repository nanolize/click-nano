"""Which object answers for the incomplete word, and with what items."""

import pytest

from click.core import Argument
from click.core import Command
from click.core import Group
from click.core import Option
from click.shell_completion import CompletionItem
from click.shell_completion import ShellComplete
from click.types import Choice


def get_items(cli, args, incomplete, ctx_args=None):
    comp = ShellComplete(cli, {} if ctx_args is None else ctx_args, cli.name, "_COMP")
    return comp.get_completions(args, incomplete)


def get_words(cli, args, incomplete):
    return [item.value for item in get_items(cli, args, incomplete)]


def get_fields(cli, args, incomplete):
    return [(i.value, i.type, i.help) for i in get_items(cli, args, incomplete)]


def test_items_are_completion_items_with_type_and_help():
    cli = Group(
        "cli",
        params=[Option(["--opt"], type=Choice(["a1", "a2", "b"]), help="An option.")],
        commands=[Command("x", help="Do x. More text here."), Command("y")],
    )
    items = get_items(cli, [], "")
    assert isinstance(items, list)
    assert len(items) == 2
    assert all(isinstance(item, CompletionItem) for item in items)

    # Subcommands carry their short help, which is empty without a help text.
    assert get_fields(cli, [], "") == [("x", "plain", "Do x."), ("y", "plain", "")]
    # Option names carry the option's help.
    assert get_fields(cli, [], "-") == [
        ("--opt", "plain", "An option."),
        ("--help", "plain", "Show this message and exit."),
    ]
    # Choices carry no help.
    assert get_fields(cli, ["--opt"], "a") == [
        ("a1", "plain", None),
        ("a2", "plain", None),
    ]


def test_subcommand_help_is_the_short_help():
    cli = Group(
        "cli",
        commands=[
            Command("x", help="Do x. More text here."),
            Command("y", short_help="short y", help="The long text of y."),
            Command("zed", help="A very long help text " + "word " * 20),
        ],
    )
    assert get_fields(cli, [], "") == [
        ("x", "plain", "Do x."),
        ("y", "plain", "short y"),
        ("zed", "plain", "A very long help text word word word word..."),
    ]


def test_every_name_of_an_option_is_offered_with_its_help():
    cli = Command(
        "cli",
        add_help_option=False,
        params=[
            Option(["-v", "--verbose"], is_flag=True, help="Be loud."),
            Option(["--shout/--no-shout"], help="Shout or not."),
            Option(["-q"], is_flag=True),
        ],
    )
    assert get_fields(cli, [], "-") == [
        ("-v", "plain", "Be loud."),
        ("--verbose", "plain", "Be loud."),
        ("--shout", "plain", "Shout or not."),
        ("--no-shout", "plain", "Shout or not."),
        ("-q", "plain", None),
    ]
    assert get_words(cli, [], "--") == ["--verbose", "--shout", "--no-shout"]
    assert get_words(cli, [], "--no") == ["--no-shout"]
    assert get_words(cli, [], "--x") == []
    # After one of its names was given, none of an option's names is offered.
    assert get_words(cli, ["--verbose"], "-") == ["--shout", "--no-shout", "-q"]
    assert get_words(cli, ["-v", "--no-shout"], "-") == ["-q"]


def test_other_option_prefixes_start_an_option_name():
    cli = Command(
        "cli",
        params=[
            Option(["/debug;/no-debug"], help="dbg"),
            Option(["+w/-w"]),
        ],
    )
    assert get_words(cli, [], "/") == ["/debug", "/no-debug"]
    assert get_words(cli, [], "/d") == ["/debug"]
    assert get_words(cli, [], "+") == ["+w"]
    assert get_words(cli, [], "-") == ["-w", "--help"]
    # A character that starts no option of the command starts no option name.
    plain = Command("cli", params=[Option(["--opt"])])
    assert get_words(plain, [], "/") == []
    assert get_words(plain, [], "+") == []


@pytest.mark.parametrize(
    ("args", "incomplete", "expect"),
    [
        # a lone "=" after the option's name: the value is still empty
        (["--opt"], "=", ["a1", "a2", "b"]),
        # name and value in one word: the name is split off
        ([], "--opt=", ["a1", "a2", "b"]),
        ([], "--opt=a", ["a1", "a2"]),
        ([], "--opt=a2", ["a2"]),
        ([], "--opt=z", []),
        # the short name, too
        ([], "-o=b", ["b"]),
        # without "=" the word is an option name
        ([], "--opt", ["--opt"]),
        ([], "--o", ["--opt", "--other"]),
        ([], "--ot", ["--other"]),
        # the value of another option is not a choice
        ([], "--other=a", []),
        (["--other"], "=", []),
        # a lone "=" where no option waits for a value: an empty word
        ([], "=", ["x", "y"]),
    ],
)
def test_equals_sign_between_option_and_value(args, incomplete, expect):
    cli = Group(
        "cli",
        add_help_option=False,
        params=[
            Option(["-o", "--opt"], type=Choice(["a1", "a2", "b"])),
            Option(["--other"]),
        ],
        commands=[Command("x"), Command("y")],
    )
    assert get_words(cli, args, incomplete) == expect


def test_equals_sign_in_a_word_that_starts_no_option():
    cli = Command(
        "cli",
        add_help_option=False,
        params=[
            Option(["--opt"]),
            Argument(["name"], type=Choice(["k=v", "k=w", "--", "-o", "--opt"])),
        ],
    )
    # The word is no option name, so it is completed whole by the argument.
    assert get_words(cli, [], "k=") == ["k=v", "k=w"]
    assert get_words(cli, [], "k=v") == ["k=v"]
    # After "--" a dash starts no option name either ...
    assert get_words(cli, ["--"], "-") == ["--", "-o", "--opt"]
    assert get_words(cli, ["--"], "--o") == ["--opt"]
    # ... while before it the command's options answer.
    assert get_words(cli, [], "--o") == ["--opt"]


def test_unknown_subcommand_leaves_completion_to_the_group():
    cli = Group(
        "cli",
        commands=[
            Command("x", params=[Option(["--deep"])]),
            Command("y"),
        ],
    )
    assert get_words(cli, ["nope"], "") == ["x", "y"]
    assert get_words(cli, ["nope"], "x") == ["x"]
    assert get_words(cli, ["nope"], "--") == ["--help"]
    # A known subcommand answers for itself.
    assert get_words(cli, ["x"], "--") == ["--deep", "--help"]
    # A command without arguments or subcommands has nothing to offer.
    assert get_words(cli, ["y"], "") == []


def test_custom_callback_receives_context_parameter_and_incomplete():
    seen = []

    def suggest(ctx, param, incomplete):
        parent = ctx.parent
        seen.append(
            {
                "resilient_parsing": ctx.resilient_parsing,
                "param": param.name,
                "incomplete": incomplete,
                "params": dict(ctx.params),
                "obj": ctx.obj,
                "info_name": ctx.info_name,
                "parent_info_name": None if parent is None else parent.info_name,
            }
        )
        words = ["two", "three", "four"]
        return [word for word in words if word.startswith(incomplete)]

    sub = Command(
        "sub",
        params=[Option(["-x"]), Option(["--pick"], shell_complete=suggest)],
    )
    cli = Group("cli", commands=[sub])
    comp = ShellComplete(cli, {"obj": {"k": 1}}, "prog", "_PROG_COMPLETE")

    items = comp.get_completions(["sub", "-x", "7", "--pick"], "t")
    assert [(i.value, i.type, i.help) for i in items] == [
        ("two", "plain", None),
        ("three", "plain", None),
    ]
    assert all(isinstance(item, CompletionItem) for item in items)
    assert seen == [
        {
            "resilient_parsing": True,
            "param": "pick",
            "incomplete": "t",
            "params": {"x": "7", "pick": None},
            "obj": {"k": 1},
            "info_name": "sub",
            "parent_info_name": "prog",
        }
    ]

    # A second request on the same object starts from the arguments it is given.
    items = comp.get_completions(["sub", "--pick"], "")
    assert [item.value for item in items] == ["two", "three", "four"]
    assert len(seen) == 2
    assert seen[1]["incomplete"] == ""
    assert seen[1]["params"] == {"x": None, "pick": None}
    assert seen[1]["obj"] == {"k": 1}


def test_custom_callback_items_keep_type_help_and_metadata():
    def suggest(ctx, param, incomplete):
        return [
            CompletionItem("one", help="first", rank=5),
            CompletionItem("docs", type="dir"),
        ]

    cli = Command("cli", params=[Argument(["x"], shell_complete=suggest)])
    items = get_items(cli, [], "zzz")
    # What the callback returns is not filtered by the incomplete word.
    assert [(i.value, i.type, i.help, i.rank) for i in items] == [
        ("one", "plain", "first", 5),
        ("docs", "dir", None, None),
    ]


def test_custom_callback_may_return_nothing():
    def suggest(ctx, param, incomplete):
        return []

    cli = Command(
        "cli",
        params=[Option(["--pick"], shell_complete=suggest), Argument(["x"])],
    )
    assert get_items(cli, ["--pick"], "") == []
    assert get_items(cli, ["--pick"], "a") == []


def test_completion_does_not_prompt_or_fail_for_missing_values():
    cli = Command(
        "cli",
        params=[
            Option(["--name"], prompt=True),
            Option(["--token"], required=True),
            Argument(["a"], type=Choice(["a1", "b1"])),
            Argument(["b"], type=Choice(["c1", "d1"])),
        ],
    )
    assert get_words(cli, [], "") == ["a1", "b1"]
    assert get_words(cli, ["a1"], "") == ["c1", "d1"]
    assert get_words(cli, ["a1"], "d") == ["d1"]
    # Both arguments have a value: nothing is left to complete.
    assert get_words(cli, ["a1", "c1"], "") == []
    assert get_words(cli, [], "--t") == ["--token"]


def test_hidden_and_deprecated_names():
    cli = Group(
        "cli",
        params=[
            Option(["-s", "--secret"], hidden=True),
            Option(["--old"], deprecated=True, help="An old one."),
        ],
        commands=[
            Command("gone", hidden=True),
            Command("aged", deprecated=True, help="Aged."),
        ],
    )
    assert get_fields(cli, [], "-") == [
        ("--old", "plain", "An old one. (DEPRECATED)"),
        ("--help", "plain", "Show this message and exit."),
    ]
    assert get_fields(cli, [], "") == [("aged", "plain", "Aged. (DEPRECATED)")]
    assert get_words(cli, [], "g") == []


def test_arguments_given_to_get_completions_are_not_consumed():
    cli = Group(
        "cli",
        commands=[Command("sub", params=[Option(["-c"], type=Choice(["p", "q"]))])],
    )
    comp = ShellComplete(cli, {}, "cli", "_COMP")
    args = ["sub", "-c"]
    assert [item.value for item in comp.get_completions(args, "")] == ["p", "q"]
    assert args == ["sub", "-c"]
    # The same request again gives the same answer.
    assert [item.value for item in comp.get_completions(args, "")] == ["p", "q"]
    assert [item.value for item in comp.get_completions(args, "q")] == ["q"]
    assert [item.value for item in comp.get_completions([], "")] == ["sub"]
