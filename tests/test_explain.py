import re

import pytest

from clearlab.analytes import ANALYTES
from clearlab.explain import TEXTS, explain

# Words that would amount to a diagnosis or treatment advice.
FORBIDDEN = re.compile(
    r"diagnos|you have|you may have|disease|disorder|cancer|diabet|anemi|anaemi|hypo|hyper|"
    r"infection|failure|treat|therap|medic|drug|supplement|pill|dose|prescri|"
    r"you should|should take|take |stop |start |avoid|eat more|eat less",
    re.IGNORECASE,
)


def test_every_analyte_has_texts():
    assert set(TEXTS) == set(ANALYTES)
    for t in TEXTS.values():
        assert set(t) == {"what", "low", "high"}


@pytest.mark.parametrize("key", sorted(ANALYTES))
@pytest.mark.parametrize("status", ["low", "high", "check"])
def test_explanations_are_short_plain_and_non_diagnostic(key, status):
    text = explain(key, status)
    assert text
    assert len(text) < 400
    assert not FORBIDDEN.search(text), FORBIDDEN.search(text)


@pytest.mark.parametrize("key", sorted(ANALYTES))
def test_direction_is_stated(key):
    assert "below" in explain(key, "low")
    assert "above" in explain(key, "high")


def test_ok_is_silent_and_check_asks_to_compare():
    assert explain("glucose", "ok") == ""
    assert "compare it with your printed report" in explain("glucose", "Check")


def test_unknown_status_raises():
    with pytest.raises(ValueError):
        explain("glucose", "critical")
