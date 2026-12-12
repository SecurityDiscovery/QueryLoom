import pickle
from copy import copy, deepcopy

import pytest

from queryloom import (
    Field,
    Fofa,
    Logic,
    Op,
    ProviderField,
    Query,
    ZoomEye,
    fofa,
    http,
    zoomeye,
)


@pytest.mark.parametrize("engine", [fofa, zoomeye])
def test_comparison_negation_preserves_original_operators(
    engine: Fofa | ZoomEye,
) -> None:
    exact = http.title.equals("Home")
    contains = http.title.contains("Admin")
    status = http.status == 200
    for expr in (exact, contains, status, exact & (contains | ~status)):
        assert Query(~~expr).compile(engine) == Query(expr).compile(engine)

    assert Query(~(~exact & contains)).compile(engine) == (
        '(title=="Home" || title!="Admin")'
    )


@pytest.mark.parametrize("engine", [fofa, zoomeye])
def test_large_query_requirements_and_compilation(engine: Fofa | ZoomEye) -> None:
    clause = http.title.equals("Home")
    query = Query().where(*([clause] * 1_500))
    assert query.requirements == {(Field.TITLE, Op.EQ), Logic.AND}

    term = 'title=="Home"'
    compiled = query.compile(engine)
    assert compiled == "(" * 1_499 + term + f" && {term})" * 1_499

    assert query.expression is not None
    term = 'title!="Home"'
    expected = "(" * 1_499 + term + f" || {term})" * 1_499
    assert Query(~query.expression).compile(engine) == expected

    restored = pickle.loads(pickle.dumps(compiled))
    assert restored == compiled
    assert engine.negate(restored) == expected
    assert engine.negate(deepcopy(compiled)) == expected


@pytest.mark.parametrize("exact_name", ["", "bad name", "bad\tname", "bad\0name"])
def test_provider_field_rejects_invalid_exact_name(exact_name: str) -> None:
    with pytest.raises(ValueError, match="exact_name"):
        ProviderField("category", str, exact_name=exact_name)


@pytest.mark.parametrize("engine", [fofa, zoomeye])
def test_compiled_comparison_query_copy_and_pickle(engine: Fofa | ZoomEye) -> None:
    expr = ~http.title.equals("Home") | http.title.contains("Admin")
    compiled = Query(expr).compile(engine)
    negated = Query(~expr).compile(engine)
    for clone in (copy(compiled), deepcopy(compiled)):
        assert clone == compiled
        assert engine.negate(clone) == negated
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        restored = pickle.loads(pickle.dumps(compiled, protocol=protocol))
        assert restored == compiled
        assert engine.negate(restored) == negated
