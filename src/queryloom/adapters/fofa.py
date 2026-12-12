"""FOFA asset-search dork adapter."""

from collections.abc import Mapping
from typing import ClassVar

from .base import ComparisonAdapter, ProviderField


class Fofa(ComparisonAdapter):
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
