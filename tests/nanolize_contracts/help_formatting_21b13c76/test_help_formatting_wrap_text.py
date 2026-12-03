"""``click.wrap_text`` / ``click.formatting.wrap_text``: wrapping of help text."""

import pytest

import click
import click.formatting

LOREM = "Lorem ipsum dolor sit amet, consectetur adipiscing elit"


@pytest.fixture(params=["click", "click.formatting"])
def wrap_text(request):
    """The function under both names the public interface gives it."""

    def call(*args, **kwargs):
        if request.param == "click":
            return click.wrap_text(*args, **kwargs)
        return click.formatting.wrap_text(*args, **kwargs)

    return call


def test_wraps_between_words_at_the_width(wrap_text):
    assert wrap_text(LOREM, 20) == (
        "Lorem ipsum dolor\nsit amet,\nconsectetur\nadipiscing elit"
    )
    assert wrap_text(LOREM, width=30) == (
        "Lorem ipsum dolor sit amet,\nconsectetur adipiscing elit"
    )


def test_text_shorter_than_the_width_is_returned_unchanged(wrap_text):
    assert wrap_text(LOREM, 200) == LOREM
    assert wrap_text("x", 1) == "x"


@pytest.mark.parametrize(
    ("width", "expected"),
    [
        pytest.param(11, "abcde fghij", id="line-exactly-as-wide-as-width"),
        pytest.param(10, "abcde\nfghij", id="line-one-wider-than-width"),
        pytest.param(5, "abcde\nfghij", id="word-exactly-as-wide-as-width"),
        pytest.param(1, "abcde\nfghij", id="smallest-width"),
    ],
)
def test_width_boundary(wrap_text, width, expected):
    assert wrap_text("abcde fghij", width) == expected


def test_default_width_is_78(wrap_text):
    fits = "a" * 76 + " b"
    assert wrap_text(fits) == fits

    too_wide = "a" * 77 + " b"
    assert wrap_text(too_wide) == "a" * 77 + "\nb"


@pytest.mark.parametrize("text", ["", "   ", "\n", " \t "])
def test_text_without_words_gives_empty_string(wrap_text, text):
    assert wrap_text(text) == ""
    assert wrap_text(text, 10, preserve_paragraphs=True) == ""


def test_surrounding_whitespace(wrap_text):
    # The whitespace a line break replaces is dropped, the text's own leading
    # whitespace is kept.
    assert wrap_text("  leading and trailing  ", 10) == "  leading\nand\ntrailing"
    # Whitespace inside a line is kept as written.
    assert wrap_text("a  b   c", 5) == "a  b\nc"


def test_initial_and_subsequent_indent(wrap_text):
    expected = "> alpha beta\n    gamma\n    delta"
    assert wrap_text("alpha beta gamma delta", 12, "> ", "    ") == expected
    assert (
        wrap_text(
            "alpha beta gamma delta",
            width=12,
            initial_indent="> ",
            subsequent_indent="    ",
        )
        == expected
    )
    # Without the indents the same width holds more words on a line.
    assert wrap_text("alpha beta gamma delta", 12) == "alpha beta\ngamma delta"


def test_indent_only_on_first_or_only_on_following_lines(wrap_text):
    assert wrap_text("alpha beta gamma", 8, initial_indent="* ") == (
        "* alpha\nbeta\ngamma"
    )
    assert wrap_text("alpha beta gamma", 8, subsequent_indent="  ") == (
        "alpha\n  beta\n  gamma"
    )


def test_single_paragraph_mode_keeps_newlines_of_the_text(wrap_text):
    assert wrap_text("a\nb") == "a\nb"
    assert wrap_text("a\n\nb") == "a\n\nb"
    assert wrap_text("one two\nthree four five six", 9) == (
        "one two\nthree\nfour five\nsix"
    )


def test_tabs_are_expanded_to_spaces(wrap_text):
    assert wrap_text("a\tb") == "a       b"
    assert wrap_text("a\tb", preserve_paragraphs=True) == "a       b"


