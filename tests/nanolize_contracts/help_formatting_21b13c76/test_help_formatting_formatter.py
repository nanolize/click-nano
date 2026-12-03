"""``click.HelpFormatter``: the pieces a help page is written from."""

import pytest

import click

LOREM = "Lorem ipsum dolor sit amet, consectetur adipiscing elit"
OPTION_ROWS = [
    ("--name TEXT", "The name to greet."),
    ("-v", "Verbose."),
    ("--help", "Show this message and exit."),
]


def test_new_formatter_is_empty():
    assert click.HelpFormatter().getvalue() == ""
    assert click.HelpFormatter(4, 30, 60).getvalue() == ""


def test_write_appends_strings_as_they_are():
    f = click.HelpFormatter(width=40)
    assert f.write("a") is None
    f.write("b\n")
    f.write("")
    assert f.getvalue() == "ab\n"
    # Reading the value does not empty the formatter.
    assert f.getvalue() == "ab\n"
    f.write("  c  ")
    assert f.getvalue() == "ab\n  c  "


def test_write_is_not_indented_or_wrapped():
    f = click.HelpFormatter(width=10)
    f.indent()
    f.write(LOREM)
    assert f.getvalue() == LOREM


def test_formatters_do_not_share_their_text():
    first = click.HelpFormatter(width=40)
    second = click.HelpFormatter(width=40)
    first.write("one")
    second.indent()
    second.write_heading("Two")
    first.write_heading("One")
    assert first.getvalue() == "oneOne:\n"
    assert second.getvalue() == "  Two:\n"


def test_write_heading_adds_colon_and_newline():
    f = click.HelpFormatter(width=40)
    assert f.write_heading("Options") is None
    f.write_heading("")
    assert f.getvalue() == "Options:\n:\n"


def test_indent_and_dedent_move_by_the_default_increment_of_two():
    f = click.HelpFormatter(width=40)
    assert f.indent() is None
    f.write_heading("Options")
    f.indent()
    f.write_heading("Sub")
    assert f.dedent() is None
    f.dedent()
    f.write_heading("Top")
    assert f.getvalue() == "  Options:\n    Sub:\nTop:\n"


@pytest.mark.parametrize(
    ("increment", "expected"),
    [
        (0, "Deep:\nBack:\n"),
        (1, "  Deep:\n Back:\n"),
        (4, "        Deep:\n    Back:\n"),
    ],
)
def test_indent_increment(increment, expected):
    for f in (
        click.HelpFormatter(increment, 40),
        click.HelpFormatter(indent_increment=increment, width=40),
    ):
        f.indent()
        f.indent()
        f.write_heading("Deep")
        f.dedent()
        f.write_heading("Back")
        assert f.getvalue() == expected


def test_write_paragraph_writes_nothing_into_an_empty_formatter():
    f = click.HelpFormatter(width=40)
    assert f.write_paragraph() is None
    f.write_paragraph()
    assert f.getvalue() == ""


def test_write_paragraph_writes_an_empty_line_after_text():
    f = click.HelpFormatter(width=40)
    f.write_paragraph()
    f.write_text("one")
    f.write_paragraph()
    f.write_text("two")
    f.write_paragraph()
    f.write_paragraph()
    assert f.getvalue() == "one\n\ntwo\n\n\n"


def test_write_paragraph_is_not_indented():
    f = click.HelpFormatter(width=40)
    f.write("x")
    f.indent()
    f.write_paragraph()
    assert f.getvalue() == "x\n"


def test_write_usage_default_prefix():
    f = click.HelpFormatter(width=40)
    assert f.write_usage("cli", "[OPTIONS] CITY") is None
    assert f.getvalue() == "Usage: cli [OPTIONS] CITY\n"


def test_write_usage_without_arguments_has_no_trailing_space():
    f = click.HelpFormatter(width=40)
    f.write_usage("cli")
    f.write_usage("tool", "")
    f.write_usage("run", prefix="Try: ")
    assert f.getvalue() == "Usage: cli\nUsage: tool\nTry: run\n"


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [
        ("Run: ", "Run: cli [OPTIONS]\n"),
        ("", "cli [OPTIONS]\n"),
        ("Error in ", "Error in cli [OPTIONS]\n"),
    ],
)
def test_write_usage_custom_prefix(prefix, expected):
    by_keyword = click.HelpFormatter(width=40)
    by_keyword.write_usage("cli", "[OPTIONS]", prefix=prefix)
    assert by_keyword.getvalue() == expected

    by_position = click.HelpFormatter(width=40)
    by_position.write_usage("cli", "[OPTIONS]", prefix)
    assert by_position.getvalue() == expected


