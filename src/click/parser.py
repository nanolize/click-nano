# This code uses parts of optparse written by Gregory P. Ward and
# maintained by the Python Software Foundation.
# Copyright 2001-2006 Gregory P. Ward
# Copyright 2002-2006 Python Software Foundation
from __future__ import annotations

import collections.abc as cabc
import typing as t
from collections import deque
from gettext import gettext as _
from gettext import ngettext

from ._utils import FLAG_NEEDS_VALUE
from ._utils import UNSET
from .exceptions import BadArgumentUsage
from .exceptions import BadOptionUsage
from .exceptions import NoSuchOption
from .exceptions import UsageError

if t.TYPE_CHECKING:
    from ._utils import T_FLAG_NEEDS_VALUE
    from ._utils import T_UNSET
    from .core import Argument as CoreArgument
    from .core import Context
    from .core import Option as CoreOption
    from .core import Parameter as CoreParameter

V = t.TypeVar("V")


def _unpack_args(
    args: cabc.Sequence[str], nargs_spec: cabc.Sequence[int]
) -> tuple[cabc.Sequence[str | cabc.Sequence[str | T_UNSET] | T_UNSET], list[str]]:
    """Distributes ``args`` over the positional slots of ``nargs_spec``.
    Returns one entry per slot and the unused arguments. A slot that found
    no argument holds UNSET. The slots after a ``nargs=-1`` slot are filled
    from the end, and that slot takes everything between.
    """
    pool = deque(args)
    spec = list(nargs_spec)
    stars = [i for i, nargs in enumerate(spec) if nargs < 0]

    if len(stars) > 1:
        raise TypeError("Cannot have two nargs < 0")

    def fill(slots: cabc.Iterable[int], take: t.Callable[[], str]) -> list[t.Any]:
        def one() -> str | T_UNSET:
            try:
                return take()
            except IndexError:
                return UNSET

        filled: list[t.Any] = []
        for nargs in slots:
            if nargs == 1:
                filled.append(one())
            elif nargs > 1:
                filled.append(tuple(one() for _ in range(nargs)))
        return filled

    if not stars:
        return tuple(fill(spec, pool.popleft)), list(pool)

    star = stars[0]
    head = fill(spec[:star], pool.popleft)
    # Taken right to left, so both the slots and their values come reversed.
    tail = [
        slot[::-1] if isinstance(slot, tuple) else slot
        for slot in fill(reversed(spec[star + 1 :]), pool.pop)
    ]
    return (*head, tuple(pool), *reversed(tail)), []


def _split_opt(opt: str) -> tuple[str, str]:
    """Splits ``--name`` into ``("--", "name")``. The prefix is empty when
    ``opt`` starts with a letter or a digit.
    """
    first = opt[:1]
    if first.isalnum():
        return "", opt
    width = 2 if opt[1:2] == first else 1
    return opt[:width], opt[width:]


def _normalize_opt(opt: str, ctx: Context | None) -> str:
    if ctx is None or ctx.token_normalize_func is None:
        return opt
    prefix, name = _split_opt(opt)
    return prefix + ctx.token_normalize_func(name)


class _Option:
    def __init__(
        self,
        obj: CoreOption,
        opts: cabc.Sequence[str],
        dest: str | None,
        action: str | None = None,
        nargs: int = 1,
        const: t.Any | None = None,
    ):
        self._short_opts = []
        self._long_opts = []
        self.prefixes: set[str] = set()

        for opt in opts:
            prefix, name = _split_opt(opt)
            if not prefix:
                raise ValueError(
                    _("Invalid start character for option ({option})").format(
                        option=opt
                    )
                )
            self.prefixes.add(prefix[0])
            if len(prefix) == len(name) == 1:
                self._short_opts.append(opt)
            else:
                self._long_opts.append(opt)
                self.prefixes.add(prefix)

        self.dest = dest
        self.action = action or "store"
        self.nargs = nargs
        self.const = const
        self.obj = obj

    @property
    def takes_value(self) -> bool:
        return self.action in ("store", "append")

    def process(self, value: t.Any, state: _ParsingState) -> None:
        opts: dict[t.Any, t.Any] = state.opts
        dest = self.dest

        match self.action:
            case "store":
                opts[dest] = value
            case "store_const":
                opts[dest] = self.const
            case "append":
                opts.setdefault(dest, []).append(value)
            case "append_const":
                opts.setdefault(dest, []).append(self.const)
            case "count":
                opts[dest] = opts.get(dest, 0) + 1
            case _:
                raise ValueError(f"unknown action '{self.action}'")

        state.order.append(self.obj)


