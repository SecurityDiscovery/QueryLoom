import pytest

from queryloom import (
    Expression,
    Op,
    ProviderField,
    Query,
    Shodan,
    UnsupportedOperation,
    censys,
    http,
    leakix,
    network,
    service,
    shodan,
    tls,
)


@pytest.mark.parametrize(
    ("expr", "shodan_query", "censys_query", "leakix_query"),
    [
        (
            service.product.equals("nginx"),
            'product:"nginx"',
            'host.services.software.product="nginx"',
            'service.software.name:="nginx"',
        ),
        (
            http.server.contains("nginx"),
            None,
            'host.services.endpoints.http.headers:(key="Server" and value=~"nginx")',
            'http.header.server:"nginx"',
        ),
        (
            http.content_length == 1200,
            None,
            "host.services.endpoints.http.body_size=1200",
            "http.length:1200",
        ),
        (
            http.body_hash.mmh3 == -247388890,
            "http.html_hash:-247388890",
            None,
            None,
        ),
        (
            http.body_hash.sha256.contains("abc"),
            None,
            'host.services.endpoints.http.body_hash_sha256=~"abc"',
            None,
        ),
        (
            network.hostname.equals("example.com"),
            'hostname:"example.com"',
            'host.dns.names="example.com"',
            'host:="example.com"',
        ),
        (
            tls.cert.subject.equals("example"),
            'ssl.cert.subject:"example"',
            'host.services.cert.parsed.subject_dn="example"',
            'ssl.certificate.cn:="example"',
        ),
        (
            tls.cert.issuer.equals("example"),
            'ssl.cert.issuer:"example"',
            'host.services.cert.parsed.issuer_dn="example"',
            'ssl.certificate.issuer_name:="example"',
        ),
        (
            tls.jarm.equals("jarm"),
            'ssl.jarm:"jarm"',
            'host.services.jarm.fingerprint="jarm"',
            'ssl.jarm:="jarm"',
        ),
    ],
)
def test_provider_field_maps(
    expr: Expression,
    shodan_query: str | None,
    censys_query: str | None,
    leakix_query: str | None,
) -> None:
    query = Query().where(expr)
    for engine, expected in (
        (shodan, shodan_query),
        (censys, censys_query),
        (leakix, leakix_query),
    ):
        if expected is None:
            with pytest.raises(UnsupportedOperation):
                query.compile(engine)
        else:
            assert query.compile(engine) == expected


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (
            http.server.equals("nginx"),
            'host.services.endpoints.http.headers:(key="Server" and value="nginx")',
        ),
        (
            http.server.starts_with("nginx"),
            'host.services.endpoints.http.headers:(key="Server" and value=~"^nginx")',
        ),
    ],
)
def test_censys_keyed_header_matches(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(censys) == expected


def test_provider_field_key_validation() -> None:
    with pytest.raises(ValueError, match="keys"):
        ProviderField("host.services.endpoints.http.headers", str, key="")


def test_provider_field_text_ops_validation() -> None:
    with pytest.raises(ValueError, match="text_ops"):
        Shodan(
            fields={
                "custom.field": ProviderField(
                    "custom.field",
                    str,
                    text_ops=frozenset({Op.PREFIX}),
                )
            }
        )
