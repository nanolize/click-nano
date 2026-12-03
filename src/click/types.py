from __future__ import annotations

import abc
import collections.abc as cabc
import enum
import os
import stat
import sys
import typing as t
import uuid
from datetime import datetime
from gettext import gettext as _
from gettext import ngettext

from ._compat import _get_argv_encoding
from ._compat import open_stream
from .exceptions import BadParameter
from .utils import _LazyFile
from .utils import _safecall
from .utils import format_filename

if t.TYPE_CHECKING:
    import typing_extensions as te

    from .core import Context
    from .core import Parameter
    from .shell_completion import CompletionItem

_ValueT = t.TypeVar("_ValueT")
_ValueT_contra = t.TypeVar("_ValueT_contra", contravariant=True)
_ValueT_co = t.TypeVar("_ValueT_co", covariant=True)

# TypeVar defaults (PEP 696) exist at runtime from Python 3.13 on. Before
# that, ParamType.__class_getitem__ fills in the omitted input type.
if t.TYPE_CHECKING:
    _InputT_contra = te.TypeVar("_InputT_contra", contravariant=True, default=t.Any)
    _PathT_co = te.TypeVar(
        "_PathT_co", covariant=True, default="str | bytes | os.PathLike[str]"
    )
elif sys.version_info >= (3, 13):
    _InputT_contra = t.TypeVar("_InputT_contra", contravariant=True, default=t.Any)
    _PathT_co = t.TypeVar(
        "_PathT_co", covariant=True, default=str | bytes | os.PathLike[str]
    )
else:
    _InputT_contra = t.TypeVar("_InputT_contra", contravariant=True)
    _PathT_co = t.TypeVar("_PathT_co", covariant=True)

_FloatValueT = t.TypeVar("_FloatValueT", bound=float)
_FloatValueT_co = t.TypeVar("_FloatValueT_co", bound=float, covariant=True)


class ParamTypeInfoDict(t.TypedDict):
    param_type: str
    name: str


class ParamType(t.Generic[_ValueT_co, _InputT_contra], abc.ABC):
    is_composite: t.ClassVar[bool] = False
    arity: int = 1
    name: str
    # Separator of a list of values in an environment variable. None
    # splits on any whitespace.
    envvar_list_splitter: t.ClassVar[str | None] = None

    if sys.version_info < (3, 13):

        def __class_getitem__(cls, params: t.Any) -> t.Any:
            if cls is ParamType:
                if not isinstance(params, tuple):
                    params = (params,)
                if len(params) == 1:
                    params += (t.Any,)
            return super().__class_getitem__(params)  # type: ignore[misc]

    def to_info_dict(self) -> ParamTypeInfoDict:
        # The class name up to its "ParamType" or "ParameterType" suffix.
        param_type = type(self).__name__.partition("ParamType")[0]
        param_type = param_type.partition("ParameterType")[0]
        return {"param_type": param_type, "name": getattr(self, "name", param_type)}

    @t.overload
    def __call__(
        self,
        value: None,
        param: Parameter | None = None,
        ctx: Context | None = None,
    ) -> None: ...

    @t.overload
    def __call__(
        self,
        value: _InputT_contra,
        param: Parameter | None = None,
        ctx: Context | None = None,
    ) -> _ValueT_co: ...

    def __call__(
        self,
        value: _InputT_contra | None,
        param: Parameter | None = None,
        ctx: Context | None = None,
    ) -> _ValueT_co | None:
        if value is None:
            return None
        return self.convert(value, param, ctx)

    def get_metavar(self, param: Parameter, ctx: Context) -> str | None:
        return None

    def get_missing_message(self, param: Parameter, ctx: Context | None) -> str | None:
        return None

    def convert(
        self, value: _InputT_contra, param: Parameter | None, ctx: Context | None
    ) -> _ValueT_co:
        return t.cast("_ValueT_co", value)

    def split_envvar_value(self, rv: str) -> cabc.Sequence[str]:
        return (rv or "").split(self.envvar_list_splitter)

    def fail(
        self,
        message: str,
        param: Parameter | None = None,
        ctx: Context | None = None,
    ) -> t.NoReturn:
        raise BadParameter(message, ctx=ctx, param=param)

    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        return []


class CompositeParamType(ParamType[_ValueT_co]):
    is_composite: t.ClassVar[bool] = True

    @property
    @abc.abstractmethod
    def arity(self) -> int: ...  # type: ignore[override]


