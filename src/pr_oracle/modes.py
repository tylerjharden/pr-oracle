from __future__ import annotations

from typing import assert_never

from pr_oracle.bm25 import bm25_top
from pr_oracle.diff import touched_paths
from pr_oracle.model import Blob, BlobKind, ContextPack, Mode


def select_mode(pack: ContextPack, mode: Mode, *, k: int = 20) -> tuple[Blob, ...]:
    diff = [blob for blob in pack.blobs if blob.kind == BlobKind.DIFF]
    rest = [blob for blob in pack.blobs if blob.kind != BlobKind.DIFF]
    if mode is Mode.DIFF_ONLY:
        touched = set(touched_paths(diff[0].text if diff else ""))
        files = [
            blob
            for blob in rest
            if blob.kind == BlobKind.FILE and blob.key in touched
        ]
        return tuple(diff + files)
    if mode is Mode.RAG:
        documents = [(blob_id(blob), blob.text) for blob in rest]
        query = diff[0].text if diff else ""
        chosen = set(bm25_top(query, documents, k))
        picked = [blob for blob in rest if blob_id(blob) in chosen]
        return tuple(diff + picked)
    if mode is Mode.FULL_CONTEXT:
        return pack.blobs
    assert_never(mode)


def blob_id(blob: Blob) -> str:
    return f"{blob.kind.value}:{blob.key}"
