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
    Scope,
    Scoped,
    UnsupportedOperation,
    censys,
    endpoint,
    fofa,
    header,
    http,
    leakix,
    netlas,
    network,
    service,
    shodan,
    tls,
    within,
    zoomeye,
)

from .reference_engines import Memory


def test_scoped_kafka_tls_predicates_match_one_service() -> None:
    query = Query().where(
        within("service", service.protocol.equals("KAFKA"), tls.present.exists())
    )
    assert (
        query.compile(censys)
        == 'host.services:(protocol="KAFKA" and tls.version_selected:*)'
    )
    assert query.requirements == {
        Scope.SERVICE,
        (Field.PROTOCOL, Op.EQ),
        (Field.TLS_PRESENT, Op.EXISTS),
        # Multiple arguments to within() mean AND.
        Logic.AND,
    }
    plain = Query().where(
        within(Scope.SERVICE, service.protocol.equals("KAFKA"), ~tls.present.exists())
    )
    assert (
        plain.compile(censys)
        == 'host.services:(protocol="KAFKA" and not (tls.version_selected:*))'
    )


def test_nested_service_and_endpoint_scopes_preserve_object_boundaries() -> None:
    expr = within(
        "service",
        service.port == 443,
        within("endpoint", http.title.matches("Dashboard"), http.status == 200),
    )
    assert Query().where(expr).compile(censys) == (
        'host.services:(port=443 and endpoints:(http.html_title:"Dashboard" and http.status_code=200))'
    )


def test_header_key_and_value_are_bound_within_the_same_endpoint() -> None:
    query = Query().where(
        within("endpoint", header("X-App").matches("portal"), http.status == 200)
    )
    assert query.compile(censys) == (
        'host.services.endpoints:(http.headers:(key="X-App" and value:"portal") and http.status_code=200)'
    )


def test_host_and_web_profiles_have_distinct_endpoint_and_asset_mappings() -> None:
    web = Censys(profile="web")
    query = Query().where(
        within("endpoint", http.title.matches("Home"), http.status == 200)
    )
    assert (
        query.compile(censys)
        == 'host.services.endpoints:(http.html_title:"Home" and http.status_code=200)'
    )
    assert (
        query.compile(web)
        == 'web.endpoints:(http.html_title:"Home" and http.status_code=200)'
    )
    assert (
        Query()
        .where(service.port == 8443, network.hostname.equals("app.example"))
        .compile(web)
        == '(web.port=8443 and web.hostname="app.example")'
    )
    assert (
        Query().where(tls.present.exists()).compile(web) == "web.tls.version_selected:*"
    )
    assert (
        Query().where(within("endpoint", endpoint.type.equals("HTTP"))).compile(web)
        == 'web.endpoints:(endpoint_type="HTTP")'
    )
    assert (
        Query().where(http.body.matches("API")).compile(web)
        == 'web.endpoints.http.body:"API"'
    )


def test_tokenized_match_is_distinct_from_literal_match_and_escaped() -> None:
    value = 'Admin "Console" \\ East'
    assert (
        Query().where(http.title.matches(value)).compile(censys)
        == 'host.services.endpoints.http.html_title:"Admin \\"Console\\" \\\\ East"'
    )
    assert (
        Query().where(http.title.equals("Admin")).compile(censys).endswith('="Admin"')
    )
    assert (
        Query()
        .where(http.title.contains("Admin"))
        .compile(censys)
        .endswith('=~"Admin"')
    )
    assert (
        Query()
        .where(http.title.matches("Admin"))
        .compile(censys, strict=False)
        .endswith(':"Admin"')
    )


def test_country_and_body_are_built_in_host_fields() -> None:
    assert (
        Query().where(~network.country.equals("China")).compile(censys)
        == 'not (host.location.country="China")'
    )
    assert (
        Query().where(http.body.matches("error")).compile(censys)
        == 'host.services.endpoints.http.body:"error"'
    )
    assert (
        Query().where(service.port >= 1024).compile(censys)
        == 'host.services.port>="1024"'
    )


@pytest.mark.parametrize("engine", [shodan, leakix, netlas, zoomeye, fofa])
def test_other_providers_reject_scopes_and_tokenized_match(engine: Any) -> None:
    with pytest.raises(UnsupportedOperation, match="endpoint"):
        Query().where(within("endpoint", http.title.contains("Home"))).compile(engine)
    with pytest.raises(UnsupportedOperation, match="matches"):
        Query().where(http.title.matches("Home")).compile(engine)


@pytest.mark.parametrize(
    "expr",
    [
        within("endpoint", network.country.equals("China")),
        within("service", network.hostname.equals("app.example")),
        within("endpoint", service.port == 443),
        within("endpoint", within("service", service.protocol.equals("HTTP"))),
        within("service", within("service", service.protocol.equals("HTTP"))),
    ],
)
def test_fields_and_scopes_cannot_escape_the_selected_nested_object(expr: Any) -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(expr).compile(censys)


