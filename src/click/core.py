from __future__ import annotations

import collections.abc as cabc
import enum
import errno
import inspect
import os
import sys
import typing as t
from abc import ABC
from abc import abstractmethod
from collections import Counter
from contextlib import AbstractContextManager
from contextlib import contextmanager
from contextlib import ExitStack
from functools import update_wrapper
from gettext import gettext as _
from gettext import ngettext
from types import TracebackType

from . import types
from ._utils import FLAG_NEEDS_VALUE
from ._utils import UNSET
from .exceptions import Abort
from .exceptions import BadParameter
from .exceptions import ClickException
from .exceptions import Exit
from .exceptions import MissingParameter
from .exceptions import NoArgsIsHelpError
from .exceptions import NoSuchCommand
from .exceptions import UsageError
from .formatting import HelpFormatter
from .formatting import join_options
from .globals import pop_context
from .globals import push_context
from .parser import _OptionParser
from .parser import _split_opt
from .termui import confirm
from .termui import prompt
from .termui import style
from .utils import _detect_program_name
from .utils import _expand_args
from .utils import _make_default_short_help
from .utils import _PacifyFlushWrapper
from .utils import echo
from .utils import make_str

if t.TYPE_CHECKING:
    from .shell_completion import CompletionItem

F = t.TypeVar("F", bound="t.Callable[..., t.Any]")
V = t.TypeVar("V")

# The name the automatic help option stores under, kept clear of the names
# users give their parameters.
_HELP_OPTION_STORAGE_NAME = "_click_default_help"


def _complete_visible_commands(
    ctx: Context, incomplete: str
) -> cabc.Iterator[tuple[str, Command]]:
    group = t.cast(Group, ctx.command)

    for name in group.list_commands(ctx):
        if not name.startswith(incomplete):
            continue

        command = group.get_command(ctx, name)

        if command is not None and not command.hidden:
            yield name, command


def _check_nested_chain(
    base_command: Group, cmd_name: str, cmd: Command, register: bool = False
) -> None:
    if not (base_command.chain and isinstance(cmd, Group)):
        return

    if register:
        raise RuntimeError(
            f"It is not possible to add the group {cmd_name!r} to another"
            f" group {base_command.name!r} that is in chain mode."
        )

    raise RuntimeError(
        f"Found the group {cmd_name!r} as subcommand to another group "
        f" {base_command.name!r} that is in chain mode. This is not supported."
    )


def _echo_aborted() -> None:
    echo(_("Aborted!"), file=sys.stderr)


def _echo_deprecation(message: str) -> None:
    echo(style(message, fg="red"), err=True)


def _outside_click_stacklevel(skip: cabc.Container[str] = ()) -> int:
    """The ``stacklevel`` with which a warning raised by the caller points
    at the first frame outside of click and of the modules in ``skip``.
    """
    level = 1
    frame = sys._getframe(1)

    while frame is not None:
        module = frame.f_globals.get("__name__", "")

        if not (module == "click" or module.startswith("click.") or module in skip):
            break

        level += 1
        frame = frame.f_back

    return level


def _format_deprecated_label(deprecated: bool | str) -> str:
    label = _("deprecated").upper()
    reason = f": {deprecated}" if isinstance(deprecated, str) else ""
    return f"({label}{reason})"


def _format_deprecated_suffix(deprecated: bool | str) -> str:
    return f" {deprecated}" if isinstance(deprecated, str) else ""


def _append_deprecated_label(text: str | None, deprecated: bool | str) -> str:
    label = _format_deprecated_label(deprecated)
    return f"{text} {label}" if text else label


def batch(iterable: cabc.Iterable[V], batch_size: int) -> list[tuple[V, ...]]:
    # An incomplete last batch is dropped.
    source = iter(iterable)
    return list(zip(*[source] * batch_size))


@contextmanager
def augment_usage_errors(
    ctx: Context, param: Parameter | None = None
) -> cabc.Generator[None]:
    """Attaches the context, and the parameter, to usage errors that pass
    through and lack them.
    """
    try:
        yield
    except UsageError as e:
        if e.ctx is None:
            e.ctx = ctx

        if isinstance(e, BadParameter) and param is not None and e.param is None:
            e.param = param

        raise


def iter_params_for_processing(
    invocation_order: cabc.Sequence[Parameter],
    declaration_order: cabc.Sequence[Parameter],
) -> list[Parameter]:
    """Eager parameters first, and within both groups the parameters in the
    order they were given, followed by those not given, as declared.
    """

    def order(param: Parameter) -> tuple[bool, float]:
        try:
            return not param.is_eager, invocation_order.index(param)
        except ValueError:
            return not param.is_eager, float("inf")

    return sorted(declaration_order, key=order)


class ParameterSource(enum.IntEnum):
    # Ordered from the most to the least explicit source.
    PROMPT = enum.auto()
    COMMANDLINE = enum.auto()
    ENVIRONMENT = enum.auto()
    DEFAULT_MAP = enum.auto()
    DEFAULT = enum.auto()