def test_preserve_paragraphs_rewraps_each_paragraph(wrap_text):
    text = "first line\nsecond line\n\nnext para\ncontinues"
    # Lines of one paragraph are joined, paragraphs stay apart.
    assert wrap_text(text, 78, preserve_paragraphs=True) == (
        "first line second line\n\nnext para continues"
    )
    assert wrap_text(text, 12, preserve_paragraphs=True) == (
        "first line\nsecond line\n\nnext para\ncontinues"
    )
    # Without the flag the newlines of the text stay where they are.
    assert wrap_text(text, 78) == text


def test_preserve_paragraphs_collapses_several_empty_lines(wrap_text):
    assert wrap_text("a\n\n\n\nb", preserve_paragraphs=True) == "a\n\nb"
    assert wrap_text("\n\na\n\nb\n\n", preserve_paragraphs=True) == "a\n\nb"


def test_preserve_paragraphs_backspace_marker_stops_rewrapping(wrap_text):
    text = "\b\nkeep   this\n  as is\n\nwrap this text please"
    assert wrap_text(text, 10, preserve_paragraphs=True) == (
        "keep   this\n  as is\n\nwrap this\ntext\nplease"
    )
    # The marker line itself is never part of the result.
    assert "\b" not in wrap_text(text, 10, preserve_paragraphs=True)


def test_preserve_paragraphs_keeps_the_indent_of_a_paragraph(wrap_text):
    text = "    indented para that is long\ncontinued here\n\nnormal para"
    assert wrap_text(text, 20, preserve_paragraphs=True) == (
        "    indented para\n    that is long\n    continued here\n\nnormal para"
    )


def test_preserve_paragraphs_applies_indents_to_every_paragraph(wrap_text):
    assert wrap_text("alpha beta\n\ngamma delta", 8, "> ", "| ", True) == (
        "> alpha\n| beta\n\n> gamma\n| delta"
    )
    unwrapped = wrap_text(
        "\b\nraw one\nraw two\n\nwrapped",
        20,
        initial_indent="> ",
        subsequent_indent="| ",
        preserve_paragraphs=True,
    )
    assert unwrapped == "> raw one\n| raw two\n\n> wrapped"


@pytest.mark.parametrize(
    ("text", "width", "expected"),
    [
        pytest.param("ab-cd ef-gh", 6, "ab-cd\nef-gh", id="hyphen-fits"),
        pytest.param(
            "use --dry-run now", 8, "use\n--dry-run\nnow", id="hyphenated-wider"
        ),
        pytest.param(
            "to Llanfairpwllgwyngyll we go",
            8,
            "to\nLlanfairpwllgwyngyll\nwe go",
            id="long-word",
        ),
    ],
)
def test_words_are_never_cut(wrap_text, text, width, expected):
    assert wrap_text(text, width) == expected


def test_ansi_sequences_do_not_count_toward_the_width(wrap_text):
    styled = "\x1b[31malpha\x1b[0m \x1b[31mbeta\x1b[0m"
    # Ten visible characters fit a width of ten.
    assert wrap_text(styled, 10) == styled
    assert wrap_text(styled, 9) == "\x1b[31malpha\x1b[0m\n\x1b[31mbeta\x1b[0m"
    # A styled indent takes its visible width only.
    assert wrap_text("alpha beta", 12, initial_indent="\x1b[1m>\x1b[0m ") == (
        "\x1b[1m>\x1b[0m alpha beta"
    )


@pytest.mark.parametrize("width", [0, -3])
def test_width_below_one_is_rejected(wrap_text, width):
    with pytest.raises(ValueError, match=f"invalid width {width}"):
        wrap_text("Rain in Paris.", width)
    with pytest.raises(ValueError, match=f"invalid width {width}"):
        wrap_text("Rain in Paris.", width, preserve_paragraphs=True)


def test_result_is_a_string_and_repeats(wrap_text):
    first = wrap_text(LOREM, 20, "- ", "  ", True)
    second = wrap_text(LOREM, 20, "- ", "  ", True)
    assert isinstance(first, str)
    assert first == second == (
        "- Lorem ipsum dolor\n  sit amet,\n  consectetur\n  adipiscing elit"
    )