class FuncParamTypeInfoDict(ParamTypeInfoDict, t.Generic[_ValueT_contra, _ValueT_co]):
    func: t.Callable[[_ValueT_contra], _ValueT_co]


class FuncParamType(ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]):
    name: str
    func: t.Callable[[_ValueT_contra], _ValueT_co]

    def __init__(self, func: t.Callable[[_ValueT_contra], _ValueT_co]) -> None:
        self.name = func.__name__
        self.func = func

    def to_info_dict(self) -> FuncParamTypeInfoDict[_ValueT_contra, _ValueT_co]:
        return {"func": self.func, **super().to_info_dict()}

    def convert(
        self, value: _ValueT_contra, param: Parameter | None, ctx: Context | None
    ) -> _ValueT_co:
        try:
            return self.func(value)
        except ValueError as error:
            message = str(error)

        if not message:
            try:
                message = str(value)
            except UnicodeError:
                message = t.cast("bytes", value).decode("utf-8", "replace")

        self.fail(message, param, ctx)


class UnprocessedParamType(ParamType[t.Any]):
    name = "text"

    def convert(
        self, value: _ValueT, param: Parameter | None, ctx: Context | None
    ) -> _ValueT:
        return value

    def __repr__(self) -> str:
        return "UNPROCESSED"


class StringParamType(ParamType[str]):
    name = "text"

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> str:
        if not isinstance(value, bytes):
            return str(value)

        for encoding in dict.fromkeys(
            (_get_argv_encoding(), sys.getfilesystemencoding())
        ):
            try:
                return value.decode(encoding)
            except UnicodeError:
                pass

        return value.decode("utf-8", "replace")

    def __repr__(self) -> str:
        return "STRING"


class ChoiceInfoDict(ParamTypeInfoDict, t.Generic[_ValueT_co]):
    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool


class Choice(ParamType[_ValueT_co], t.Generic[_ValueT_co]):
    name: str = "choice"
    choices: tuple[_ValueT_co, ...]
    case_sensitive: bool

    def __init__(
        self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True
    ) -> None:
        self.choices = tuple(choices)
        self.case_sensitive = case_sensitive

    def to_info_dict(self) -> ChoiceInfoDict[_ValueT_co]:
        return {
            "choices": self.choices,
            "case_sensitive": self.case_sensitive,
            **super().to_info_dict(),
        }

    def _normalized_mapping(
        self, ctx: Context | None = None
    ) -> cabc.Mapping[_ValueT_co, str]:
        return {c: self.normalize_choice(choice=c, ctx=ctx) for c in self.choices}

    def normalize_choice(self, choice: object, ctx: Context | None) -> str:
        """The string a user types to select ``choice``: the name of an
        enum member, otherwise ``str(choice)``, normalized by the context.
        """
        text = choice.name if isinstance(choice, enum.Enum) else str(choice)

        if ctx is not None and ctx.token_normalize_func is not None:
            text = ctx.token_normalize_func(text)

        return text if self.case_sensitive else text.casefold()

    def get_metavar(self, param: Parameter, ctx: Context) -> str | None:
        names: cabc.Iterable[str]

        if param.param_type_name == "option" and not param.show_choices:  # type: ignore[attr-defined]
            names = dict.fromkeys(
                convert_type(type(choice)).name.upper() for choice in self.choices
            )
        else:
            names = map(str, self._normalized_mapping(ctx=ctx).values())

        joined = "|".join(names)

        # Curly braces mark a required argument.
        if param.required and param.param_type_name == "argument":
            return f"{{{joined}}}"

        return f"[{joined}]"

    def get_missing_message(self, param: Parameter, ctx: Context | None) -> str:
        return _("Choose from:\n\t{choices}").format(
            choices=",\n\t".join(self._normalized_mapping(ctx=ctx).values())
        )

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> _ValueT_co:
        wanted = self.normalize_choice(choice=value, ctx=ctx)

        for choice, normalized in self._normalized_mapping(ctx=ctx).items():
            if normalized == wanted:
                return choice

        self.fail(
            self.get_invalid_choice_message(value=value, ctx=ctx),
            param=param,
            ctx=ctx,
        )

    def get_invalid_choice_message(self, value: t.Any, ctx: Context | None) -> str:
        listed = ", ".join(map(repr, self._normalized_mapping(ctx=ctx).values()))
        return ngettext(
            "{value!r} is not {choice}.",
            "{value!r} is not one of {choices}.",
            len(self.choices),
        ).format(value=value, choice=listed, choices=listed)

    def __repr__(self) -> str:
        return _("Choice({choices})").format(choices=list(self.choices))

    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        from click.shell_completion import CompletionItem

        fold: t.Callable[[str], str] = str if self.case_sensitive else str.lower
        start = fold(incomplete)
        return [
            CompletionItem(name)
            for name in (self.normalize_choice(c, ctx) for c in self.choices)
            if fold(name).startswith(start)
        ]


