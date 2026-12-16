<p align="center">
  <img src="assets/queryloom-banner.webp" alt="A dark metal loom turning one glowing thread into four colored strands" width="100%">
</p>

<h1 align="center">QueryLoom</h1>

<p align="center">
  <strong>One Python expression. Six search dialects.</strong>
  <br>
  A preview library for compiling typed queries for Shodan, Censys, LeakIX, ZoomEye, FOFA, and Netlas.
</p>

<p align="center">
  <a href="#quick-start"><img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat&amp;logo=python&amp;logoColor=white" alt="Python 3.12 or newer"></a>
  <a href="tests"><img src="https://img.shields.io/badge/test_coverage-100%25-238636?style=flat&amp;logo=pytest&amp;logoColor=white" alt="Measured test coverage: 100%"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/runtime_dependencies-0-087F8C?style=flat" alt="Zero runtime dependencies"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--only-7356A8?style=flat" alt="License: GPL-3.0-only"></a>
  <img src="https://img.shields.io/badge/vibe%20coded-with%20AI-8250DF?style=flat" alt="Vibe coded with AI">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#compatibility-matrix">Compatibility</a> ·
  <a href="#native-mappings">Field mappings</a> ·
  <a href="#custom-fields">Custom fields</a> ·
  <a href="#development">Development</a>
</p>

---

Build an immutable expression once, inspect the operations it needs, and render
it in the syntax of your chosen provider. Compilation runs locally and makes
no network requests.

## Quick start

QueryLoom requires Python 3.12 or newer. After the first PyPI release, install it
in your Python environment and open a Python session.

```sh
python -m pip install queryloom
python
```

With a local checkout, use `uv sync --locked` and `uv run --locked python`.

Compile the same title and status filters for all six providers.

```python
from queryloom import Query, censys, fofa, http, leakix, netlas, shodan, zoomeye

query = Query().where(
    http.title.contains("Documentation"),
    http.status == 200,
)

for name, engine in (
    ("Shodan", shodan),
    ("Censys", censys),
    ("LeakIX", leakix),
    ("ZoomEye", zoomeye),
    ("FOFA", fofa),
    ("Netlas", netlas),
):
    print(f"{name}: {query.compile(engine)}")
```

```text
Shodan: (http.title:"Documentation" http.status:200)
Censys: (host.services.endpoints.http.html_title=~"Documentation" and host.services.endpoints.http.status_code=200)
LeakIX: (+(http.title:"Documentation") +(http.status:200))
ZoomEye: (title="Documentation" && http.header.status_code=200)
FOFA: (title="Documentation" && status_code=200)
Netlas: (http.title:"Documentation" AND http.status_code:200)
```

Each call to `where()` creates a new query. Commas combine conditions with AND.
Use `&`, `|`, and `~` for AND, OR, and NOT, with parentheses around comparisons.
Python's `and`, `or`, and `not` raise `TypeError` on expressions.

### Check provider support

Use `query.requirements - engine.supports` as a preliminary check for missing
field, operator, and scope capabilities. For example, an exact HTTP title
match requires an operation that Shodan's title filter cannot express.

```python
from queryloom import Field, Op, Query, http, shodan

exact_title = Query().where(http.title.equals("Documentation"))
assert exact_title.requirements - shodan.supports == {(Field.TITLE, Op.EQ)}
```

The capability check sees each field and scope independently. An empty
result can still leave an invalid combination, such as a host country filter
inside an endpoint scope. Call `query.compile(engine)` to validate scope
placement.

## Provider adapters

Use the ready-made `shodan`, `censys`, `leakix`, `zoomeye`, `fofa`, and `netlas`
instances, or instantiate the `Shodan`, `Censys`, `LeakIX`, `ZoomEye`, `Fofa`, and
`Netlas` classes yourself. The Censys adapter emits Censys Query Language (CenQL)
for the current Censys Platform. Its default profile targets host records
and supports `service.protocol`. Use `Censys(profile="web")` for web
properties and `endpoint.type` for their endpoint classification. Custom
mappings can also target certificate fields. The LeakIX adapter emits YQL
using its documented global fields.

Fields are typed descriptors rather than an enum allow-list. `Field.TITLE` and
`Field.STATUS` retain the familiar names, while `Field("service.port", int)`
can define any additional integer field. The `text()` and `integer()` helpers
turn those field names into expression factories.

## Compatibility matrix

A check mark indicates support. A dash means compilation raises
`UnsupportedOperation`.

