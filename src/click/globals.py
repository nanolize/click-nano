from __future__ import annotations

import typing as t
from threading import local

if t.TYPE_CHECKING:
    from .core import Context

_local = local()


@t.overload
def get_current_context(silent: t.Literal[False] = False) -> Context: ...


@t.overload
def get_current_context(silent: bool = ...) -> Context | None: ...


def get_current_context(silent: bool = False) -> Context | None:
    stack = getattr(_local, "stack", None)
    if stack:
        return t.cast("Context", stack[-1])
    if silent:
        return None
    raise RuntimeError("There is no active click context.")


def push_context(ctx: Context) -> None:
    if not hasattr(_local, "stack"):
        _local.stack = []
    _local.stack.append(ctx)


def pop_context() -> None:
    _local.stack.pop()


def resolve_color_default(color: bool | None = None) -> bool | None:
    if color is None:
        ctx = get_current_context(silent=True)
        if ctx is not None:
            color = ctx.color
    return color
