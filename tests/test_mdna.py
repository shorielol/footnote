"""The model may only point at the filing's own words. Anything else is thrown away."""

import json

import pytest

from footnote import mdna
from footnote.mdna import Passage, ask_ollama, compare, silent_on
from footnote.models import FootnoteError

BEFORE = Passage({29: "Commodity Risk The team adopts hedging on the\ncommodity through options "
                      "contract. Cyber Fraud Risk cyber risk has emerged as one of the big threats "
                      "for businesses."})
AFTER = Passage({30: "Commodity risk Gensol maintains a diversified supplier base and stra￾tegic "
                     "inventories. Climate risk Heavy rain can delay projects for many weeks."})


def model(before, after, measures=None):
    """Stands in for Ollama: lists headings first, then answers once per shared risk."""
    lists = iter([before, after])

    def ask(prompt, schema):
        if "headings" in schema["properties"]:
            return json.dumps({"headings": next(lists)})
        risk = next(r for r in (measures or {"": ("", "")}) if r in prompt)
        only_before, only_after = measures[risk]
        return json.dumps({"only_before": only_before, "only_after": only_after})
    return ask


NOTHING = {"Commodity Risk": ("", "")}


def found(result):
    return [(c.kind, c.risk, c.page) for c in result.kept]


def test_code_not_the_model_decides_what_was_added_or_dropped():
    ask = model(["Commodity Risk", "Cyber Fraud Risk"], ["Commodity risk", "Climate risk"], NOTHING)
    assert found(compare(BEFORE, AFTER, ask)) == [("risk dropped", "Cyber Fraud Risk", 29),
                                                  ("risk added", "Climate risk", 30)]


def test_heading_the_model_overlooked_is_not_reported_as_dropped():
    ask = model(["Commodity Risk", "Cyber Fraud Risk"], ["Climate risk"])
    result = compare(BEFORE, AFTER, ask)
    assert ("risk dropped", "Commodity Risk", 29) not in found(result)


def test_invented_heading_is_rejected():
    ask = model(["Commodity Risk", "Liquidity risk"], ["Commodity risk"], NOTHING)
    result = compare(BEFORE, AFTER, ask)
    assert not result.kept
    assert result.rejected == (("Liquidity risk", "heading is not in the filing"),)


def test_measures_survive_line_breaks_and_soft_hyphens():
    ask = model(["Commodity Risk"], ["Commodity risk"], {"Commodity Risk": (
        "hedging on the commodity through options contract",
        "diversified supplier base and strategic inventories")})
    assert found(compare(BEFORE, AFTER, ask)) == [("measure dropped", "Commodity Risk", 29),
                                                  ("measure added", "Commodity Risk", 30)]


@pytest.mark.parametrize("quote, why", [
    ("hedging through swaps and other contracts", "quote is not in the filing"),
    ("options contract", "quote is too short to mean much"),
])
def test_unsupported_measures_are_rejected(quote, why):
    ask = model(["Commodity Risk"], ["Commodity risk"], {"Commodity Risk": (quote, "")})
    result = compare(BEFORE, AFTER, ask)
    assert not result.kept and result.rejected[0][1] == why


def test_rewording_is_not_a_change():
    old = Passage({1: "Operational risk inadequate control on processes, people and systems"})
    new = Passage({2: "Operational risk inadequate control over people, processes and systems"})
    ask = model(["Operational risk"], ["Operational risk"], {"Operational risk": (
        "inadequate control on processes, people and systems", "")})
    assert compare(old, new, ask).rejected[0][1] == "the other year uses nearly the same words"


@pytest.mark.parametrize("reply", ["not json", "[]", '{"items": []}', '{"headings": "Cyber"}'])
def test_malformed_reply_is_an_error_not_an_empty_result(reply):
    with pytest.raises(FootnoteError, match="model"):
        compare(BEFORE, AFTER, lambda prompt, schema: reply)


def test_no_headings_at_all_is_an_error():
    with pytest.raises(FootnoteError, match="no risk headings"):
        compare(BEFORE, AFTER, model([], ["Climate risk"]))


def test_silent_on_reports_terms_neither_passage_uses():
    later = Passage({1: "Liquidity risk is managed by the treasury team."})
    assert "liquidity" in silent_on(BEFORE)
    assert "liquidity" not in silent_on(later)


def test_ollama_is_only_ever_called_on_this_machine(monkeypatch):
    sent = {}

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def read(self): return json.dumps({"message": {"content": "{}"}}).encode()

    def fake(request, timeout):
        sent.update(url=request.full_url, body=json.loads(request.data))
        return Reply()

    monkeypatch.setattr(mdna.urllib.request, "urlopen", fake)
    assert ask_ollama("qwen3:14b")("hello", {"type": "object"}) == "{}"
    assert sent["url"].startswith("http://127.0.0.1:11434/")
    assert sent["body"]["options"]["temperature"] == 0
    assert sent["body"]["stream"] is False


def test_ollama_not_running_is_explained(monkeypatch):
    def refuse(request, timeout): raise mdna.urllib.error.URLError("refused")
    monkeypatch.setattr(mdna.urllib.request, "urlopen", refuse)
    with pytest.raises(FootnoteError, match="Ollama"):
        ask_ollama("qwen3:14b")("hello", {})


def test_scanned_pages_are_refused():
    with pytest.raises(FootnoteError, match="no readable text"):
        Passage({33: "  "}).check()