class DateTimeInfoDict(ParamTypeInfoDict):
    formats: cabc.Sequence[str]


class DateTime(ParamType[datetime]):
    name = "datetime"
    formats: cabc.Sequence[str]

    def __init__(self, formats: cabc.Sequence[str] | None = None):
        self.formats = formats or [
            "%Y-%m-%d",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
        ]

    def to_info_dict(self) -> DateTimeInfoDict:
        return {"formats": self.formats, **super().to_info_dict()}

    def get_metavar(self, param: Parameter, ctx: Context) -> str:
        return f"[{'|'.join(self.formats)}]"

    def _try_to_convert_date(self, value: t.Any, format: str) -> datetime | None:
        try:
            return datetime.strptime(value, format)
        except ValueError:
            return None

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> datetime:
        if isinstance(value, datetime):
            return value

        for format in self.formats:
            parsed = self._try_to_convert_date(value, format)
            if parsed is not None:
                return parsed

        listed = ", ".join(map(repr, self.formats))
        self.fail(
            ngettext(
                "{value!r} does not match the format {format}.",
                "{value!r} does not match the formats {formats}.",
                len(self.formats),
            ).format(value=value, format=listed, formats=listed),
            param,
            ctx,
        )

    def __repr__(self) -> str:
        return "DateTime"


class _NumberParamTypeBase(
    ParamType[_ValueT_co], t.Generic[_ValueT_contra, _ValueT_co]
):
    _number_class: t.Callable[[_ValueT_contra], _ValueT_co]

    def convert(
        self, value: _ValueT_contra, param: Parameter | None, ctx: Context | None
    ) -> _ValueT_co:
        try:
            return self._number_class(value)
        except ValueError:
            self.fail(
                _("{value!r} is not a valid {number_type}.").format(
                    value=value, number_type=self.name
                ),
                param,
                ctx,
            )


class NumberRangeInfoDict(ParamTypeInfoDict, t.Generic[_FloatValueT_co]):
    min: _FloatValueT_co | None
    max: _FloatValueT_co | None
    min_open: bool
    max_open: bool
    clamp: bool


class _NumberRangeBase(
    _NumberParamTypeBase[_ValueT_contra, _FloatValueT_co],
    t.Generic[_ValueT_contra, _FloatValueT_co],
):
    min: _FloatValueT_co | None
    max: _FloatValueT_co | None
    min_open: bool
    max_open: bool
    clamp: bool

    def __init__(
        self,
        min: _FloatValueT_co | None = None,
        max: _FloatValueT_co | None = None,
        min_open: bool = False,
        max_open: bool = False,
        clamp: bool = False,
    ) -> None:
        self.min = min
        self.max = max
        self.min_open = min_open
        self.max_open = max_open
        self.clamp = clamp

    def to_info_dict(self) -> NumberRangeInfoDict[_FloatValueT_co]:
        return {
            "min": self.min,
            "max": self.max,
            "min_open": self.min_open,
            "max_open": self.max_open,
            "clamp": self.clamp,
            **super().to_info_dict(),
        }

    def convert(
        self, value: _ValueT_contra, param: Parameter | None, ctx: Context | None
    ) -> _FloatValueT_co:
        number = super().convert(value, param, ctx)
        low, high = self.min, self.max
        below = low is not None and (number <= low if self.min_open else number < low)
        above = high is not None and (
            number >= high if self.max_open else number > high
        )

        if self.clamp:
            if low is not None and below:
                return self._clamp(low, 1, self.min_open)
            if high is not None and above:
                return self._clamp(high, -1, self.max_open)

        if below or above:
            self.fail(
                _("{value} is not in the range {range}.").format(
                    value=number, range=self._describe_range()
                ),
                param,
                ctx,
            )

        return number

    @abc.abstractmethod
    def _clamp(
        self: _NumberRangeBase[t.Any, _FloatValueT],
        bound: _FloatValueT,
        dir: t.Literal[1, -1],
        open: bool,
    ) -> _FloatValueT:
        """The value nearest to ``bound`` that is inside the range.
        ``dir`` is 1 for the lower bound and -1 for the upper bound.
        """

    def _describe_range(self) -> str:
        lower = "<" if self.min_open else "<="
        upper = "<" if self.max_open else "<="

        if self.min is None:
            return f"x{upper}{self.max}"
        if self.max is None:
            return f"x>{'' if self.min_open else '='}{self.min}"
        return f"{self.min}{lower}x{upper}{self.max}"

    def __repr__(self) -> str:
        clamp = " clamped" if self.clamp else ""
        return f"<{type(self).__name__} {self._describe_range()}{clamp}>"


