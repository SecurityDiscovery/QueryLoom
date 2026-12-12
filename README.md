# QueryLoom

A typed Python expression library for provider-specific search queries.
SecurityDiscovery · Preview · Python 3.12+ · No runtime dependencies

Build an immutable expression once, inspect the operations it needs, and compile
it to a Shodan, Censys, LeakIX, or ZoomEye search string. QueryLoom only renders queries; it makes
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

## Compile one query to every engine

Keep the query as a provider-neutral expression and compile it for each engine:
the same conditions can target services with titles containing `Jenkins` and
HTTP status `200` without changing the request.

```python
from queryloom import Query, censys, http, leakix, shodan, zoomeye

query = Query().where(
    http.title.contains("Jenkins"),
    http.status == 200,
)

assert query.compile(shodan) == ('(http.title:"Jenkins" http.status:200)')
assert query.compile(censys) == (
    '(host.services.endpoints.http.html_title=~"Jenkins" '
    "and host.services.endpoints.http.status_code=200)"
)
assert query.compile(leakix) == ('(+(http.title:"Jenkins") +(http.status:200))')
assert query.compile(zoomeye) == ('(title="Jenkins" && http.header.status_code=200)')
```

The result differs only in each engine's field names, operators, and boolean
grouping. Use custom `ProviderField` mappings when a deployment needs
provider-native fields beyond the shared defaults.

## Provider adapters

Use the ready-made `shodan`, `censys`, `leakix`, and `zoomeye` instances, or
instantiate the `Shodan`, `Censys`, `LeakIX`, and `ZoomEye` classes yourself. The
Censys adapter emits Censys Query Language (CenQL) for the current Censys Platform. Its default
fields target host records; custom mappings can also target web-property or
certificate fields. The LeakIX adapter emits YQL using its documented global
fields.

Fields are typed descriptors rather than an enum allow-list. `Field.TITLE` and
`Field.STATUS` retain the familiar names, while `Field("service.port", int)`
can define any additional integer field. The `text()` and `integer()` helpers
turn those field names into expression factories.

## Compatibility matrix

A check mark means the adapter implements the operation. A dash means compiling
raises `UnsupportedOperation`; the compiler does not silently substitute an
approximate match.

| Expression | Operation | Core | Shodan | Censys | LeakIX | ZoomEye |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| `http.title` | `equals` | ✓ | — | ✓ | ✓ | ✓ |
| `http.title` | `contains` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `http.title` | `starts_with` | ✓ | — | ✓ | — | — |
| `http.status` | `equals` | ✓ | ✓ | ✓ | ✓ | ✓ |
| `http.status` | `>=` | ✓ | ✓ | ✓ | ✓ | — |
| `http.status` | `<` | ✓ | ✓ | ✓ | ✓ | — |
| `http.favicon.mmh3` | `equals` | ✓ | ✓ | — | — | ✓ |
| `http.favicon.mmh3` | `>=` | ✓ | ✓ | — | — | — |
| `http.favicon.mmh3` | `<` | ✓ | ✓ | — | — | — |
| Group | `AND` | ✓ | ✓ | ✓ | ✓ | ✓ |
| Group | `OR` | ✓ | ✓ | ✓ | ✓ | ✓ |
| Group | `NOT` | ✓ | ✓ | ✓ | ✓ | ✓ |

Status accepts integers from 100 through 599. The expression `http.status != 200`
requires equality and NOT. Exact equality and substring matching are distinct.

## Native mappings

Every logical field has one value type. The provider tables below map it to the
native field used to render a query; rows are omitted where an engine has no
mapping.

### Logical fields

| Logical field | Type |
| --- | --- |
| `http.title` | string |
| `http.status` | integer |
| `http.content_length` | integer |
| `http.body_hash.mmh3` | integer |
| `http.body_hash.md5` | string |
| `http.body_hash.sha256` | string |
| `http.server` | string |
| `service.product` | string |
| `network.hostname` | string |
| `tls.cert.subject` | string |
| `tls.cert.issuer` | string |
| `tls.jarm` | string |
| `http.favicon.mmh3` | integer |

