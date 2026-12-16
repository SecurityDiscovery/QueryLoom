"""Provider adapter foundations and reusable query rendering."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import ClassVar, Never

from queryloom.model import (
    Capabilities,
    Condition,
    Field,
    Logic,
    Op,
    UnsupportedOperation,
)

KEYWORD_OPS = frozenset({Op.EQ})
FUZZY_OPS = frozenset({Op.CONTAINS})
TEXT_CONTAINS_OPS = frozenset({Op.EQ, Op.CONTAINS})


def quote_literal(value: str) -> str:
    """Quote a literal for provider syntaxes using double-quoted strings."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def unsupported(engine: str, expr: Condition) -> Never:
    raise UnsupportedOperation(f"{engine} does not support {expr.field} {expr.op}")


@dataclass(frozen=True, slots=True)
class ProviderField:
    """A provider-native field name and its native value type.

    The logical field must use the same type; adapters deliberately do not
    silently convert between string and integer representations. Set `key` for
    native keyed objects, such as Censys HTTP header entries. `text_ops` can
    narrow or replace an adapter's default text-operation set for native
    keyword or fuzzy fields.
    """

    name: str
    value_type: type[str] | type[int]
    key: str | None = None
    text_ops: frozenset[Op] | None = None
    exact_name: str | None = None

    def __post_init__(self) -> None:
        if self.key is not None and (not self.key or "\0" in self.key):
            raise ValueError("Provider field keys cannot be empty or contain NUL")
        names = [("names", self.name)]
        if self.exact_name is not None:
            names.append(("exact_name", self.exact_name))
        for label, name in names:
            if not name or "\0" in name or any(char.isspace() for char in name):
                raise ValueError(
                    f"Provider field {label} cannot be empty or contain "
                    "whitespace or NUL"
                )
        if self.value_type not in (str, int):
            raise TypeError("Provider field value_type must be str or int")


class ProviderAdapter(ABC):
    name: str
    _default_fields: ClassVar[Mapping[str, ProviderField]]
    _text_ops: ClassVar[frozenset[Op]]
    _integer_ops: ClassVar[frozenset[Op]]

    def __init__(self, fields: Mapping[str, ProviderField] | None = None):
        self._fields = {**self._field_defaults(), **(fields or {})}
        for target in self._fields.values():
            if target.text_ops is not None and not target.text_ops <= self._text_ops:
                raise ValueError(
                    f"{target.name} text_ops are not supported by this adapter"
                )
        conditions = {
            (Field(logical_name, target.value_type), op)
            for logical_name, target in self._fields.items()
            for op in (
                self._text_ops_for(target)
                if target.value_type is str
                else self._integer_ops
            )
        }
        self.supports: Capabilities = frozenset({*Logic}) | conditions

    def _field_defaults(self) -> Mapping[str, ProviderField]:
        return self._default_fields

    def _native_text_ops(self, target: ProviderField) -> frozenset[Op]:
        return self._text_ops if target.text_ops is None else target.text_ops

    def _text_ops_for(
        self, target: ProviderField, *, strict: bool = True
    ) -> frozenset[Op]:
        native = self._native_text_ops(target)
        if strict or Op.CONTAINS not in native:
            return native
        return native | frozenset({Op.EQ})

    def _target(self, field: Field) -> ProviderField | None:
        target = self._fields.get(field.value)
        if target is not None:
            return target
        if field.value.startswith("http.header."):
            header_name = field.key or field.value.removeprefix("http.header.")
            return self._header_target(header_name)
        return None

    def _header_target(self, name: str) -> ProviderField | None:
        return None

    def supports_condition(self, field: Field, op: Op, *, strict: bool = True) -> bool:
        target = self._target(field)
        if target is None or target.value_type is not field.value_type:
            return False
        operations = (
            self._text_ops_for(target, strict=strict)
            if target.value_type is str
            else self._integer_ops
        )
        return op in operations

    def condition(self, expr: Condition, *, strict: bool = True) -> str:
        target = self._target(expr.field)
        if target is None or target.value_type is not expr.field.value_type:
            unsupported(self.name, expr)
        if target.value_type is str:
            assert isinstance(expr.value, str)
            operation = self._text_operation(target, expr, strict=strict)
            return self._text(target, Condition(expr.field, operation, expr.value))
        assert type(expr.value) is int
        if expr.op not in self._integer_ops:
            unsupported(self.name, expr)
        return self._integer(target, expr)

    def _text_operation(
        self, target: ProviderField, expr: Condition, *, strict: bool
    ) -> Op:
        native = self._native_text_ops(target)
        if (
            expr.op is Op.EQ
            and not strict
            and Op.EQ not in native
            and Op.CONTAINS in native
        ):
            return Op.CONTAINS
        if expr.op not in self._text_ops_for(target, strict=strict):
            unsupported(self.name, expr)
        return expr.op

    @abstractmethod
    def _text(self, target: ProviderField, expr: Condition) -> str: ...

    @abstractmethod
    def _integer(self, target: ProviderField, expr: Condition) -> str: ...


