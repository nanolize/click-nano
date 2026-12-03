from __future__ import annotations

import enum
import typing as t


class Sentinel(enum.Enum):
    UNSET = object()
    FLAG_NEEDS_VALUE = object()

    def __repr__(self) -> str:
        return f"{type(self).__name__}.{self.name}"

    def __copy__(self) -> Sentinel:
        return self

    def __deepcopy__(self, memo: dict[int, t.Any]) -> Sentinel:
        return self

    # The member values are bare objects, so pickle members by name.
    def __reduce_ex__(self, protocol: object) -> tuple[t.Any, ...]:
        return getattr, (type(self), self.name)


UNSET: t.Literal[Sentinel.UNSET] = Sentinel.UNSET
# The parser's marker for an option given without the value it may omit.
FLAG_NEEDS_VALUE: t.Literal[Sentinel.FLAG_NEEDS_VALUE] = Sentinel.FLAG_NEEDS_VALUE

T_UNSET: t.TypeAlias = t.Literal[Sentinel.UNSET]
T_FLAG_NEEDS_VALUE: t.TypeAlias = t.Literal[Sentinel.FLAG_NEEDS_VALUE]
