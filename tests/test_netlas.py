import pytest

from queryloom import (
    Expression,
    Netlas,
    ProviderField,
    Query,
    UnsupportedOperation,
    http,
    integer,
    netlas,
    network,
    service,
    text,
    tls,
)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (http.title.equals("Jenkins"), 'http.title.keyword:"Jenkins"'),
        (http.title.contains("Jenkins"), 'http.title:"Jenkins"'),
        (http.status == 200, "http.status_code:200"),
        (http.status >= 400, "http.status_code:>=400"),
        (http.status < 300, "http.status_code:<300"),
        (http.content_length >= 1024, "http.content_length:>=1024"),
        (
            http.body_hash.sha256.equals("abc"),
            'http.body_sha256:"abc"',
        ),
        (
            http.server.equals("nginx"),
            'http.headers.server.keyword:"nginx"',
        ),
        (http.server.contains("nginx"), 'http.headers.server:"nginx"'),
        (service.product.equals("Nginx"), 'tag.name.keyword:"Nginx"'),
        (network.hostname.equals("example.com"), 'host:"example.com"'),
        (
            tls.cert.subject.equals("example.com"),
            'certificate.subject_dn.keyword:"example.com"',
        ),
        (
            tls.cert.issuer.equals("Encrypt"),
            'certificate.issuer_dn.keyword:"Encrypt"',
        ),
        (tls.jarm.equals("jarm"), 'jarm:"jarm"'),
    ],
)
def test_conditions(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(netlas) == expected


def test_boolean_groups() -> None:
    query = Query().where(
        (http.title.contains("Home") | (http.status == 201)) & ~(http.status == 200)
    )
    assert query.compile(netlas) == (
        '((http.title:"Home" OR http.status_code:201) AND NOT (http.status_code:200))'
    )


@pytest.mark.parametrize(
    "expr",
    [
        http.title.starts_with("Home"),
    ],
)
def test_unsupported_operations(expr: Expression) -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(expr).compile(netlas)


def test_custom_fields() -> None:
    category = text("service.category")
    code = integer("http.code")
    engine = Netlas(
        fields={
            "service.category": ProviderField("category", str),
            "http.code": ProviderField("http.status_code", int),
        }
    )
    query = Query().where(category.equals("finance"), code == 404)
    assert query.compile(engine) == ('(category:"finance" AND http.status_code:404)')
