"""Censys Platform CenQL adapter."""

import json
import re
from collections.abc import Mapping
from typing import ClassVar

from queryloom.model import Condition, Op

from .base import (
    ProviderAdapter,
    ProviderField,
    quote_literal,
)


def _censys_regex(value: str, *, prefix: bool = False) -> str:
    """Render a literal as a safely double-escaped CenQL regular expression."""
    pattern = re.escape(value)
    if prefix:
        pattern = f"^{pattern}"
    return json.dumps(pattern, ensure_ascii=False)


class Censys(ProviderAdapter):
    """Compile expressions to CenQL for Censys Platform host records."""

    name = "Censys"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("host.services.endpoints.http.html_title", str),
        "http.status": ProviderField("host.services.endpoints.http.status_code", int),
        "http.content_length": ProviderField(
            "host.services.endpoints.http.body_size", int
        ),
        "http.content_type": ProviderField(
            "host.services.endpoints.http.headers",
            str,
            key="Content-Type",
        ),
        "http.favicon.md5": ProviderField(
            "host.services.endpoints.http.favicons.hash_md5", str
        ),
        "http.favicon.sha256": ProviderField(
            "host.services.endpoints.http.favicons.hash_sha256", str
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
    _text_ops = frozenset({Op.EQ, Op.CONTAINS, Op.PREFIX, Op.EXISTS})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def _header_target(self, name: str) -> ProviderField:
        return ProviderField(
            "host.services.endpoints.http.headers",
            str,
            key=name,
            text_ops=self._text_ops,
        )

    def _text(self, target: ProviderField, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if target.key is not None:
            key = quote_literal(target.key)
            if expr.op is Op.EXISTS:
                return f"{target.name}:(key={key} and value:*)"
            return f"{target.name}:(key={key} and {self._text_match('value', expr)})"
        return self._text_match(target.name, expr)

    def _text_match(self, target: str, expr: Condition) -> str:
        assert isinstance(expr.value, str)
        if expr.op is Op.EQ:
            return f"{target}={quote_literal(expr.value)}"
        if expr.op is Op.CONTAINS:
            return f"{target}=~{_censys_regex(expr.value)}"
        if expr.op is Op.PREFIX:
            return f"{target}=~{_censys_regex(expr.value, prefix=True)}"
        assert expr.op is Op.EXISTS
        return f"{target}:*"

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
