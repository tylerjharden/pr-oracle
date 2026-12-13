from functools import lru_cache

import tiktoken

ENCODING_NAME = "o200k_base"
WINDOW_TOKENS = 4_000_000
CONTENT_BUDGET = 3_500_000


@lru_cache(maxsize=1)
def encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING_NAME)


def count_tokens(text: str) -> int:
    if not text:
        return 0
    return len(encoding().encode(text))
