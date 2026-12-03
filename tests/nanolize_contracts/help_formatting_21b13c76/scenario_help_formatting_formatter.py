import click


def scenario_write_paragraph_after_writing_empty_string():
    f = click.HelpFormatter(width=40)
    f.write("")
    f.write_paragraph()
    return f.getvalue()


def scenario_write_heading_with_newline_in_heading():
    f = click.HelpFormatter(width=40)
    f.indent()
    f.write_heading("Two\nlines")
    return f.getvalue()


def scenario_write_heading_longer_than_width():
    f = click.HelpFormatter(width=10)
    f.write_heading("A heading that is longer than the width")
    return f.getvalue()


def scenario_write_usage_empty_program_name():
    f = click.HelpFormatter(width=40)
    f.write_usage("", "ARG")
    f.write_usage("")
    return f.getvalue()


def scenario_write_usage_arguments_with_extra_whitespace():
    f = click.HelpFormatter(width=40)
    f.write_usage("cli", "  A   B  ")
    return f.getvalue()


def scenario_write_usage_indent_wider_than_prefix_arguments_below():
    f = click.HelpFormatter(indent_increment=12, width=40)
    f.indent()
    f.write_usage("cli", "[OPTIONS] SOURCE DESTINATION")
    return f.getvalue()


def scenario_write_usage_inside_section():
    f = click.HelpFormatter(width=60)
    with f.section("Try"):
        f.write_usage("cli", "[OPTIONS] SOURCE DESTINATION")
        f.write_usage("cli sync", prefix="or: ")
    return f.getvalue()


def scenario_write_usage_prefix_without_trailing_space():
    f = click.HelpFormatter(width=40)
    f.write_usage("cli", "ARG", prefix="Usage:")
    f.write_usage("cli", prefix="Usage:")
    return f.getvalue()


def scenario_write_usage_width_zero_with_arguments():
    f = click.HelpFormatter(width=0)
    f.write_usage("cli", "ARG")
    return f.getvalue()


def scenario_write_usage_width_zero_without_arguments():
    f = click.HelpFormatter(width=0)
    f.write_usage("cli")
    return f.getvalue()


def scenario_write_text_width_zero():
    f = click.HelpFormatter(width=0)
    f.write_text("abc")
    return f.getvalue()


def scenario_write_text_indent_wider_than_width():
    f = click.HelpFormatter(indent_increment=8, width=5)
    f.indent()
    f.write_text("rain in Paris")
    return f.getvalue()


def scenario_write_text_only_blank_lines():
    f = click.HelpFormatter(width=40)
    f.indent()
    f.write_text("\n\n   \n")
    return f.getvalue()


def scenario_write_text_text_ending_with_newline():
    f = click.HelpFormatter(width=40)
    f.write_text("alpha beta\n")
    f.write_text("gamma")
    return f.getvalue()


def scenario_write_dl_mixed_row_lengths():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a",), ("bb", "two")])
    return f.getvalue()


def scenario_write_dl_whitespace_only_description():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", "   "), ("bbb", "two")])
    return f.getvalue()


def scenario_write_dl_col_max_zero():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", "one"), ("bbb", "two")], col_max=0)
    return f.getvalue()


def scenario_write_dl_col_spacing_zero():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", "one"), ("bbb", "two")], col_spacing=0)
    return f.getvalue()


def scenario_write_dl_empty_terms():
    f = click.HelpFormatter(width=40)
    f.write_dl([("", "one"), ("", "two")])
    return f.getvalue()


def scenario_write_dl_term_exactly_col_max_wide():
    f = click.HelpFormatter(width=60)
    f.write_dl([("x" * 30, "thirty"), ("y" * 31, "thirty-one"), ("z", "one")])
    return f.getvalue()


def scenario_write_dl_long_term_indented_description_wraps():
    f = click.HelpFormatter(width=30)
    f.indent()
    f.write_dl(
        [
            ("--a-long-option-name", "A description that wraps over lines."),
            ("-s", "Short."),
        ],
        col_max=6,
    )
    return f.getvalue()


def scenario_write_dl_description_word_wider_than_column():
    f = click.HelpFormatter(width=24)
    f.write_dl([("--city", "See Llanfairpwllgwyngyll-on-sea or --avoid-it now.")])
    return f.getvalue()


def scenario_write_dl_description_starts_with_newline():
    f = click.HelpFormatter(width=40)
    f.write_dl([("--city", "\nSecond line."), ("-v", "Verbose.")])
    return f.getvalue()


def scenario_write_dl_twice_columns_measured_per_call():
    f = click.HelpFormatter(width=40)
    f.write_dl([("a", "one")])
    f.write_dl([("a-much-wider-term", "two")])
    return f.getvalue()


def scenario_write_dl_empty_rows_inside_section():
    f = click.HelpFormatter(width=40)
    with f.section("Options"):
        f.write_dl([])
    return f.getvalue()


def scenario_write_dl_generator_of_three_column_rows():
    f = click.HelpFormatter(width=40)
    f.write_dl(row for row in [("a", "b", "c")])
    return f.getvalue()


def scenario_section_first_after_usage_and_nested_three_deep():
    f = click.HelpFormatter(indent_increment=3, width=40)
    f.write_usage("cli")
    with f.section("One"):
        with f.section("Two"):
            with f.section("Three"):
                f.write_dl([("k", "v")])
        f.write_text("back in one")
    return f.getvalue()


def scenario_section_with_empty_name():
    f = click.HelpFormatter(width=40)
    f.write_text("before")
    with f.section(""):
        f.write_text("body")
    return f.getvalue()


def scenario_section_reused_after_error_in_body():
    f = click.HelpFormatter(width=40)
    try:
        with f.section("Broken"):
            raise KeyError("lost")
    except KeyError:
        f.write_text("recovered")
    with f.section("Next"):
        f.write_text("body")
    return f.getvalue()


def scenario_indent_twice_dedent_once():
    f = click.HelpFormatter(width=40)
    f.indent()
    f.indent()
    f.dedent()
    f.write_text("one level")
    f.write_dl([("k", "v")])
    f.write_heading("Head")
    return f.getvalue()


def scenario_indent_increment_zero_section_and_indentation():
    f = click.HelpFormatter(indent_increment=0, width=40)
    with f.section("Flat"):
        with f.indentation():
            f.write_text("still flat")
    return f.getvalue()


def scenario_max_width_zero_default_width():
    f = click.HelpFormatter(max_width=0)
    f.write_text("a" * 48 + " b")
    f.write_text("a" * 49 + " b")
    return f.getvalue()


def scenario_getvalue_between_writes():
    f = click.HelpFormatter(width=40)
    values = [f.getvalue()]
    f.write_heading("A")
    values.append(f.getvalue())
    f.write_paragraph()
    values.append(f.getvalue())
    f.write_text("b")
    values.append(f.getvalue())
    values.append(f.getvalue())
    return values
