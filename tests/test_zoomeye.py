import pytest

from queryloom import (
    Expression,
    ProviderField,
    Query,
    UnsupportedOperation,
    ZoomEye,
    http,
    integer,
    network,
    service,
    text,
    tls,
    zoomeye,
)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (http.title.equals("Jenkins"), 'title=="Jenkins"'),
        (http.title.contains("Jenkins"), 'title="Jenkins"'),
        (http.status == 200, "http.header.status_code=200"),
        (http.body_hash.md5.equals("abc"), 'http.body_hash=="abc"'),
        (http.server.equals("nginx"), 'http.header.server=="nginx"'),
        (service.product.equals("Nginx"), 'product=="Nginx"'),
        (network.hostname.equals("example.com"), 'hostname=="example.com"'),
        (
            tls.cert.subject.equals("example.com"),
            'ssl.cert.subject.cn=="example.com"',
        ),
        (tls.cert.issuer.equals("Encrypt"), 'ssl.cert.issuer.cn=="Encrypt"'),
        (tls.jarm.equals("jarm"), 'ssl.jarm=="jarm"'),
        (http.favicon.mmh3 == -247388890, "iconhash=-247388890"),
    ],
)
def test_conditions(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(zoomeye) == expected


def test_quoted_literals() -> None:
    query = Query().where(http.title.contains('Admin "Console" \\ east'))
    assert query.compile(zoomeye) == ('title="Admin \\"Console\\" \\\\ east"')


def test_boolean_groups() -> None:
    query = Query().where(
        (http.title.contains("Home") | (http.status == 201)) & ~(http.status == 200)
    )
    assert query.compile(zoomeye) == (
        '((title="Home" || http.header.status_code=201) '
        "&& http.header.status_code!=200)"
    )


def test_negation_uses_de_morgan() -> None:
    query = Query().where(~(http.title.contains("Admin") & (http.status == 200)))
    assert query.compile(zoomeye) == (
        '(title!="Admin" || http.header.status_code!=200)'
    )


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
        Query().where(expr).compile(zoomeye)


def test_custom_fields() -> None:
    category = text("service.category")
    code = integer("http.code")
    engine = ZoomEye(
        fields={
            "service.category": ProviderField("category", str),
            "http.code": ProviderField("http.header.status_code", int),
        }
    )
    query = Query().where(category.equals("finance"), code == 404)
    assert query.compile(engine) == (
        '(category=="finance" && http.header.status_code=404)'
    )
