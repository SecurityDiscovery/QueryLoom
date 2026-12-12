"""Netlas Lucene-style response query adapter."""

from collections.abc import Mapping
from typing import ClassVar

from queryloom.model import Condition, Op

from .base import (
    KEYWORD_OPS,
    TEXT_CONTAINS_OPS,
    ProviderAdapter,
    ProviderField,
    quote_literal,
)


class Netlas(ProviderAdapter):
    """Compile expressions to Netlas Lucene-style response queries."""

    name = "Netlas"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField(
            "http.title",
            str,
            text_ops=TEXT_CONTAINS_OPS,
            exact_name="http.title.keyword",
        ),
        "http.status": ProviderField("http.status_code", int),
        "http.content_length": ProviderField("http.content_length", int),
        "http.body_hash.sha256": ProviderField(
            "http.body_sha256", str, text_ops=KEYWORD_OPS
        ),
        "http.server": ProviderField(
            "http.headers.server",
            str,
            text_ops=TEXT_CONTAINS_OPS,
            exact_name="http.headers.server.keyword",
        ),
        "service.product": ProviderField(
            "tag.name",
            str,
            text_ops=TEXT_CONTAINS_OPS,
            exact_name="tag.name.keyword",
        ),
        "network.hostname": ProviderField("host", str, text_ops=KEYWORD_OPS),
        "tls.cert.subject": ProviderField(
            "certificate.subject_dn",
            str,
            text_ops=TEXT_CONTAINS_OPS,
            exact_name="certificate.subject_dn.keyword",
        ),
        "tls.cert.issuer": ProviderField(
            "certificate.issuer_dn",
            str,
            text_ops=TEXT_CONTAINS_OPS,
            exact_name="certificate.issuer_dn.keyword",
        ),
        "tls.jarm": ProviderField("jarm", str, text_ops=KEYWORD_OPS),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            field_name = target.exact_name or target.name
            return f"{field_name}:{quote_literal(expr.value)}"
        return f"{target.name}:{quote_literal(expr.value)}"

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
