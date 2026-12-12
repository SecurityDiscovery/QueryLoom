"""Render typed expressions with extensible provider field mappings."""

from __future__ import annotations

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


_KEYWORD_OPS = frozenset({Op.EQ})
_FUZZY_OPS = frozenset({Op.CONTAINS})
_TEXT_CONTAINS_OPS = frozenset({Op.EQ, Op.CONTAINS})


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

    def _text_ops_for(self, target: ProviderField) -> frozenset[Op]:
        return self._text_ops if target.text_ops is None else target.text_ops

    def condition(self, expr: Condition) -> str:
        target = self._fields.get(expr.field.value)
        if target is None or target.value_type is not expr.field.value_type:
            _unsupported(self.name, expr)
        if target.value_type is str:
            assert isinstance(expr.value, str)
            if expr.op not in self._text_ops_for(target):
                _unsupported(self.name, expr)
            return self._text(target, expr)
        assert type(expr.value) is int
        if expr.op not in self._integer_ops:
            _unsupported(self.name, expr)
        return self._integer(target, expr)

    @abstractmethod
    def _text(self, target: ProviderField, expr: Condition) -> str: ...

    @abstractmethod
    def _integer(self, target: ProviderField, expr: Condition) -> str: ...


class Shodan(_ProviderAdapter):
    """Compile expressions to Shodan search filters.

    Shodan text filters perform containment searches, not exact whole-value or
    prefix comparisons. Numeric ranges use exclusive comparison syntax.
    """

    name = "Shodan"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("http.title", str, text_ops=_FUZZY_OPS),
        "http.status": ProviderField("http.status", int),
        "http.body_hash.mmh3": ProviderField("http.html_hash", int),
        "service.product": ProviderField("product", str, text_ops=_KEYWORD_OPS),
        "network.hostname": ProviderField("hostname", str, text_ops=_KEYWORD_OPS),
        "tls.cert.subject": ProviderField(
            "ssl.cert.subject", str, text_ops=_KEYWORD_OPS
        ),
        "tls.cert.issuer": ProviderField("ssl.cert.issuer", str, text_ops=_KEYWORD_OPS),
        "tls.jarm": ProviderField("ssl.jarm", str, text_ops=_KEYWORD_OPS),
        "http.favicon.mmh3": ProviderField("http.favicon.hash", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert expr.op in (Op.EQ, Op.CONTAINS)
        assert isinstance(expr.value, str)
        return f"{target.name}:{_quote(expr.value)}"

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op in self._integer_ops
        if expr.op is Op.EQ:
            return f"{target.name}:{expr.value}"
        if expr.op is Op.GE:
            return f"{target.name}:>{expr.value - 1}"
        return f"{target.name}:<{expr.value}"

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
        "http.content_length": ProviderField(
            "host.services.endpoints.http.body_size", int
        ),
        "http.body_hash.sha256": ProviderField(
            "host.services.endpoints.http.body_hash_sha256", str
        ),
        "http.server": ProviderField(
            "host.services.endpoints.http.headers", str, key="Server"
        ),
        "service.product": ProviderField("host.services.software.product", str),
        "network.hostname": ProviderField("host.dns.names", str),
        "tls.cert.subject": ProviderField("host.services.cert.parsed.subject_dn", str),
        "tls.cert.issuer": ProviderField("host.services.cert.parsed.issuer_dn", str),
        "tls.jarm": ProviderField("host.services.jarm.fingerprint", str),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS, Op.PREFIX})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if target.key is not None:
            return f"{target.name}:(key={_quote(target.key)} and {self._text_match('value', expr)})"
        return self._text_match(target.name, expr)

    def _text_match(self, target: str, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target}={_quote(expr.value)}"
        if expr.op is Op.CONTAINS:
            return f"{target}=~{_censys_regex(expr.value)}"
        assert expr.op is Op.PREFIX
        return f"{target}=~{_censys_regex(expr.value, prefix=True)}"

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op in self._integer_ops
        if expr.op is Op.EQ:
            return f"{target.name}={expr.value}"
        if expr.op is Op.GE:
            return f'{target.name}>="{expr.value}"'
        return f'{target.name}<"{expr.value}"'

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
        "http.content_length": ProviderField("http.length", int),
        "http.server": ProviderField("http.header.server", str),
        "service.product": ProviderField("service.software.name", str),
        "network.hostname": ProviderField("host", str),
        "tls.cert.subject": ProviderField("ssl.certificate.cn", str),
        "tls.cert.issuer": ProviderField("ssl.certificate.issuer_name", str),
        "tls.jarm": ProviderField("ssl.jarm", str),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target.name}:={_quote(expr.value)}"
        assert expr.op is Op.CONTAINS
        return f"{target.name}:{_quote(expr.value)}"

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op in self._integer_ops
        if expr.op is Op.EQ:
            return f"{target.name}:{expr.value}"
        if expr.op is Op.GE:
            return f"{target.name}:>{expr.value - 1}"
        return f"{target.name}:<{expr.value}"

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        if require_all:
            return f"(+({left}) +({right}))"
        return f"(({left}) ({right}))"

    def negate(self, child: str) -> str:
        return f"-({child})"


@dataclass(frozen=True, slots=True)
class _Term:
    field: str
    operator: str
    value: str

    def negate(self) -> _Term:
        return _Term(self.field, "!=", self.value)

    def render(self) -> str:
        return f"{self.field}{self.operator}{self.value}"


