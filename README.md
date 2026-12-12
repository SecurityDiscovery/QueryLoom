# QueryLoom

A typed Python expression library for provider-specific search queries.
SecurityDiscovery · Private preview · Python 3.12+ · No runtime dependencies

Build an immutable expression once, inspect the operations it needs, and compile
it to a Shodan, Censys, or LeakIX search string. QueryLoom only renders queries; it makes
no network requests.

```python
from queryloom import Field, Logic, Op, Query, censys, http

query = Query().where(
    http.title.equals("My exact title"),
    http.status == 200,
)

assert query.requirements == {
    (Field.TITLE, Op.EQ),
    (Field.STATUS, Op.EQ),
    Logic.AND,
}
assert query.compile(censys) == (
    '(host.services.endpoints.http.html_title="My exact title" '
    "and host.services.endpoints.http.status_code=200)"
)
```

Each call to `where()` creates a new query. Commas combine conditions with AND.
Use `&`, `|` and `~` for grouping, with parentheses around comparisons.
Python's `and`, `or` and `not` raise a type error on expressions.

## Provider adapters

Use the ready-made `shodan`, `censys`, and `leakix` instances, or instantiate
the `Shodan`, `Censys`, and `LeakIX` classes yourself. The Censys adapter emits
Censys Query Language (CenQL) for the current Censys Platform. Its default
fields target host records; custom mappings can also target web-property or
certificate fields. The LeakIX adapter emits YQL using its documented global
fields.

Fields are typed descriptors rather than an enum allow-list. `Field.TITLE` and
`Field.STATUS` retain the familiar names, while `Field("service.port", int)`
can define any additional integer field. The `text()` and `integer()` helpers
turn those field names into expression factories.

The native mappings are:

| Engine | Logical field | Type | Engine field |
| --- | --- | --- | --- |
| Shodan | `http.title` | string | `http.title` |
| Shodan | `http.status` | integer | `http.status` |
| Shodan | `http.content_length` | integer | — |
| Shodan | `http.body_hash.mmh3` | integer | `http.html_hash` |
| Shodan | `http.body_hash.sha256` | string | — |
| Shodan | `http.server` | string | — |
| Shodan | `service.product` | string | `product` |
| Shodan | `network.hostname` | string | `hostname` |
| Shodan | `tls.cert.subject` | string | `ssl.cert.subject` |
| Shodan | `tls.cert.issuer` | string | `ssl.cert.issuer` |
| Shodan | `tls.jarm` | string | `ssl.jarm` |
| Shodan | `http.favicon.mmh3` | integer | `http.favicon.hash` |
| Censys | `http.title` | string | `host.services.endpoints.http.html_title` |
| Censys | `http.status` | integer | `host.services.endpoints.http.status_code` |
| Censys | `http.content_length` | integer | `host.services.endpoints.http.body_size` |
| Censys | `http.body_hash.mmh3` | integer | — |
| Censys | `http.body_hash.sha256` | string | `host.services.endpoints.http.body_hash_sha256` |
| Censys | `http.server` | string | keyed `host.services.endpoints.http.headers` |
| Censys | `service.product` | string | `host.services.software.product` |
| Censys | `network.hostname` | string | `host.dns.names` |
| Censys | `tls.cert.subject` | string | `host.services.cert.parsed.subject_dn` |
| Censys | `tls.cert.issuer` | string | `host.services.cert.parsed.issuer_dn` |
| Censys | `tls.jarm` | string | `host.services.jarm.fingerprint` |
| Censys | `http.favicon.mmh3` | integer | — |
| LeakIX | `http.title` | string | `http.title` |
| LeakIX | `http.status` | integer | `http.status` |
| LeakIX | `http.content_length` | integer | `http.length` |
| LeakIX | `http.body_hash.mmh3` | integer | — |
| LeakIX | `http.body_hash.sha256` | string | — |
| LeakIX | `http.server` | string | `http.header.server` |
| LeakIX | `service.product` | string | `service.software.name` |
| LeakIX | `network.hostname` | string | `host` |
| LeakIX | `tls.cert.subject` | string | `ssl.certificate.cn` |
| LeakIX | `tls.cert.issuer` | string | `ssl.certificate.issuer_name` |
| LeakIX | `tls.jarm` | string | `ssl.jarm` |
| LeakIX | `http.favicon.mmh3` | integer | — |

Censys Platform documents MD5 and SHA-256 favicon hashes, not a
Shodan-compatible MMH3 field. Censys therefore rejects `http.favicon.mmh3`
rather than incorrectly treating an MD5 or SHA-256 value as MMH3. Shodan still
supports it directly:

