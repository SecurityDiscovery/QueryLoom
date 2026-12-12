import pytest

from queryloom import (
    Condition,
    Expression,
    Field,
    LeakIX,
    Op,
    ProviderField,
    Query,
    UnsupportedOperation,
    http,
    integer,
    leakix,
    text,
)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (http.title.equals("Home"), 'http.title:="Home"'),
        (http.title.contains("Home"), 'http.title:"Home"'),
        (http.status == 200, "http.status:200"),
        (http.status >= 400, "http.status:>399"),
        (http.status < 300, "http.status:<300"),
    ],
)
def test_conditions(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(leakix) == expected


def test_quoted_literals() -> None:
    query = Query().where(http.title.equals('Admin "Console" \\ east'))
    assert query.compile(leakix) == ('http.title:="Admin \\"Console\\" \\\\ east"')


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (
            http.title.contains("Home") & (http.status == 200),
            '(+(http.title:"Home") +(http.status:200))',
        ),
        (
            (http.title.contains("Home") | (http.status == 201)),
            '((http.title:"Home") (http.status:201))',
        ),
        (~(http.status == 200), "-(http.status:200)"),
        (
            (http.title.contains("Home") | (http.status == 201))
            & ~(http.status >= 400),
            '(+(((http.title:"Home") (http.status:201))) +(-(http.status:>399)))',
        ),
    ],
)
def test_boolean_groups(expr: Expression, expected: str) -> None:
    assert Query().where(expr).compile(leakix) == expected


@pytest.mark.parametrize(
    "expr",
    [
        http.title.starts_with("Home"),
        http.favicon.mmh3 == -247388890,
    ],
)
def test_unsupported_operations(expr: Expression) -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(expr).compile(leakix)


def test_direct_unsupported_conditions() -> None:
    with pytest.raises(UnsupportedOperation, match="LeakIX does not support"):
        leakix.condition(http.title.starts_with("Home"))
    with pytest.raises(UnsupportedOperation, match="LeakIX does not support"):
        leakix.condition(Condition(Field.STATUS, Op.PREFIX, 200))


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (
            text("service.product").equals("nginx"),
            'service.software.name:="nginx"',
        ),
        (
            text("service.product").contains("nginx"),
            'service.software.name:"nginx"',
        ),
        (integer("http.length") == 1200, "http.length:1200"),
        (integer("http.length") >= 1200, "http.length:>1199"),
        (integer("http.length") < 1200, "http.length:<1200"),
    ],
)
def test_custom_mappings(expr: Expression, expected: str) -> None:
    engine = LeakIX(
        fields={
            "service.product": ProviderField("service.software.name", str),
            "http.length": ProviderField("http.length", int),
        }
    )
    assert Query().where(expr).compile(engine) == expected
