from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from second_reading.api import create_app
from second_reading.interpreters import ClaudeInterpreter, InterpretationFailed, SavedInterpreter
from second_reading.readings import Interpretation

ACTIVE = "How many active customers do we have?"


@pytest.mark.parametrize("question, status", [
    (ACTIVE, "asking"), ("Which region has the most active customers?", "answered"),
    ("What was our revenue in March 2026?", "answered"), ("What was our revenue in June 2026?", "asking"),
    ("What was June 2026 revenue per active customer?", "asking"), ("How many people signed up in 2026?", "answered"),
    ("Which region is the most profitable?", "cannot_answer")])
def test_asks_only_when_the_number_changes(service, question, status):
    assert service.ask(question)["status"] == status


def test_a_meaning_that_matches_trusted_numbers_is_saved_and_reused(service):
    q = service.ask(ACTIVE)
    done = service.choose(q["id"], "active_customer", "Paid in the last 30 days", person="Mo", save=True)
    assert done["answer"]["rows"] == ((467,),) and done["definition"]["saved"]
    again = service.ask(ACTIVE)
    assert again["status"] == "answered" and again["used"][0]["source"] == "saved"
    service.forget("active_customer")
    assert service.ask(ACTIVE)["status"] == "asking"


def test_a_meaning_that_breaks_a_trusted_number_is_used_once_only(service):
    q = service.ask(ACTIVE)
    done = service.choose(q["id"], "active_customer", "Has not cancelled", person="Mo", save=True)
    assert done["answer"]["rows"] == ((531,),)
    assert not done["definition"]["saved"] and done["definition"]["checks"][0]["expected"] == 467
    assert service.definitions() == [] and service.ask(ACTIVE)["status"] == "asking"


def test_two_unclear_terms_are_settled_one_at_a_time(service):
    q = service.ask("What was June 2026 revenue per active customer?")
    terms = []
    while q["status"] == "asking":
        terms.append(q["term"])
        q = service.choose(q["id"], q["term"], q["options"][1]["label"], person="Mo", save=False)
    assert sorted(terms) == ["active_customer", "revenue"] and q["answer"]["rows"] == ((41.95,),)


def test_api(service):
    http = TestClient(create_app(service, SavedInterpreter().questions, live=False))
    q = http.post("/api/questions", json={"text": ACTIVE}).json()
    bad = http.post(f"/api/questions/{q['id']}/choice", json={"term": "active_customer", "label": "Nope"})
    assert bad.status_code == 404
    assert http.post("/api/questions", json={"text": "Why is the sky blue?"}).status_code == 502


def claude(reply):
    def parse(**request):
        claude.request = request
        if isinstance(reply, Exception):
            raise reply
        return reply
    return ClaudeInterpreter(SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse))))


def test_claude_gets_the_schema_and_approved_meanings():
    found = Interpretation(query="SELECT 1", terms=[], cannot_answer="")
    model = claude(SimpleNamespace(stop_reason="end_turn", parsed_output=found))
    assert model.interpret("Q?", "CREATE TABLE t", {"revenue": "SELECT 9"}) == found
    assert "CREATE TABLE t" in claude.request["system"] and "revenue: SELECT 9" in claude.request["system"]


@pytest.mark.parametrize("reply", [
    SimpleNamespace(stop_reason="refusal", parsed_output=None), SimpleNamespace(stop_reason="max_tokens", parsed_output=None),
    anthropic.APIConnectionError(request=httpx2.Request("POST", "http://test"))])
def test_unusable_replies_become_clear_errors(reply):
    with pytest.raises(InterpretationFailed):
        claude(reply).interpret("Q?", "", {})
