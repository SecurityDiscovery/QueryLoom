from typing import Any

import pytest

from queryloom import (
    Censys,
    Condition,
    Field,
    Logic,
    Op,
    ProviderField,
    Query,
    Shodan,
    integer,
    text,
)
from queryloom.model import IntegerField, TextField

from .reference_engines import sqlite


def test_typed_field_identity() -> None:
    assert Field("http.title", str) == Field.TITLE
    assert Field("http.status", int) == Field.STATUS
    assert str(Field.FAVICON_MMH3) == "http.favicon.mmh3"
    assert text("service.product").contains("nginx").field.value_type is str
    assert integer("service.port").equals(8080).field.value_type is int


def test_equivalent_builtin_descriptors() -> None:
    reconstructed = Query().where(text("http.title").equals("Home"))
    builtin = Query().where(Condition(Field.TITLE, Op.EQ, "Home"))
    assert reconstructed.requirements == builtin.requirements
    assert reconstructed.compile(sqlite).where == builtin.compile(sqlite).where


@pytest.mark.parametrize("name", ["", "two words", "line\nbreak", "bad\0name"])
def test_invalid_field_names(name: str) -> None:
    with pytest.raises(ValueError, match="Field names"):
        Field(name, str)
    with pytest.raises(ValueError, match="Provider field names"):
        ProviderField(name, str)


def test_invalid_field_key() -> None:
    with pytest.raises(ValueError, match="keys"):
        Field("custom.field", str, key="bad\0key")


@pytest.mark.parametrize("value_type", [str, int])
def test_provider_field_types(value_type: type[str] | type[int]) -> None:
    assert ProviderField("custom.field", value_type).value_type is value_type


@pytest.mark.parametrize("value_type", [float, bool, None, "str"])
def test_invalid_field_types(value_type: Any) -> None:
    with pytest.raises(TypeError, match="value_type"):
        Field("custom.field", value_type)
    with pytest.raises(TypeError, match="value_type"):
        ProviderField("custom.field", value_type)


def test_factory_type_checks() -> None:
    with pytest.raises(TypeError, match="string Field"):
        TextField(Field.STATUS)
    with pytest.raises(TypeError, match="integer Field"):
        IntegerField(Field.TITLE)


@pytest.mark.parametrize("bad", [True, "8080", 80.0, None])
def test_custom_integer_values(bad: Any) -> None:
    with pytest.raises(ValueError, match="integer"):
        integer("service.port").equals(bad)


@pytest.mark.parametrize("bad", [42, True, None])
def test_custom_text_values(bad: Any) -> None:
    with pytest.raises(ValueError, match="text"):
        text("service.product").equals(bad)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (integer("service.port") == 8080, "custom_port:8080"),
        (integer("service.port") >= 1024, "custom_port:>1023"),
        (integer("service.port") < 1024, "custom_port:<1024"),
        (text("service.product").contains("nginx"), 'custom_product:"nginx"'),
    ],
)
def test_custom_shodan_mapping(expr: Condition, expected: str) -> None:
    engine = Shodan(
        fields={
            "service.port": ProviderField("custom_port", int),
            "service.product": ProviderField("custom_product", str),
        }
    )
    assert Query().where(expr).compile(engine) == expected


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (integer("service.port") == 8080, "custom_port=8080"),
        (integer("service.port") >= 1024, 'custom_port>="1024"'),
        (integer("service.port") < 1024, 'custom_port<"1024"'),
        (text("service.product").equals("nginx"), 'custom_product="nginx"'),
        (
            text("service.product").contains("nginx"),
            'custom_product=~"nginx"',
        ),
        (text("service.product").starts_with("nginx"), 'custom_product=~"^nginx"'),
    ],
)
def test_custom_censys_mapping(expr: Condition, expected: str) -> None:
    engine = Censys(
        fields={
            "service.port": ProviderField("custom_port", int),
            "service.product": ProviderField("custom_product", str),
        }
    )
    assert Query().where(expr).compile(engine) == expected


def test_custom_fields_in_shared_query() -> None:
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
    assert query.requirements == {
        (Field("service.product", str), Op.CONTAINS),
        (Field("service.port", int), Op.EQ),
        Logic.AND,
    }
