from enterprise_search.observability.timing import TimedEmbedder, TimedReranker, start_stages


class Inner:
    model_name = "m"

    def embed(self, texts):
        return ["e"]

    def rerank(self, query, hits, top_k):
        return hits[:top_k]


def test_timed_proxies_accumulate_into_the_active_stage_dict():
    stages = start_stages()
    TimedEmbedder(Inner()).embed(["q"])
    TimedEmbedder(Inner()).embed(["q"])
    assert TimedReranker(Inner()).rerank("q", [1, 2], 1) == [1]
    assert set(stages) == {"embed_s", "rerank_s"}


def test_proxy_delegates_other_attributes():
    assert TimedEmbedder(Inner()).model_name == "m"
