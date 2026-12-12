# QueryLoom

Build a typed filter once and choose the local execution engine when you compile it.
Python 3.12+ · No runtime dependencies · Private to SecurityDiscovery

```python
from queryloom import Query, http, memory, sqlite

query = Query().where(
    http.title.equals("My exact title"),
    http.status == 200,
)

matches = query.compile(memory)
assert matches({"http.title": "My exact title", "http.status": 200})

where, params = query.compile(sqlite)
assert params == ("My exact title", 200)
```

With a SQLite connection named `db` and an inventory table containing
`http_title TEXT` and `http_status INTEGER`, pass the parameters separately.

```python
rows = db.execute(f"SELECT * FROM inventory WHERE {where}", params)
```

## Compose filters

Each `where()` adds conditions with AND and returns a new query.
Use parentheses around comparisons and combine groups with `&`, `|` and `~`.
Python's `and`, `or` and `not` raise a type error on expressions.

```python
success = Query().where(http.status >= 200, http.status < 300)
pages = success.where(http.title.starts_with("Docs") | http.title.equals("Home"))
other = success.where(~http.title.contains("Archive"))
```

## Operation support

| Field | Operation | Memory | SQLite |
| --- | --- | :---: | :---: |
| `http.title` | `equals` | ✓ | ✓ |
| `http.title` | `contains` | ✓ | ✓ |
| `http.title` | `starts_with` | ✓ | ✓ |
| `http.status` | `equals` | ✓ | ✓ |
| `http.status` | `>=` | ✓ | ✓ |
| `http.status` | `<` | ✓ | ✓ |

Status accepts integers from 100 through 599. Use `==` for status equality
and `!=` for negated equality. Text comparisons are case-sensitive and literal.
Missing, null and mistyped values fail a condition, so its negation matches them.
Compiling an empty query raises `ValueError`.

## Add a local engine

Implement the [Engine protocol](src/queryloom/model.py) with the desired output
type. Give the engine a name and a frozen set of supported `(Field, Op)` pairs.
Implement `condition`, `combine` and `negate`. Pass the instance directly to
`query.compile(engine)`. The compiler handles traversal and raises
`UnsupportedOperation` for any undeclared pair, including inside groups.

See the [local implementations](src/queryloom/engines.py). Add a column here
and exercise the new engine against the [shared cases](tests/test_query.py).
Tests check this table against the engines' declarations.

## Development

```sh
git clone git@github.com:SecurityDiscovery/QueryLoom.git
cd QueryLoom
uv sync --locked
uv run ruff format
uv run ruff check
uv run mypy
uv run pytest
uv build
```

The repository is private. CI builds distributions locally and has no publishing step.
