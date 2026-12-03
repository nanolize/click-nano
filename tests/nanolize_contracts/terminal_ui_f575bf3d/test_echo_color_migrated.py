import io
import sys

import click


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


def echo_to(stream, *args, **kwargs):
    """Echo with ``stream`` as the standard output and return what it got."""
    saved = sys.stdout
    sys.stdout = stream
    try:
        click.echo(*args, **kwargs)
    finally:
        sys.stdout = saved
    return stream.getvalue()


def test_echo_color_flag():
    text = "foo"
    styled_text = click.style(text, fg="red")
    assert styled_text == "\x1b[31mfoo\x1b[0m"

    # Standard output is a terminal.
    assert echo_to(TtyStringIO(), styled_text, color=False) == f"{text}\n"
    assert echo_to(TtyStringIO(), styled_text, color=True) == f"{styled_text}\n"
    assert echo_to(TtyStringIO(), styled_text) == f"{styled_text}\n"

    # Standard output is not a terminal.
    assert echo_to(io.StringIO(), styled_text) == f"{text}\n"
    assert echo_to(io.StringIO(), styled_text, color=True) == f"{styled_text}\n"
