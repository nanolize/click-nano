from __future__ import annotations

import inspect
import typing as t
from functools import update_wrapper
from gettext import gettext as _

from .core import Argument
from .core import Command
from .core import Context
from .core import Group
from .core import Option
from .core import Parameter
from .globals import get_current_context
from .utils import echo

P = t.ParamSpec("P")
R = t.TypeVar("R")
T = t.TypeVar("T")
_AnyCallable = t.Callable[..., t.Any]
FC = t.TypeVar("FC", bound="_AnyCallable | Command")


def pass_context(f: t.Callable[t.Concatenate[Context, P], R]) -> t.Callable[P, R]:
    def new_func(*args: P.args, **kwargs: P.kwargs) -> R:
        return f(get_current_context(), *args, **kwargs)

    return update_wrapper(new_func, f)


def pass_obj(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
    def new_func(*args: P.args, **kwargs: P.kwargs) -> R:
        return f(get_current_context().obj, *args, **kwargs)

    return update_wrapper(new_func, f)


def _pass_from_context(
    lookup: t.Callable[[Context], T],
) -> t.Callable[[t.Callable[t.Concatenate[T, P], R]], t.Callable[P, R]]:
    def decorator(f: t.Callable[t.Concatenate[T, P], R]) -> t.Callable[P, R]:
        def new_func(*args: P.args, **kwargs: P.kwargs) -> R:
            ctx = get_current_context()
            return ctx.invoke(f, lookup(ctx), *args, **kwargs)

        return update_wrapper(new_func, f)

    return decorator


def make_pass_decorator(
    object_type: type[T], ensure: bool = False
) -> t.Callable[[t.Callable[t.Concatenate[T, P], R]], t.Callable[P, R]]:
    def lookup(ctx: Context) -> T:
        find = ctx.ensure_object if ensure else ctx.find_object
        obj = find(object_type)

        if obj is None:
            raise RuntimeError(
                "Managed to invoke callback without a context"
                f" object of type {object_type.__name__!r}"
                " existing."
            )

        return obj

    return _pass_from_context(lookup)


def pass_meta_key(
    key: str, *, doc_description: str | None = None
) -> t.Callable[[t.Callable[t.Concatenate[T, P], R]], t.Callable[P, R]]:
    decorator = _pass_from_context(lambda ctx: ctx.meta[key])

    if doc_description is None:
        doc_description = f"the {key!r} key from :attr:`click.Context.meta`"

    decorator.__doc__ = (
        f"Decorator that passes {doc_description} as the first argument"
        " to the decorated function."
    )
    return decorator


CmdType = t.TypeVar("CmdType", bound=Command)


@t.overload
def command(name: _AnyCallable) -> Command: ...


@t.overload
def command(
    name: str | None,
    cls: type[CmdType],
    **attrs: t.Any,
) -> t.Callable[[_AnyCallable], CmdType]: ...


@t.overload
def command(
    name: None = None,
    *,
    cls: type[CmdType],
    **attrs: t.Any,
) -> t.Callable[[_AnyCallable], CmdType]: ...


@t.overload
def command(
    name: str | None = ..., cls: None = None, **attrs: t.Any
) -> t.Callable[[_AnyCallable], Command]: ...


def command(
    name: str | _AnyCallable | None = None,
    cls: type[CmdType] | None = None,
    **attrs: t.Any,
) -> Command | t.Callable[[_AnyCallable], Command | CmdType]:
    func: _AnyCallable | None = None

    # Used without parentheses: the function comes in place of the name.
    if callable(name):
        func, name = name, None
        assert cls is None, "Use 'command(cls=cls)(callable)' to specify a class."
        assert not attrs, "Use 'command(**kwargs)(callable)' to provide arguments."

    command_class = t.cast("type[CmdType]", Command if cls is None else cls)

    def decorator(f: _AnyCallable) -> CmdType:
        if isinstance(f, Command):
            raise TypeError("Attempted to convert a callback into a command twice.")

        params = attrs.pop("params", None)
        if params is None:
            params = []

        # The parameter decorators run bottom up, so their list is reversed.
        memo = getattr(f, "__click_params__", None)
        if memo is not None:
            del f.__click_params__  # type: ignore[attr-defined]
            params.extend(reversed(memo))

        if attrs.get("help") is None:
            attrs["help"] = f.__doc__

        cmd_name = t.cast("str | None", name)

        if cmd_name is None:
            cmd_name = f.__name__.lower().replace("_", "-")
            stem, sep, suffix = cmd_name.rpartition("-")

            if sep and suffix in {"command", "cmd", "group", "grp"}:
                cmd_name = stem

        cmd = command_class(name=cmd_name, callback=f, params=params, **attrs)
        cmd.__doc__ = f.__doc__
        return cmd

    if func is not None:
        return decorator(func)

    return decorator


GrpType = t.TypeVar("GrpType", bound=Group)


@t.overload
def group(name: _AnyCallable) -> Group: ...


@t.overload
def group(
    name: str | None,
    cls: type[GrpType],
    **attrs: t.Any,
) -> t.Callable[[_AnyCallable], GrpType]: ...


@t.overload
def group(
    name: None = None,
    *,
    cls: type[GrpType],
    **attrs: t.Any,
) -> t.Callable[[_AnyCallable], GrpType]: ...


@t.overload
def group(
    name: str | None = ..., cls: None = None, **attrs: t.Any
) -> t.Callable[[_AnyCallable], Group]: ...


def group(
    name: str | _AnyCallable | None = None,
    cls: type[GrpType] | None = None,
    **attrs: t.Any,
) -> Group | t.Callable[[_AnyCallable], Group | GrpType]:
    group_class = t.cast("type[GrpType]", Group if cls is None else cls)

    if callable(name):
        return command(cls=group_class, **attrs)(name)

    return command(name, group_class, **attrs)


def _param_memo(f: t.Callable[..., t.Any], param: Parameter) -> None:
    if isinstance(f, Command):
        f.params.append(param)
        return

    if not hasattr(f, "__click_params__"):
        f.__click_params__ = []  # type: ignore

    f.__click_params__.append(param)  # type: ignore


def _param_decorator(
    cls: type[Parameter], param_decls: tuple[str, ...], attrs: dict[str, t.Any]
) -> t.Callable[[FC], FC]:
    def decorator(f: FC) -> FC:
        _param_memo(f, cls(param_decls, **attrs))
        return f

    return decorator


def argument(
    *param_decls: str, cls: type[Argument] | None = None, **attrs: t.Any
) -> t.Callable[[FC], FC]:
    return _param_decorator(cls or Argument, param_decls, attrs)


def option(
    *param_decls: str, cls: type[Option] | None = None, **attrs: t.Any
) -> t.Callable[[FC], FC]:
    return _param_decorator(cls or Option, param_decls, attrs)


def confirmation_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
    def callback(ctx: Context, param: Parameter, value: bool) -> None:
        if not value:
            ctx.abort()

    kwargs.setdefault("is_flag", True)
    kwargs.setdefault("callback", callback)
    kwargs.setdefault("expose_value", False)
    kwargs.setdefault("prompt", _("Do you want to continue?"))
    kwargs.setdefault("help", _("Confirm the action without prompting."))
    return option(*(param_decls or ("--yes",)), **kwargs)


def password_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
    kwargs.setdefault("prompt", True)
    kwargs.setdefault("confirmation_prompt", True)
    kwargs.setdefault("hide_input", True)
    return option(*(param_decls or ("--password",)), **kwargs)


def _eager_flag(
    param_decls: tuple[str, ...],
    kwargs: dict[str, t.Any],
    default_decl: str,
    help: str,
) -> t.Callable[[FC], FC]:
    kwargs.setdefault("is_flag", True)
    kwargs.setdefault("expose_value", False)
    kwargs.setdefault("is_eager", True)
    kwargs.setdefault("help", help)
    return option(*(param_decls or (default_decl,)), **kwargs)


def version_option(
    version: str | None = None,
    *param_decls: str,
    package_name: str | None = None,
    prog_name: str | None = None,
    message: str | None = None,
    **kwargs: t.Any,
) -> t.Callable[[FC], FC]:
    if message is None:
        message = _("%(prog)s, version %(version)s")

    if version is None and package_name is None:
        # The top-level package of the module that called this function.
        frame = inspect.currentframe()
        caller = frame.f_back if frame is not None else None
        caller_globals = caller.f_globals if caller is not None else None
        # A frame holds a reference to itself through its locals.
        del frame, caller

        if caller_globals is not None:
            package_name = caller_globals.get("__name__")

            if package_name == "__main__":
                package_name = caller_globals.get("__package__")

            if package_name:
                package_name = package_name.partition(".")[0]

    def callback(ctx: Context, param: Parameter, value: bool) -> None:
        if not value or ctx.resilient_parsing:
            return

        nonlocal prog_name, version, package_name

        if prog_name is None:
            prog_name = ctx.find_root().info_name

        if version is None and package_name is not None:
            import importlib.metadata

            try:
                version = importlib.metadata.version(package_name)
            except importlib.metadata.PackageNotFoundError:
                # It may be an import name that a distribution of another
                # name provides, as PIL is provided by Pillow.
                providers = importlib.metadata.packages_distributions().get(
                    package_name, []
                )

                if not providers:
                    raise RuntimeError(
                        f"{package_name!r} is not installed. Try passing"
                        " 'package_name' instead."
                    ) from None

                if len(providers) > 1:
                    raise RuntimeError(
                        f"{package_name!r} maps to multiple installed"
                        f" distributions ({', '.join(providers)})."
                        " Pass 'package_name' to disambiguate."
                    ) from None

                package_name = providers[0]
                version = importlib.metadata.version(package_name)

        if version is None:
            raise RuntimeError(
                f"Could not determine the version for {package_name!r} automatically."
            )

        echo(
            message % {"prog": prog_name, "package": package_name, "version": version},
            color=ctx.color,
        )
        ctx.exit()

    kwargs["callback"] = callback
    return _eager_flag(
        param_decls, kwargs, "--version", _("Show the version and exit.")
    )


def custom_version_option(
    callback: t.Callable[[Context], str],
    *param_decls: str,
    **kwargs: t.Any,
) -> t.Callable[[FC], FC]:
    def show_version(ctx: Context, param: Parameter, value: bool) -> None:
        if value and not ctx.resilient_parsing:
            echo(callback(ctx), color=ctx.color)
            ctx.exit()

    kwargs["callback"] = show_version
    return _eager_flag(
        param_decls, kwargs, "--version", _("Show the version and exit.")
    )


def help_option(*param_decls: str, **kwargs: t.Any) -> t.Callable[[FC], FC]:
    def show_help(ctx: Context, param: Parameter, value: bool) -> None:
        if value and not ctx.resilient_parsing:
            echo(ctx.get_help(), color=ctx.color)
            ctx.exit()

    kwargs.setdefault("callback", show_help)
    return _eager_flag(param_decls, kwargs, "--help", _("Show this message and exit."))
