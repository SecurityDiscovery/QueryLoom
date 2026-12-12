# QueryLoom

A typed Python expression library for provider-specific search queries.
SecurityDiscovery · Private preview · Python 3.12+ · No runtime dependencies

**Current scope** — Build immutable expressions and inspect the operations
they need. This release has no provider adapters and cannot emit Shodan or
Censys query strings. It makes no network requests.

```python
from queryloom import Field, Logic, Op, Query, http

query = Query().where(
    http.title.equals("My exact title"),
    http.status == 200,
)

assert query.requirements == {
    (Field.TITLE, Op.EQ),
    (Field.STATUS, Op.EQ),
    Logic.AND,
}
```

Each call to `where()` creates a new query. Commas combine conditions with AND.
Use `&`, `|` and `~` for grouping, with parentheses around comparisons.
Python's `and`, `or` and `not` raise a type error on expressions.

## Support matrix

✓ means the core can express the operation. A dash means QueryLoom has
no implementation for that provider. It says nothing about the provider's
own capabilities.

| Expression | Operation | Core | Shodan | Censys |
| --- | --- | :---: | :---: | :---: |
| `http.title` | `equals` | ✓ | — | — |
| `http.title` | `contains` | ✓ | — | — |
| `http.title` | `starts_with` | ✓ | — | — |
| `http.status` | `equals` | ✓ | — | — |
| `http.status` | `>=` | ✓ | — | — |
| `http.status` | `<` | ✓ | — | — |
| Group | `AND` | ✓ | — | — |
| Group | `OR` | ✓ | — | — |
| Group | `NOT` | ✓ | — | — |

Status accepts integers from 100 through 599. The expression `http.status != 200`
requires equality and NOT. Exact equality and substring matching are distinct.

## Compatibility checks

The caller selects a target by passing an instance of the
[Engine protocol](src/queryloom/model.py) to `query.compile(engine)`.
Inspect `query.requirements - engine.supports` to see missing operations
without compiling. The compiler raises `UnsupportedOperation` before rendering
if any are missing. Diagnostics omit literal values. An empty query raises
`ValueError` on compilation.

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

CI checks Python 3.12 through 3.15. There is no publishing step.
