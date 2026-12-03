import click
import click.formatting


def scenario_empty_text_width_zero():
    return click.wrap_text("", 0)


def scenario_width_one_many_words():
    return click.wrap_text("a bb ccc d", 1)


def scenario_negative_width_preserve_paragraphs():
    return click.formatting.wrap_text("Rain in Paris.", -1, preserve_paragraphs=True)


def scenario_indent_wider_than_width():
    return click.wrap_text("x y", 5, initial_indent=" " * 8)


def scenario_subsequent_indent_wider_than_width():
    return click.wrap_text("alpha beta gamma", 6, subsequent_indent=" " * 9)


def scenario_blank_line_of_spaces_between_paragraphs():
    return click.wrap_text("one\n   \ntwo", 20, preserve_paragraphs=True)


def scenario_marker_alone_preserve_paragraphs():
    return click.wrap_text("\b", preserve_paragraphs=True)


def scenario_marker_block_without_lines_after_paragraph():
    return click.wrap_text("x\n\n\b\n", preserve_paragraphs=True)


def scenario_indented_marker_block():
    return click.wrap_text("    \b\n  raw one\nraw two", 20, preserve_paragraphs=True)


def scenario_marker_without_preserve_paragraphs():
    return click.wrap_text("\b\nraw one\nraw two")


def scenario_marker_block_wider_than_width():
    return click.wrap_text(
        "\b\nthis raw line is wider than the width\nshort",
        10,
        preserve_paragraphs=True,
    )


def scenario_carriage_return_line_endings_preserve_paragraphs():
    return click.wrap_text("a\r\nb\r\n\r\nc", preserve_paragraphs=True)


def scenario_tab_inside_wrapped_text():
    return click.wrap_text("ab\tcd ef\tgh", 12)


def scenario_sentence_with_two_spaces():
    return click.wrap_text("Hello. World.  Again", 14)


def scenario_non_ascii_words():
    return click.wrap_text("été à Paris 日本語", 6)


def scenario_styled_word_wider_than_width():
    return click.wrap_text("go \x1b[1mLlanfairpwllgwyngyll\x1b[0m now", 6)


def scenario_differently_indented_paragraphs_with_indents():
    return click.wrap_text(
        "  two in\nsame para\n\n      six in and wraps here\n\nnone",
        16,
        initial_indent="# ",
        subsequent_indent="#   ",
        preserve_paragraphs=True,
    )


def scenario_second_line_of_paragraph_indented():
    return click.wrap_text("first\n    second", 30, preserve_paragraphs=True)


def scenario_trailing_newline_single_paragraph():
    return click.wrap_text("alpha beta\n", 30)


def scenario_only_newlines_single_paragraph():
    return click.wrap_text("\n\n\n")


def scenario_hundred_single_letter_words_default_width():
    return click.wrap_text(" ".join("abcdefghij" * 10))