class IntParamType(_NumberParamTypeBase[t.SupportsInt | t.SupportsIndex, int]):
    name = "integer"
    _number_class = int

    def __repr__(self) -> str:
        return "INT"


class IntRange(_NumberRangeBase[int, int], IntParamType):
    name = "integer range"

    def _clamp(self, bound: int, dir: t.Literal[1, -1], open: bool) -> int:
        return bound + dir if open else bound


class FloatParamType(_NumberParamTypeBase[t.SupportsFloat | t.SupportsIndex, float]):
    name = "float"
    _number_class = float

    def __repr__(self) -> str:
        return "FLOAT"


class FloatRange(_NumberRangeBase[float, float], FloatParamType):
    name = "float range"

    def __init__(
        self,
        min: float | None = None,
        max: float | None = None,
        min_open: bool = False,
        max_open: bool = False,
        clamp: bool = False,
    ) -> None:
        super().__init__(
            min=min, max=max, min_open=min_open, max_open=max_open, clamp=clamp
        )

        if (min_open or max_open) and clamp:
            raise TypeError("Clamping is not supported for open bounds.")

    def _clamp(self, bound: float, dir: t.Literal[1, -1], open: bool) -> float:
        if open:
            raise RuntimeError("Clamping is not supported for open bounds.")
        return bound


class BoolParamType(ParamType[bool]):
    name = "boolean"

    # Keys are lower case: str_to_bool lower-cases what it looks up.
    bool_states: dict[str, bool] = {
        "1": True,
        "0": False,
        "yes": True,
        "no": False,
        "true": True,
        "false": False,
        "on": True,
        "off": False,
        "t": True,
        "f": False,
        "y": True,
        "n": False,
        "": False,
    }

    @staticmethod
    def str_to_bool(value: str | bool) -> bool | None:
        if isinstance(value, bool):
            return value
        return BoolParamType.bool_states.get(value.strip().lower())

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> bool:
        state = self.str_to_bool(value)

        if state is None:
            self.fail(
                _(
                    "{value!r} is not a valid boolean. Recognized values: {states}"
                ).format(value=value, states=", ".join(sorted(self.bool_states))),
                param,
                ctx,
            )

        return state

    def __repr__(self) -> str:
        return "BOOL"


class UUIDParameterType(ParamType[uuid.UUID]):
    name = "uuid"

    def convert(
        self, value: uuid.UUID | str, param: Parameter | None, ctx: Context | None
    ) -> uuid.UUID:
        if isinstance(value, uuid.UUID):
            return value

        value = value.strip()

        try:
            return uuid.UUID(value)
        except ValueError:
            self.fail(
                _("{value!r} is not a valid UUID.").format(value=value), param, ctx
            )

    def __repr__(self) -> str:
        return "UUID"


class FileInfoDict(ParamTypeInfoDict):
    mode: str
    encoding: str | None


