"""Render expressions in provider-specific search query languages."""

import re
from typing import Never

from queryloom.model import (
    Capabilities,
    Condition,
    Field,
    Logic,
    Op,
    UnsupportedOperation,
)


def _quote(value: str) -> str:
    """Quote a literal for either provider's double-quoted string syntax."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _regex_literal(value: str) -> str:
    """Escape a literal inside Censys' slash-delimited regular expressions."""
    return re.escape(value).replace("/", "\\/")


def _unsupported(engine: str, expr: Condition) -> Never:
    raise UnsupportedOperation(f"{engine} does not support {expr.field} {expr.op}")


class Shodan:
    """Compile expressions to Shodan search filters.

    Shodan title filters perform text searches, not exact whole-value or prefix
    comparisons. Numeric ranges use Shodan's exclusive comparison syntax.
    """

    name = "Shodan"
    supports: Capabilities = frozenset(
        {
            *Logic,
            (Field.TITLE, Op.CONTAINS),
            (Field.STATUS, Op.EQ),
            (Field.STATUS, Op.GE),
            (Field.STATUS, Op.LT),
        }
    )

    def condition(self, expr: Condition) -> str:
        if expr.field is Field.TITLE and expr.op is Op.CONTAINS:
            assert isinstance(expr.value, str)
            return f"http.title:{_quote(expr.value)}"
        if expr.field is Field.STATUS:
            assert type(expr.value) is int
            if expr.op is Op.EQ:
                return f"http.status:{expr.value}"
            if expr.op is Op.GE:
                return f"http.status:>{expr.value - 1}"
            if expr.op is Op.LT:
                return f"http.status:<{expr.value}"
        _unsupported(self.name, expr)

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        if require_all:
            return f"({left} {right})"
        return f"({left} OR {right})"

    def negate(self, child: str) -> str:
        return f"-({child})"


class Censys:
    """Compile expressions to Censys Search Language (legacy hosts schema)."""

    name = "Censys"
    supports: Capabilities = frozenset(
        {
            *Logic,
            (Field.TITLE, Op.EQ),
            (Field.TITLE, Op.CONTAINS),
            (Field.TITLE, Op.PREFIX),
            (Field.STATUS, Op.EQ),
            (Field.STATUS, Op.GE),
            (Field.STATUS, Op.LT),
        }
    )
    _title = "services.http.response.html_title"
    _status = "services.http.response.status_code"

    def condition(self, expr: Condition) -> str:
        if expr.field is Field.TITLE:
            assert isinstance(expr.value, str)
            if expr.op is Op.EQ:
                return f"{self._title}={_quote(expr.value)}"
            if expr.op is Op.CONTAINS:
                value = _regex_literal(expr.value)
                return f"{self._title}:/.*{value}.*/"
            if expr.op is Op.PREFIX:
                value = _regex_literal(expr.value)
                return f"{self._title}:/{value}.*/"
        elif expr.field is Field.STATUS:
            assert type(expr.value) is int
            if expr.op is Op.EQ:
                return f"{self._status}:{expr.value}"
            if expr.op is Op.GE:
                return f"{self._status}>={expr.value}"
            if expr.op is Op.LT:
                return f"{self._status}<{expr.value}"
        _unsupported(self.name, expr)

    def combine(self, left: str, right: str, *, require_all: bool) -> str:
        op = "and" if require_all else "or"
        return f"({left} {op} {right})"

    def negate(self, child: str) -> str:
        return f"not ({child})"


shodan = Shodan()
censys = Censys()
