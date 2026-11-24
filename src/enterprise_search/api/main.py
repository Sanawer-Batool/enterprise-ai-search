from fastapi import FastAPI

app = FastAPI(title="Enterprise AI Search")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# TODO (week 5): POST /search and POST /ask (streaming) with auth dependency
