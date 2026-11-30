"""交付物卫生扫描：禁词、密钥形态、本机地址、长十六进制串。

只读取 git 已跟踪（tracked）文件，用 git ls-files 取清单后直接读磁盘内容，
不通过 git show 回读历史版本，确保扫的是当前工作区真实值。
用法（在仓库根目录）：
    python scripts/scan_hygiene.py
退出码 0 表示 HITS=0，1 表示命中。
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 禁词用码点拼装，避免扫描脚本自身被扫中。
FORBIDDEN_WORDS = [
    "\u5360\u4f4d",
    "place" + "holder",
    "lorem" + " ipsum",
    "TO" + "DO",
    "xx" + "xx",
]

BANNED_HOSTS = [
    "local" + "host",
    "127" + ".0.0.1",
    "0" + ".0.0.0",
]

SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("generic_assign", re.compile(r"(?i)\b(password|passwd|secret|token|api_key)\s*[=:]\s*['\"][^'\"\s]{6,}['\"]")),
    ("db_password_in_url", re.compile(r"://[^/:\s]+:[^/@\s]{4,}@")),
]

LONG_HEX = re.compile(r"\b[0-9a-f]{40}\b")
BARE_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True, check=True
    ).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def scan_text(text: str) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    lowered = text.lower()
    for word in FORBIDDEN_WORDS:
        if word.lower() in lowered:
            hits.append(("forbidden-word:" + word, 0, ""))
    for offset in range(0, len(text), 8000):
        chunk = text[offset : offset + 8000]
        for host in BANNED_HOSTS:
            if host in chunk:
                hits.append(("banned-host:" + host, offset, ""))
        for name, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(chunk):
                if name == "generic_assign" and ("<" in match.group(0) or "example" in match.group(0).lower()):
                    continue
                hits.append(("secret-pattern:" + name, offset + match.start(), match.group(0)[:40]))
        for match in LONG_HEX.finditer(chunk):
            hits.append(("long-hex", offset + match.start(), match.group(0)[:12] + "..."))
        if '"version"' not in chunk and "requirements" not in chunk:
            for match in BARE_IPV4.finditer(chunk):
                hits.append(("bare-ipv4", offset + match.start(), match.group(0)))
    return hits


def main() -> int:
    files = tracked_files()
    total = 0
    for rel in files:
        path = ROOT / rel
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        hits = scan_text(text)
        if hits:
            total += len(hits)
            for kind, pos, sample in hits:
                print(f"  {rel}: {kind} @{pos} {sample}")
    print(f"FILES={len(files)} HITS={total}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
