"""转人工意图判定：词表从 TOML 读取，可随部署环境替换。

匹配规则（与资源文件注释一致）：
- 命中同一类别的「关键词 + 线索词」任一组合，或
- 命中该类别的「直接触发短语」
即判定该问题为对应类别的转人工意图。
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class IntentCategory:
    key: str
    label: str
    keywords: tuple[str, ...]
    cues: tuple[str, ...]
    phrases: tuple[str, ...]


@dataclass
class IntentMatcher:
    categories: tuple[IntentCategory, ...] = field(default_factory=tuple)

    @classmethod
    def load(cls, path: str | Path) -> "IntentMatcher":
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"转人工意图词表不存在: {p}")
        with p.open("r", encoding="utf-8") as handle:
            data = tomllib.loads(handle.read())
        categories = []
        for key, raw in data.items():
            if not isinstance(raw, dict):
                continue
            categories.append(
                IntentCategory(
                    key=key,
                    label=str(raw.get("label", key)),
                    keywords=tuple(str(x).lower() for x in raw.get("keywords", [])),
                    cues=tuple(str(x).lower() for x in raw.get("cues", [])),
                    phrases=tuple(str(x).lower() for x in raw.get("phrases", [])),
                )
            )
        return cls(categories=tuple(categories))

    @staticmethod
    def _normalize(text: str) -> str:
        return re.sub(r"\s+", "", (text or "").lower())

    def detect(self, question: str) -> tuple[str, ...]:
        """返回命中的类别 key 列表，按词表中的顺序。"""

        text = self._normalize(question)
        if not text:
            return ()
        hits: list[str] = []
        for category in self.categories:
            if any(phrase.replace(" ", "") in text for phrase in category.phrases):
                hits.append(category.key)
                continue
            has_keyword = any(kw in text for kw in category.keywords)
            has_cue = any(cue in text for cue in category.cues)
            if has_keyword and has_cue:
                hits.append(category.key)
        return tuple(hits)
