from __future__ import annotations

from enterprise_search.embeddings.base import Embedder, Embedding, SparseVec


class BgeM3Embedder(Embedder):
    dense_dim = 1024

    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        batch_size: int = 16,
        max_length: int = 1024,
        use_fp16: bool = False,
    ) -> None:
        from FlagEmbedding import BGEM3FlagModel

        self._model = BGEM3FlagModel(model_name, use_fp16=use_fp16)
        self._batch_size = batch_size
        self._max_length = max_length

    def embed(self, texts: list[str]) -> list[Embedding]:
        out = self._model.encode(
            texts,
            batch_size=self._batch_size,
            max_length=self._max_length,
            return_dense=True,
            return_sparse=True,
            return_colbert_vecs=False,
        )
        result = []
        for dense, lex in zip(out["dense_vecs"], out["lexical_weights"], strict=True):
            result.append(
                Embedding(
                    dense=[float(x) for x in dense],
                    sparse=SparseVec([int(k) for k in lex], [float(v) for v in lex.values()]),
                )
            )
        return result
