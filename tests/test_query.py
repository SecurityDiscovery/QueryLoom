import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from queryloom import (
    Condition,
    Expression,
    Field,
    Logic,
    Op,
    Query,
    UnsupportedOperation,
    censys,
    fofa,
    http,
    leakix,
    netlas,
    shodan,
    zoomeye,
)

from .reference_engines import Memory, memory, sqlite

ROWS = [
    ("Home", 200),
    ("home", 404),
    ("O'Reilly_%", 201),
    ("☀ Home", 500),
    (None, None),
    (42, "200"),
]

CASES = [
    (http.title.equals("Home"), [0]),
    (http.title.contains("Home"), [0, 3]),
    (http.title.starts_with("☀"), [3]),
    (http.status == 200, [0]),
    (http.status >= 400, [1, 3]),
    (http.status < 300, [0, 2]),
]


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        *CASES,
        (http.title.contains("O'Reilly_%"), [2]),
        (http.status != 200, [1, 2, 3, 4, 5]),
        (
            (http.title.contains("Home") | (http.status == 201))
            & ~(http.status >= 400),
            [0, 2],
        ),
        (http.title.starts_with(""), [0, 1, 2, 3]),
        (http.title.equals("' OR 1=1 --"), []),
    ],
)
def test_engines(expr: Expression, expected: list[int]) -> None:
    query = Query().where(expr)
    matches = query.compile(memory)
    assert [
        i
        for i, (title, status) in enumerate(ROWS)
        if matches({"http.title": title, "http.status": status})
    ] == expected
    sql = query.compile(sqlite)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE inventory(http_title COLLATE NOCASE, http_status)")
        db.executemany("INSERT INTO inventory VALUES (?, ?)", ROWS)
        rows = db.execute(
            f"SELECT rowid - 1 FROM inventory WHERE {sql.where} ORDER BY rowid",
            sql.params,
        )
        assert [row[0] for row in rows] == expected


def test_reuse() -> None:
    base = Query().where(http.title.equals("My exact title"))
    query = base.where(http.status == 200)
    assert query == Query().where(
        http.title.equals("My exact title"), http.status == 200
    )
    assert base.compile(sqlite).params == ("My exact title",)
    assert query.compile(sqlite).params == ("My exact title", 200)
    assert not query.compile(memory)({})
    assert "My exact title" not in query.compile(sqlite).where


def test_partial_engine() -> None:
    class ExactOnly(Memory):
        name = "Exact"
        supports = frozenset({*Logic, (Field.TITLE, Op.EQ)})

    query = Query().where(http.title.equals("Home") | ~http.title.contains("x"))
    with pytest.raises(
        UnsupportedOperation, match=r"Exact does not support http\.title contains"
    ):
        query.compile(ExactOnly())


@pytest.mark.parametrize("bad", [True, 99, 600, "200", 200.0, None])
def test_invalid_status(bad: Any) -> None:
    with pytest.raises(ValueError, match="status"):
        http.status.equals(bad)


def test_errors() -> None:
    with pytest.raises(TypeError, match="combine"):
        bool(http.status == 200)
    with pytest.raises(ValueError, match="at least"):
        Query().compile(sqlite)
    with pytest.raises(ValueError, match="NUL"):
        http.title.contains("\0")
    invalid: Any = False
    with pytest.raises(TypeError, match="expression"):
        Query().where(invalid)
    with pytest.raises(TypeError, match="Field"):
        Condition(invalid, Op.EQ, "x")


def test_matrix() -> None:
    engines = (memory, sqlite, shodan, censys, leakix, zoomeye, fofa, netlas)
    providers = (shodan, censys, leakix, zoomeye, fofa, netlas)
    matrix_operations = [
        *((expr.field, expr.op) for expr, _ in CASES),
        (Field.FAVICON_MMH3, Op.EQ),
        (Field.FAVICON_MMH3, Op.GE),
        (Field.FAVICON_MMH3, Op.LT),
    ]
    covered = set(matrix_operations)
    assert covered | set(Logic) <= set.union(
        *(set(engine.supports) for engine in engines)
    )
    table = [
        "| Expression | Operation | Core | Shodan | Censys | LeakIX | ZoomEye | FOFA | Netlas |",
        "| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for field, op in matrix_operations:
        markers = [
            "✓" if (field, op) in engine.supports else "—" for engine in providers
        ]
        table.append(f"| `{field}` | `{op}` | ✓ | {' | '.join(markers)} |")
    for logic_op in Logic:
        markers = ["✓" if logic_op in engine.supports else "—" for engine in providers]
        table.append(f"| Group | `{logic_op}` | ✓ | {' | '.join(markers)} |")
    assert "\n".join(table) in (Path(__file__).parents[1] / "README.md").read_text()


def test_preflight() -> None:
    class Limited(Memory):
        name = "Limited"
        supports = frozenset({(Field.TITLE, Op.EQ)})

    assert not Query().requirements
    query = Query().where(http.title.equals("private") | ~(http.status == 200))
    assert query.requirements - Limited.supports == {
        Logic.OR,
        Logic.NOT,
        (Field.STATUS, Op.EQ),
    }
    with pytest.raises(
        UnsupportedOperation,
        match=r"^Limited does not support NOT, OR, http\.status equals$",
    ):
        query.compile(Limited())
