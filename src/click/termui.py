from __future__ import annotations

import collections.abc as cabc
import inspect
import io
import itertools
import os
import re
import sys
import typing as t
from contextlib import AbstractContextManager
from contextlib import redirect_stdout
from gettext import gettext as _

from . import _compat
from ._compat import isatty
from ._compat import strip_ansi
from .exceptions import Abort
from .exceptions import UsageError
from .globals import resolve_color_default
from .types import Choice
from .types import convert_type
from .types import ParamType
from .utils import _LazyFile
from .utils import echo

if t.TYPE_CHECKING:
    from ._termui_impl import ProgressBar

V = t.TypeVar("V")

# Looked up on this module at every prompt: CliRunner and the doc tools
# replace it, as they do hidden_prompt_func and _getchar.
visible_prompt_func: t.Callable[[str], str] = input

_ansi_colors = {
    name: base + n
    for prefix, base in (("", 30), ("bright_", 90))
    for n, name in enumerate(
        f"{prefix}{c}"
        for c in ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
    )
}
_ansi_colors["reset"] = 39
_ansi_reset_all = "\033[0m"

_HIDDEN_INPUT_MASK = "'***'"


def hidden_prompt_func(prompt: str) -> str:
    import getpass

    return getpass.getpass(prompt)


def _mask_hidden_input(message: str, value: str) -> str:
    message = message.replace(repr(value), _HIDDEN_INPUT_MASK)

    if value:
        # Whole words only: "1" must not be masked inside "10".
        message = re.sub(
            rf"(?<!\w){re.escape(value)}(?!\w)", _HIDDEN_INPUT_MASK, message
        )

    return message


def _readline_prompt(func: t.Callable[[str], str], text: str, err: bool) -> str:
    """Has ``func`` show ``text`` and read the answer.

    The prompt goes through ``func`` so that readline knows its width, which
    means ANSI codes are stripped here and not by echo.
    """
    stream = sys.stderr if err else sys.stdout

    # Through the module, because CliRunner patches should_strip_ansi there.
    if _compat.should_strip_ansi(stream, resolve_color_default()):
        text = strip_ansi(text)

    if not err:
        return func(text)

    with redirect_stdout(sys.stderr):
        return func(text)


def _build_prompt(
    text: str,
    suffix: str,
    show_default: bool | str = False,
    default: object | None = None,
    show_choices: bool = True,
    type: object | None = None,
) -> str:
    choices = preview = ""

    if show_choices and isinstance(type, Choice):
        choices = f" ({', '.join(map(str, type.choices))})"

    if isinstance(show_default, str) and show_default:
        preview = f" [({show_default})]"
    elif show_default and default is not None:
        preview = f" [{_format_default(default)}]"

    return f"{text}{choices}{preview}{suffix}"


def _format_default(default: V) -> V | str:
    if isinstance(default, (io.IOBase, _LazyFile)):
        name = getattr(default, "name", None)

        if name is not None:
            return str(name)

    return default


