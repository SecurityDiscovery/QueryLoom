"""Private test oracles. Each declares exactly the operations it implements."""

from collections.abc import Callable, Mapping
from typing import ClassVar, NamedTuple

from queryloom import Capabilities, Condition, Field, Logic, Op

type Predicate = Callable[[Mapping[str, object]], bool]


class Memory:
    name = "Memory"
    supports: Capabilities = frozenset(
        {
            *Logic,
            (Field.TITLE, Op.EQ),
            (Field.TITLE, Op.CONTAINS),
            (Field.TITLE, Op.PREFIX),
            (Field.STATUS, Op.EQ),
            (Field.STATUS, Op.GE),
            (Field.STATUS, Op.LT),
        }
    )

    def condition(self, expr: Condition, *, strict: bool = True) -> Predicate:
        def matches(row: Mapping[str, object]) -> bool:
            actual = row.get(expr.field.value)
            value = expr.value
            if isinstance(value, str):
                if not isinstance(actual, str):
                    return False
                if expr.op is Op.CONTAINS:
                    return value in actual
                if expr.op is Op.PREFIX:
                    return actual.startswith(value)
                return actual == value
            if type(actual) is not int:
                return False
            if expr.op is Op.GE:
                return actual >= value
            if expr.op is Op.LT:
                return actual < value
            return actual == value

        return matches

    def supports_condition(self, field: Field, op: Op, *, strict: bool = True) -> bool:
        return (field, op) in self.supports

    def combine(
        self, left: Predicate, right: Predicate, *, require_all: bool
    ) -> Predicate:
        if require_all:
            return lambda row: left(row) and right(row)
        return lambda row: left(row) or right(row)

    def negate(self, child: Predicate) -> Predicate:
        return lambda row: not child(row)


class SQL(NamedTuple):
    where: str
    params: tuple[int | str, ...]


class SQLite:
    name = "SQLite"
    _templates: ClassVar[dict[tuple[Field, Op], str]] = {
        (Field.TITLE, Op.EQ): "http_title COLLATE BINARY = ?",
        (Field.TITLE, Op.CONTAINS): "instr(http_title, ?) > 0",
        (Field.TITLE, Op.PREFIX): "instr(http_title, ?) = 1",
        (Field.STATUS, Op.EQ): "http_status = ?",
        (Field.STATUS, Op.GE): "http_status >= ?",
        (Field.STATUS, Op.LT): "http_status < ?",
    }
    supports: Capabilities = frozenset(_templates) | frozenset(Logic)

    def condition(self, expr: Condition, *, strict: bool = True) -> SQL:
        template = self._templates[expr.field, expr.op]
        guard = (
            "typeof(http_title) = 'text'"
            if expr.field.value_type is str
            else "typeof(http_status) = 'integer'"
        )
        return SQL(f"({guard} AND {template})", (expr.value,))

    def supports_condition(self, field: Field, op: Op, *, strict: bool = True) -> bool:
        return (field, op) in self.supports

    def combine(self, left: SQL, right: SQL, *, require_all: bool) -> SQL:
        op = "AND" if require_all else "OR"
        return SQL(f"({left.where} {op} {right.where})", left.params + right.params)

    def negate(self, child: SQL) -> SQL:
        return SQL(f"NOT ({child.where})", child.params)


memory = Memory()
sqlite = SQLite()