class _Argument:
    def __init__(self, obj: CoreArgument, dest: str | None, nargs: int = 1):
        self.dest = dest
        self.nargs = nargs
        self.obj = obj

    def process(
        self,
        value: str | cabc.Sequence[str | T_UNSET] | T_UNSET,
        state: _ParsingState,
    ) -> None:
        if self.nargs > 1:
            assert isinstance(value, cabc.Sequence)
            found = [item for item in value if item is not UNSET]

            if not found:
                value = UNSET
            elif len(found) != len(value):
                raise BadArgumentUsage(
                    _("Argument {name!r} takes {nargs} values.").format(
                        name=self.dest, nargs=self.nargs
                    )
                )

        # An empty nargs=-1 argument counts as not given.
        if value == ():
            value = UNSET

        state.opts[self.dest] = value  # type: ignore
        state.order.append(self.obj)


class _ParsingState:
    def __init__(self, rargs: list[str]) -> None:
        self.opts: dict[str, t.Any] = {}
        # Positional arguments collected so far.
        self.largs: list[str] = []
        # Arguments still to be read.
        self.rargs = rargs
        self.order: list[CoreParameter] = []


class _OptionParser:
    def __init__(self, ctx: Context | None = None) -> None:
        self.ctx = ctx
        # False stops the parser at the first argument that is not an option.
        self.allow_interspersed_args: bool = True
        # True passes unknown options on as arguments instead of failing.
        self.ignore_unknown_options: bool = False

        if ctx is not None:
            self.allow_interspersed_args = ctx.allow_interspersed_args
            self.ignore_unknown_options = ctx.ignore_unknown_options

        self._short_opt: dict[str, _Option] = {}
        self._long_opt: dict[str, _Option] = {}
        self._opt_prefixes = {"-", "--"}
        self._args: list[_Argument] = []

    def add_option(
        self,
        obj: CoreOption,
        opts: cabc.Sequence[str],
        dest: str | None,
        action: str | None = None,
        nargs: int = 1,
        const: t.Any | None = None,
    ) -> None:
        option = _Option(
            obj,
            [_normalize_opt(opt, self.ctx) for opt in opts],
            dest,
            action=action,
            nargs=nargs,
            const=const,
        )
        self._opt_prefixes.update(option.prefixes)
        self._short_opt.update(dict.fromkeys(option._short_opts, option))
        self._long_opt.update(dict.fromkeys(option._long_opts, option))

    def add_argument(self, obj: CoreArgument, dest: str | None, nargs: int = 1) -> None:
        self._args.append(_Argument(obj, dest=dest, nargs=nargs))

    def parse_args(
        self, args: list[str]
    ) -> tuple[dict[str, t.Any], list[str], list[CoreParameter]]:
        """Returns the values by parameter name, the leftover arguments and
        the parameters in the order they were given.
        """
        state = _ParsingState(args)
        try:
            self._process_args_for_options(state)
            self._process_args_for_args(state)
        except UsageError:
            if self.ctx is None or not self.ctx.resilient_parsing:
                raise
        return state.opts, state.largs, state.order

    def _process_args_for_args(self, state: _ParsingState) -> None:
        values, leftover = _unpack_args(
            state.largs + state.rargs, [arg.nargs for arg in self._args]
        )

        for index, arg in enumerate(self._args):
            arg.process(values[index], state)

        state.largs = leftover
        state.rargs = []

    def _looks_like_option(self, arg: str) -> bool:
        return arg[:1] in self._opt_prefixes and len(arg) > 1

    def _process_args_for_options(self, state: _ParsingState) -> None:
        rargs = state.rargs

        while rargs:
            arg = rargs.pop(0)

            if arg == "--":
                return

            if self._looks_like_option(arg):
                self._process_opts(arg, state)
            elif self.allow_interspersed_args:
                state.largs.append(arg)
            else:
                rargs.insert(0, arg)
                return

    def _match_long_opt(
        self, opt: str, explicit_value: str | None, state: _ParsingState
    ) -> None:
        option = self._long_opt.get(opt)

        if option is None:
            raise NoSuchOption(opt, possibilities=self._long_opt, ctx=self.ctx)

        value: t.Any = UNSET

        if option.takes_value:
            # Nothing raises between pushing the attached value back and
            # reading it, so it is always consumed.
            if explicit_value is not None:
                state.rargs.insert(0, explicit_value)
            value = self._get_value_from_state(opt, option, state)
        elif explicit_value is not None:
            raise BadOptionUsage(
                opt, _("Option {name!r} does not take a value.").format(name=opt)
            )

        option.process(value, state)

    def _match_short_opt(self, arg: str, state: _ParsingState) -> None:
        prefix = arg[0]
        unknown = []

        for position, char in enumerate(arg[1:], 2):
            opt = _normalize_opt(prefix + char, self.ctx)
            option = self._short_opt.get(opt)

            if not option:
                if not self.ignore_unknown_options:
                    raise NoSuchOption(opt, ctx=self.ctx)
                unknown.append(char)
                continue

            if not option.takes_value:
                option.process(UNSET, state)
                continue

            # What follows the option's letter is its value.
            attached = arg[position:]
            if attached:
                state.rargs.insert(0, attached)
            option.process(self._get_value_from_state(opt, option, state), state)
            if attached:
                break

        # The unknown letters are passed on together as one argument.
        if self.ignore_unknown_options and unknown:
            state.largs.append(prefix + "".join(unknown))

    def _get_value_from_state(
        self, option_name: str, option: _Option, state: _ParsingState
    ) -> str | cabc.Sequence[str] | T_UNSET | T_FLAG_NEEDS_VALUE:
        nargs = option.nargs
        rargs = state.rargs
        value_optional = option.obj._flag_needs_value

        if len(rargs) < nargs:
            if value_optional:
                return FLAG_NEEDS_VALUE

            raise BadOptionUsage(
                option_name,
                ngettext(
                    "Option {name!r} requires an argument.",
                    "Option {name!r} requires {nargs} arguments.",
                    nargs,
                ).format(name=option_name, nargs=nargs),
            )

        if nargs != 1:
            value = tuple(rargs[:nargs])
            del rargs[:nargs]
            return value

        # An optional value is not read from what looks like the next option.
        if (
            value_optional
            and isinstance(rargs[0], str)
            and self._looks_like_option(rargs[0])
        ):
            return FLAG_NEEDS_VALUE

        return rargs.pop(0)

    def _process_opts(self, arg: str, state: _ParsingState) -> None:
        long_opt, has_value, attached = arg.partition("=")

        # Anything is tried as a long option first, so "-foo" may be one.
        try:
            self._match_long_opt(
                _normalize_opt(long_opt, self.ctx),
                attached if has_value else None,
                state,
            )
        except NoSuchOption:
            # Only an argument with a one character prefix can be a group
            # of short options.
            if arg[:2] not in self._opt_prefixes:
                self._match_short_opt(arg, state)
            elif self.ignore_unknown_options:
                state.largs.append(arg)
            else:
                raise


def __getattr__(name: str) -> object:
    import warnings

    if name in {
        "OptionParser",
        "Argument",
        "Option",
        "split_opt",
        "normalize_opt",
        "ParsingState",
    }:
        warnings.warn(
            f"'parser.{name}' is deprecated and will be removed in Click 9.0."
            " The old parser is available in 'optparse'.",
            DeprecationWarning,
            stacklevel=2,
        )
        return globals()[f"_{name}"]

    if name == "split_arg_string":
        from .shell_completion import split_arg_string

        warnings.warn(
            "Importing 'parser.split_arg_string' is deprecated, it will only be"
            " available in 'shell_completion' in Click 9.0.",
            DeprecationWarning,
            stacklevel=2,
        )
        return split_arg_string

    raise AttributeError(name)