@t.overload
def prompt(
    text: str,
    default: str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: None = None,
    value_proc: None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> str: ...


@t.overload
def prompt(
    text: str,
    default: V | str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: ParamType[V, str] | type[V] | None = None,
    value_proc: t.Callable[[str], V] | None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> V: ...


def prompt(
    text: str,
    default: V | str | None = None,
    hide_input: bool = False,
    confirmation_prompt: bool | str = False,
    type: ParamType[V, str] | type[V] | None = None,
    value_proc: t.Callable[[str], V] | None = None,
    prompt_suffix: str = ": ",
    show_default: bool | str = True,
    err: bool = False,
    show_choices: bool = True,
) -> V:
    """Asks until the input converts (and, with ``confirmation_prompt``, is
    repeated identically). Empty input takes ``default``, which is converted
    like typed input. Raises :exc:`Abort` on interrupt or end of input.
    """

    def ask(question: str) -> str:
        try:
            func = hidden_prompt_func if hide_input else visible_prompt_func
            return _readline_prompt(func, question, err)
        except (KeyboardInterrupt, EOFError):
            # getpass leaves the cursor on the prompt line when interrupted.
            if hide_input:
                echo(None, err=err)

            raise Abort() from None

    if value_proc is None:
        value_proc = convert_type(type, default)

    question = _build_prompt(
        text, prompt_suffix, show_default, default, show_choices, type
    )
    repeat = None

    if confirmation_prompt:
        if confirmation_prompt is True:
            confirmation_prompt = _("Repeat for confirmation")

        repeat = _build_prompt(confirmation_prompt, prompt_suffix)

    while True:
        value = ask(question)

        if not value:
            if default is None:
                continue

            value = t.cast("str", default)

        try:
            result = value_proc(value)
        except UsageError as e:
            message = _mask_hidden_input(e.message, value) if hide_input else e.message
            echo(_("Error: {message}").format(message=message), err=err)
            continue

        if repeat is None:
            return result

        again = ask(repeat)

        while value and not again:
            again = ask(repeat)

        if value == again:
            return result

        echo(_("Error: The two entered values do not match."), err=err)


def confirm(
    text: str,
    default: bool | None = False,
    abort: bool = False,
    prompt_suffix: str = ": ",
    show_default: bool = True,
    err: bool = False,
) -> bool:
    """Asks a yes/no question until it is answered; empty input takes
    ``default`` unless that is ``None``. Raises :exc:`Abort` on interrupt,
    and on a negative answer when ``abort`` is set.
    """
    hint = "y/n" if default is None else "Y/n" if default else "y/N"
    question = _build_prompt(text, prompt_suffix, show_default, hint)
    answers = {"y": True, "yes": True, "n": False, "no": False}

    if default is not None:
        answers[""] = default

    while True:
        try:
            value = _readline_prompt(visible_prompt_func, question, err).lower().strip()
        except (KeyboardInterrupt, EOFError):
            raise Abort() from None

        if value in answers:
            break

        echo(_("Error: invalid input"), err=err)

    rv = answers[value]

    if abort and not rv:
        raise Abort()

    return rv


def get_pager_file(
    color: bool | None = None,
) -> t.ContextManager[t.TextIO]:
    from ._termui_impl import get_pager_file

    return get_pager_file(color=resolve_color_default(color))


def echo_via_pager(
    text_or_generator: cabc.Iterable[str] | t.Callable[[], cabc.Iterable[str]] | str,
    color: bool | None = None,
) -> None:
    if inspect.isgeneratorfunction(text_or_generator):
        parts = text_or_generator()
    elif isinstance(text_or_generator, str):
        parts = [text_or_generator]
    else:
        parts = iter(t.cast("cabc.Iterable[str]", text_or_generator))

    with get_pager_file(color=color) as pager:
        for part in itertools.chain(parts, "\n"):
            pager.write(part if isinstance(part, str) else str(part))
            # Per part, so that a slow generator shows up as it goes.
            pager.flush()


@t.overload
def progressbar(
    *,
    length: int,
    label: str | None = None,
    hidden: bool = False,
    show_eta: bool = True,
    show_percent: bool | None = None,
    show_pos: bool = False,
    fill_char: str = "#",
    empty_char: str = "-",
    bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
    info_sep: str = "  ",
    width: int = 36,
    file: t.TextIO | None = None,
    color: bool | None = None,
    update_min_steps: int = 1,
) -> ProgressBar[int]: ...


@t.overload
def progressbar(
    iterable: cabc.Iterable[V] | None = None,
    length: int | None = None,
    label: str | None = None,
    hidden: bool = False,
    show_eta: bool = True,
    show_percent: bool | None = None,
    show_pos: bool = False,
    item_show_func: t.Callable[[V | None], str | None] | None = None,
    fill_char: str = "#",
    empty_char: str = "-",
    bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
    info_sep: str = "  ",
    width: int = 36,
    file: t.TextIO | None = None,
    color: bool | None = None,
    update_min_steps: int = 1,
) -> ProgressBar[V]: ...


def progressbar(
    iterable: cabc.Iterable[V] | None = None,
    length: int | None = None,
    label: str | None = None,
    hidden: bool = False,
    show_eta: bool = True,
    show_percent: bool | None = None,
    show_pos: bool = False,
    item_show_func: t.Callable[[V | None], str | None] | None = None,
    fill_char: str = "#",
    empty_char: str = "-",
    bar_template: str = "%(label)s  [%(bar)s]  %(info)s",
    info_sep: str = "  ",
    width: int = 36,
    file: t.TextIO | None = None,
    color: bool | None = None,
    update_min_steps: int = 1,
) -> ProgressBar[V]:
    """A context manager to iterate over ``iterable`` (or ``range(length)``)
    while a bar is drawn on ``file``; ``update()`` advances it by hand. Off a
    terminal only the label is printed. ``width=0`` fills the terminal.
    """
    from ._termui_impl import ProgressBar

    return ProgressBar(
        iterable=iterable,
        length=length,
        fill_char=fill_char,
        empty_char=empty_char,
        bar_template=bar_template,
        info_sep=info_sep,
        hidden=hidden,
        show_eta=show_eta,
        show_percent=show_percent,
        show_pos=show_pos,
        item_show_func=item_show_func,
        label=label,
        file=file,
        color=resolve_color_default(color),
        update_min_steps=update_min_steps,
        width=width,
    )


def clear() -> None:
    if isatty(sys.stdout):
        echo("\033[2J\033[1;1H", nl=False)


def _is_byte(value: object) -> bool:
    # bool is excluded: True would otherwise pass for the number 1.
    return type(value) is not bool and isinstance(value, int) and 0 <= value <= 255


def _interpret_color(color: int | tuple[int, int, int] | str, offset: int = 0) -> str:
    """The SGR parameters for a colour; ``offset`` is 10 for backgrounds."""
    if isinstance(color, str) and color in _ansi_colors:
        return str(_ansi_colors[color] + offset)

    if _is_byte(color):
        return f"{38 + offset};5;{color:d}"

    if isinstance(color, (tuple, list)) and len(color) == 3 and all(map(_is_byte, color)):
        return f"{38 + offset};2;{color[0]:d};{color[1]:d};{color[2]:d}"

    raise ValueError(_("Unknown color {colour!r}").format(colour=color))


def style(
    text: t.Any,
    fg: int | tuple[int, int, int] | str | None = None,
    bg: int | tuple[int, int, int] | str | None = None,
    bold: bool | None = None,
    dim: bool | None = None,
    underline: bool | None = None,
    overline: bool | None = None,
    italic: bool | None = None,
    blink: bool | None = None,
    reverse: bool | None = None,
    strikethrough: bool | None = None,
    reset: bool = True,
) -> str:
    """Wraps ``text`` in ANSI codes. A colour is a name of ``_ansi_colors``,
    a 256-colour index or an RGB triple; a flag left at ``None`` emits nothing,
    ``False`` emits the code that switches it off.
    """
    if not isinstance(text, str):
        text = str(text)

    codes: list[object] = []

    if fg is not None:
        codes.append(_interpret_color(fg))

    if bg is not None:
        codes.append(_interpret_color(bg, 10))

    for flag, on, off in (
        (bold, 1, 22),
        (dim, 2, 22),
        (underline, 4, 24),
        (overline, 53, 55),
        (italic, 3, 23),
        (blink, 5, 25),
        (reverse, 7, 27),
        (strikethrough, 9, 29),
    ):
        if flag is not None:
            codes.append(on if flag else off)

    start = "".join(f"\033[{code}m" for code in codes)
    return start + text + (_ansi_reset_all if reset else "")


def unstyle(text: str) -> str:
    return strip_ansi(text)


def secho(
    message: t.Any | None = None,
    file: t.IO[t.AnyStr] | None = None,
    nl: bool = True,
    err: bool = False,
    color: bool | None = None,
    **styles: t.Any,
) -> None:
    """``echo(style(message, **styles))``; bytes are echoed unstyled."""
    if message is not None and not isinstance(message, (bytes, bytearray)):
        message = style(message, **styles)

    return echo(message, file=file, nl=nl, err=err, color=color)


@t.overload
def edit(
    text: bytes | bytearray,
    editor: str | None = None,
    env: cabc.Mapping[str, str] | None = None,
    require_save: bool = False,
    extension: str = ".txt",
) -> bytes | None: ...


@t.overload
def edit(
    text: str,
    editor: str | None = None,
    env: cabc.Mapping[str, str] | None = None,
    require_save: bool = True,
    extension: str = ".txt",
) -> str | None: ...


@t.overload
def edit(
    text: None = None,
    editor: str | None = None,
    env: cabc.Mapping[str, str] | None = None,
    require_save: bool = True,
    extension: str = ".txt",
    filename: str
    | os.PathLike[str]
    | cabc.Iterable[str | os.PathLike[str]]
    | None = None,
) -> None: ...


def edit(
    text: str | bytes | bytearray | None = None,
    editor: str | None = None,
    env: cabc.Mapping[str, str] | None = None,
    require_save: bool = True,
    extension: str = ".txt",
    filename: str
    | os.PathLike[str]
    | cabc.Iterable[str | os.PathLike[str]]
    | None = None,
) -> str | bytes | bytearray | None:
    """Opens ``text`` in an editor (a temporary file with ``extension``) and
    returns the result, or ``None`` when ``require_save`` is set and nothing
    was saved. With ``filename`` (one path or several) those files are edited
    in place and ``None`` is returned. The editor command must block.
    """
    from ._termui_impl import Editor

    ed = Editor(editor=editor, env=env, require_save=require_save, extension=extension)

    if filename is None:
        return ed.edit(text)

    if isinstance(filename, (str, os.PathLike)):
        filename = (filename,)

    ed.edit_files(filenames=filename)
    return None


def launch(url: str, wait: bool = False, locate: bool = False) -> int:
    """Opens ``url`` (or a file) in its default application and returns the
    exit code; ``locate`` shows the file in a file manager instead.
    """
    from ._termui_impl import open_url

    return open_url(url, wait=wait, locate=locate)


# Set by the first getchar() call, and replaced by CliRunner.
_getchar: t.Callable[[bool], str] | None = None


def getchar(echo: bool = False) -> str:
    global _getchar

    if _getchar is None:
        from ._termui_impl import getchar as _getchar

    return _getchar(echo)


def raw_terminal() -> AbstractContextManager[int]:
    from ._termui_impl import raw_terminal as f

    return f()


def pause(info: str | None = None, err: bool = False) -> None:
    if not isatty(sys.stdin) or not isatty(sys.stdout):
        return

    if info is None:
        info = _("Press any key to continue...")

    try:
        if info:
            echo(info, nl=False, err=err)

        try:
            getchar()
        except (KeyboardInterrupt, EOFError):
            pass
    finally:
        if info:
            echo(err=err)
