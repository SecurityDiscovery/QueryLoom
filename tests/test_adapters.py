import pytest

from queryloom import (
    Censys,
    Condition,
    Field,
    Op,
    ProviderField,
    Query,
    Shodan,
    UnsupportedOperation,
    censys,
    http,
    integer,
    shodan,
    text,
)


@pytest.mark.parametrize(
    ("expr", "shodan_query", "censys_query"),
    [
        (
            http.title.equals("Home"),
            None,
            'host.services.endpoints.http.html_title="Home"',
        ),
        (
            http.title.contains("Home"),
            'http.title:"Home"',
            'host.services.endpoints.http.html_title=~"Home"',
        ),
        (
            http.title.starts_with("Home"),
            None,
            'host.services.endpoints.http.html_title=~"^Home"',
        ),
        (
            http.status == 200,
            "http.status:200",
            "host.services.endpoints.http.status_code=200",
        ),
        (
            http.status >= 400,
            "http.status:>399",
            'host.services.endpoints.http.status_code>="400"',
        ),
        (
            http.status < 300,
            "http.status:<300",
            'host.services.endpoints.http.status_code<"300"',
        ),
    ],
)
def test_conditions(
    expr: Condition, shodan_query: str | None, censys_query: str | None
) -> None:
    query = Query().where(expr)
    assert query.compile(censys) == censys_query
    if shodan_query is None:
        with pytest.raises(UnsupportedOperation):
            query.compile(shodan)
    else:
        assert query.compile(shodan) == shodan_query


def test_favicon_mmh3() -> None:
    query = Query().where(http.favicon.mmh3 == -247388890)
    assert query.compile(shodan) == "http.favicon.hash:-247388890"
    with pytest.raises(
        UnsupportedOperation, match=r"Censys does not support http\.favicon\.mmh3"
    ):
        query.compile(censys)


def test_censys_regex_literals() -> None:
    query = Query().where(http.title.contains(r"a+b/(c) [d] .*"))
    assert query.compile(censys) == (
        r'host.services.endpoints.http.html_title=~"a\\+b/\\(c\\)\\ \\[d\\]\\ \\.\\*"'
    )


def test_censys_regex_string_escaping() -> None:
    query = Query().where(http.title.contains('Admin "Console" \\ `bot`\nnext'))
    output = query.compile(censys)
    assert 'Admin\\\\ \\"Console\\"' in output
    assert "\\\\\\\\ `bot`" in output
    assert "\\\\nnext" in output
    assert output.endswith('"')
    assert "\n" not in output


@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        (shodan, 'http.title:"Admin \\"Console\\" \\\\ east"'),
        (
            censys,
            'host.services.endpoints.http.html_title="Admin \\"Console\\" \\\\ east"',
        ),
    ],
)
def test_quoted_literals(engine: Shodan | Censys, expected: str) -> None:
    title = 'Admin "Console" \\ east'
    expr = http.title.contains(title) if engine is shodan else http.title.equals(title)
    assert Query().where(expr).compile(engine) == expected


@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        (
            shodan,
            '((http.title:"Home" OR http.status:201) -(http.status:>399))',
        ),
        (
            censys,
            '((host.services.endpoints.http.html_title=~"^Home" or '
            "host.services.endpoints.http.status_code=201) and not "
            '(host.services.endpoints.http.status_code>="400"))',
        ),
    ],
)
def test_grouping(engine: Shodan | Censys, expected: str) -> None:
    if engine is shodan:
        title = http.title.contains("Home")
    else:
        title = http.title.starts_with("Home")
    query = Query().where((title | (http.status == 201)) & ~(http.status >= 400))
    assert query.compile(engine) == expected


@pytest.mark.parametrize(
    ("engine", "expected"),
    [
        (shodan, "(http.status:200 http.status:<300)"),
        (
            censys,
            '(host.services.endpoints.http.status_code=200 and host.services.endpoints.http.status_code<"300")',
        ),
    ],
)
def test_where_uses_and(engine: Shodan | Censys, expected: str) -> None:
    query = Query().where(http.status == 200, http.status < 300)
    assert query.compile(engine) == expected


@pytest.mark.parametrize(
    ("expr", "missing"),
    [
        (http.title.equals("Home"), "http.title equals"),
        (http.title.starts_with("Home"), "http.title starts_with"),
    ],
)
def test_shodan_rejects_approximate_title_matches(
    expr: Condition, missing: str
) -> None:
    with pytest.raises(UnsupportedOperation, match=missing):
        Query().where(expr).compile(shodan)


def test_adapter_classes_and_direct_errors() -> None:
    assert isinstance(shodan, Shodan)
    assert isinstance(censys, Censys)
    with pytest.raises(UnsupportedOperation, match="Shodan does not support"):
        shodan.condition(Condition(Field.TITLE, Op.EQ, "Home"))
    with pytest.raises(UnsupportedOperation, match="Censys does not support"):
        censys.condition(Condition(Field.TITLE, Op.GE, "Home"))
    with pytest.raises(UnsupportedOperation, match="does not support"):
        shodan.condition(Condition(Field.STATUS, Op.PREFIX, 200))
    with pytest.raises(UnsupportedOperation, match="does not support"):
        censys.condition(Condition(Field.STATUS, Op.PREFIX, 200))
    with pytest.raises(UnsupportedOperation, match="does not support"):
        shodan.condition(text("unmapped.field").contains("value"))


def test_mapping_type_mismatch() -> None:
    engine = Shodan(fields={"custom.port": ProviderField("port", str)})
    expr = integer("custom.port").equals(8080)
    with pytest.raises(UnsupportedOperation, match=r"custom\.port equals"):
        Query().where(expr).compile(engine)
    with pytest.raises(UnsupportedOperation, match=r"custom\.port equals"):
        engine.condition(expr)
