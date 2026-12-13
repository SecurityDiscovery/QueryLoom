"""ZoomEye AI dork adapter."""

from collections.abc import Mapping
from typing import ClassVar

from .base import ComparisonAdapter, ProviderField


class ZoomEye(ComparisonAdapter):
    """Compile expressions to ZoomEye AI cyberspace search dork syntax."""

    name = "ZoomEye"
    _default_fields: ClassVar[Mapping[str, ProviderField]] = {
        "http.title": ProviderField("title", str),
        "http.status": ProviderField("http.header.status_code", int),
        "http.body_hash.md5": ProviderField("http.body_hash", str),
        "http.content_type": ProviderField("http.header.content_type", str),
        "http.favicon.md5": ProviderField("iconhash", str),
        "http.server": ProviderField("http.header.server", str),
        "service.product": ProviderField("product", str),
        "network.hostname": ProviderField("hostname", str),
        "tls.cert.subject": ProviderField("ssl.cert.subject.cn", str),
        "tls.cert.issuer": ProviderField("ssl.cert.issuer.cn", str),
        "tls.jarm": ProviderField("ssl.jarm", str),
        "http.favicon.mmh3": ProviderField("iconhash", int),
    }

    def _header_target(self, name: str) -> ProviderField:
        return ProviderField(f"http.header.{name}", str)
