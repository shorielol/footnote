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


def answering(*items):
    return lambda prompt, schema: json.dumps({"items": list(items)})


def item(kind, risk, before="", after=""):
    return {"kind": kind, "risk": risk, "quote_before": before, "quote_after": after}


DROPPED = item("dropped", "Cyber Fraud Risk",
               before="cyber risk has emerged as one of the big threats")
CHANGED = item("changed", "Commodity Risk",
               before="hedging on the commodity through options contract",
               after="diversified supplier base and strategic inventories")


def test_true_quotes_survive_line_breaks_and_soft_hyphens():
    result = compare(BEFORE, AFTER, answering(DROPPED, CHANGED))
    assert [c.kind for c in result.kept] == ["dropped", "changed"]
    assert (result.kept[1].page_before, result.kept[1].page_after) == (29, 30)
    assert not result.rejected


@pytest.mark.parametrize("bad, why", [
    (item("dropped", "Cyber Fraud Risk", before="cyber risk is a very large threat to us"),
     "quote is not in the earlier filing"),
    (item("added", "Climate risk", after="Heavy rain may delay projects for weeks"),
     "quote is not in the later filing"),
    (item("dropped", "Liquidity risk", before="cyber risk has emerged as one of the big threats"),
     "no such heading in the earlier filing"),
    (item("dropped", "Commodity Risk", before="hedging on the commodity through options contract"),
     "heading is still in the later filing"),
    (item("added", "Commodity risk", after="diversified supplier base and strategic inventories"),
     "heading was already in the earlier filing"),
    (item("dropped", "Cyber Fraud Risk", before="cyber risk"), "quote is too short to mean much"),
])
def test_unsupported_items_are_rejected_with_a_reason(bad, why):
    result = compare(BEFORE, AFTER, answering(bad))
    assert not result.kept
    assert result.rejected[0][1] == why


def test_changed_item_whose_wording_is_the_same_in_both_years_is_rejected():
    same = Passage({1: "Operational risk inadequate control of people and systems"})
    claim = item("changed", "Operational risk", "inadequate control of people and systems",
                 "inadequate control of people and systems")
    assert compare(same, same, answering(claim)).rejected[0][1] == "both quotes are the same"


@pytest.mark.parametrize("reply", ["not json", "[]", '{"items": [{"kind": "added"}]}',
                                   '{"items": [{"kind": "worse", "risk": "a", "quote_before": "",'
                                   ' "quote_after": ""}]}'])
def test_malformed_reply_is_an_error_not_an_empty_result(reply):
    with pytest.raises(FootnoteError, match="model"):
        compare(BEFORE, AFTER, lambda prompt, schema: reply)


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
