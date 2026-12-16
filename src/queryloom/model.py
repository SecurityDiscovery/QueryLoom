"""Immutable typed expressions independent of storage and execution."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Never, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class Field:
    """A logical field name and the type used in expressions and provider data."""

    value: str
    value_type: type[str] | type[int]
    key: str | None = None

    TITLE: ClassVar[Field]
    STATUS: ClassVar[Field]
    CONTENT_LENGTH: ClassVar[Field]
    CONTENT_TYPE: ClassVar[Field]
    TECHNOLOGY: ClassVar[Field]
    BODY_HASH_MMH3: ClassVar[Field]
    BODY_HASH_MD5: ClassVar[Field]
    BODY_HASH_SHA256: ClassVar[Field]
    SERVER: ClassVar[Field]
    PRODUCT: ClassVar[Field]
    HOSTNAME: ClassVar[Field]
    TLS_CERT_SUBJECT: ClassVar[Field]
    TLS_CERT_ISSUER: ClassVar[Field]
    TLS_JARM: ClassVar[Field]
    FAVICON_MMH3: ClassVar[Field]
    FAVICON_MD5: ClassVar[Field]
    FAVICON_SHA256: ClassVar[Field]
    URL: ClassVar[Field]
    FREE_TEXT: ClassVar[Field]
    BODY: ClassVar[Field]
    PROTOCOL: ClassVar[Field]
    ENDPOINT_TYPE: ClassVar[Field]
    PORT: ClassVar[Field]
    COUNTRY: ClassVar[Field]
    TLS_PRESENT: ClassVar[Field]

    def __post_init__(self) -> None:
        if self.key is not None and (not self.key or "\0" in self.key):
            raise ValueError("Field keys cannot be empty or contain NUL")
        if (
            not self.value
            or "\0" in self.value
            or any(char.isspace() for char in self.value)
        ):
            raise ValueError("Field names must be non-empty and contain no whitespace")
        if self.value_type not in (str, int):
            raise TypeError("Field value_type must be str or int")

    def __str__(self) -> str:
        return self.value


Field.TITLE = Field("http.title", str)
Field.STATUS = Field("http.status", int)
Field.CONTENT_LENGTH = Field("http.content_length", int)
Field.CONTENT_TYPE = Field("http.content_type", str)
Field.TECHNOLOGY = Field("service.technology", str)
Field.BODY_HASH_MMH3 = Field("http.body_hash.mmh3", int)
Field.BODY_HASH_MD5 = Field("http.body_hash.md5", str)
Field.BODY_HASH_SHA256 = Field("http.body_hash.sha256", str)
Field.SERVER = Field("http.server", str)
Field.PRODUCT = Field("service.product", str)
Field.HOSTNAME = Field("network.hostname", str)
Field.TLS_CERT_SUBJECT = Field("tls.cert.subject", str)
Field.TLS_CERT_ISSUER = Field("tls.cert.issuer", str)
Field.TLS_JARM = Field("tls.jarm", str)
Field.FAVICON_MMH3 = Field("http.favicon.mmh3", int)
Field.FAVICON_MD5 = Field("http.favicon.md5", str)
Field.FAVICON_SHA256 = Field("http.favicon.sha256", str)
Field.URL = Field("http.url", str)
Field.FREE_TEXT = Field("http.free_text", str)
Field.BODY = Field("http.body", str)
Field.PROTOCOL = Field("service.protocol", str)
Field.ENDPOINT_TYPE = Field("endpoint.type", str)
Field.PORT = Field("service.port", int)
Field.COUNTRY = Field("network.country", str)
Field.TLS_PRESENT = Field("tls.present", str)


class Op(StrEnum):
    EQ = "equals"
    CONTAINS = "contains"
    PREFIX = "starts_with"
    GE = ">="
    LT = "<"
    EXISTS = "exists"
    MATCH = "matches"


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
        if self.field.value_type is int:
            if type(self.value) is not int:
                raise ValueError(f"{self.field} expects an integer value")
            if self.field == Field.STATUS and not 100 <= self.value <= 599:
                raise ValueError("HTTP status must be an integer from 100 to 599")
        elif not isinstance(self.value, str) or "\0" in self.value:
            raise ValueError("Expected text without NUL characters")


def _check(expr: Expression) -> None:
    if not isinstance(expr, Condition | Junction | Negation | Scoped):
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


class Scope(StrEnum):
    SERVICE = "service"
    ENDPOINT = "endpoint"


@dataclass(frozen=True, slots=True)
class Scoped(Expression):
    scope: Scope
    child: Expression

    def __post_init__(self) -> None:
        if not isinstance(self.scope, Scope):
            raise TypeError("Expected a Scope")
        _check(self.child)


def within(scope: Scope | str, first: Expression, *rest: Expression) -> Scoped:
    """Require predicates to match one service or endpoint rather than one host."""
    _check(first)
    child = first
    for expr in rest:
        child = child & expr
    return Scoped(Scope(scope), child)


class TextField:
    """An expression factory for a logical string field."""

    __slots__ = ("_field",)

    def __init__(self, field: Field):
        if field.value_type is not str:
            raise TypeError("TextField requires a string Field")
        self._field = field

    def equals(self, value: str) -> Condition:
        return Condition(self._field, Op.EQ, value)

    def contains(self, value: str) -> Condition:
        return Condition(self._field, Op.CONTAINS, value)

    def matches(self, value: str) -> Condition:
        """Use provider tokenized matching, distinct from literal substring matching."""
        return Condition(self._field, Op.MATCH, value)

    def starts_with(self, value: str) -> Condition:
        return Condition(self._field, Op.PREFIX, value)

    def exists(self) -> Condition:
        return Condition(self._field, Op.EXISTS, "")


class IntegerField:
    """An expression factory for a logical integer field."""

    __slots__ = ("_field",)

    def __init__(self, field: Field):
        if field.value_type is not int:
            raise TypeError("IntegerField requires an integer Field")
        self._field = field

    def equals(self, value: int) -> Condition:
        return Condition(self._field, Op.EQ, value)

    def __eq__(self, value: int) -> Condition:  # type: ignore[override]
        return self.equals(value)

    def __ne__(self, value: int) -> Negation:  # type: ignore[override]
        return ~self.equals(value)

    def __ge__(self, value: int) -> Condition:
        return Condition(self._field, Op.GE, value)

    def __lt__(self, value: int) -> Condition:
        return Condition(self._field, Op.LT, value)


def text(name: str) -> TextField:
    """Create a custom logical string field."""
    return TextField(Field(name, str))


def integer(name: str) -> IntegerField:
    """Create a custom logical integer field."""
    return IntegerField(Field(name, int))


def header(name: str) -> TextField:
    """Create a request/response HTTP header field."""
    return TextField(Field(f"http.header.{name}", str, key=name))


class _HttpFavicon:
    mmh3 = IntegerField(Field.FAVICON_MMH3)
    md5 = TextField(Field.FAVICON_MD5)
    sha256 = TextField(Field.FAVICON_SHA256)


class _BodyHash:
    mmh3 = IntegerField(Field.BODY_HASH_MMH3)
    md5 = TextField(Field.BODY_HASH_MD5)
    sha256 = TextField(Field.BODY_HASH_SHA256)


class _Http:
    title = TextField(Field.TITLE)
    status = IntegerField(Field.STATUS)
    content_length = IntegerField(Field.CONTENT_LENGTH)
    content_type = TextField(Field.CONTENT_TYPE)
    body_hash = _BodyHash()
    server = TextField(Field.SERVER)
    url = TextField(Field.URL)
    free_text = TextField(Field.FREE_TEXT)
    body = TextField(Field.BODY)
    favicon = _HttpFavicon()


class _Service:
    protocol = TextField(Field.PROTOCOL)
    port = IntegerField(Field.PORT)
    product = TextField(Field.PRODUCT)
    technology = TextField(Field.TECHNOLOGY)


class _Endpoint:
    type = TextField(Field.ENDPOINT_TYPE)


class _Network:
    country = TextField(Field.COUNTRY)
    hostname = TextField(Field.HOSTNAME)


class _TlsCert:
    subject = TextField(Field.TLS_CERT_SUBJECT)
    issuer = TextField(Field.TLS_CERT_ISSUER)


class _Tls:
    present = TextField(Field.TLS_PRESENT)
    cert = _TlsCert()
    jarm = TextField(Field.TLS_JARM)


http = _Http()
service = _Service()
endpoint = _Endpoint()
network = _Network()
tls = _Tls()


class UnsupportedOperation(ValueError):
    """The target cannot preserve the requested operation."""


class Logic(StrEnum):
    AND = "AND"
    OR = "OR"
    NOT = "NOT"


type Capabilities = frozenset[tuple[Field, Op] | Logic | Scope]


def _requirements(expr: Expression) -> Capabilities:
    requirements: set[tuple[Field, Op] | Logic | Scope] = set()
    pending = [expr]
    while pending:
        node = pending.pop()
        if isinstance(node, Condition):
            requirements.add((node.field, node.op))
        elif isinstance(node, Scoped):
            requirements.add(node.scope)
            pending.append(node.child)
        elif isinstance(node, Negation):
            requirements.add(Logic.NOT)
            pending.append(node.child)
        else:
            assert isinstance(node, Junction)
            requirements.add(Logic.AND if node.require_all else Logic.OR)
            pending.extend((node.right, node.left))
    return frozenset(requirements)


class Engine[T](Protocol):
    @property
    def name(self) -> str: ...
    @property
    def supports(self) -> Capabilities: ...
    def supports_condition(
        self, field: Field, op: Op, *, strict: bool = True
    ) -> bool: ...
    def condition(self, expr: Condition, *, strict: bool = True) -> T: ...
    def combine(self, left: T, right: T, *, require_all: bool) -> T: ...
    def negate(self, child: T) -> T: ...


@runtime_checkable
class ScopedEngine[T](Protocol):
    def scoped(self, scope: Scope, child: Expression, *, strict: bool = True) -> T: ...


def _compile[T](expr: Expression, engine: Engine[T], *, strict: bool) -> T:
    pending = [(expr, False)]
    results: list[T] = []
    while pending:
        node, children_compiled = pending.pop()
        if isinstance(node, Condition):
            results.append(engine.condition(node, strict=strict))
        elif isinstance(node, Scoped):
            if not isinstance(engine, ScopedEngine):
                raise UnsupportedOperation(
                    f"{engine.name} does not support {node.scope.value} scopes"
                )
            results.append(engine.scoped(node.scope, node.child, strict=strict))
        elif isinstance(node, Negation):
            if children_compiled:
                results.append(engine.negate(results.pop()))
            else:
                pending.extend(((node, True), (node.child, False)))
        else:
            assert isinstance(node, Junction)
            if children_compiled:
                right = results.pop()
                left = results.pop()
                results.append(
                    engine.combine(left, right, require_all=node.require_all)
                )
            else:
                pending.extend(((node, True), (node.right, False), (node.left, False)))
    return results.pop()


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
        """Return distinct operations without literal values or scope placement."""
        if self.expression is None:
            return frozenset()
        return _requirements(self.expression)

    def _missing[T](self, engine: Engine[T], *, strict: bool) -> Capabilities:
        def supported(requirement: tuple[Field, Op] | Logic | Scope) -> bool:
            if not isinstance(requirement, tuple) or requirement in engine.supports:
                return requirement in engine.supports
            field, op = requirement
            return engine.supports_condition(field, op, strict=strict)

        return frozenset(
            requirement
            for requirement in self.requirements
            if not supported(requirement)
        )

    def compile[T](self, engine: Engine[T], *, strict: bool = True) -> T:
        if self.expression is None:
            raise ValueError("Add at least one condition with where()")
        missing = self._missing(engine, strict=strict)
        if missing:
            labels = sorted(
                item.value
                if isinstance(item, Logic | Scope)
                else f"{item[0]} {item[1]}"
                for item in missing
            )
            raise UnsupportedOperation(
                f"{engine.name} does not support {', '.join(labels)}"
            )
        return _compile(self.expression, engine, strict=strict)