@dataclass(frozen=True, slots=True)
class ComparisonTerm:
    field: str
    operator: str
    value: str
    negated: bool = False

    def negate(self) -> ComparisonTerm:
        return ComparisonTerm(self.field, self.operator, self.value, not self.negated)

    def render(self, inverted: bool = False) -> str:
        operator = "!=" if self.negated != inverted else self.operator
        return f"{self.field}{operator}{self.value}"


@dataclass(frozen=True, slots=True)
class ComparisonGroup:
    require_all: bool
    left: ComparisonNode
    right: ComparisonNode
    negated: bool = False

    def negate(self) -> ComparisonGroup:
        return ComparisonGroup(
            self.require_all, self.left, self.right, not self.negated
        )

    def render(self) -> str:
        parts: list[str] = []
        pending: list[str | tuple[ComparisonNode, bool]] = [(self, False)]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                parts.append(item)
                continue
            node, inverted = item
            if isinstance(node, ComparisonTerm):
                parts.append(node.render(inverted))
                continue
            # De Morgan's laws flip both the join and the children's polarity.
            inverted ^= node.negated
            operator = " && " if node.require_all != inverted else " || "
            parts.append("(")
            pending.extend(
                (")", (node.right, inverted), operator, (node.left, inverted))
            )
        return "".join(parts)


type ComparisonNode = ComparisonTerm | ComparisonGroup
type ComparisonRecord = ComparisonTerm | tuple[bool, bool]


def _comparison_records(root: ComparisonNode) -> list[ComparisonRecord]:
    # Store the tree as a flat preorder sequence so pickle can handle deep groups.
    records: list[ComparisonRecord] = []
    pending = [root]
    while pending:
        node = pending.pop()
        if isinstance(node, ComparisonTerm):
            records.append(node)
        else:
            records.append((node.require_all, node.negated))
            pending.extend((node.right, node.left))
    return records


def _restore_comparison_query(
    cls: type[ComparisonQuery], records: list[ComparisonRecord], rendered: str
) -> ComparisonQuery:
    nodes: list[ComparisonNode] = []
    for record in reversed(records):
        if isinstance(record, ComparisonTerm):
            nodes.append(record)
        else:
            require_all, negated = record
            left = nodes.pop()
            right = nodes.pop()
            nodes.append(ComparisonGroup(require_all, left, right, negated))
    return cls(nodes.pop(), rendered)


class ComparisonQuery(str):
    """A compiled comparison query that preserves its expression tree."""

    __slots__ = ("node",)
    node: ComparisonNode

    def __new__(
        cls, node: ComparisonNode, rendered: str | None = None
    ) -> ComparisonQuery:
        self = super().__new__(cls, node.render() if rendered is None else rendered)
        self.node = node
        return self

    def __reduce__(
        self,
    ) -> tuple[
        Callable[[type[ComparisonQuery], list[ComparisonRecord], str], ComparisonQuery],
        tuple[type[ComparisonQuery], list[ComparisonRecord], str],
    ]:
        return _restore_comparison_query, (
            type(self),
            _comparison_records(self.node),
            str(self),
        )


def comparison_node(query: str) -> ComparisonNode:
    assert isinstance(query, ComparisonQuery)
    return query.node


class ComparisonAdapter(ProviderAdapter):
    """Render `=`, `==`, `!=`, `&&`, and `||` style query languages."""

    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        operator = "==" if expr.op is Op.EQ else "="
        return ComparisonQuery(
            ComparisonTerm(target.name, operator, quote_literal(expr.value))
        )

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op is Op.EQ
        return ComparisonQuery(ComparisonTerm(target.name, "=", str(expr.value)))

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        operator = " && " if require_all else " || "
        return ComparisonQuery(
            ComparisonGroup(require_all, comparison_node(left), comparison_node(right)),
            f"({left}{operator}{right})",
        )

    def negate(self, child: str) -> str:
        return ComparisonQuery(comparison_node(child).negate())
