"""Render typed expressions with extensible provider field mappings."""

import json
import re
from abc import ABC, abstractmethod
from collections.abc import Mapping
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


def _quote(value: str) -> str:
    """Quote a literal for either provider's double-quoted string syntax."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _censys_regex(value: str, *, prefix: bool = False) -> str:
    """Render a literal as a safely double-escaped CenQL regular expression."""
    pattern = re.escape(value)
    if prefix:
        pattern = f"^{pattern}"
    return json.dumps(pattern, ensure_ascii=False)


def _unsupported(engine: str, expr: Condition) -> Never:
    raise UnsupportedOperation(f"{engine} does not support {expr.field} {expr.op}")


@dataclass(frozen=True, slots=True)
class ProviderField:
    """A provider-native field name and its native value type.

    The logical field must use the same type; adapters deliberately do not
    silently convert between string and integer representations.
    """

    name: str
    value_type: type[str] | type[int]

    def __post_init__(self) -> None:
        if (
            not self.name
            or "\0" in self.name
            or any(char.isspace() for char in self.name)
        ):
            raise ValueError(
                "Provider field names cannot be empty or contain whitespace"
            )
        if self.value_type not in (str, int):
            raise TypeError("Provider field value_type must be str or int")


class _ProviderAdapter(ABC):
    name: str
    _default_fields: ClassVar[Mapping[str, ProviderField]]
    _text_ops: ClassVar[frozenset[Op]]
    _integer_ops: ClassVar[frozenset[Op]]

    def __init__(self, fields: Mapping[str, ProviderField] | None = None):
        self._fields = {**self._default_fields, **(fields or {})}
        conditions = {
            (Field(logical_name, target.value_type), op)
            for logical_name, target in self._fields.items()
            for op in (
                self._text_ops if target.value_type is str else self._integer_ops
            )
        }
        self.supports: Capabilities = frozenset({*Logic}) | conditions

    def condition(self, expr: Condition) -> str:
        target = self._fields.get(expr.field.value)
        if target is None or target.value_type is not expr.field.value_type:
            _unsupported(self.name, expr)
        if target.value_type is str:
            assert isinstance(expr.value, str)
            return self._text(target.name, expr)
        assert type(expr.value) is int
        return self._integer(target.name, expr)

    @abstractmethod
    def _text(self, target: str, expr: Condition) -> str: ...

    @abstractmethod
    def _integer(self, target: str, expr: Condition) -> str: ...


class Shodan(_ProviderAdapter):
    """Compile expressions to Shodan search filters.

    Shodan text filters perform containment searches, not exact whole-value or
    prefix comparisons. Numeric ranges use exclusive comparison syntax.
    """

    name = "Shodan"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("http.title", str),
        "http.status": ProviderField("http.status", int),
        "http.favicon.mmh3": ProviderField("http.favicon.hash", int),
    }
    _text_ops = frozenset({Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: str, expr: Condition) -> str:
        if expr.op is Op.CONTAINS:
            assert isinstance(expr.value, str)
            return f"{target}:{_quote(expr.value)}"
        _unsupported(self.name, expr)

    def _integer(self, target: str, expr: Condition) -> str:
        assert type(expr.value) is int
        if expr.op is Op.EQ:
            return f"{target}:{expr.value}"
        if expr.op is Op.GE:
            return f"{target}:>{expr.value - 1}"
        if expr.op is Op.LT:
            return f"{target}:<{expr.value}"
        _unsupported(self.name, expr)

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        if require_all:
            return f"({left} {right})"
        return f"({left} OR {right})"

    def negate(self, child: str) -> str:
        return f"-({child})"


class Censys(_ProviderAdapter):
    """Compile expressions to CenQL for Censys Platform host records."""

    name = "Censys"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("host.services.endpoints.http.html_title", str),
        "http.status": ProviderField("host.services.endpoints.http.status_code", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS, Op.PREFIX})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: str, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target}={_quote(expr.value)}"
        if expr.op is Op.CONTAINS:
            return f"{target}=~{_censys_regex(expr.value)}"
        if expr.op is Op.PREFIX:
            return f"{target}=~{_censys_regex(expr.value, prefix=True)}"
        _unsupported(self.name, expr)

    def _integer(self, target: str, expr: Condition) -> str:
        assert type(expr.value) is int
        if expr.op is Op.EQ:
            return f"{target}={expr.value}"
        if expr.op is Op.GE:
            return f'{target}>="{expr.value}"'
        if expr.op is Op.LT:
            return f'{target}<"{expr.value}"'
        _unsupported(self.name, expr)

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        op = "and" if require_all else "or"
        return f"({left} {op} {right})"

    def negate(self, child: str) -> str:
        return f"not ({child})"


class LeakIX(_ProviderAdapter):
    """Compile expressions to LeakIX YQL using its global search fields."""

    name = "LeakIX"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("http.title", str),
        "http.status": ProviderField("http.status", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: str, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target}:={_quote(expr.value)}"
        if expr.op is Op.CONTAINS:
            return f"{target}:{_quote(expr.value)}"
        _unsupported(self.name, expr)

    def _integer(self, target: str, expr: Condition) -> str:
        assert type(expr.value) is int
        if expr.op is Op.EQ:
            return f"{target}:{expr.value}"
        if expr.op is Op.GE:
            return f"{target}:>{expr.value - 1}"
        if expr.op is Op.LT:
            return f"{target}:<{expr.value}"
        _unsupported(self.name, expr)

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        if require_all:
            return f"(+({left}) +({right}))"
        return f"(({left}) ({right}))"

    def negate(self, child: str) -> str:
        return f"-({child})"


shodan = Shodan()
censys = Censys()
leakix = LeakIX()
