import pytest

from queryloom import (
    Query,
    UnsupportedOperation,
    censys,
    header,
    http,
    leakix,
    netlas,
    shodan,
    zoomeye,
)


def test_exact_title_requires_strict_by_default() -> None:
    query = Query().where(http.title.equals("Jenkins"))
    with pytest.raises(UnsupportedOperation):
        query.compile(shodan)
    assert query.compile(shodan, strict=False) == 'http.title:"Jenkins"'


def test_relaxed_mode_does_not_reject_existing_exact_matches() -> None:
    query = Query().where(http.title.equals("Jenkins"))
    assert query.compile(censys, strict=False) == (
        'host.services.endpoints.http.html_title="Jenkins"'
    )


def test_relaxed_mode_only_broadens_equal_to_contains() -> None:
    query = Query().where(http.title.starts_with("Jenkins"))
    with pytest.raises(UnsupportedOperation):
        query.compile(shodan, strict=False)


def test_header_value_and_presence() -> None:
    query = Query().where(
        header("X-App").contains("portal"),
        header("X-App").exists(),
    )
    assert query.compile(censys) == (
        '(host.services.endpoints.http.headers:(key="X-App" and value=~"portal") '
        'and host.services.endpoints.http.headers:(key="X-App" and value:*))'
    )
    assert query.compile(netlas) == (
        '(http.headers.x_app:"portal" AND http.headers.x_app:*)'
    )


def test_header_exact_quote() -> None:
    query = Query().where(header("X-App").equals('Admin "Console"'))
    assert query.compile(zoomeye, strict=False) == (
        'http.header.X-App=="Admin \\"Console\\""'
    )


def test_content_type_and_favicon_fields() -> None:
    content_type = Query().where(http.content_type.contains("application/json"))
    assert content_type.compile(censys) == (
        'host.services.endpoints.http.headers:(key="Content-Type" and '
        'value=~"application/json")'
    )
    assert content_type.compile(zoomeye) == (
        'http.header.content_type="application/json"'
    )
    assert content_type.compile(netlas) == (
        'http.headers.content_type:"application/json"'
    )

    favicon_md5 = Query().where(http.favicon.md5.equals("abc"))
    assert favicon_md5.compile(censys) == (
        'host.services.endpoints.http.favicons.hash_md5="abc"'
    )
    assert favicon_md5.compile(zoomeye) == 'iconhash=="abc"'
    with pytest.raises(UnsupportedOperation):
        favicon_md5.compile(netlas)


def test_leakix_custom_header_field() -> None:
    query = Query().where(header("X-App").contains("portal"))
    assert query.compile(leakix) == 'http.header.x-app:"portal"'


def test_unmapped_header_and_non_header_existence() -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(header("X-App").exists()).compile(shodan)
    assert Query().where(http.title.exists()).compile(censys) == (
        "host.services.endpoints.http.html_title:*"
    )