```python
from queryloom import Query, http, shodan

query = Query().where(http.favicon.mmh3 == -247388890)
assert query.compile(shodan) == "http.favicon.hash:-247388890"
```

For Censys Platform favicon searches, define a custom typed field and map it to
`host.services.endpoints.http.favicons.hash_md5` or
`host.services.endpoints.http.favicons.hash_sha256` as appropriate.

Body hashes are algorithm-specific for the same reason: Shodan exposes
`http.html_hash`, while Censys exposes a SHA-256 body digest. LeakIX documents
no body-hash field. Censys `http.content_length` maps to body size rather than
a `Content-Length` header value. For `http.server`, Censys renders the keyed
nested `host.services.endpoints.http.headers` condition so only the `Server`
header is matched.

### Custom fields

Pass additional `ProviderField` mappings when constructing an adapter. A native
field's type must match the logical expression's type; adapters never silently
convert integer and string representations. Custom mappings augment the defaults,
and a mapping with the same logical name can override a default. For keyed native
objects, set `key`, as in
`ProviderField("host.services.endpoints.http.headers", str, key="Server")`.

```python
from queryloom import Censys, ProviderField, Query, Shodan, integer, text

product = text("service.product")
port = integer("service.port")
query = Query().where(product.contains("nginx"), port == 8080)

custom_shodan = Shodan(fields={
    "service.product": ProviderField("product", str),
    "service.port": ProviderField("port", int),
})
custom_censys = Censys(fields={
    "service.product": ProviderField("host.services.software.product", str),
    "service.port": ProviderField("host.services.port", int),
})

assert query.compile(custom_shodan) == '(product:"nginx" port:8080)'
assert query.compile(custom_censys) == (
    '(host.services.software.product=~"nginx" and host.services.port=8080)'
)
```

Quoted literals have their quotes and backslashes escaped. Censys substring and
prefix matches use CenQL's `=~` operator with safely double-escaped regular
expressions. CenQL regex matches are unanchored by default; prefix matching adds
`^` at the start. Integer range bounds are quoted as required by CenQL.

Shodan title filters support text containment but cannot preserve exact-title or
prefix matching, so those operations are rejected. Native keyword-like fields
such as product, hostname, TLS identifiers, and JARM support exact equality.
`ProviderField.text_ops` records both kinds of native matching behavior for
custom fields and is validated against the adapter's syntax. Shodan `>=` ranges
use an exclusive lower bound: for example, `http.status >= 400` becomes
`http.status:>399`. Shodan's `OR` operator requires a Corporate or Enterprise
plan, as documented by Shodan.

LeakIX `:=` conditions provide precise text equality, while a quoted field value
uses its native text matching. Added `+` groups are required for AND, optional
groups represent OR, and `-` groups represent NOT. Integer `>=` again uses an
exclusive lower bound. LeakIX currently documents no favicon field, and the
adapter does not claim whole-title prefix matching.

```python
from queryloom import Query, http, leakix

query = Query().where(http.title.contains("Home"), http.status >= 400)
assert query.compile(leakix) == '(+(http.title:"Home") +(http.status:>399))'
```

## Support matrix

A check mark means the adapter implements the operation. A dash means compiling
raises `UnsupportedOperation`; the compiler does not silently substitute an
approximate match.

| Expression | Operation | Core | Shodan | Censys | LeakIX |
| --- | --- | :---: | :---: | :---: | :---: |
| `http.title` | `equals` | ✓ | — | ✓ | ✓ |
| `http.title` | `contains` | ✓ | ✓ | ✓ | ✓ |
| `http.title` | `starts_with` | ✓ | — | ✓ | — |
| `http.status` | `equals` | ✓ | ✓ | ✓ | ✓ |
| `http.status` | `>=` | ✓ | ✓ | ✓ | ✓ |
| `http.status` | `<` | ✓ | ✓ | ✓ | ✓ |
| `http.favicon.mmh3` | `equals` | ✓ | ✓ | — | — |
| `http.favicon.mmh3` | `>=` | ✓ | ✓ | — | — |
| `http.favicon.mmh3` | `<` | ✓ | ✓ | — | — |
| Group | `AND` | ✓ | ✓ | ✓ | ✓ |
| Group | `OR` | ✓ | ✓ | ✓ | ✓ |
| Group | `NOT` | ✓ | ✓ | ✓ | ✓ |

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