class Context:
    formatter_class: type[HelpFormatter] = HelpFormatter

    parent: Context | None
    command: Command
    info_name: str | None
    params: dict[str, t.Any]
    args: list[str]
    _protected_args: list[str]
    _opt_prefixes: set[str]
    obj: t.Any
    _meta: dict[str, t.Any]
    default_map: cabc.MutableMapping[str, t.Any] | None
    invoked_subcommand: str | None
    terminal_width: int | None
    max_content_width: int | None
    allow_extra_args: bool
    allow_interspersed_args: bool
    ignore_unknown_options: bool
    help_option_names: list[str]
    token_normalize_func: t.Callable[[str], str] | None
    resilient_parsing: bool
    auto_envvar_prefix: str | None
    color: bool | None
    show_default: bool | None
    _close_callbacks: list[t.Callable[[], t.Any]]
    _depth: int
    _parameter_source: dict[str, ParameterSource]
    _param_default_explicit: dict[str, bool]
    _exit_stack: ExitStack

    def __init__(
        self,
        command: Command,
        parent: Context | None = None,
        info_name: str | None = None,
        obj: t.Any | None = None,
        auto_envvar_prefix: str | None = None,
        default_map: cabc.MutableMapping[str, t.Any] | None = None,
        terminal_width: int | None = None,
        max_content_width: int | None = None,
        resilient_parsing: bool = False,
        allow_extra_args: bool | None = None,
        allow_interspersed_args: bool | None = None,
        ignore_unknown_options: bool | None = None,
        help_option_names: list[str] | None = None,
        token_normalize_func: t.Callable[[str], str] | None = None,
        color: bool | None = None,
        show_default: bool | None = None,
    ) -> None:
        def inherit(value: t.Any, attr: str, source: t.Any = parent) -> t.Any:
            if value is None and source is not None:
                return getattr(source, attr)
            return value

        self.parent = parent
        self.command = command
        self.info_name = info_name
        # Values by parameter name, without the parameters that do not
        # expose their value.
        self.params = {}
        # The arguments parsing left over.
        self.args = []
        # A group's arguments that name and belong to its subcommands.
        self._protected_args = []
        self._opt_prefixes = set(parent._opt_prefixes) if parent else set()
        self.obj = inherit(obj, "obj")
        self._meta = getattr(parent, "meta", {})

        if (
            default_map is None
            and info_name is not None
            and parent is not None
            and parent.default_map is not None
        ):
            default_map = parent.default_map.get(info_name)

        self.default_map = default_map
        # The name of the subcommand a group is about to run, "*" for the
        # subcommands of a chained group, None for none.
        self.invoked_subcommand = None
        self.terminal_width = inherit(terminal_width, "terminal_width")
        self.max_content_width = inherit(max_content_width, "max_content_width")
        self.allow_extra_args = inherit(allow_extra_args, "allow_extra_args", command)
        self.allow_interspersed_args = inherit(
            allow_interspersed_args, "allow_interspersed_args", command
        )
        self.ignore_unknown_options = inherit(
            ignore_unknown_options, "ignore_unknown_options", command
        )

        if help_option_names is None:
            help_option_names = (
                ["--help"] if parent is None else parent.help_option_names
            )

        self.help_option_names = help_option_names
        self.token_normalize_func = inherit(
            token_normalize_func, "token_normalize_func"
        )
        self.resilient_parsing = resilient_parsing

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.upper()
        elif (
            parent is not None
            and parent.auto_envvar_prefix is not None
            and info_name is not None
        ):
            # A subcommand extends its parent's prefix by its own name.
            auto_envvar_prefix = f"{parent.auto_envvar_prefix}_{info_name.upper()}"

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")

        self.auto_envvar_prefix = auto_envvar_prefix
        self.color = inherit(color, "color")
        self.show_default = inherit(show_default, "show_default")
        self._close_callbacks = []
        self._depth = 0
        self._parameter_source = {}
        # Per name in params: whether the parameter that wrote the value
        # was given its default explicitly.
        self._param_default_explicit = {}
        self._exit_stack = ExitStack()

    @property
    def protected_args(self) -> list[str]:
        import warnings

        warnings.warn(
            "'protected_args' is deprecated and will be removed in Click 9.0."
            " 'args' will contain remaining unparsed tokens.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._protected_args

    def to_info_dict(self) -> dict[str, t.Any]:
        return {
            "command": self.command.to_info_dict(self),
            "info_name": self.info_name,
            "allow_extra_args": self.allow_extra_args,
            "allow_interspersed_args": self.allow_interspersed_args,
            "ignore_unknown_options": self.ignore_unknown_options,
            "auto_envvar_prefix": self.auto_envvar_prefix,
        }

    def __enter__(self) -> t.Self:
        self._depth += 1
        push_context(self)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None:
        self._depth -= 1
        suppress = None

        # Only leaving the outermost ``with`` block closes the context.
        if self._depth == 0:
            suppress = self._close_with_exception_info(exc_type, exc_value, tb)

        pop_context()
        return suppress

    @contextmanager
    def scope(self, cleanup: bool = True) -> cabc.Generator[Context]:
        # An extra level of depth keeps the context from closing on exit.
        keep_open = 0 if cleanup else 1
        self._depth += keep_open

        try:
            with self as rv:
                yield rv
        finally:
            self._depth -= keep_open

    @property
    def meta(self) -> dict[str, t.Any]:
        return self._meta

    def make_formatter(self) -> HelpFormatter:
        return self.formatter_class(
            width=self.terminal_width, max_width=self.max_content_width
        )

    def with_resource(self, context_manager: AbstractContextManager[V]) -> V:
        return self._exit_stack.enter_context(context_manager)

    def call_on_close(self, f: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:
        return self._exit_stack.callback(f)

    def close(self) -> None:
        self._close_with_exception_info(None, None, None)

    def _close_with_exception_info(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None:
        suppress = self._exit_stack.__exit__(exc_type, exc_value, tb)
        # A context that is used again starts with a fresh stack.
        self._exit_stack = ExitStack()
        return suppress

    @property
    def command_path(self) -> str:
        path = self.info_name or ""
        parent = self.parent

        if parent is not None:
            pieces = [parent.command_path]

            if isinstance(parent.command, Command):
                for param in parent.command.get_params(self):
                    pieces.extend(param.get_usage_pieces(self))

            path = f"{' '.join(pieces)} {path}"

        return path.lstrip()

    def find_root(self) -> Context:
        ctx = self

        while ctx.parent is not None:
            ctx = ctx.parent

        return ctx

    def find_object(self, object_type: type[V]) -> V | None:
        ctx: Context | None = self

        while ctx is not None:
            if isinstance(ctx.obj, object_type):
                return ctx.obj

            ctx = ctx.parent

        return None

    def ensure_object(self, object_type: type[V]) -> V:
        found = self.find_object(object_type)

        if found is None:
            self.obj = found = object_type()

        return found

    def _default_map_has(self, name: str | None) -> bool:
        defaults = self.default_map
        return (
            name is not None
            and defaults is not None
            and name in defaults
            and defaults[name] is not UNSET
        )

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[True] = True
    ) -> t.Any | None: ...

    @t.overload
    def lookup_default(
        self, name: str, call: t.Literal[False] = ...
    ) -> t.Any | t.Callable[[], t.Any] | None: ...

    def lookup_default(self, name: str, call: bool = True) -> t.Any | None:
        if not self._default_map_has(name):
            return None

        value = t.cast("cabc.MutableMapping[str, t.Any]", self.default_map)[name]
        return value() if call and callable(value) else value

    def fail(self, message: str) -> t.NoReturn:
        raise UsageError(message, self)

    def abort(self) -> t.NoReturn:
        raise Abort()

    def exit(self, code: int = 0) -> t.NoReturn:
        self.close()
        raise Exit(code)

    def get_usage(self) -> str:
        return self.command.get_usage(self)

    def get_help(self) -> str:
        return self.command.get_help(self)

    def _make_sub_context(self, command: Command) -> Context:
        return type(self)(command, info_name=command.name, parent=self)

    @t.overload
    def invoke(
        self, callback: t.Callable[..., V], /, *args: t.Any, **kwargs: t.Any
    ) -> V: ...

    @t.overload
    def invoke(self, callback: Command, /, *args: t.Any, **kwargs: t.Any) -> t.Any: ...

    def invoke(
        self, callback: Command | t.Callable[..., V], /, *args: t.Any, **kwargs: t.Any
    ) -> t.Any | V:
        ctx = self

        if isinstance(callback, Command):
            command = callback

            if command.callback is None:
                raise TypeError(
                    "The given command does not have a callback that can be invoked."
                )

            callback = t.cast("t.Callable[..., V]", command.callback)
            ctx = self._make_sub_context(command)

            # The parameters the caller left out get their defaults.
            for param in command.params:
                if param.expose_value and param.name not in kwargs:
                    default = param.get_default(ctx)
                    kwargs[param.name] = param.type_cast_value(
                        ctx, None if default is UNSET else default
                    )

            # forward() passes these on to the next command.
            ctx.params.update(kwargs)

        with augment_usage_errors(self), ctx:
            return callback(*args, **kwargs)

    def forward(self, cmd: Command, /, *args: t.Any, **kwargs: t.Any) -> t.Any:
        if not isinstance(cmd, Command):
            raise TypeError("Callback is not a command.")

        for name, value in self.params.items():
            kwargs.setdefault(name, value)

        return self.invoke(cmd, *args, **kwargs)

    def set_parameter_source(self, name: str, source: ParameterSource) -> None:
        self._parameter_source[name] = source

    def get_parameter_source(self, name: str) -> ParameterSource | None:
        return self._parameter_source.get(name)


class Command:
    context_class: type[Context] = Context

    # Defaults of the context settings of the same names.
    allow_extra_args = False
    allow_interspersed_args = True
    ignore_unknown_options = False

    name: str | None
    context_settings: cabc.MutableMapping[str, t.Any]
    callback: t.Callable[..., t.Any] | None
    params: list[Parameter]
    help: str | None
    epilog: str | None
    options_metavar: str | None
    short_help: str | None
    add_help_option: bool
    _help_option: Option | None
    no_args_is_help: bool
    hidden: bool
    deprecated: bool | str

    def __init__(
        self,
        name: str | None,
        context_settings: cabc.MutableMapping[str, t.Any] | None = None,
        callback: t.Callable[..., t.Any] | None = None,
        params: list[Parameter] | None = None,
        help: str | None = None,
        epilog: str | None = None,
        short_help: str | None = None,
        options_metavar: str | None = "[OPTIONS]",
        add_help_option: bool = True,
        no_args_is_help: bool = False,
        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:
        self.name = name
        self.context_settings = {} if context_settings is None else context_settings
        self.callback = callback
        self.params = params or []
        self.help = help
        self.epilog = epilog
        self.options_metavar = options_metavar
        self.short_help = short_help
        self.add_help_option = add_help_option
        self._help_option = None
        self.no_args_is_help = no_args_is_help
        self.hidden = hidden
        self.deprecated = deprecated

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
        return {
            "name": self.name,
            "params": [param.to_info_dict() for param in self.get_params(ctx)],
            "help": self.help,
            "epilog": self.epilog,
            "short_help": self.short_help,
            "hidden": self.hidden,
            "deprecated": self.deprecated,
        }

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name}>"

    def get_usage(self, ctx: Context) -> str:
        formatter = ctx.make_formatter()
        self.format_usage(ctx, formatter)
        return formatter.getvalue().rstrip("\n")

    def get_params(self, ctx: Context) -> list[Parameter]:
        params = self.params
        help_option = self.get_help_option(ctx)

        if help_option is not None:
            params = [*params, help_option]

        if __debug__:
            import warnings

            spellings = Counter(opt for param in params for opt in param.opts)

            for opt, count in spellings.items():
                if count > 1:
                    warnings.warn(
                        f"The parameter {opt} is used more than once. "
                        "Remove its duplicate as parameters should be unique.",
                        stacklevel=3,
                    )

            # Options may share a name on purpose, to compete for one value.
            by_name: dict[str, list[Parameter]] = {}

            for param in params:
                by_name.setdefault(param.name, []).append(param)

            for name, sharers in by_name.items():
                if len(sharers) < 2:
                    continue

                if help_option in sharers:
                    warnings.warn(
                        f"The name {name!r} is reserved for the "
                        "automatic help option. Give the parameter a "
                        "different name.",
                        stacklevel=3,
                    )
                elif any(isinstance(param, Argument) for param in sharers):
                    warnings.warn(
                        f"The name {name!r} is used by an argument "
                        "and another parameter. They will overwrite each "
                        "other's value during parsing. Give each parameter "
                        "a unique name.",
                        stacklevel=3,
                    )

        return params

    def format_usage(self, ctx: Context, formatter: HelpFormatter) -> None:
        formatter.write_usage(
            ctx.command_path, " ".join(self.collect_usage_pieces(ctx))
        )

    def collect_usage_pieces(self, ctx: Context) -> list[str]:
        pieces = [self.options_metavar] if self.options_metavar else []

        for param in self.get_params(ctx):
            pieces += param.get_usage_pieces(ctx)

        return pieces

    def get_help_option_names(self, ctx: Context) -> list[str]:
        taken = {
            opt for param in self.params for opt in (*param.opts, *param.secondary_opts)
        }
        return [
            name for name in dict.fromkeys(ctx.help_option_names) if name not in taken
        ]

    def get_help_option(self, ctx: Context) -> Option | None:
        names = self.get_help_option_names(ctx)

        if not names or not self.add_help_option:
            return None

        # Created once: parameters are ordered and compared by identity.
        if self._help_option is None:
            from .decorators import help_option

            help_option(*names, _HELP_OPTION_STORAGE_NAME)(self)
            self._help_option = t.cast(Option, self.params.pop())

        return self._help_option

    def make_parser(self, ctx: Context) -> _OptionParser:
        parser = _OptionParser(ctx)

        for param in self.get_params(ctx):
            param.add_to_parser(parser, ctx)

        return parser

    def get_help(self, ctx: Context) -> str:
        formatter = ctx.make_formatter()
        self.format_help(ctx, formatter)
        return formatter.getvalue().rstrip("\n")

    def get_short_help_str(self, limit: int = 45) -> str:
        if self.short_help:
            text = inspect.cleandoc(self.short_help)
        elif self.help:
            text = _make_default_short_help(self.help, limit)
        else:
            text = ""

        if self.deprecated:
            text = f"{text} {_format_deprecated_label(self.deprecated)}"

        return text.strip()

    def format_help(self, ctx: Context, formatter: HelpFormatter) -> None:
        self.format_usage(ctx, formatter)
        self.format_help_text(ctx, formatter)
        self.format_arguments(ctx, formatter)
        self.format_options(ctx, formatter)
        self.format_epilog(ctx, formatter)

    @staticmethod
    def _write_indented(formatter: HelpFormatter, text: str) -> None:
        formatter.write_paragraph()

        with formatter.indentation():
            formatter.write_text(text)

    def format_help_text(self, ctx: Context, formatter: HelpFormatter) -> None:
        text = ""

        if self.help is not None:
            # A form feed ends the part of the help that is shown.
            text = inspect.cleandoc(self.help).partition("\f")[0]

        if self.deprecated:
            text = _append_deprecated_label(text, self.deprecated)

        if text:
            self._write_indented(formatter, text)

    def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
        records = [
            record
            for param in self.get_params(ctx)
            if (record := param.get_help_record(ctx)) is not None
            and not isinstance(param, Argument)
        ]

        if records:
            with formatter.section(_("Options")):
                formatter.write_dl(records)

    def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
        arguments = [
            param for param in self.get_params(ctx) if isinstance(param, Argument)
        ]

        # The section appears as soon as one argument documents itself.
        if any(argument.help is not None for argument in arguments):
            with formatter.section(_("Positional arguments")):
                formatter.write_dl(
                    [argument.get_help_record(ctx) for argument in arguments]
                )

    def format_epilog(self, ctx: Context, formatter: HelpFormatter) -> None:
        if self.epilog:
            self._write_indented(formatter, inspect.cleandoc(self.epilog))

    def make_context(
        self,
        info_name: str | None,
        args: list[str],
        parent: Context | None = None,
        **extra: t.Any,
    ) -> Context:
        settings = {**self.context_settings, **extra}
        ctx = self.context_class(self, info_name=info_name, parent=parent, **settings)

        with ctx.scope(cleanup=False):
            self.parse_args(ctx, args)

        return ctx

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        if not args and self.no_args_is_help and not ctx.resilient_parsing:
            raise NoArgsIsHelpError(ctx)

        parser = self.make_parser(ctx)
        opts, args, given = parser.parse_args(args=args)

        for param in iter_params_for_processing(given, self.get_params(ctx)):
            args = param.handle_parse_result(ctx, opts, args)[1]

        # UNSET stays in place until every parameter is processed, so that
        # parameters sharing a name see which of them found no value.
        for name, value in ctx.params.items():
            if value is UNSET:
                ctx.params[name] = None

        if args and not ctx.allow_extra_args and not ctx.resilient_parsing:
            ctx.fail(
                ngettext(
                    "Got unexpected extra argument ({args})",
                    "Got unexpected extra arguments ({args})",
                    len(args),
                ).format(args=" ".join(map(str, args)))
            )

        ctx.args = args
        ctx._opt_prefixes.update(parser._opt_prefixes)
        return args

    def invoke(self, ctx: Context) -> t.Any:
        if self.deprecated:
            _echo_deprecation(
                _(
                    "DeprecationWarning: The command {name!r} is deprecated."
                    "{extra_message}"
                ).format(
                    name=self.name,
                    extra_message=_format_deprecated_suffix(self.deprecated),
                )
            )

        if self.callback is not None:
            return ctx.invoke(self.callback, **ctx.params)

    def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
        from click.shell_completion import CompletionItem

        results: list[CompletionItem] = []

        if incomplete and not incomplete[0].isalnum():
            for param in self.get_params(ctx):
                if not isinstance(param, Option) or param.hidden:
                    continue

                # An option that was given is offered again only when it
                # can be given several times.
                if (
                    not param.multiple
                    and ctx.get_parameter_source(param.name)
                    is ParameterSource.COMMANDLINE
                ):
                    continue

                results += [
                    CompletionItem(name, help=param.help)
                    for name in (*param.opts, *param.secondary_opts)
                    if name.startswith(incomplete)
                ]

        # The subcommands of a chained ancestor can follow this command.
        while ctx.parent is not None:
            ctx = ctx.parent

            if isinstance(ctx.command, Group) and ctx.command.chain:
                results += [
                    CompletionItem(name, help=command.get_short_help_str())
                    for name, command in _complete_visible_commands(ctx, incomplete)
                    if name not in ctx._protected_args
                ]

        return results

    @t.overload
    def main(
        self,
        args: cabc.Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: t.Literal[True] = True,
        **extra: t.Any,
    ) -> t.NoReturn: ...

    @t.overload
    def main(
        self,
        args: cabc.Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = ...,
        **extra: t.Any,
    ) -> t.Any: ...

    def main(
        self,
        args: cabc.Sequence[str] | None = None,
        prog_name: str | None = None,
        complete_var: str | None = None,
        standalone_mode: bool = True,
        windows_expand_args: bool = True,
        **extra: t.Any,
    ) -> t.Any:
        if args is not None:
            args = list(args)
        else:
            args = sys.argv[1:]

            if os.name == "nt" and windows_expand_args:
                args = _expand_args(args)

        if prog_name is None:
            prog_name = _detect_program_name()

        self._main_shell_completion(extra, prog_name, complete_var)

        # In standalone mode each handler notes what to print and the exit
        # code, and both happen after the inner ``try``. An interrupt that
        # arrives during that printing may lose the message, never the code.
        report: cabc.Callable[[], None] | None = None
        exit_code = 1

        try:
            try:
                with self.make_context(prog_name, args, **extra) as ctx:
                    rv = self.invoke(ctx)

                    if not standalone_mode:
                        return rv

                    # The return value is not an exit code: commands
                    # return arbitrary data.
                    ctx.exit()
            except Exit as e:
                if not standalone_mode:
                    return e.exit_code

                exit_code = e.exit_code
            except Abort:
                if not standalone_mode:
                    raise

                report = _echo_aborted
            except (EOFError, KeyboardInterrupt) as e:
                # Ends the line on which the terminal echoed "^C".
                echo(file=sys.stderr)

                if not standalone_mode:
                    raise Abort() from e

                report = _echo_aborted
            except ClickException as e:
                if not standalone_mode:
                    raise

                report, exit_code = e.show, e.exit_code
            except OSError as e:
                if e.errno != errno.EPIPE:
                    raise

                sys.stdout = t.cast(t.TextIO, _PacifyFlushWrapper(sys.stdout))
                sys.stderr = t.cast(t.TextIO, _PacifyFlushWrapper(sys.stderr))

            if report is not None:
                report()

            sys.exit(exit_code)
        except (EOFError, KeyboardInterrupt):
            if not standalone_mode:
                raise

            sys.exit(exit_code)

    def _main_shell_completion(
        self,
        ctx_args: cabc.MutableMapping[str, t.Any],
        prog_name: str,
        complete_var: str | None = None,
    ) -> None:
        if complete_var is None:
            identifier = prog_name.replace("-", "_").replace(".", "_")
            complete_var = f"_{identifier}_COMPLETE".upper()

        instruction = os.environ.get(complete_var)

        if instruction:
            from .shell_completion import shell_complete

            sys.exit(
                shell_complete(self, ctx_args, prog_name, complete_var, instruction)
            )

    def __call__(self, *args: t.Any, **kwargs: t.Any) -> t.Any:
        return self.main(*args, **kwargs)


class _FakeSubclassCheck(type):
    """Makes every instance and subclass of the class's base pass for one
    of the class, for the deprecated aliases of ``Command`` and ``Group``.
    """

    def __subclasscheck__(cls, subclass: type) -> bool:
        return issubclass(subclass, cls.__bases__[0])

    def __instancecheck__(cls, instance: t.Any) -> bool:
        return isinstance(instance, cls.__bases__[0])


class _BaseCommand(Command, metaclass=_FakeSubclassCheck):
    pass


class Group(Command):
    allow_extra_args = True
    allow_interspersed_args = False

    # The default ``cls`` of the command() and group() decorators. For
    # group_class, the value ``type`` stands for this group's own class.
    command_class: type[Command] | None = None
    group_class: type[Group | type] | None = None

    commands: cabc.MutableMapping[str, Command]
    invoke_without_command: bool
    subcommand_metavar: str
    chain: bool
    _result_callback: t.Callable[..., t.Any] | None

    def __init__(
        self,
        name: str | None = None,
        commands: cabc.MutableMapping[str, Command]
        | cabc.Sequence[Command]
        | None = None,
        invoke_without_command: bool = False,
        no_args_is_help: bool | None = None,
        subcommand_metavar: str | None = None,
        chain: bool = False,
        result_callback: t.Callable[..., t.Any] | None = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(name, **kwargs)

        if commands is None:
            commands = {}
        elif isinstance(commands, cabc.Sequence):
            commands = {c.name: c for c in commands if c.name is not None}

        self.commands = commands
        self.no_args_is_help = (
            not invoke_without_command if no_args_is_help is None else no_args_is_help
        )
        self.invoke_without_command = invoke_without_command

        if subcommand_metavar is None:
            # Brackets show that the group runs without a subcommand too.
            first = "COMMAND1" if chain else "COMMAND"

            if invoke_without_command:
                first = f"[{first}]"

            subcommand_metavar = f"{first} [ARGS]..."

            if chain:
                subcommand_metavar += " [COMMAND2 [ARGS]...]..."

        self.subcommand_metavar = subcommand_metavar
        self.chain = chain
        self._result_callback = result_callback

        if chain and any(
            isinstance(param, Argument) and not param.required
            for param in self.params
        ):
            raise RuntimeError("A group in chain mode cannot have optional arguments.")

    def to_info_dict(self, ctx: Context) -> dict[str, t.Any]:
        commands = {}

        for name in self.list_commands(ctx):
            command = self.get_command(ctx, name)

            if command is None:
                continue

            sub_ctx = ctx._make_sub_context(command)

            with sub_ctx.scope(cleanup=False):
                commands[name] = command.to_info_dict(sub_ctx)

        return {**super().to_info_dict(ctx), "commands": commands, "chain": self.chain}

    def add_command(self, cmd: Command, name: str | None = None) -> None:
        name = name or cmd.name

        if name is None:
            raise TypeError("Command has no name.")

        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd

    def _registering(
        self,
        factory: t.Callable[..., t.Any],
        kind: str,
        default_cls: t.Any,
        args: tuple[t.Any, ...],
        kwargs: dict[str, t.Any],
    ) -> t.Any:
        """The decorator ``factory`` (command or group) with ``args`` and
        ``kwargs``, which also adds what it creates to this group. Applied
        at once when the only argument is the function to decorate.
        """
        func = None

        if args and callable(args[0]):
            assert len(args) == 1 and not kwargs, (
                f"Use '{kind}(**kwargs)(callable)' to provide arguments."
            )
            (func,) = args
            args = ()

        if default_cls is not None and kwargs.get("cls") is None:
            kwargs["cls"] = default_cls

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = factory(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd

        return decorator if func is None else decorator(func)

    @t.overload
    def command(self, __func: t.Callable[..., t.Any]) -> Command: ...

    @t.overload
    def command(
        self, *args: t.Any, **kwargs: t.Any
    ) -> t.Callable[[t.Callable[..., t.Any]], Command]: ...

    def command(
        self, *args: t.Any, **kwargs: t.Any
    ) -> t.Callable[[t.Callable[..., t.Any]], Command] | Command:
        from .decorators import command

        return self._registering(
            command, "command", self.command_class or None, args, kwargs
        )

    @t.overload
    def group(self, __func: t.Callable[..., t.Any]) -> Group: ...

    @t.overload
    def group(
        self, *args: t.Any, **kwargs: t.Any
    ) -> t.Callable[[t.Callable[..., t.Any]], Group]: ...

    def group(
        self, *args: t.Any, **kwargs: t.Any
    ) -> t.Callable[[t.Callable[..., t.Any]], Group] | Group:
        from .decorators import group

        cls = type(self) if self.group_class is type else self.group_class
        return self._registering(group, "group", cls, args, kwargs)

    def result_callback(self, replace: bool = False) -> t.Callable[[F], F]:
        def decorator(f: F) -> F:
            previous = self._result_callback

            if previous is None or replace:
                self._result_callback = f
                return f

            # Chain: the new callback receives the previous one's result.
            def function(value: t.Any, /, *args: t.Any, **kwargs: t.Any) -> t.Any:
                return f(previous(value, *args, **kwargs), *args, **kwargs)

            self._result_callback = chained = update_wrapper(t.cast(F, function), f)
            return chained  # type: ignore[return-value]

        return decorator

    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        return self.commands.get(cmd_name)

    def list_commands(self, ctx: Context) -> list[str]:
        return sorted(self.commands)

    def collect_usage_pieces(self, ctx: Context) -> list[str]:
        return [*super().collect_usage_pieces(ctx), self.subcommand_metavar]

    def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
        super().format_options(ctx, formatter)
        self.format_commands(ctx, formatter)

    def format_commands(self, ctx: Context, formatter: HelpFormatter) -> None:
        visible = [
            (name, command)
            for name in self.list_commands(ctx)
            if (command := self.get_command(ctx, name)) is not None
            and not command.hidden
        ]

        if not visible:
            return

        # Leaves room for three times the default column spacing.
        limit = formatter.width - 6 - max(len(name) for name, command in visible)

        with formatter.section(_("Commands")):
            formatter.write_dl(
                [(name, command.get_short_help_str(limit)) for name, command in visible]
            )

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:
        rest = super().parse_args(ctx, args)

        if self.chain:
            ctx._protected_args, ctx.args = rest, []
        elif rest:
            ctx._protected_args, ctx.args = rest[:1], rest[1:]

        return ctx.args

    def invoke(self, ctx: Context) -> t.Any:
        def finish(value: t.Any) -> t.Any:
            if self._result_callback is None:
                return value

            return ctx.invoke(self._result_callback, value, **ctx.params)

        if not ctx._protected_args:
            if not self.invoke_without_command:
                ctx.fail(_("Missing command."))

            # Without a subcommand the result callback gets the group's
            # own return value, or an empty list from a chained group.
            with ctx:
                rv = super().invoke(ctx)
                return finish([] if self.chain else rv)

        args = [*ctx._protected_args, *ctx.args]
        ctx.args = []
        ctx._protected_args = []

        # The group's context stays entered, so that its resources live
        # until the result callback has run.
        with ctx:
            if not self.chain:
                cmd_name, cmd, args = self.resolve_command(ctx, args)
                assert cmd is not None
                ctx.invoked_subcommand = cmd_name
                super().invoke(ctx)
                sub_ctx = cmd.make_context(cmd_name, args, parent=ctx)

                with sub_ctx:
                    return finish(sub_ctx.command.invoke(sub_ctx))

            # The group's callback runs before any subcommand is parsed,
            # so it only learns that there are some.
            ctx.invoked_subcommand = "*" if args else None
            super().invoke(ctx)

            # Every subcommand is parsed before the first one runs.
            sub_contexts = []

            while args:
                cmd_name, cmd, args = self.resolve_command(ctx, args)
                assert cmd is not None
                sub_ctx = cmd.make_context(
                    cmd_name,
                    args,
                    parent=ctx,
                    allow_extra_args=True,
                    allow_interspersed_args=False,
                )
                sub_contexts.append(sub_ctx)
                args, sub_ctx.args = sub_ctx.args, []

            results = []

            for sub_ctx in sub_contexts:
                with sub_ctx:
                    results.append(sub_ctx.command.invoke(sub_ctx))

            return finish(results)

    def resolve_command(
        self, ctx: Context, args: list[str]
    ) -> tuple[str | None, Command | None, list[str]]:
        cmd_name = make_str(args[0])
        cmd = self.get_command(ctx, cmd_name)

        if cmd is None and ctx.token_normalize_func is not None:
            cmd_name = ctx.token_normalize_func(cmd_name)
            cmd = self.get_command(ctx, cmd_name)

        if cmd is None and not ctx.resilient_parsing:
            # What looks like an option is parsed as one of the group's,
            # which reports it or handles it, like --help.
            if _split_opt(cmd_name)[0]:
                self.parse_args(ctx, args)

            raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)

        return cmd_name if cmd else None, cmd, args[1:]

    def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
        from click.shell_completion import CompletionItem

        return [
            *(
                CompletionItem(name, help=command.get_short_help_str())
                for name, command in _complete_visible_commands(ctx, incomplete)
            ),
            *super().shell_complete(ctx, incomplete),
        ]


class _MultiCommand(Group, metaclass=_FakeSubclassCheck):
    pass


class CommandCollection(Group):
    sources: list[Group]

    def __init__(
        self,
        name: str | None = None,
        sources: list[Group] | None = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(name, **kwargs)
        self.sources = sources or []

    def add_source(self, group: Group) -> None:
        self.sources.append(group)

    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        found = super().get_command(ctx, cmd_name)

        if found is not None:
            return found

        for source in self.sources:
            found = source.get_command(ctx, cmd_name)

            if found is not None:
                if self.chain:
                    _check_nested_chain(self, cmd_name, found)

                return found

        return None

    def list_commands(self, ctx: Context) -> list[str]:
        names = set(super().list_commands(ctx))

        for source in self.sources:
            names.update(source.list_commands(ctx))

        return sorted(names)


def _check_iter(value: cabc.Iterable[V]) -> cabc.Iterator[V]:
    # A string is not accepted as a sequence of values.
    if isinstance(value, str):
        raise TypeError

    return iter(value)


class Parameter(ABC):
    param_type_name = "parameter"

    # The key in Context.params and the callback's keyword argument.
    name: str
    # The spellings on the command line; for an argument its declaration.
    opts: list[str]
    # The spellings that switch a boolean option off.
    secondary_opts: list[str]
    required: bool
    callback: t.Callable[[Context, Parameter, t.Any], t.Any] | None
    nargs: int
    multiple: bool
    expose_value: bool
    default: t.Any | t.Callable[[], t.Any] | None
    _default_explicit: bool
    is_eager: bool
    metavar: str | None
    envvar: str | cabc.Sequence[str] | None
    _custom_shell_complete: (
        t.Callable[[Context, Parameter, str], list[CompletionItem] | list[str]] | None
    )
    deprecated: bool | str
    help: str | None

    def __init_subclass__(cls, **kwargs: t.Any) -> None:
        super().__init_subclass__(**kwargs)

        if "human_readable_name" in cls.__dict__:
            import warnings

            warnings.warn(
                f"{cls.__name__} overrides 'human_readable_name'. Click no"
                " longer reads that property. Override 'spec' instead. Click"
                " will remove 'human_readable_name' in 9.0.",
                DeprecationWarning,
                stacklevel=_outside_click_stacklevel(skip=("abc",)),
            )

    def __init__(
        self,
        param_decls: cabc.Sequence[str] | None = None,
        type: types.ParamType[t.Any] | t.Any | None = None,
        required: bool = False,
        default: t.Any | t.Callable[[], t.Any] | None = UNSET,
        callback: t.Callable[[Context, Parameter, t.Any], t.Any] | None = None,
        nargs: int | None = None,
        multiple: bool = False,
        metavar: str | None = None,
        expose_value: bool = True,
        is_eager: bool = False,
        envvar: str | cabc.Sequence[str] | None = None,
        shell_complete: t.Callable[
            [Context, Parameter, str], list[CompletionItem] | list[str]
        ]
        | None = None,
        deprecated: bool | str = False,
        help: str | None = None,
    ) -> None:
        self.name, self.opts, self.secondary_opts = self._parse_decls(
            param_decls or (), expose_value
        )
        self.type: types.ParamType[t.Any] = types.convert_type(type, default)
        composite = self.type.is_composite

        if nargs is None:
            nargs = self.type.arity if composite else 1

        self.required = required
        self.callback = callback
        self.nargs = nargs
        self.multiple = multiple
        self.expose_value = expose_value
        self.default = default
        # Stays False for a default that a subclass derives later on.
        self._default_explicit = default is not UNSET
        self.is_eager = is_eager
        self.metavar = metavar
        self.envvar = envvar
        self._custom_shell_complete = shell_complete
        self.deprecated = deprecated

        if help:
            help = inspect.cleandoc(help)

        if deprecated:
            help = _append_deprecated_label(help, deprecated)

        self.help = help

        if __debug__:
            if composite and nargs != self.type.arity:
                raise ValueError(
                    f"'nargs' must be {self.type.arity} (or None) for"
                    f" type {self.type!r}, but it was {nargs}."
                )

            if required and deprecated:
                kind = self.param_type_name
                raise ValueError(
                    f"The {kind} '{self.spec}' "
                    "is deprecated and still required. A deprecated "
                    f"{kind} cannot be required."
                )

    @staticmethod
    def _hide_unset(value: t.Any) -> t.Any:
        return None if value is UNSET else value

    def to_info_dict(self) -> dict[str, t.Any]:
        return {
            "name": self.name,
            "param_type_name": self.param_type_name,
            "opts": self.opts,
            "secondary_opts": self.secondary_opts,
            "type": self.type.to_info_dict(),
            "required": self.required,
            "nargs": self.nargs,
            "multiple": self.multiple,
            "default": self._hide_unset(self.default),
            "envvar": self.envvar,
            "help": self.help,
        }

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name}>"

    @abstractmethod
    def _parse_decls(
        self, decls: cabc.Sequence[str], expose_value: bool
    ) -> tuple[str, list[str], list[str]]:
        """Returns the name, the opts and the secondary opts."""

    def _check_name_is_usable(self, name: str, decls: cabc.Sequence[str]) -> None:
        import keyword

        if keyword.iskeyword(name):
            reason = "which is a Python keyword"
        elif not name.isidentifier():
            reason = "which is not a valid Python identifier"
        else:
            return

        import warnings

        warnings.warn(
            f"{self.param_type_name.capitalize()} {list(decls)!r} uses {name!r}"
            f" as its name, {reason}. This is deprecated and will raise a"
            " TypeError in Click 9.0.",
            DeprecationWarning,
            stacklevel=_outside_click_stacklevel(),
        )

    @property
    def spec(self) -> str:
        """The spelling that stands for the parameter in messages: of the
        opts, the first with the longest prefix.
        """
        if not self.opts:
            return self.name

        return max(self.opts, key=lambda opt: len(_split_opt(opt)[0]))

    @property
    def human_readable_name(self) -> str:
        import warnings

        warnings.warn(
            "'human_readable_name' is deprecated and will be removed in Click"
            " 9.0. Use 'spec' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.spec

    def get_help_spec(self, ctx: Context) -> str:
        return self.spec

    def make_metavar(self, ctx: Context) -> str:
        if self.metavar is not None:
            return self.metavar

        metavar = self.type.get_metavar(param=self, ctx=ctx)

        if metavar is None:
            metavar = self.type.name.upper()

        return metavar if self.nargs == 1 else f"{metavar}..."

    @t.overload
    def get_default(
        self, ctx: Context, call: t.Literal[True] = True
    ) -> t.Any | None: ...

    @t.overload
    def get_default(
        self, ctx: Context, call: bool = ...
    ) -> t.Any | t.Callable[[], t.Any] | None: ...

    def get_default(
        self, ctx: Context, call: bool = True
    ) -> t.Any | t.Callable[[], t.Any] | None:
        value = ctx.lookup_default(self.name, call=False)

        # A None the default map holds on purpose stands.
        if value is None and not ctx._default_map_has(self.name):
            value = self.default

        return value() if call and callable(value) else value

    @abstractmethod
    def add_to_parser(self, parser: _OptionParser, ctx: Context) -> None: ...

    def consume_value(
        self, ctx: Context, opts: cabc.Mapping[str, t.Any]
    ) -> tuple[t.Any, ParameterSource]:
        """The unconverted value, UNSET if there is none, and where it is
        from: the command line, the environment, the default map or the
        default, in that order.
        """
        value = opts.get(self.name, UNSET)

        if value is not UNSET:
            return value, ParameterSource.COMMANDLINE

        value = self.value_from_envvar(ctx)

        if value is not None:
            return value, ParameterSource.ENVIRONMENT

        value = ctx.lookup_default(self.name)

        if value is not None or ctx._default_map_has(self.name):
            # A string is split for several values, like an envvar.
            if isinstance(value, str) and self.nargs != 1:
                value = self.type.split_envvar_value(value)

            return value, ParameterSource.DEFAULT_MAP

        return self.get_default(ctx), ParameterSource.DEFAULT

    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
        if value is None:
            return () if self.multiple or self.nargs == -1 else None

        def items(value: t.Any) -> cabc.Iterator[t.Any]:
            # Only values passed in by hand can fail here: the parser
            # always builds sequences.
            try:
                return _check_iter(value)
            except TypeError:
                raise BadParameter(
                    _("Value must be an iterable."), ctx=ctx, param=self
                ) from None

        def convert(value: t.Any) -> t.Any:
            if self.nargs == 1 or self.type.is_composite:
                return self.type(value, param=self, ctx=ctx)

            values = tuple(items(value))

            if self.nargs != -1 and len(values) != self.nargs:
                raise BadParameter(
                    ngettext(
                        "Takes {nargs} values but 1 was given.",
                        "Takes {nargs} values but {len} were given.",
                        len(values),
                    ).format(nargs=self.nargs, len=len(values)),
                    ctx=ctx,
                    param=self,
                )

            return tuple(self.type(item, self, ctx) for item in values)

        if self.multiple:
            return tuple(convert(item) for item in items(value))

        return convert(value)

    def value_is_missing(self, value: t.Any) -> bool:
        return value is UNSET or (
            (self.nargs != 1 or self.multiple) and value == ()
        )

    def process_value(self, ctx: Context, value: t.Any) -> t.Any:
        # UNSET never reaches type_cast_value, which subclasses override.
        if value is not UNSET:
            value = self.type_cast_value(ctx, value)
        elif self.multiple or self.nargs == -1:
            value = ()

        if self.required and self.value_is_missing(value):
            raise MissingParameter(ctx=ctx, param=self)

        if self.callback is None:
            return value

        # Callbacks never see UNSET: neither as their value nor in the
        # values of the parameters processed before them.
        if value is UNSET:
            value = None

        unset_names = [name for name, v in ctx.params.items() if v is UNSET]

        if not unset_names:
            return self.callback(ctx, self, value)

        with ctx:
            ctx.params.update(dict.fromkeys(unset_names))
            value = self.callback(ctx, self, value)

            # Put UNSET back, except where the callback changed the value.
            for name in unset_names:
                if name in ctx.params and ctx.params[name] is None:
                    ctx.params[name] = UNSET

        return value

    def resolve_envvar_value(self, ctx: Context) -> str | None:
        """The first non-empty value among the parameter's variables."""
        if not self.envvar:
            return None

        names = [self.envvar] if isinstance(self.envvar, str) else self.envvar

        for name in names:
            value = os.environ.get(name)

            if value:
                return value

        return None

    def value_from_envvar(self, ctx: Context) -> str | cabc.Sequence[str] | None:
        value = self.resolve_envvar_value(ctx)

        if value is not None and self.nargs != 1:
            return self.type.split_envvar_value(value)

        return value

    def handle_parse_result(
        self, ctx: Context, opts: cabc.Mapping[str, t.Any], args: list[str]
    ) -> tuple[t.Any, list[str]]:
        name = self.name
        # What an earlier parameter of the same name left behind.
        held_value = ctx.params.get(name, UNSET)
        held_source = ctx.get_parameter_source(name)
        held_explicit = ctx._param_default_explicit.get(name, False)

        with augment_usage_errors(ctx, param=self):
            value, source = self.consume_value(ctx, opts)
            # Set before processing, for callbacks and types to read.
            ctx.set_parameter_source(name, source)

            if (
                self.deprecated
                and value is not UNSET
                and source < ParameterSource.DEFAULT_MAP
            ):
                _echo_deprecation(
                    _(
                        "DeprecationWarning: The {param_type} {name!r} is deprecated."
                        "{extra_message}"
                    ).format(
                        param_type=self.param_type_name,
                        name=self.spec,
                        extra_message=_format_deprecated_suffix(self.deprecated),
                    )
                )

            try:
                value = self.process_value(ctx, value)
            except Exception:
                if not ctx.resilient_parsing:
                    raise

                # A value that cannot be processed counts as missing.
                value = UNSET

        # Parameters that share a name compete for it. The more explicit
        # source wins. Of equal sources the later parameter wins, unless
        # its default is derived and the earlier one's was given.
        if held_value is UNSET:
            wins = True
        elif held_source is None:
            wins = False
        elif source != held_source:
            wins = source < held_source
        else:
            wins = not (
                source == ParameterSource.DEFAULT
                and held_explicit
                and not self._default_explicit
            )

        if wins:
            if self.expose_value:
                ctx.params[name] = value
                ctx._param_default_explicit[name] = self._default_explicit
        elif held_source is not None:
            ctx.set_parameter_source(name, held_source)
        # Otherwise something other than a parameter wrote the value, such
        # as a callback, and the source recorded above stays.

        return value, args

    def get_help_record(self, ctx: Context) -> tuple[str, str] | None:
        return None

    def get_usage_pieces(self, ctx: Context) -> list[str]:
        return []

    def get_error_hint(self, ctx: Context | None) -> str:
        return " / ".join(f"'{opt}'" for opt in self.opts or [self.spec])

    def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
        if self._custom_shell_complete is None:
            return self.type.shell_complete(ctx, self, incomplete)

        results = self._custom_shell_complete(ctx, self, incomplete)

        if results and isinstance(results[0], str):
            from click.shell_completion import CompletionItem

            results = [CompletionItem(c) for c in results]

        return t.cast("list[CompletionItem]", results)


class Option(Parameter):
    param_type_name = "option"

    prompt: str | None
    confirmation_prompt: bool | str
    prompt_required: bool
    hide_input: bool
    hidden: bool
    # Whether the parser lets the option stand without a value.
    _flag_needs_value: bool
    is_flag: bool
    flag_value: t.Any
    type: types.ParamType[t.Any]
    default: t.Any | t.Callable[[], t.Any] | None
    count: bool
    allow_from_autoenv: bool
    show_default: bool | str | None
    show_choices: bool
    show_envvar: bool

    def __init__(
        self,
        param_decls: cabc.Sequence[str] | None = None,
        show_default: bool | str | None = None,
        prompt: bool | str = False,
        confirmation_prompt: bool | str = False,
        prompt_required: bool = True,
        hide_input: bool = False,
        is_flag: bool | None = None,
        flag_value: t.Any = UNSET,
        multiple: bool = False,
        count: bool = False,
        allow_from_autoenv: bool = True,
        type: types.ParamType[t.Any] | t.Any | None = None,
        help: str | None = None,
        hidden: bool = False,
        show_choices: bool = True,
        show_envvar: bool = False,
        deprecated: bool | str = False,
        **attrs: t.Any,
    ) -> None:
        super().__init__(
            param_decls,
            type=type,
            multiple=multiple,
            deprecated=deprecated,
            help=help,
            **attrs,
        )

        if prompt is True:
            if not self.name:
                raise TypeError("'name' is required with 'prompt=True'.")

            self.prompt = self.name.replace("_", " ").capitalize()
        else:
            self.prompt = None if prompt is False else prompt

        self.confirmation_prompt = confirmation_prompt
        self.prompt_required = prompt_required
        self.hide_input = hide_input
        self.hidden = hidden

        # With an optional prompt the option can stand without a value.
        value_optional = self.prompt is not None and not prompt_required

        if is_flag is None:
            # A flag_value or a secondary name makes the option a flag.
            is_flag = flag_value is not UNSET or (
                not value_optional and bool(self.secondary_opts)
            )
        elif is_flag is False and not value_optional:
            value_optional = flag_value is not UNSET or self.default is UNSET

        self.is_flag = bool(is_flag)
        self._flag_needs_value = value_optional

        if type is None:
            if count:
                self.type = types.IntRange(min=0)
            elif self.is_flag:
                self.type = self._flag_type(flag_value)

        # flag_value and default keep UNSET when not given, so that it can
        # be told later. flag_activation_value and get_default resolve it.
        self.flag_value = flag_value
        self.count = count

        if count and self.default is UNSET:
            self.default = 0

        self.allow_from_autoenv = allow_from_autoenv
        self.show_default = show_default
        self.show_choices = show_choices
        self.show_envvar = show_envvar

        if __debug__:
            self._validate(prompt, deprecated)

    @staticmethod
    def _flag_type(flag_value: t.Any) -> types.ParamType[t.Any]:
        if flag_value is UNSET or isinstance(flag_value, bool):
            return types.BoolParamType()

        guessed: types.ParamType[t.Any] = types.convert_type(None, flag_value)

        # A flag_value of no basic type is an object of the program's, not
        # input: it is passed through instead of being made a string.
        if (
            isinstance(guessed, types.StringParamType)
            and not isinstance(flag_value, str)
            and flag_value is not None
        ):
            return types.UNPROCESSED

        return guessed

    @property
    def is_bool_flag(self) -> bool:
        return self.is_flag and isinstance(self.type, types.BoolParamType)

    @property
    def flag_activation_value(self) -> t.Any:
        """What giving the option as a flag stores."""
        if self.flag_value is not UNSET:
            return self.flag_value

        return True if self.is_flag else None

    def _resolve_lazy_default(self, value: t.Any) -> t.Any:
        if not self.is_flag:
            return value

        if value is UNSET:
            if self.multiple and not self.required and not self.prompt:
                return ()

            if self.is_bool_flag and not self.required:
                return False

        # default=True on a flag with a value stands for that value.
        if value is True and not self.is_bool_flag:
            return self.flag_activation_value

        return value

    def _validate(self, prompt: bool | str, deprecated: bool | str) -> None:
        if deprecated and prompt:
            raise ValueError("`deprecated` options cannot use `prompt`.")

        if self.nargs == -1:
            raise TypeError("nargs=-1 is not supported for options.")

        if self.is_bool_flag:
            if self.hide_input and self.prompt is not None:
                raise TypeError(
                    "'prompt' with 'hide_input' is not valid for boolean flag."
                )
        elif self.secondary_opts:
            raise TypeError("Secondary flag is not valid for non-boolean flag.")

        if self.count:
            if self.multiple:
                raise TypeError("'count' is not valid with 'multiple'.")

            if self.is_flag:
                raise TypeError("'count' is not valid with 'is_flag'.")

    def to_info_dict(self) -> dict[str, t.Any]:
        return {
            **super().to_info_dict(),
            "default": self._hide_unset(self._resolve_lazy_default(self.default)),
            "prompt": self.prompt,
            "is_flag": self.is_flag,
            "flag_value": self.flag_activation_value,
            "count": self.count,
            "hidden": self.hidden,
        }

    def get_default(
        self, ctx: Context, call: bool = True
    ) -> t.Any | t.Callable[[], t.Any] | None:
        stored = super().get_default(ctx, call=False)
        value = self._resolve_lazy_default(stored)

        # A flag_value that took the place of True is never called: it
        # is often a class.
        if value is stored and call and callable(value):
            value = value()

        return value

    def get_error_hint(self, ctx: Context | None) -> str:
        hint = super().get_error_hint(ctx)

        if self.show_envvar and self.envvar:
            names = [self.envvar] if isinstance(self.envvar, str) else self.envvar
            # Quoted, as a variable's name may hold a space or a comma.
            quoted = ", ".join(f"'{name}'" for name in names)
            hint += f" (env var: {quoted})"

        return hint

    def _check_name_is_normalized(self, name: str, decls: cabc.Sequence[str]) -> None:
        lowered = name.lower()

        if lowered != name:
            import warnings

            warnings.warn(
                f"Option {list(decls)!r} uses {name!r} as its name. Click 9.0"
                f" lower cases an explicit name like any other declaration, naming"
                f" {lowered!r} instead.",
                DeprecationWarning,
                stacklevel=_outside_click_stacklevel(),
            )

    def _parse_decls(
        self, decls: cabc.Sequence[str], expose_value: bool
    ) -> tuple[str, list[str], list[str]]:
        opts: list[str] = []
        secondary_opts: list[str] = []
        explicit_name = None
        # (prefix, name) of each primary spelling.
        candidates = []

        for decl in decls:
            if decl.isidentifier():
                if explicit_name is not None:
                    raise TypeError(
                        _("Name '{name}' defined twice").format(name=explicit_name)
                    )

                explicit_name = decl
                continue

            # "--on/--off"; ";" separates where "/" is the prefix.
            on, separator, off = decl.partition(";" if decl[:1] == "/" else "/")
            on = on.rstrip() if separator else on

            if on or not separator:
                candidates.append(_split_opt(on))
                opts.append(on)

            if separator:
                off = off.lstrip()

                if off:
                    secondary_opts.append(off)

                if on == off:
                    raise ValueError(
                        _(
                            "Boolean option {decl!r} cannot use the"
                            " same flag for true/false."
                        ).format(decl=decl)
                    )

        name = explicit_name

        if name is None and candidates:
            # The first of the spellings with the longest prefix.
            longest = max(candidates, key=lambda candidate: len(candidate[0]))
            name = longest[1].replace("-", "_").lower()

        if name is None or not name.isidentifier():
            if expose_value:
                raise TypeError(
                    _(
                        "Could not determine name for option with declarations"
                        " {decls!r}"
                    ).format(decls=decls)
                )

            self._check_name_is_usable(name or "", decls)
            return "", opts, secondary_opts

        if not opts and not secondary_opts:
            raise TypeError(
                _(
                    "No options defined but a name was passed ({name})."
                    " Did you mean to declare an argument instead? Did"
                    " you mean to pass '--{name}'?"
                ).format(name=name)
            )

        if explicit_name is not None:
            self._check_name_is_normalized(explicit_name, decls)

        self._check_name_is_usable(name, decls)
        return name, opts, secondary_opts

    def add_to_parser(self, parser: _OptionParser, ctx: Context) -> None:
        action = "append" if self.multiple else "count" if self.count else "store"

        if not self.is_flag:
            parser.add_option(
                obj=self,
                opts=self.opts,
                dest=self.name,
                action=action,
                nargs=self.nargs,
            )
            return

        action += "_const"

        if self.is_bool_flag and self.secondary_opts:
            switches = [(self.opts, True), (self.secondary_opts, False)]
        else:
            switches = [(self.opts, self.flag_activation_value)]

        for opts, const in switches:
            parser.add_option(
                obj=self, opts=opts, dest=self.name, action=action, const=const
            )

    def get_help_spec(self, ctx: Context) -> str:
        takes_value = not self.is_flag and not self.count
        parts = []
        slash_prefix = False

        groups = [self.opts]

        if self.secondary_opts:
            groups.append(self.secondary_opts)

        for opts in groups:
            joined, any_slashes = join_options(opts)
            slash_prefix = slash_prefix or any_slashes

            if takes_value:
                joined += f" {self.make_metavar(ctx=ctx)}"

            parts.append(joined)

        # "/" cannot separate spellings that use it as their prefix.
        return ("; " if slash_prefix else " / ").join(parts)

    def get_help_record(self, ctx: Context) -> tuple[str, str] | None:
        if self.hidden:
            return None

        extra = self.get_help_extra(ctx)
        notes = []

        if "envvars" in extra:
            notes.append(_("env var: {var}").format(var=", ".join(extra["envvars"])))

        if "default" in extra:
            notes.append(_("default: {default}").format(default=extra["default"]))

        if "range" in extra:
            notes.append(extra["range"])

        if "required" in extra:
            notes.append(_(extra["required"]))

        help = self.help or ""

        if notes:
            bracketed = f"[{'; '.join(notes)}]"
            help = f"{help}  {bracketed}" if help else bracketed

        return self.get_help_spec(ctx), help

    def _auto_envvar(self, ctx: Context) -> str | None:
        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:
            return f"{ctx.auto_envvar_prefix}_{self.name.upper()}"

        return None

    def get_help_extra(self, ctx: Context) -> types.OptionHelpExtra:
        extra: types.OptionHelpExtra = {}

        if self.show_envvar:
            envvar = self.envvar or self._auto_envvar(ctx)

            if envvar:
                extra["envvars"] = (
                    (envvar,) if isinstance(envvar, str) else tuple(map(str, envvar))
                )

        # Resilient parsing keeps a default that cannot be converted from
        # failing the help page.
        resilient = ctx.resilient_parsing
        ctx.resilient_parsing = True

        try:
            default = self.get_default(ctx, call=False)
        finally:
            ctx.resilient_parsing = resilient

        shown = ""

        if isinstance(self.show_default, str):
            shown = f"({self.show_default})"
        elif (
            ctx.show_default if self.show_default is None else self.show_default
        ) and default not in (None, UNSET):
            if isinstance(default, (list, tuple)):
                shown = ", ".join(map(str, default))
            elif isinstance(default, enum.Enum):
                shown = default.name
            elif inspect.isfunction(default):
                shown = _("(dynamic)")
            elif self.is_bool_flag:
                # An on/off pair shows the name of the default spelling,
                # a lone flag only shows a default that is on.
                if self.secondary_opts:
                    spellings = self.opts if default else self.secondary_opts
                    shown = _split_opt(spellings[0])[1]
                elif default:
                    shown = str(default)
            elif isinstance(default, str) and default == "":
                shown = '""'
            else:
                shown = str(default)

        if shown:
            extra["default"] = shown

        number_type = self.type

        if isinstance(number_type, types._NumberRangeBase) and not (
            # The range that count gives itself says nothing.
            self.count and number_type.min == 0 and number_type.max is None
        ):
            described = number_type._describe_range()

            if described:
                extra["range"] = described

        if self.required:
            extra["required"] = "required"

        return extra

    def prompt_for_value(self, ctx: Context) -> t.Any:
        assert self.prompt is not None

        # The default is fixed before the user is asked anything.
        default = self.get_default(ctx)

        if self.is_bool_flag:
            # A yes/no question: without a default the user has to answer,
            # and any other default counts by its truth.
            return confirm(
                self.prompt, None if default in (UNSET, None) else bool(default)
            )

        prompt_kwargs: t.Any = {}

        if self.show_default is not None:
            prompt_kwargs["show_default"] = self.show_default

        return prompt(
            self.prompt,
            # Without a default the prompt repeats until it has a value.
            default=self._hide_unset(default),
            type=self.type,
            hide_input=self.hide_input,
            show_choices=self.show_choices,
            confirmation_prompt=self.confirmation_prompt,
            value_proc=lambda x: self.process_value(ctx, x),
            **prompt_kwargs,
        )

    def resolve_envvar_value(self, ctx: Context) -> str | None:
        value = super().resolve_envvar_value(ctx)

        if value is None:
            auto = self._auto_envvar(ctx)

            if auto is not None:
                value = os.environ.get(auto) or None

        return value

    def value_from_envvar(self, ctx: Context) -> t.Any:
        value = self.resolve_envvar_value(ctx)

        if value is None:
            return None

        if self.is_flag and not self.is_bool_flag:
            # The variable may hold the flag's own value, or say as a
            # boolean whether the flag is given. Anything else is ignored.
            if value == self.flag_value:
                return self.flag_value

            given = types.BoolParamType.str_to_bool(value)

            if given is None:
                return None

            return self.flag_value if given else False

        if self.nargs == 1 and not self.multiple:
            return value

        values = self.type.split_envvar_value(value)

        if self.multiple and self.nargs != 1:
            return batch(values, self.nargs)

        return values

    def consume_value(
        self, ctx: Context, opts: cabc.Mapping[str, Parameter]
    ) -> tuple[t.Any, ParameterSource]:
        value, source = super().consume_value(ctx, opts)
        can_prompt = self.prompt is not None and not ctx.resilient_parsing
        from_user = source < ParameterSource.DEFAULT_MAP

        if value is FLAG_NEEDS_VALUE:
            # Given without a value: ask for it, or take the flag's.
            if can_prompt:
                return self.prompt_for_value(ctx), ParameterSource.PROMPT

            return self.flag_activation_value, ParameterSource.COMMANDLINE

        if (
            self.multiple
            and value is not UNSET
            and isinstance(value, cabc.Iterable)
            and from_user
            and any(v is FLAG_NEEDS_VALUE for v in value)
        ):
            # The same for the occurrences of an option given repeatedly.
            value = [
                self.flag_activation_value if v is FLAG_NEEDS_VALUE else v
                for v in value
            ]
            return value, ParameterSource.COMMANDLINE

        if (
            (value is UNSET or not from_user)
            and can_prompt
            and (self.required or self.prompt_required)
        ):
            return self.prompt_for_value(ctx), ParameterSource.PROMPT

        return value, source

    def process_value(self, ctx: Context, value: t.Any) -> t.Any:
        # A boolean flag that is not given is False, without conversion.
        if value is UNSET and self.is_bool_flag and not self.required:
            if self.callback is not None:
                return self.callback(ctx, self, False)

            return False

        return super().process_value(ctx, value)


class Argument(Parameter):
    param_type_name = "argument"

    def __init__(
        self,
        param_decls: cabc.Sequence[str],
        required: bool | None = None,
        help: str | None = None,
        **attrs: t.Any,
    ) -> None:
        if required is None:
            # Required unless it has a default or accepts no value at all.
            required = (
                attrs.get("default", UNSET) is UNSET and attrs.get("nargs", 1) > 0
            )

        if "multiple" in attrs:
            raise TypeError("__init__() got an unexpected keyword argument 'multiple'.")

        super().__init__(param_decls, required=required, help=help, **attrs)

    @property
    def spec(self) -> str:
        return self.name.upper() if self.metavar is None else self.metavar

    def make_metavar(self, ctx: Context) -> str:
        if self.metavar is not None:
            return self.metavar

        var = self.type.get_metavar(param=self, ctx=ctx) or self.name.upper()
        # Types such as Choice bracket their metavar themselves, and those
        # brackets serve to mark an optional argument as well.
        bracketed = var.startswith("[") and var.endswith("]")

        if self.deprecated:
            var += "!"

        if not self.required and not bracketed:
            var = f"[{var}]"

        if self.nargs != 1:
            var += "..."

        return var

    def _parse_decls(
        self, decls: cabc.Sequence[str], expose_value: bool
    ) -> tuple[str, list[str], list[str]]:
        if not decls:
            if expose_value:
                raise TypeError(
                    "Argument is marked as exposed, but does not have a name."
                )

            self._check_name_is_usable("", decls)
            return "", [], []

        if len(decls) > 1:
            raise TypeError(
                _(
                    "Arguments take exactly one parameter declaration, got"
                    " {length}: {decls}."
                ).format(length=len(decls), decls=decls)
            )

        (decl,) = decls
        name = decl.replace("-", "_").lower()
        self._check_name_is_usable(name, decls)
        return name, [decl], []

    def get_usage_pieces(self, ctx: Context) -> list[str]:
        return [self.make_metavar(ctx)]

    def get_help_spec(self, ctx: Context) -> str:
        return self.make_metavar(ctx)

    def get_help_record(self, ctx: Context) -> tuple[str, str]:
        return self.get_help_spec(ctx), self.help or ""

    def get_error_hint(self, ctx: Context | None) -> str:
        return f"'{self.spec if ctx is None else self.get_help_spec(ctx)}'"

    def add_to_parser(self, parser: _OptionParser, ctx: Context) -> None:
        parser.add_argument(dest=self.name, nargs=self.nargs, obj=self)


def __getattr__(name: str) -> object:
    import warnings

    replacements = {"BaseCommand": "Command", "MultiCommand": "Group"}

    if name in replacements:
        warnings.warn(
            f"'{name}' is deprecated and will be removed in Click 9.0. Use"
            f" '{replacements[name]}' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return globals()[f"_{name}"]

    raise AttributeError(name)