def test_write_usage_wraps_arguments_under_their_first_column():
    f = click.HelpFormatter(width=35)
    f.write_usage("cli", "[OPTIONS] SOURCE DESTINATION [EXTRA]...")
    assert f.getvalue() == (
        "Usage: cli [OPTIONS] SOURCE\n           DESTINATION [EXTRA]...\n"
    )


def test_write_usage_puts_arguments_below_a_prefix_that_leaves_too_little_room():
    args = "[OPTIONS] SOURCE DESTINATION [EXTRA]..."
    # "Usage: cli " is 11 wide: with 20 more columns the arguments start on
    # the same line ...
    beside = click.HelpFormatter(width=31)
    beside.write_usage("cli", args)
    assert beside.getvalue() == (
        "Usage: cli [OPTIONS] SOURCE\n"
        "           DESTINATION\n"
        "           [EXTRA]...\n"
    )
    # ... and with one column less they go below it, indented by the width
    # of the prefix and four more.
    below = click.HelpFormatter(width=30)
    below.write_usage("cli", args)
    assert below.getvalue() == (
        "Usage: cli \n"
        "           [OPTIONS] SOURCE\n"
        "           DESTINATION\n"
        "           [EXTRA]...\n"
    )


def test_write_usage_long_program_name():
    f = click.HelpFormatter(width=30)
    f.write_usage("a-rather-long-program-name", "[OPTIONS] CITY")
    assert f.getvalue() == (
        "Usage: a-rather-long-program-name \n           [OPTIONS] CITY\n"
    )


def test_write_usage_twice_writes_two_usage_lines():
    f = click.HelpFormatter(width=40)
    f.write_usage("a", "X")
    f.write_usage("b", "Y")
    assert f.getvalue() == "Usage: a X\nUsage: b Y\n"


def test_write_usage_pads_the_prefix_to_the_indentation():
    # A prefix shorter than the indentation is right aligned in it.
    f = click.HelpFormatter(indent_increment=10, width=40)
    f.indent()
    f.write_usage("cli")
    f.write_usage("cli", "[OPTIONS] CITY")
    assert f.getvalue() == (
        "   Usage: cli\n   Usage: cli \n              [OPTIONS] CITY\n"
    )
    # A prefix wider than the indentation starts in the first column.
    g = click.HelpFormatter(width=40)
    g.indent()
    g.write_usage("cli", "[OPTIONS] CITY")
    assert g.getvalue() == "Usage: cli [OPTIONS] CITY\n"


def test_write_text_wraps_to_the_width():
    f = click.HelpFormatter(width=29)
    assert f.write_text(LOREM) is None
    assert f.getvalue() == "Lorem ipsum dolor sit amet,\nconsectetur adipiscing elit\n"


def test_write_text_indents_every_line_and_counts_the_indent():
    f = click.HelpFormatter(width=29)
    f.indent()
    f.write_text(LOREM)
    assert f.getvalue() == (
        "  Lorem ipsum dolor sit amet,\n  consectetur adipiscing elit\n"
    )

    narrow = click.HelpFormatter(width=28)
    narrow.indent()
    narrow.write_text(LOREM)
    assert narrow.getvalue() == (
        "  Lorem ipsum dolor sit\n  amet, consectetur\n  adipiscing elit\n"
    )


def test_write_text_preserves_paragraphs_and_unwrapped_blocks():
    f = click.HelpFormatter(width=20)
    f.indent()
    f.write_text(
        "first para\nsame para\n\n"
        "\b\nraw   one\n  raw two\n\n"
        "   third para is indented more"
    )
    assert f.getvalue() == (
        "  first para same\n"
        "  para\n"
        "\n"
        "  raw   one\n"
        "    raw two\n"
        "\n"
        "     third para is\n"
        "     indented more\n"
    )


def test_write_text_of_empty_text_writes_a_newline():
    f = click.HelpFormatter(width=20)
    f.write_text("")
    f.write_text("x")
    assert f.getvalue() == "\nx\n"


def test_write_dl_aligns_the_second_column():
    f = click.HelpFormatter(width=40)
    assert f.write_dl(OPTION_ROWS) is None
    assert f.getvalue() == (
        "--name TEXT  The name to greet.\n"
        "-v           Verbose.\n"
        "--help       Show this message and\n"
        "             exit.\n"
    )


