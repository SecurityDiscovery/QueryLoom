import pytest

from queryloom import (
    Expression,
    Fofa,
    ProviderField,
    Query,
    UnsupportedOperation,
    fofa,
    http,
    integer,
    network,
    service,
    text,
    tls,
)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (http.title.equals("Jenkins"), 'title=="Jenkins"'),
        (http.title.contains("Jenkins"), 'title="Jenkins"'),
        (http.status == 200, "status_code=200"),
        (http.server.equals("nginx"), 'server=="nginx"'),
        (service.product.equals("Nginx"), 'app=="Nginx"'),
        (network.hostname.equals("example.com"), 'host=="example.com"'),
        (tls.cert.subject.equals("example.com"), 'cert.subject=="example.com"'),
        (tls.cert.issuer.equals("Encrypt"), 'cert.issuer=="Encrypt"'),
        (tls.jarm.equals("jarm"), 'jarm=="jarm"'),
        (http.favicon.mmh3 == -247388890, "icon_hash=-247388890"),
    ],
)
def test_conditions(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(fofa) == expected


def test_boolean_groups() -> None:
    query = Query().where(
        (http.title.contains("Home") | (http.status == 201)) & ~(http.status == 200)
    )
    assert query.compile(fofa) == (
        '((title="Home" || status_code=201) && status_code!=200)'
    )


def test_negation_uses_de_morgan() -> None:
    query = Query().where(~(http.title.contains("Admin") & (http.status == 200)))
    assert query.compile(fofa) == '(title!="Admin" || status_code!=200)'


@pytest.mark.parametrize(
    "expr",
    [
        http.title.starts_with("Home"),
        http.status >= 400,
        http.status < 300,
    ],
)
def test_unsupported_operations(expr: Expression) -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(expr).compile(fofa)


def test_custom_fields() -> None:
    category = text("service.category")
    code = integer("http.code")
    engine = Fofa(
        fields={
            "service.category": ProviderField("category", str),
            "http.code": ProviderField("status_code", int),
        }
    )
    query = Query().where(category.equals("finance"), code == 404)
    assert query.compile(engine) == '(category=="finance" && status_code=404)'