### Shodan

| Logical field | Shodan field |
| --- | --- |
| `http.title` | `http.title` |
| `http.status` | `http.status` |
| `http.body_hash.mmh3` | `http.html_hash` |
| `service.product` | `product` |
| `network.hostname` | `hostname` |
| `tls.cert.subject` | `ssl.cert.subject` |
| `tls.cert.issuer` | `ssl.cert.issuer` |
| `tls.jarm` | `ssl.jarm` |
| `http.favicon.mmh3` | `http.favicon.hash` |

### Censys

| Logical field | Censys field |
| --- | --- |
| `http.title` | `host.services.endpoints.http.html_title` |
| `http.status` | `host.services.endpoints.http.status_code` |
| `http.content_length` | `host.services.endpoints.http.body_size` |
| `http.body_hash.sha256` | `host.services.endpoints.http.body_hash_sha256` |
| `http.server` | keyed `host.services.endpoints.http.headers` |
| `service.product` | `host.services.software.product` |
| `network.hostname` | `host.dns.names` |
| `tls.cert.subject` | `host.services.cert.parsed.subject_dn` |
| `tls.cert.issuer` | `host.services.cert.parsed.issuer_dn` |
| `tls.jarm` | `host.services.jarm.fingerprint` |

### LeakIX

| Logical field | LeakIX field |
| --- | --- |
| `http.title` | `http.title` |
| `http.status` | `http.status` |
| `http.content_length` | `http.length` |
| `http.server` | `http.header.server` |
| `service.product` | `service.software.name` |
| `network.hostname` | `host` |
| `tls.cert.subject` | `ssl.certificate.cn` |
| `tls.cert.issuer` | `ssl.certificate.issuer_name` |
| `tls.jarm` | `ssl.jarm` |

### ZoomEye

| Logical field | ZoomEye field |
| --- | --- |
| `http.title` | `title` |
| `http.status` | `http.header.status_code` |
| `http.body_hash.md5` | `http.body_hash` |
| `http.server` | `http.header.server` |
| `service.product` | `product` |
| `network.hostname` | `hostname` |
| `tls.cert.subject` | `ssl.cert.subject.cn` |
| `tls.cert.issuer` | `ssl.cert.issuer.cn` |
| `tls.jarm` | `ssl.jarm` |
| `http.favicon.mmh3` | `iconhash` |

### Native mapping notes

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
`http.html_hash`, Censys exposes a SHA-256 body digest, and ZoomEye exposes
`http.body_hash`, which its query reference documents as MD5. LeakIX documents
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

custom_shodan = Shodan(
    fields={
        "service.product": ProviderField("product", str),
        "service.port": ProviderField("port", int),
    }
)
custom_censys = Censys(
    fields={
        "service.product": ProviderField("host.services.software.product", str),
        "service.port": ProviderField("host.services.port", int),
    }
)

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

ZoomEye dorks use `=` for fuzzy (case-insensitive, word-segmented) matching.
Exact matching uses case-sensitive `==`. Groups use `&&` and `||`. It supports
`!=` rather than a standalone `!`, so QueryLoom expands negated groups with De
Morgan's laws to valid ZoomEye field negations. ZoomEye does not document
prefix or numeric-range search conditions, so those operations are rejected.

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

## Compatibility checks

The caller selects a target by passing an instance of the
[Engine protocol](src/queryloom/model.py) to `query.compile(engine)`.
Inspect `query.requirements - engine.supports` to see missing operations
without compiling. The compiler raises `UnsupportedOperation` before rendering
if any are missing. Diagnostics omit literal values. An empty query raises
`ValueError` on compilation.

## Community

Read the [contribution guide](CONTRIBUTING.md) and [code of conduct](CODE_OF_CONDUCT.md).
For suspected vulnerabilities, use the [private reporting instructions](SECURITY.md).

## License

Copyright © 2026 Security Discovery LLC.

QueryLoom is licensed under the [GNU General Public License, version 3 only](LICENSE)
(`GPL-3.0-only`). It comes without warranty. See the license for the full terms.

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