def test_web_profile_rejects_host_only_scope_and_country_instead_of_guessing() -> None:
    web = Censys(profile="web")
    with pytest.raises(UnsupportedOperation, match="service"):
        Query().where(within("service", service.protocol.equals("HTTP"))).compile(web)
    with pytest.raises(UnsupportedOperation, match=r"network\.country"):
        Query().where(network.country.equals("China")).compile(web)


def test_web_endpoint_type_is_distinct_from_host_service_protocol() -> None:
    web = Censys(profile="web")
    protocol = Query().where(service.protocol.equals("HTTP"))
    assert protocol.compile(censys) == 'host.services.protocol="HTTP"'
    assert protocol.requirements - web.supports == {(Field.PROTOCOL, Op.EQ)}
    with pytest.raises(UnsupportedOperation, match=r"service\.protocol"):
        protocol.compile(web)


def test_flat_capabilities_do_not_validate_scope_placement() -> None:
    query = Query().where(within("endpoint", network.country.equals("United States")))
    assert not query.requirements - censys.supports
    with pytest.raises(UnsupportedOperation, match=r"network\.country is outside"):
        query.compile(censys)


def test_exists_only_tls_does_not_claim_to_be_a_text_or_boolean_value() -> None:
    with pytest.raises(UnsupportedOperation):
        Query().where(tls.present.equals("true")).compile(censys)
    with pytest.raises(UnsupportedOperation):
        Query().where(tls.present.contains("TLS")).compile(censys, strict=False)


def test_custom_mapping_is_relativized_structurally_not_by_replacing_literals() -> None:
    engine = Censys(
        fields={
            "http.title": ProviderField(
                "host.services.endpoints.http.custom_title", str
            )
        }
    )
    query = Query().where(
        within(
            "endpoint", http.title.matches("host.services.endpoints.should-not-change")
        )
    )
    assert (
        query.compile(engine)
        == 'host.services.endpoints:(http.custom_title:"host.services.endpoints.should-not-change")'
    )
    assert (
        Query().where(http.title.matches("Home")).compile(engine)
        == 'host.services.endpoints.http.custom_title:"Home"'
    )
    assert (
        Query().where(http.title.matches("Home")).compile(censys)
        == 'host.services.endpoints.http.html_title:"Home"'
    )


def test_scoped_custom_mapping_outside_the_context_is_rejected() -> None:
    engine = Censys(fields={"http.title": ProviderField("host.location.city", str)})
    with pytest.raises(UnsupportedOperation, match="outside"):
        Query().where(within("endpoint", http.title.equals("Home"))).compile(engine)


def test_custom_exact_mapping_is_validated_against_scope() -> None:
    engine = Censys(
        fields={
            "http.title": ProviderField(
                "host.services.endpoints.http.title",
                str,
                exact_name="host.location.city",
            )
        }
    )
    with pytest.raises(UnsupportedOperation, match="exact field"):
        Query().where(within("endpoint", http.title.equals("Home"))).compile(engine)
    valid = Censys(
        fields={
            "http.title": ProviderField(
                "host.services.endpoints.http.title",
                str,
                exact_name="host.services.endpoints.http.exact_title",
            )
        }
    )
    assert (
        Query().where(within("endpoint", http.title.equals("Home"))).compile(valid)
        == 'host.services.endpoints:(http.title="Home")'
    )


def test_profile_and_scope_validation() -> None:
    invalid: Any = "certificate"
    with pytest.raises(ValueError, match="profile"):
        Censys(profile=invalid)
    with pytest.raises(ValueError, match=r"scope|not a valid Scope"):
        within("invalid scope", http.title.equals("Home"))
    with pytest.raises(TypeError, match="Scope"):
        Scoped(invalid, http.title.equals("Home"))
    bad: Any = False
    with pytest.raises(TypeError, match="expression"):
        within("endpoint", bad)
    with pytest.raises(TypeError, match="expression"):
        within("endpoint", http.title.equals("Home"), bad)


def test_scope_capability_requires_an_actual_scope_compiler() -> None:
    class Incomplete(Memory):
        supports = Memory.supports | frozenset({Scope.ENDPOINT})

    with pytest.raises(UnsupportedOperation, match="scopes"):
        Query().where(within("endpoint", http.title.equals("Home"))).compile(
            Incomplete()
        )


def test_scoped_compilation_preserves_custom_adapter_behavior() -> None:
    class CaseFolded(Censys):
        def _text_match(self, target: str, expr: Condition) -> str:
            if expr.op is Op.MATCH:
                return f'{target}:"custom"'
            return super()._text_match(target, expr)

    adapter = CaseFolded()
    assert (
        Query().where(within("endpoint", http.title.matches("Home"))).compile(adapter)
        == 'host.services.endpoints:(http.html_title:"custom")'
    )
    assert Query().where(service.port == 80).compile(adapter) == "host.services.port=80"
