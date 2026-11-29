import json

from fastapi.testclient import TestClient

from enterprise_search.api.main import Services, create_app
from enterprise_search.generation.answer import REFUSAL
from enterprise_search.generation.llm import BudgetExceededError, LLMResult
from enterprise_search.retrieval.base import Hit
from enterprise_search.security.users import UserDirectory


def make_hit(i: int, dense: float | None = 0.7) -> Hit:
    text = f"unique passage number {i} " * 6 + f"z{i}q"
    return Hit(f"c{i}", f"x:d{i}", 0.03, text, ["S"], "x", dense)


class FakeRetriever:
    def __init__(self, hits):
        self.hits, self.calls = hits, []

    def retrieve(self, query, top_k=50, acl=None):
        self.calls.append(acl)
        return self.hits


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def stream(self, messages, *, purpose, max_tokens=800):
        self.calls += 1
        yield "Answer "
        yield "[1]."
        yield LLMResult("Answer [1].", "fake", 10, 5, 0.001, 0.1)


class BrokeLLM:
    def stream(self, messages, *, purpose, max_tokens=800):
        raise BudgetExceededError("cap")
        yield


def build(hits=None, llm=None):
    hits = [make_hit(1)] if hits is None else hits
    hybrid, reranked, llm = FakeRetriever(hits), FakeRetriever(hits), llm or FakeLLM()
    users = UserDirectory({"alice-hr": ["HR", "Everyone"], "bob": ["Finance", "Everyone"]})
    services = Services(
        hybrid, reranked, llm, users, refuse_below=0.616, max_chunks=6, max_tokens=6000
    )
    return services, hybrid, reranked, llm


def client_for(services):
    return TestClient(create_app(lambda: services, log_path=None))


def ask(client, **body):
    body.setdefault("question", "What?")
    body.setdefault("user", "alice-hr")
    return client.post("/ask", json=body)


def parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def test_answer_streams_context_then_tokens_then_done():
    services, *_ = build()
    with client_for(services) as client:
        events = parse_sse(ask(client).text)
    names = [name for name, _ in events]
    assert names[0] == "context" and names[-1] == "done" and "token" in names
    done = events[-1][1]
    assert done["citations"] == [1] and not done["refused"] and done["cost_usd"] == 0.001
    assert {"embed_s", "retrieve_s", "rerank_s", "generate_s", "total_s"} <= set(done["latency"])
    assert done["retrieved_chunk_ids"] == ["c1"]
    assert events[0][1]["citations"][0]["doc_id"] == "x:d1"


def test_low_score_refuses_without_llm_call_and_sends_no_context():
    services, _, _, llm = build(hits=[make_hit(1, dense=0.5)])
    with client_for(services) as client:
        events = parse_sse(ask(client).text)
    assert llm.calls == 0
    assert events[0] == ("context", {"citations": []})
    assert events[-1][1]["refused"]
    assert events[-1][1]["refusal_reason"] == "low_retrieval_score"
    assert "".join(data["text"] for name, data in events if name == "token") == REFUSAL


def test_unknown_user_is_401():
    services, *_ = build()
    with client_for(services) as client:
        assert ask(client, user="mallory").status_code == 401


def test_empty_question_is_422():
    services, *_ = build()
    with client_for(services) as client:
        assert ask(client, question="   ").status_code == 422
        assert ask(client, question="").status_code == 422


def test_server_derives_groups_and_ignores_client_supplied_groups():
    services, hybrid, *_ = build()
    with client_for(services) as client:
        ask(client, user="alice-hr", groups=["Finance"])
    assert hybrid.calls == [{"field": "acl_groups", "match_any": ["Everyone", "HR"]}]


def test_rerank_flag_selects_the_reranked_retriever():
    services, hybrid, reranked, _ = build()
    with client_for(services) as client:
        ask(client, rerank=True)
    assert len(reranked.calls) == 1 and hybrid.calls == []


def test_users_endpoint_lists_groups():
    services, *_ = build()
    with client_for(services) as client:
        assert {"user_id": "alice-hr", "groups": ["Everyone", "HR"]} in client.get("/users").json()


def test_budget_error_becomes_an_error_event():
    services, *_ = build(llm=BrokeLLM())
    with client_for(services) as client:
        events = parse_sse(ask(client).text)
    assert events[-1][0] == "error"


def test_frontend_routes_serve_html_and_assets():
    services, *_ = build()
    with client_for(services) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "Enterprise AI Search" in home.text
        assert client.get("/static/styles.css").status_code == 200
        assert client.get("/static/app.js").status_code == 200