@dataclass(frozen=True, slots=True)
class _Group:
    require_all: bool
    children: tuple[_Term | _Group, ...]

    def render(self) -> str:
        operator = " && " if self.require_all else " || "
        return f"({operator.join(child.render() for child in self.children)})"


type _Node = _Term | _Group


def _negate_terms(node: _Node) -> _Node:
    if isinstance(node, _Term):
        return node.negate()
    return _Group(
        not node.require_all,
        tuple(_negate_terms(child) for child in node.children),
    )


class _ComparisonAdapter(_ProviderAdapter):
    """Handles `&&`, `||`, and `!=` dork-style boolean composition."""

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        return _FieldQuery(_Group(require_all, (_term_node(left), _term_node(right))))

    def negate(self, child: str) -> str:
        return _FieldQuery(_negate_terms(_term_node(child)))


class _FieldQuery(str):
    """A compiled ZoomEye query that preserves its expression tree."""

    __slots__ = ("node",)
    node: _Node

    def __new__(cls, node: _Node) -> _FieldQuery:
        self = super().__new__(cls, node.render())
        self.node = node
        return self


def _term_node(query: str) -> _Node:
    assert isinstance(query, _FieldQuery)
    return query.node


class ZoomEye(_ComparisonAdapter):
    """Compile expressions to ZoomEye AI cyberspace search dork syntax."""

    name = "ZoomEye"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("title", str),
        "http.status": ProviderField("http.header.status_code", int),
        "http.body_hash.md5": ProviderField("http.body_hash", str),
        "http.server": ProviderField("http.header.server", str),
        "service.product": ProviderField("product", str),
        "network.hostname": ProviderField("hostname", str),
        "tls.cert.subject": ProviderField("ssl.cert.subject.cn", str),
        "tls.cert.issuer": ProviderField("ssl.cert.issuer.cn", str),
        "tls.jarm": ProviderField("ssl.jarm", str),
        "http.favicon.mmh3": ProviderField("iconhash", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        operator = "==" if expr.op is Op.EQ else "="
        return _FieldQuery(_Term(target.name, operator, _quote(expr.value)))

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op is Op.EQ
        return _FieldQuery(_Term(target.name, "=", str(expr.value)))


class Fofa(_ComparisonAdapter):
    """Compile expressions to FOFA asset-search dork syntax."""

    name = "FOFA"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("title", str),
        "http.status": ProviderField("status_code", int),
        "http.server": ProviderField("server", str),
        "service.product": ProviderField("app", str),
        "network.hostname": ProviderField("host", str),
        "tls.cert.subject": ProviderField("cert.subject", str),
        "tls.cert.issuer": ProviderField("cert.issuer", str),
        "tls.jarm": ProviderField("jarm", str),
        "http.favicon.mmh3": ProviderField("icon_hash", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        operator = "==" if expr.op is Op.EQ else "="
        return _FieldQuery(_Term(target.name, operator, _quote(expr.value)))

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        assert expr.op is Op.EQ
        return _FieldQuery(_Term(target.name, "=", str(expr.value)))


class Netlas(_ProviderAdapter):
    """Compile expressions to Netlas Lucene-style response queries."""

    name = "Netlas"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField(
            "http.title",
            str,
            text_ops=_TEXT_CONTAINS_OPS,
            exact_name="http.title.keyword",
        ),
        "http.status": ProviderField("http.status_code", int),
        "http.content_length": ProviderField("http.content_length", int),
        "http.body_hash.sha256": ProviderField(
            "http.body_sha256", str, text_ops=_KEYWORD_OPS
        ),
        "http.server": ProviderField(
            "http.headers.server",
            str,
            text_ops=_TEXT_CONTAINS_OPS,
            exact_name="http.headers.server.keyword",
        ),
        "service.product": ProviderField(
            "tag.name",
            str,
            text_ops=_TEXT_CONTAINS_OPS,
            exact_name="tag.name.keyword",
        ),
        "network.hostname": ProviderField("host", str, text_ops=_KEYWORD_OPS),
        "tls.cert.subject": ProviderField(
            "certificate.subject_dn",
            str,
            text_ops=_TEXT_CONTAINS_OPS,
            exact_name="certificate.subject_dn.keyword",
        ),
        "tls.cert.issuer": ProviderField(
            "certificate.issuer_dn",
            str,
            text_ops=_TEXT_CONTAINS_OPS,
            exact_name="certificate.issuer_dn.keyword",
        ),
        "tls.jarm": ProviderField("jarm", str, text_ops=_KEYWORD_OPS),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            field_name = target.exact_name or target.name
            return f"{field_name}:{_quote(expr.value)}"
        return f"{target.name}:{_quote(expr.value)}"

    def _integer(self, target: ProviderField, expr: Condition) -> str:
        assert type(expr.value) is int
        if expr.op is Op.EQ:
            return f"{target.name}:{expr.value}"
        if expr.op is Op.GE:
            return f"{target.name}:>={expr.value}"
        return f"{target.name}:<{expr.value}"

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        operator = " AND " if require_all else " OR "
        return f"({left}{operator}{right})"

    def negate(self, child: str) -> str:
        return f"NOT ({child})"


shodan = Shodan()
censys = Censys()
leakix = LeakIX()
zoomeye = ZoomEye()
fofa = Fofa()
netlas = Netlas()
