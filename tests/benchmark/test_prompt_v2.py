"""The working examples and field table must agree with the 1.2 reader."""

import pytest

from benchmark.paths import ensure_cliff_format
from benchmark.prompts import cliff_prompt_v2 as prompts
from benchmark.prompts.cliff_rules import SCOPES


@pytest.mark.parametrize("scope", ["header", "group", "entry"])
def test_fields_by_scope(scope):
    ensure_cliff_format()
    from cliff_format import revision

    assert SCOPES[scope].split() == getattr(revision, scope.upper())
    assert SCOPES[scope] in prompts.CLIFF_FACTS


def test_embedded_example_is_valid():
    ensure_cliff_format()
    import cliff_format as cf

    doc = cf.parse(prompts.EXAMPLES)
    assert doc.spec_version == "1.2"
    assert cf.serialize(doc) == prompts.EXAMPLES
    assert {doc.resolve(g, e)["format"] for g, e in doc.entries()} == {"plain", "mf1", "mf2"}