class File(ParamType[t.IO[t.Any]]):
    name = "filename"
    envvar_list_splitter: t.ClassVar[str] = os.path.pathsep
    mode: str
    encoding: str | None
    errors: str | None
    lazy: bool | None
    atomic: bool

    def __init__(
        self,
        mode: str = "r",
        encoding: str | None = None,
        errors: str | None = "strict",
        lazy: bool | None = None,
        atomic: bool = False,
    ) -> None:
        self.mode = mode
        self.encoding = encoding
        self.errors = errors
        self.lazy = lazy
        self.atomic = atomic

    def to_info_dict(self) -> FileInfoDict:
        return {
            "mode": self.mode,
            "encoding": self.encoding,
            **super().to_info_dict(),
        }

    def resolve_lazy_flag(self, value: str | os.PathLike[str]) -> bool:
        if self.lazy is not None:
            return self.lazy
        return os.fspath(value) != "-" and "w" in self.mode

    def convert(
        self,
        value: str | os.PathLike[str] | t.IO[t.Any],
        param: Parameter | None,
        ctx: Context | None,
    ) -> t.IO[t.Any]:
        if _is_file_like(value):
            return value

        # With a context the file is closed, or a standard stream flushed,
        # when the context closes. Without one that is left to the caller.
        try:
            if self.resolve_lazy_flag(value):
                lazy_file = _LazyFile(
                    value, self.mode, self.encoding, self.errors, atomic=self.atomic
                )

                if ctx is not None:
                    ctx.call_on_close(lazy_file.close_intelligently)

                return t.cast("t.IO[t.Any]", lazy_file)

            f, should_close = open_stream(
                value, self.mode, self.encoding, self.errors, atomic=self.atomic
            )

            if ctx is not None:
                ctx.call_on_close(_safecall(f.close if should_close else f.flush))

            return f
        except OSError as e:
            self.fail(f"'{format_filename(value)}': {e.strerror}", param, ctx)

    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        from click.shell_completion import CompletionItem

        return [CompletionItem(incomplete, type="file")]


def _is_file_like(value: t.Any) -> te.TypeIs[t.IO[t.Any]]:
    return hasattr(value, "read") or hasattr(value, "write")


class PathInfoDict(ParamTypeInfoDict):
    exists: bool
    file_okay: bool
    dir_okay: bool
    writable: bool
    readable: bool
    allow_dash: bool


class Path(ParamType[_PathT_co, str | os.PathLike[str]], t.Generic[_PathT_co]):
    envvar_list_splitter: t.ClassVar[str] = os.path.pathsep
    exists: bool
    file_okay: bool
    dir_okay: bool
    readable: bool
    writable: bool
    executable: bool
    resolve_path: bool
    allow_dash: bool
    name: str

    def __init__(
        self,
        exists: bool = False,
        file_okay: bool = True,
        dir_okay: bool = True,
        writable: bool = False,
        readable: bool = True,
        resolve_path: bool = False,
        allow_dash: bool = False,
        path_type: type[_PathT_co] | None = None,
        executable: bool = False,
    ) -> None:
        self.exists = exists
        self.file_okay = file_okay
        self.dir_okay = dir_okay
        self.readable = readable
        self.writable = writable
        self.executable = executable
        self.resolve_path = resolve_path
        self.allow_dash = allow_dash
        self.type: type[_PathT_co] | None = path_type

        if file_okay and not dir_okay:
            self.name = _("file")
        elif dir_okay and not file_okay:
            self.name = _("directory")
        else:
            self.name = _("path")

    def to_info_dict(self) -> PathInfoDict:
        return {
            "exists": self.exists,
            "file_okay": self.file_okay,
            "dir_okay": self.dir_okay,
            "writable": self.writable,
            "readable": self.readable,
            "allow_dash": self.allow_dash,
            **super().to_info_dict(),
        }

    def coerce_path_result(self, value: str | os.PathLike[str]) -> _PathT_co:
        wanted: type[t.Any] | None = self.type
        result: t.Any = value

        if wanted is not None and not isinstance(value, wanted):
            if wanted is str:
                result = os.fsdecode(value)
            elif wanted is bytes:
                result = os.fsencode(value)
            else:
                result = wanted(value)

        return t.cast("_PathT_co", result)

    def convert(
        self,
        value: str | os.PathLike[str],
        param: Parameter | None,
        ctx: Context | None,
    ) -> _PathT_co:
        path = value

        def reject(template: str) -> t.NoReturn:
            self.fail(
                template.format(
                    name=self.name.title(), filename=format_filename(value)
                ),
                param,
                ctx,
            )

        if not (
            self.file_okay
            and self.allow_dash
            and path == (b"-" if isinstance(path, bytes) else "-")
        ):
            if self.resolve_path:
                path = os.path.realpath(path)

            try:
                mode = os.stat(path).st_mode
            except OSError:
                if not self.exists:
                    return self.coerce_path_result(path)
                reject(_("{name} {filename!r} does not exist."))

            if not self.file_okay and stat.S_ISREG(mode):
                reject(_("{name} {filename!r} is a file."))

            if not self.dir_okay and stat.S_ISDIR(mode):
                reject(_("{name} {filename!r} is a directory."))

            if self.readable and not os.access(path, os.R_OK):
                reject(_("{name} {filename!r} is not readable."))

            if self.writable and not os.access(path, os.W_OK):
                reject(_("{name} {filename!r} is not writable."))

            # Checked on the path as given, not the resolved one.
            if self.executable and not os.access(value, os.X_OK):
                reject(_("{name} {filename!r} is not executable."))

        return self.coerce_path_result(path)

    def shell_complete(
        self, ctx: Context, param: Parameter, incomplete: str
    ) -> list[CompletionItem]:
        from click.shell_completion import CompletionItem

        only_dirs = self.dir_okay and not self.file_okay
        return [CompletionItem(incomplete, type="dir" if only_dirs else "file")]