def test_write_dl_is_indented():
    f = click.HelpFormatter(width=40)
    f.indent()
    f.write_dl(OPTION_ROWS)
    assert f.getvalue() == (
        "  --name TEXT  The name to greet.\n"
        "  -v           Verbose.\n"
        "  --help       Show this message and\n"
        "               exit.\n"
    )


def test_write_dl_accepts_any_iterable_of_rows():
    f = click.HelpFormatter(width=40)
    f.write_dl(row for row in [("a", "one"), ("bb", "two")])
    assert f.getvalue() == "a   one\nbb  two\n"


def test_write_dl_wraps_the_second_column():
    f = click.HelpFormatter(width=30)
    f.write_dl(
        [
            ("--city", "The city whose weather forecast should be shown today."),
            ("-v", "Verbose."),
        ]
    )
    assert f.getvalue() == (
        "--city  The city whose\n"
        "        weather forecast\n"
        "        should be shown\n"
        "        today.\n"
        "-v      Verbose.\n"
    )


def test_write_dl_second_column_is_never_narrower_than_ten():
    f = click.HelpFormatter(width=5)
    f.write_dl([("--city", "The city whose weather forecast should be shown.")])
    assert f.getvalue() == (
        "--city  The city\n"
        "        whose\n"
        "        weather\n"
        "        forecast\n"
        "        should be\n"
        "        shown.\n"
    )


def test_write_dl_term_wider_than_col_max_gets_a_line_of_its_own():
    f = click.HelpFormatter(width=60)
    f.write_dl(
        [
            ("--a-very-long-option-name-that-is-wide TEXT", "Long one."),
            ("-v", "Verbose."),
        ]
    )
    # The first column is as wide as the default col_max of 30, plus spacing.
    assert f.getvalue() == (
        "--a-very-long-option-name-that-is-wide TEXT\n"
        + " " * 32
        + "Long one.\n"
        + "-v"
        + " " * 30
        + "Verbose.\n"
    )


def test_write_dl_col_max_boundary():
    rows = [("123456", "six"), ("12345", "five"), ("1234", "four")]
    f = click.HelpFormatter(width=40)
    f.write_dl(rows, col_max=5)
    assert f.getvalue() == "123456\n       six\n12345  five\n1234   four\n"

    indented = click.HelpFormatter(width=40)
    indented.indent()
    indented.write_dl(rows, 5)
    assert indented.getvalue() == (
        "  123456\n         six\n  12345  five\n  1234   four\n"
    )

    wide_enough = click.HelpFormatter(width=40)
    wide_enough.write_dl(rows, col_max=6)
    assert wide_enough.getvalue() == "123456  six\n12345   five\n1234    four\n"


def test_write_dl_col_spacing():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", "one"), ("bbb", "two")], col_spacing=5)
    assert f.getvalue() == "a       one\nbbb     two\n"

    by_position = click.HelpFormatter(width=40)
    by_position.write_dl([("a", "one"), ("bbb", "two")], 2, 1)
    assert by_position.getvalue() == "a  one\nbbb\n   two\n"


def test_write_dl_row_without_description_writes_the_term_alone():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", ""), ("bbb", "two")])
    assert f.getvalue() == "a\nbbb  two\n"

    all_empty = click.HelpFormatter(width=40)
    all_empty.indent()
    all_empty.write_dl([("a", ""), ("bbb", "")])
    assert all_empty.getvalue() == "  a\n  bbb\n"


def test_write_dl_keeps_paragraphs_of_a_description():
    f = click.HelpFormatter(width=40)
    f.write_dl([("--city", "First para\nwraps.\n\n\b\nraw   line\n  two\n\nlast")])
    assert f.getvalue() == (
        "--city  First para wraps.\n"
        "        \n"
        "        raw   line\n"
        "          two\n"
        "        \n"
        "        last\n"
    )


def test_write_dl_measures_styled_terms_by_their_visible_width():
    f = click.HelpFormatter(width=40)
    f.write_dl([("\x1b[31m--red\x1b[0m", "Red."), ("--blue-ish", "Blue.")])
    assert f.getvalue() == "\x1b[31m--red\x1b[0m       Red.\n--blue-ish  Blue.\n"


@pytest.mark.parametrize(
    "rows",
    [
        pytest.param([], id="no-rows"),
        pytest.param([("a",)], id="one-column"),
        pytest.param([("a", "b", "c")], id="three-columns"),
        pytest.param([("a", "b"), ("c", "d", "e")], id="one-row-too-wide"),
    ],
)
def test_write_dl_rejects_rows_that_are_not_two_columns(rows):
    f = click.HelpFormatter(width=40)
    f.write_text("before")
    with pytest.raises(TypeError, match="Expected two columns for definition list"):
        f.write_dl(rows)
    # Nothing of the rejected list is written, and the formatter still works.
    assert f.getvalue() == "before\n"
    f.write_dl([("a", "b")])
    assert f.getvalue() == "before\na  b\n"


