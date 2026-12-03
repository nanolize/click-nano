from __future__ import annotations

import collections.abc as cabc
import typing as t
from gettext import gettext as _
from gettext import ngettext

from ._compat import get_text_stderr
from .globals import resolve_color_default
from .utils import echo
from .utils import format_filename

if t.TYPE_CHECKING:
    from .core import Command
    from .core import Context
    from .core import Parameter


def _join_param_hints(param_hint: cabc.Sequence[str] | str | None) -> str | None:
    if param_hint is None or isinstance(param_hint, str):
        return param_hint
    return " / ".join(map(repr, param_hint))


def _format_possibilities(possibilities: list[str]) -> str:
    names = ", ".join(map(repr, sorted(possibilities)))
    return ngettext(
        "Did you mean {possibility}?",
        "(Did you mean one of: {possibilities}?)",
        len(possibilities),
    ).format(possibility=names, possibilities=names)


class ClickException(Exception):
    exit_code: t.ClassVar[int] = 1
    show_color: t.Final[bool | None]
    message: t.Final[str]

    def __init__(self, message: str) -> None:
        super().__init__(message)
        # The context is gone by the time the error is shown.
        self.show_color = resolve_color_default()
        self.message = message

    def format_message(self) -> str:
        return self.message

    def __str__(self) -> str:
        return self.message

    def _echo_error(self, file: t.IO[t.Any], color: bool | None) -> None:
        echo(
            _("Error: {message}").format(message=self.format_message()),
            file=file,
            color=color,
        )

    def show(self, file: t.IO[t.Any] | None = None) -> None:
        self._echo_error(get_text_stderr() if file is None else file, self.show_color)


class UsageError(ClickException):
    exit_code: t.ClassVar[int] = 2
    ctx: Context | None
    cmd: t.Final[Command | None]

    def __init__(self, message: str, ctx: Context | None = None) -> None:
        super().__init__(message)
        self.ctx = ctx
        self.cmd = ctx.command if ctx else None

    def show(self, file: t.IO[t.Any] | None = None) -> None:
        if file is None:
            file = get_text_stderr()

        ctx = self.ctx
        color = None

        if ctx is not None:
            color = ctx.color
            hint = ""

            if ctx.command.get_help_option(ctx) is not None:
                hint = _("Try '{command} {option}' for help.").format(
                    command=ctx.command_path,
                    option=max(ctx.command.get_help_option_names(ctx), key=len),
                )
                hint += "\n"

            echo(f"{ctx.get_usage()}\n{hint}", file=file, color=color)

        self._echo_error(file, color)


class BadParameter(UsageError):
    param: Parameter | None
    param_hint: cabc.Sequence[str] | str | None

    def __init__(
        self,
        message: str,
        ctx: Context | None = None,
        param: Parameter | None = None,
        param_hint: cabc.Sequence[str] | str | None = None,
    ) -> None:
        super().__init__(message, ctx)
        self.param = param
        self.param_hint = param_hint

    def _resolve_hint(self) -> str | None:
        hint = self.param_hint
        if hint is None and self.param is not None:
            hint = self.param.get_error_hint(self.ctx)
        return _join_param_hints(hint)

    def format_message(self) -> str:
        if self.param_hint is None and self.param is None:
            return _("Invalid value: {message}").format(message=self.message)

        return _("Invalid value for {param_hint}: {message}").format(
            param_hint=self._resolve_hint(), message=self.message
        )


class MissingParameter(BadParameter):
    param_type: t.Final[str | None]

    def __init__(
        self,
        message: str | None = None,
        ctx: Context | None = None,
        param: Parameter | None = None,
        param_hint: cabc.Sequence[str] | str | None = None,
        param_type: str | None = None,
    ) -> None:
        super().__init__(message or "", ctx, param, param_hint)
        self.param_type = param_type

    def format_message(self) -> str:
        hint = self._resolve_hint()
        param = self.param
        kind = self.param_type
        details = [self.message] if self.message else []

        if param is not None:
            if kind is None:
                kind = param.param_type_name

            extra = param.type.get_missing_message(param=param, ctx=self.ctx)
            if extra:
                details.append(extra)

        if kind == "argument":
            missing = _("Missing argument")
        elif kind == "option":
            missing = _("Missing option")
        elif kind == "parameter":
            missing = _("Missing parameter")
        else:
            missing = _("Missing {param_type}").format(param_type=kind)

        if hint:
            missing += f" {hint}"
        if details:
            return f"{missing}. {'. '.join(details)}"
        return f"{missing}."

    def __str__(self) -> str:
        if self.message:
            return self.message
        return _("Missing parameter: {param_name}").format(
            param_name=self.param.name if self.param else None
        )


class _NoSuchName(UsageError):
    possibilities: t.Final[list[str] | None]

    def __init__(
        self,
        name: str,
        message: str | None,
        possibilities: cabc.Iterable[str] | None,
        ctx: Context | None,
        default_message: str,
    ) -> None:
        if message is None:
            message = default_message.format(name=name)
        super().__init__(message, ctx)
        close = None
        if possibilities:
            from difflib import get_close_matches

            close = get_close_matches(name, possibilities)
        self.possibilities = close

    def format_message(self) -> str:
        if self.possibilities:
            return f"{self.message} {_format_possibilities(self.possibilities)}"
        return self.message


class NoSuchOption(_NoSuchName):
    option_name: t.Final[str]

    def __init__(
        self,
        option_name: str,
        message: str | None = None,
        possibilities: cabc.Iterable[str] | None = None,
        ctx: Context | None = None,
    ) -> None:
        super().__init__(
            option_name, message, possibilities, ctx, _("No such option {name!r}.")
        )
        self.option_name = option_name


class NoSuchCommand(_NoSuchName):
    command_name: t.Final[str]

    def __init__(
        self,
        command_name: str,
        message: str | None = None,
        possibilities: cabc.Iterable[str] | None = None,
        ctx: Context | None = None,
    ) -> None:
        super().__init__(
            command_name, message, possibilities, ctx, _("No such command {name!r}.")
        )
        self.command_name = command_name


class BadOptionUsage(UsageError):
    option_name: t.Final[str]

    def __init__(
        self, option_name: str, message: str, ctx: Context | None = None
    ) -> None:
        super().__init__(message, ctx)
        self.option_name = option_name


class BadArgumentUsage(UsageError):
    pass


class NoArgsIsHelpError(UsageError):
    ctx: Context

    def __init__(self, ctx: Context) -> None:
        super().__init__(ctx.get_help(), ctx=ctx)

    def show(self, file: t.IO[t.Any] | None = None) -> None:
        echo(self.format_message(), file=file, err=True, color=self.ctx.color)


class FileError(ClickException):
    ui_filename: t.Final[str]
    filename: t.Final[str]

    def __init__(self, filename: str, hint: str | None = None) -> None:
        super().__init__(_("unknown error") if hint is None else hint)
        self.ui_filename = format_filename(filename)
        self.filename = filename

    def format_message(self) -> str:
        return _("Could not open file {filename!r}: {message}").format(
            filename=self.ui_filename, message=self.message
        )


class Abort(RuntimeError):
    pass


class Exit(RuntimeError):
    __slots__ = ("exit_code",)
    exit_code: t.Final[int]

    def __init__(self, code: int = 0) -> None:
        self.exit_code = code
