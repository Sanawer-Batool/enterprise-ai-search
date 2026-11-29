"""Streaming question-answering API. Users are simulated (configs/acl.yaml); real SSO/JWT is a
deferred upgrade. The client sends only a user id: groups are always looked up on the server."""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from enterprise_search.generation.answer import finish, prepare
from enterprise_search.generation.context import ContextChunk
from enterprise_search.generation.llm import BudgetExceededError, LLMResult
from enterprise_search.observability.timing import start_stages
from enterprise_search.retrieval.base import Hit, Retriever
from enterprise_search.security.users import UnknownUserError, User, UserDirectory

log = logging.getLogger("enterprise_search.ask")
DEFAULT_LOG_PATH = Path("data/logs/ask.jsonl")
STATIC_DIR = Path(__file__).resolve().parent / "static"


@dataclass
class Services:
    hybrid: Retriever
    reranked: Retriever
    llm: Any
    users: UserDirectory
    refuse_below: float
    max_chunks: int
    max_tokens: int
    retrieve_top_k: int = 10
    lock: threading.Lock = field(default_factory=threading.Lock)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    user: str
    rerank: bool = False


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _cite(chunk: ContextChunk) -> dict:
    return {
        "cid": chunk.cid,
        "doc_id": chunk.doc_id,
        "section": " > ".join(chunk.section_path),
        "text": chunk.text,
        "also_in": list(chunk.duplicate_doc_ids),
    }


def _retrieve(svc: Services, retriever: Retriever, question: str, acl: dict):
    """Run retrieval under the lock and split its time into embed / retrieve / rerank."""
    with svc.lock:
        stages = start_stages()
        start = time.perf_counter()
        hits = retriever.retrieve(question, top_k=svc.retrieve_top_k, acl=acl)
        total = time.perf_counter() - start
    embed = stages.get("embed_s", 0.0)
    rerank = stages.get("rerank_s", 0.0)
    return hits, {
        "embed_s": embed,
        "retrieve_s": max(total - embed - rerank, 0.0),
        "rerank_s": rerank,
    }


def _events(svc: Services, req: AskRequest, user: User) -> Iterator[str]:
    request_id = uuid.uuid4().hex[:8]
    started = time.perf_counter()
    retriever = svc.reranked if req.rerank else svc.hybrid
    try:
        hits, latency = _retrieve(svc, retriever, req.question, user.acl)
        prepared = prepare(
            req.question,
            hits,
            refuse_below=svc.refuse_below,
            max_chunks=svc.max_chunks,
            max_tokens=svc.max_tokens,
        )
        yield sse("context", {"citations": [_cite(chunk) for chunk in prepared.context]})

        generate_s = 0.0
        if prepared.early is not None:
            answer = prepared.early
            yield sse("token", {"text": answer.text})
        else:
            gen_start = time.perf_counter()
            result = None
            for item in svc.llm.stream(prepared.messages, purpose="answer", max_tokens=600):
                if isinstance(item, LLMResult):
                    result = item
                else:
                    yield sse("token", {"text": item})
            generate_s = time.perf_counter() - gen_start
            if result is None:
                raise RuntimeError("LLM stream ended without a final result")
            answer = finish(prepared, result)

        elapsed = {
            **latency,
            "generate_s": generate_s,
            "total_s": time.perf_counter() - started,
        }
        score = answer.top_dense_score
        done = {
            "user": user.user_id,
            "rerank": req.rerank,
            "refused": answer.refused,
            "refusal_reason": answer.refusal_reason,
            "citations": answer.citations,
            "invalid_citations": answer.invalid_citations,
            "uncited": answer.uncited,
            "top_dense_score": None if score is None else round(score, 4),
            "latency": {name: round(seconds, 3) for name, seconds in elapsed.items()},
            "retrieved_chunk_ids": [hit.chunk_id for hit in hits],
            "cost_usd": answer.cost_usd,
            "prompt_tokens": answer.prompt_tokens,
            "completion_tokens": answer.completion_tokens,
        }
        yield sse("done", done)
        log.info(json.dumps({"request_id": request_id, "q_chars": len(req.question), **done}))
    except BudgetExceededError:
        log.warning(json.dumps({"request_id": request_id, "error": "budget_exceeded"}))
        yield sse("error", {"message": "The LLM budget for this project is used up."})
    except Exception:
        log.exception("ask failed (request %s)", request_id)
        yield sse("error", {"message": "Something went wrong. See the server log."})


def _setup_logging(log_path: Path | None) -> None:
    if log_path is None or log.handlers:
        return
    log.setLevel(logging.INFO)
    log.propagate = False
    log_path.parent.mkdir(parents=True, exist_ok=True)
    for handler in (logging.StreamHandler(), logging.FileHandler(log_path)):
        handler.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(handler)


def create_app(
    factory: Callable[[], Services], log_path: Path | None = DEFAULT_LOG_PATH
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _setup_logging(log_path)
        app.state.svc = factory()
        yield

    app = FastAPI(title="Enterprise AI Search", lifespan=lifespan)

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/users")
    def users() -> list[dict]:
        return [
            {"user_id": user.user_id, "groups": list(user.groups)}
            for user in app.state.svc.users.all()
        ]

    @app.post("/ask")
    def ask(req: AskRequest) -> StreamingResponse:
        svc: Services = app.state.svc
        if not req.question.strip():
            raise HTTPException(status_code=422, detail="question is empty")
        try:
            user = svc.users.get(req.user)
        except UnknownUserError:
            raise HTTPException(status_code=401, detail="unknown user") from None
        return StreamingResponse(
            _events(svc, req, user),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


def build_services() -> Services:
    from qdrant_client import QdrantClient

    from enterprise_search.config import Settings, load_yaml_config
    from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
    from enterprise_search.generation.llm import LLMClient
    from enterprise_search.indexing.qdrant_store import QdrantStore
    from enterprise_search.observability.timing import TimedEmbedder, TimedReranker
    from enterprise_search.retrieval.hybrid import HybridRetriever
    from enterprise_search.retrieval.reranker import BgeReranker, RerankedRetriever

    settings = Settings()
    config = load_yaml_config()
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    embedder = TimedEmbedder(BgeM3Embedder(model_name=settings.embedding_model))
    reranker = TimedReranker(BgeReranker(quantize=True))
    hybrid = HybridRetriever(embedder, store)
    services = Services(
        hybrid=hybrid,
        reranked=RerankedRetriever(hybrid, reranker, candidates=10),
        llm=LLMClient.from_settings(),
        users=UserDirectory.from_policy(),
        refuse_below=float(config["generation"]["refuse_below_score"]),
        max_chunks=int(config["retrieval"]["final_context_chunks"]),
        max_tokens=int(config["generation"]["max_context_tokens"]),
    )

    nobody = {"field": "acl_groups", "match_any": ["__warmup__"]}
    hybrid.retrieve("warm up", top_k=1, acl=nobody)

    def warm_reranker() -> None:
        with services.lock:
            reranker.rerank("warm up", [Hit("w", "w:w", 0.0, "warm up", [], "w")], 1)

    threading.Thread(target=warm_reranker, daemon=True, name="reranker-warmup").start()
    return services


app = create_app(build_services)
