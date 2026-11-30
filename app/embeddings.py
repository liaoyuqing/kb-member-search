"""本地确定性嵌入：字符 n-gram 哈希向量，完全离线，不外发数据。

实现说明：
- 中文按「单字 + 相邻双字」切分，英文与数字按单词切分；
- 每个 token 用 blake2b 稳定哈希（不用 Python 内建 hash，它按进程随机化）；
- 词频取对数权重，抑制高频单字的支配作用；
- 输出做 L2 归一化，余弦相似度即点积，库里的余弦距离即 1 - 相似度。
相同文本在任何机器、任何进程都会得到相同向量，便于复现与取证。
"""

from __future__ import annotations

import hashlib
import math
import re

from .constants import EMBEDDING_DIM

_LATIN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text: str) -> list[str]:
    lowered = (text or "").lower()
    tokens = list(_LATIN_RE.findall(lowered))
    cjk = "".join(_CJK_RE.findall(lowered))
    tokens.extend(cjk)
    tokens.extend(cjk[i : i + 2] for i in range(len(cjk) - 1))
    return tokens


def embed_text(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """把文本映射成单位长度的稠密向量。"""

    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        return vec
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    for token, count in counts.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
        index = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[index] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vec))
    if norm == 0.0:
        return vec
    return [value / norm for value in vec]