def test_section_writes_heading_and_indents_its_body():
    f = click.HelpFormatter(width=40)
    with f.section("Options"):
        f.write_dl([("-v", "Verbose.")])
    with f.section("Commands"):
        f.write_text("sync  Sync it.")
        with f.section("Nested"):
            f.write_text("deep")
    f.write_text("after")
    assert f.getvalue() == (
        "Options:\n"
        "  -v  Verbose.\n"
        "\n"
        "Commands:\n"
        "  sync  Sync it.\n"
        "\n"
        "  Nested:\n"
        "    deep\n"
        "after\n"
    )


def test_section_uses_the_indent_increment():
    f = click.HelpFormatter(indent_increment=4, width=40)
    with f.section("Options"):
        f.write_text("body")
    assert f.getvalue() == "Options:\n    body\n"


def test_empty_section_writes_only_its_heading():
    f = click.HelpFormatter(width=40)
    with f.section("Empty"):
        pass
    with f.section("Also empty"):
        pass
    assert f.getvalue() == "Empty:\n\nAlso empty:\n"


def test_section_dedents_after_an_error_in_its_body():
    f = click.HelpFormatter(width=40)
    with pytest.raises(RuntimeError, match="boom"):
        with f.section("Broken"):
            f.write_text("inside")
            raise RuntimeError("boom")
    f.write_text("after")
    assert f.getvalue() == "Broken:\n  inside\nafter\n"


def test_indentation_indents_inside_the_block_only():
    f = click.HelpFormatter(width=40)
    f.write_text("zero")
    with f.indentation():
        f.write_text("one")
        with f.indentation():
            f.write_text("two")
        f.write_text("one again")
    f.write_text("zero again")
    assert f.getvalue() == "zero\n  one\n    two\n  one again\nzero again\n"


def test_indentation_writes_nothing_itself_and_uses_the_increment():
    f = click.HelpFormatter(indent_increment=3, width=40)
    with f.indentation():
        pass
    assert f.getvalue() == ""
    with f.indentation():
        f.write_heading("In")
    f.write_heading("Out")
    assert f.getvalue() == "   In:\nOut:\n"


def test_indentation_dedents_after_an_error_in_its_body():
    f = click.HelpFormatter(width=40)
    with pytest.raises(RuntimeError, match="boom"):
        with f.indentation():
            f.write_text("inside")
            raise RuntimeError("boom")
    f.write_text("after")
    assert f.getvalue() == "  inside\nafter\n"


def test_width_is_given_by_position_or_keyword():
    for f in (click.HelpFormatter(2, 12), click.HelpFormatter(width=12)):
        f.write_text("alpha beta gamma")
        assert f.getvalue() == "alpha beta\ngamma\n"


def test_explicit_width_is_not_limited_by_max_width():
    f = click.HelpFormatter(width=60, max_width=20)
    f.write_text("a" * 58 + " b")
    f.write_text("a" * 59 + " b")
    assert f.getvalue() == "a" * 58 + " b\n" + "a" * 59 + "\nb\n"


@pytest.mark.parametrize("max_width", [40, 52, 1])
def test_width_without_a_given_width_is_never_below_fifty(max_width):
    # max_width less the margin of two would be below 50 on any terminal.
    by_keyword = click.HelpFormatter(max_width=max_width)
    by_position = click.HelpFormatter(2, None, max_width)
    for f in (by_keyword, by_position):
        f.write_text("a" * 48 + " b")
        f.write_text("a" * 49 + " b")
        assert f.getvalue() == "a" * 48 + " b\n" + "a" * 49 + "\nb\n"


def test_whole_help_page():
    f = click.HelpFormatter(width=44)
    f.write_usage("greet", "[OPTIONS] NAME")
    f.write_paragraph()
    with f.indentation():
        f.write_text("Greet NAME politely, and wrap this text at the width.")
    with f.section("Options"):
        f.write_dl(OPTION_ROWS)
    assert f.getvalue() == (
        "Usage: greet [OPTIONS] NAME\n"
        "\n"
        "  Greet NAME politely, and wrap this text at\n"
        "  the width.\n"
        "\n"
        "Options:\n"
        "  --name TEXT  The name to greet.\n"
        "  -v           Verbose.\n"
        "  --help       Show this message and exit.\n"
    )
    assert isinstance(f.getvalue(), str)
