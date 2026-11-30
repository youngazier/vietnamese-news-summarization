"""Prepare extracted Vietnamese source text for summarization."""

import re
from dataclasses import dataclass
from unicodedata import normalize

from app.services.article_quality import split_sentences

RELATED_READING = re.compile(
    r"^[>»\s]*xem\s+thêm(?:\s*$|\s*[:：–—-]|\s+(?:tại\s+)?https?://\S)",
    re.IGNORECASE,
)
AUTHOR_CREDIT = re.compile(
    r"^(?:tác giả|bài(?: và ảnh|,\s*ảnh)?|tin và ảnh|thực hiện|phóng viên|theo)"
    r"\s*[:：–—-]\s*\S",
    re.IGNORECASE,
)
COMMON_SURNAMES = {
    "bùi",
    "dương",
    "đặng",
    "đinh",
    "đỗ",
    "đoàn",
    "hoàng",
    "huỳnh",
    "lê",
    "ngô",
    "nguyễn",
    "phan",
    "phạm",
    "trần",
    "trịnh",
    "trương",
    "võ",
    "vũ",
}
PARAGRAPH_GAP = re.compile(r"\n(?:[^\S\n]*\n)+")


@dataclass(frozen=True)
class PreparedSource:
    text: str
    numbered_sentences: tuple[str, ...]


def _is_byline(line: str) -> bool:
    line = normalize("NFC", line)
    if AUTHOR_CREDIT.match(line):
        return True
    name = line.split()
    return (
        2 <= len(name) <= 5
        and name[0].casefold() in COMMON_SURNAMES
        and all(part.isalpha() and (part.istitle() or part.isupper()) for part in name)
    )


def prepare_source(source: str) -> PreparedSource:
    """Remove publisher clutter before assigning one-based source sentence IDs."""
    lines = [
        line for line in source.splitlines() if not RELATED_READING.match(normalize("NFC", line))
    ]
    while lines and (not (tail := lines[-1].strip()) or _is_byline(tail)):
        lines.pop()
    text = PARAGRAPH_GAP.sub("\n\n", "\n".join(lines).strip())
    numbered_sentences = tuple(
        f"[{index}] {sentence}" for index, sentence in enumerate(split_sentences(text), start=1)
    )
    return PreparedSource(text=text, numbered_sentences=numbered_sentences)