class TupleInfoDict(ParamTypeInfoDict):
    types: cabc.Sequence[ParamTypeInfoDict]


class Tuple(CompositeParamType[tuple[t.Any, ...]]):
    def __init__(self, types: cabc.Sequence[type[t.Any] | ParamType[t.Any]]) -> None:
        self.types: cabc.Sequence[ParamType[t.Any]] = [convert_type(ty) for ty in types]

    def to_info_dict(self) -> TupleInfoDict:
        return {
            "types": [ty.to_info_dict() for ty in self.types],
            **super().to_info_dict(),
        }

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"<{' '.join(ty.name for ty in self.types)}>"

    @property
    def arity(self) -> int:  # type: ignore[override]
        return len(self.types)

    def convert(
        self, value: t.Any, param: Parameter | None, ctx: Context | None
    ) -> tuple[t.Any, ...]:
        expected = len(self.types)
        given = len(value)

        if given != expected:
            self.fail(
                ngettext(
                    "{len_type} values are required, but {len_value} was given.",
                    "{len_type} values are required, but {len_value} were given.",
                    given,
                ).format(len_type=expected, len_value=given),
                param=param,
                ctx=ctx,
            )

        return tuple(ty(item, param, ctx) for ty, item in zip(self.types, value))


def _guess_type(
    ty: type[t.Any] | ParamType[t.Any] | None,
    default: t.Any | None,
) -> type[t.Any] | tuple[type[t.Any], ...] | ParamType[t.Any] | None:
    if ty is not None or default is None:
        return ty

    if not isinstance(default, (tuple, list)):
        return type(default)

    # An empty default tells nothing, so the type will be STRING.
    if not default:
        return None

    first = default[0]

    # A sequence of sequences describes a tuple type by its first item.
    if isinstance(first, (tuple, list)):
        return tuple(map(type, first))

    return type(first)


@t.overload
def convert_type(ty: None, default: None = None) -> StringParamType: ...


@t.overload
def convert_type(
    ty: type | ParamType[t.Any], default: t.Any | None = None
) -> ParamType[t.Any]: ...


@t.overload
def convert_type(
    ty: t.Any | None, default: t.Any | None = None
) -> ParamType[t.Any]: ...


def convert_type(
    ty: t.Any | None = None, default: t.Any | None = None
) -> ParamType[t.Any]:
    guessed = _guess_type(ty, default)

    if isinstance(guessed, tuple):
        return Tuple(guessed)

    if isinstance(guessed, ParamType):
        return guessed

    if guessed is None or guessed is str:
        return STRING

    if guessed is int:
        return INT

    if guessed is float:
        return FLOAT

    if guessed is bool:
        return BOOL

    # A type guessed from the default is only trusted for the basic types.
    if guessed is not ty:
        return STRING

    if __debug__:
        try:
            if issubclass(guessed, ParamType):
                raise AssertionError(
                    f"Attempted to use an uninstantiated parameter type ({guessed})."
                )
        except TypeError:
            # An instance, not a class: the expected case.
            pass

    return FuncParamType(guessed)


# Passes values through untouched, bytes included.
UNPROCESSED: t.Final[UnprocessedParamType] = UnprocessedParamType()
STRING: t.Final[StringParamType] = StringParamType()
INT: t.Final[IntParamType] = IntParamType()
FLOAT: t.Final[FloatParamType] = FloatParamType()
BOOL: t.Final[BoolParamType] = BoolParamType()
UUID: t.Final[UUIDParameterType] = UUIDParameterType()


class OptionHelpExtra(t.TypedDict, total=False):
    envvars: tuple[str, ...]
    default: str
    range: str
    required: str
