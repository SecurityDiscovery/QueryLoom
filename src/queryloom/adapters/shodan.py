"""Shodan search-filter adapter."""

from collections.abc import Mapping
from typing import ClassVar

from queryloom.model import Condition, Op

from .base import (
    FUZZY_OPS,
    KEYWORD_OPS,
    ProviderAdapter,
    ProviderField,
    quote_literal,
)


class Shodan(ProviderAdapter):
    """Compile expressions to Shodan search filters.

    Shodan text filters perform containment searches, not exact whole-value or
    prefix comparisons. Numeric ranges use exclusive comparison syntax.
    """

    name = "Shodan"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("http.title", str, text_ops=FUZZY_OPS),
        "http.status": ProviderField("http.status", int),
        "http.body_hash.mmh3": ProviderField("http.html_hash", int),
        "service.product": ProviderField("product", str, text_ops=KEYWORD_OPS),
        "network.hostname": ProviderField("hostname", str, text_ops=KEYWORD_OPS),
        "tls.cert.subject": ProviderField(
            "ssl.cert.subject", str, text_ops=KEYWORD_OPS
        ),
        "tls.cert.issuer": ProviderField("ssl.cert.issuer", str, text_ops=KEYWORD_OPS),
        "tls.jarm": ProviderField("ssl.jarm", str, text_ops=KEYWORD_OPS),
        "http.favicon.mmh3": ProviderField("http.favicon.hash", int),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert expr.op in (Op.EQ, Op.CONTAINS)
        assert isinstance(expr.value, str)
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
            return f"({left} {right})"
        return f"({left} OR {right})"

    def negate(self, child: str) -> str:
        return f"-({child})"