| Expression | Operation | Core | Shodan | Censys | LeakIX | ZoomEye | FOFA | Netlas |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `http.title` | `equals` | ✓ | — | ✓ | ✓ | ✓ | ✓ | ✓ |
| `http.title` | `contains` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `http.title` | `starts_with` | ✓ | — | ✓ | — | — | — | — |
| `http.status` | `equals` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `http.status` | `>=` | ✓ | ✓ | ✓ | ✓ | — | — | ✓ |
| `http.status` | `<` | ✓ | ✓ | ✓ | ✓ | — | — | ✓ |
| `http.favicon.mmh3` | `equals` | ✓ | ✓ | — | — | ✓ | ✓ | — |
| `http.favicon.mmh3` | `>=` | ✓ | ✓ | — | — | — | — | — |
| `http.favicon.mmh3` | `<` | ✓ | ✓ | — | — | — | — | — |
| Group | `AND` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Group | `OR` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Group | `NOT` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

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
| `http.content_type` | string |
| `http.url` | string |
| `http.free_text` | string |
| `http.body_hash.mmh3` | integer |
| `http.body_hash.md5` | string |
| `http.body_hash.sha256` | string |
| `http.server` | string |
| `service.product` | string |
| `service.technology` | string |
| `network.hostname` | string |
| `tls.cert.subject` | string |
| `tls.cert.issuer` | string |
| `tls.jarm` | string |
| `http.favicon.mmh3` | integer |
| `http.favicon.md5` | string |
| `http.favicon.sha256` | string |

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
| `http.content_type` | keyed `host.services.endpoints.http.headers` (`Content-Type`) |
| `http.favicon.md5` | `host.services.endpoints.http.favicons.hash_md5` |
| `http.favicon.sha256` | `host.services.endpoints.http.favicons.hash_sha256` |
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
| `http.content_type` | `http.header.content_type` |
| `http.favicon.md5` | `iconhash` |
| `http.server` | `http.header.server` |
| `service.product` | `product` |
| `network.hostname` | `hostname` |
| `tls.cert.subject` | `ssl.cert.subject.cn` |
| `tls.cert.issuer` | `ssl.cert.issuer.cn` |
| `tls.jarm` | `ssl.jarm` |
| `http.favicon.mmh3` | `iconhash` |

### FOFA

| Logical field | FOFA field |
| --- | --- |
| `http.title` | `title` |
| `http.status` | `status_code` |
| `http.server` | `server` |
| `service.product` | `app` |
| `network.hostname` | `host` |
| `tls.cert.subject` | `cert.subject` |
| `tls.cert.issuer` | `cert.issuer` |
| `tls.jarm` | `jarm` |
| `http.favicon.mmh3` | `icon_hash` |

### Netlas

| Logical field | Netlas field |
| --- | --- |
| `http.title` | `http.title` |
| `http.status` | `http.status_code` |
| `http.content_length` | `http.content_length` |
| `http.content_type` | `http.headers.content_type` |
| `http.favicon.sha256` | `http.favicon.hash_sha256` |
| `http.url` | `uri` |
| `http.body_hash.sha256` | `http.body_sha256` |
| `http.server` | `http.headers.server` |
| `service.product` | `tag.name` |
| `network.hostname` | `host` |
| `tls.cert.subject` | `certificate.subject_dn` |
| `tls.cert.issuer` | `certificate.issuer_dn` |
| `tls.jarm` | `jarm` |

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
`http.html_hash`, Censys and Netlas expose SHA-256 body digests, and ZoomEye
exposes MD5 as `http.body_hash`. FOFA and LeakIX do not document a body-hash
field. Censys `http.content_length` maps to body size rather than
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

`Query.compile` defaults to `strict=True`, so a condition must preserve its
semantics. Pass `query.compile(engine, strict=False)` when a broadened result is
acceptable: only exact text matches are then rewritten to containment. Prefix
and range conditions are never broadened automatically. Header matching uses
`header("X-App").contains(...)` and `header("X-App").exists()` where a provider
exposes keyed headers.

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

FOFA dorks use `=` for fuzzy matching and `==` for exact matching. FOFA exposes
no documented prefix or numeric-range search conditions, so those operations are
rejected. Netlas follows Lucene-style text and keyword fields: exact text
matches target its `.keyword` field where available, while quoted text fields
perform its native tokenized matching. Netlas supports numeric ranges directly.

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
The compiler raises `UnsupportedOperation` before rendering
if the engine lacks any required operations. Diagnostics omit literal values. An empty query raises
`ValueError` on compilation.

## Development

```sh
git clone git@github.com:SecurityDiscovery/QueryLoom.git
cd QueryLoom
uv sync --locked
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest
uv build
```

CI checks Python 3.12 through 3.15. To publish to PyPI, create and publish a
GitHub release with a tag such as `v0.1.1`. The workflow uses the tag to set
the package version in the wheel and source distribution.

## Community

Read the [contribution guide](CONTRIBUTING.md) and [code of conduct](CODE_OF_CONDUCT.md).
For suspected vulnerabilities, use the [private reporting instructions](SECURITY.md).

## License

Copyright © 2026 Security Discovery LLC.

QueryLoom is licensed under the [GNU General Public License, version 3 only](LICENSE)
(`GPL-3.0-only`). It comes without warranty. See the license for the full terms.
