"""LeakIX YQL adapter."""

from collections.abc import Mapping
from typing import ClassVar

from queryloom.model import Condition, Op

from .base import (
    ProviderAdapter,
    ProviderField,
    quote_literal,
)


class LeakIX(ProviderAdapter):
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

    def _header_target(self, name: str) -> ProviderField:
        return ProviderField(f"http.header.{name.lower()}", str)

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target.name}:={quote_literal(expr.value)}"
        assert expr.op is Op.CONTAINS
        return f"{target.name}:{quote_literal(expr.value)}"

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
