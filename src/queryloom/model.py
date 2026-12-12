"""Immutable expressions independent of storage and execution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Never, Protocol


class Field(StrEnum):
    TITLE = "http.title"
    STATUS = "http.status"


class Op(StrEnum):
    EQ = "equals"
    CONTAINS = "contains"
    PREFIX = "starts_with"
    GE = ">="
    LT = "<"


class Expression:
    __slots__ = ()

    def __bool__(self) -> Never:
        raise TypeError("Use &, | and ~ to combine expressions")

    def __and__(self, other: Expression) -> Junction:
        return Junction(self, other, require_all=True)

    def __or__(self, other: Expression) -> Junction:
        return Junction(self, other, require_all=False)

    def __invert__(self) -> Negation:
        return Negation(self)


@dataclass(frozen=True, slots=True)
class Condition(Expression):
    field: Field
    op: Op
    value: str | int

    def __post_init__(self) -> None:
        if not isinstance(self.field, Field) or not isinstance(self.op, Op):
            raise TypeError("Expected Field and Op")
        if self.field is Field.STATUS:
            if type(self.value) is not int or not 100 <= self.value <= 599:
                raise ValueError("HTTP status must be an integer from 100 to 599")
        elif not isinstance(self.value, str) or "\0" in self.value:
            raise ValueError("Expected text without NUL characters")


def _check(expr: Expression) -> None:
    if not isinstance(expr, Condition | Junction | Negation):
        raise TypeError("Expected a query expression")


@dataclass(frozen=True, slots=True)
class Junction(Expression):
    left: Expression
    right: Expression
    require_all: bool

    def __post_init__(self) -> None:
        _check(self.left)
        _check(self.right)


@dataclass(frozen=True, slots=True)
class Negation(Expression):
    child: Expression

    def __post_init__(self) -> None:
        _check(self.child)


class TextField:
    __slots__ = ()

    def equals(self, value: str) -> Condition:
        return Condition(Field.TITLE, Op.EQ, value)

    def contains(self, value: str) -> Condition:
        return Condition(Field.TITLE, Op.CONTAINS, value)

    def starts_with(self, value: str) -> Condition:
        return Condition(Field.TITLE, Op.PREFIX, value)


class StatusField:
    __slots__ = ()

    def equals(self, value: int) -> Condition:
        return Condition(Field.STATUS, Op.EQ, value)

    def __eq__(self, value: int) -> Condition:  # type: ignore[override]
        return self.equals(value)

    def __ne__(self, value: int) -> Negation:  # type: ignore[override]
        return ~self.equals(value)

    def __ge__(self, value: int) -> Condition:
        return Condition(Field.STATUS, Op.GE, value)

    def __lt__(self, value: int) -> Condition:
        return Condition(Field.STATUS, Op.LT, value)


class http:
    title = TextField()
    status = StatusField()


class UnsupportedOperation(ValueError):
    """The target cannot preserve the requested operation."""


class Logic(StrEnum):
    AND = "AND"
    OR = "OR"
    NOT = "NOT"


type Capabilities = frozenset[tuple[Field, Op] | Logic]


def _requirements(expr: Expression) -> Capabilities:
    if isinstance(expr, Condition):
        return frozenset({(expr.field, expr.op)})
    if isinstance(expr, Negation):
        return _requirements(expr.child) | {Logic.NOT}
    assert isinstance(expr, Junction)
    join = Logic.AND if expr.require_all else Logic.OR
    return _requirements(expr.left) | _requirements(expr.right) | {join}


class Engine[T](Protocol):
    @property
    def name(self) -> str: ...
    @property
    def supports(self) -> Capabilities: ...
    def condition(self, expr: Condition) -> T: ...
    def combine(self, left: T, right: T, *, require_all: bool) -> T: ...
    def negate(self, child: T) -> T: ...


def _compile[T](expr: Expression, engine: Engine[T]) -> T:
    if isinstance(expr, Condition):
        return engine.condition(expr)
    if isinstance(expr, Negation):
        return engine.negate(_compile(expr.child, engine))
    assert isinstance(expr, Junction)
    return engine.combine(
        _compile(expr.left, engine),
        _compile(expr.right, engine),
        require_all=expr.require_all,
    )


@dataclass(frozen=True, slots=True)
class Query:
    expression: Expression | None = None

    def __post_init__(self) -> None:
        if self.expression is not None:
            _check(self.expression)

    def where(self, first: Expression, *rest: Expression) -> Query:
        expr = self.expression
        for clause in (first, *rest):
            _check(clause)
            expr = clause if expr is None else expr & clause
        return Query(expr)

    @property
    def requirements(self) -> Capabilities:
        """Return distinct operations without including literal values."""
        if self.expression is None:
            return frozenset()
        return _requirements(self.expression)

    def compile[T](self, engine: Engine[T]) -> T:
        if self.expression is None:
            raise ValueError("Add at least one condition with where()")
        missing = self.requirements - engine.supports
        if missing:
            labels = sorted(
                item.value if isinstance(item, Logic) else f"{item[0]} {item[1]}"
                for item in missing
            )
            raise UnsupportedOperation(
                f"{engine.name} does not support {', '.join(labels)}"
            )
        return _compile(self.expression, engine)
