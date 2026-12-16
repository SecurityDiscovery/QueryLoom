"""Censys Platform CenQL adapter."""

import json
import re
from collections.abc import Mapping
from copy import copy
from dataclasses import replace
from typing import ClassVar, Literal

from queryloom.model import (
    Condition,
    Expression,
    Field,
    Junction,
    Op,
    Query,
    Scope,
    UnsupportedOperation,
)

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
    _web_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("web.endpoints.http.html_title", str),
        "http.status": ProviderField("web.endpoints.http.status_code", int),
        "http.content_length": ProviderField("web.endpoints.http.body_size", int),
        "http.content_type": ProviderField(
            "web.endpoints.http.headers", str, key="Content-Type"
        ),
        "http.favicon.md5": ProviderField("web.endpoints.http.favicons.hash_md5", str),
        "http.favicon.sha256": ProviderField(
            "web.endpoints.http.favicons.hash_sha256", str
        ),
        "http.body_hash.sha256": ProviderField(
            "web.endpoints.http.body_hash_sha256", str
        ),
        "http.server": ProviderField("web.endpoints.http.headers", str, key="Server"),
        "service.product": ProviderField("web.software.product", str),
        "network.hostname": ProviderField("web.hostname", str),
        "tls.cert.subject": ProviderField("web.cert.parsed.subject_dn", str),
        "tls.cert.issuer": ProviderField("web.cert.parsed.issuer_dn", str),
        "tls.jarm": ProviderField("web.jarm.fingerprint", str),
    }
    _text_ops = frozenset({Op.EQ, Op.CONTAINS, Op.PREFIX, Op.EXISTS, Op.MATCH})
    _integer_ops = frozenset({Op.EQ, Op.GE, Op.LT})

    def __init__(
        self,
        fields: Mapping[str, ProviderField] | None = None,
        *,
        profile: Literal["host", "web"] = "host",
    ):
        if profile not in ("host", "web"):
            raise ValueError("Censys profile must be 'host' or 'web'")
        self.profile = profile
        self._context = ""
        self._http_path = (
            "host.services.endpoints.http"
            if profile == "host"
            else "web.endpoints.http"
        )
        super().__init__(fields)
        scopes = frozenset(Scope) if profile == "host" else frozenset({Scope.ENDPOINT})
        self.supports = self.supports | scopes

    def _field_defaults(self) -> Mapping[str, ProviderField]:
        if self.profile == "host":
            return {
                **self._default_fields,
                "service.protocol": ProviderField("host.services.protocol", str),
                "service.port": ProviderField("host.services.port", int),
                "network.country": ProviderField("host.location.country", str),
                "tls.present": ProviderField(
                    "host.services.tls.version_selected",
                    str,
                    text_ops=frozenset({Op.EXISTS}),
                ),
                "http.body": ProviderField("host.services.endpoints.http.body", str),
            }
        return {
            **self._web_fields,
            "service.protocol": ProviderField("web.endpoints.endpoint_type", str),
            "service.port": ProviderField("web.port", int),
            "tls.present": ProviderField(
                "web.tls.version_selected", str, text_ops=frozenset({Op.EXISTS})
            ),
            "http.body": ProviderField("web.endpoints.http.body", str),
        }

    def _target(self, field: Field) -> ProviderField | None:
        target = super()._target(field)
        if target is None or not self._context:
            return target
        prefix = f"{self._context}."
        if not target.name.startswith(prefix):
            raise UnsupportedOperation(
                f"{self.name} field {field} is outside {self._context} scope"
            )
        exact = target.exact_name
        if exact is not None:
            if not exact.startswith(prefix):
                raise UnsupportedOperation(
                    f"{self.name} exact field is outside {self._context} scope"
                )
            exact = exact.removeprefix(prefix)
        return replace(target, name=target.name.removeprefix(prefix), exact_name=exact)

    def scoped(self, scope: Scope, child: Expression, *, strict: bool = True) -> str:
        scopes = {
            Scope.ENDPOINT: "host.services.endpoints"
            if self.profile == "host"
            else "web.endpoints",
        }
        if self.profile == "host":
            scopes[Scope.SERVICE] = "host.services"
        path = scopes.get(scope)
        if path is None or (self._context and not path.startswith(f"{self._context}.")):
            raise UnsupportedOperation(
                f"{self.name} cannot nest {scope.value} inside {self._context or self.profile}"
            )
        label = path.removeprefix(f"{self._context}.") if self._context else path
        engine = copy(self)
        engine._context = path
        compiled = Query(child).compile(engine, strict=strict)
        return (
            f"{label}:{compiled}"
            if isinstance(child, Junction)
            else f"{label}:({compiled})"
        )

    def _header_target(self, name: str) -> ProviderField:
        return ProviderField(
            f"{self._http_path}.headers",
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
        if expr.op is Op.MATCH:
            return f"{target}:{quote_literal(expr.value)}"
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
