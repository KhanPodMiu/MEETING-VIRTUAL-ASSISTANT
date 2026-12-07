"""Check that a quote the LLM gave really appears in the transcript segments it cites."""

import unicodedata

from pydantic import BaseModel

from .transcript import Segment, index_by_id


class Evidence(BaseModel):
    # Both empty means "no verified evidence": the UI shows a "no evidence" flag.
    segment_ids: list[str] = []
    quote: str = ""

    @property
    def is_empty(self) -> bool:
        return not self.segment_ids

    def merged_with(self, other: "Evidence") -> "Evidence":
        """Cite both statements: the old ids first, then the new ones; the newest quote."""
        return Evidence(
            segment_ids=self.segment_ids + [i for i in other.segment_ids if i not in self.segment_ids],
            quote=other.quote or self.quote,
        )


def normalize(text: str) -> str:
    # NFC keeps Vietnamese diacritics comparable; whitespace/case differences are tolerated.
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def verify(segment_ids: list[str], quote: str, by_id: dict[str, Segment]) -> bool:
    """True only when every id exists and the quote is verbatim in their joined text."""
    needle = normalize(quote or "")
    if not needle or not segment_ids or any(i not in by_id for i in segment_ids):
        return False
    return needle in normalize(" ".join(by_id[i].text for i in segment_ids))


def locate(quote: str, segments: list[Segment]) -> list[str]:
    """Ids of the one segment containing the quote; [] when none or ambiguous."""
    needle = normalize(quote or "")
    if not needle:
        return []
    hits = [s.id for s in segments if needle in normalize(s.text)]
    return hits if len(hits) == 1 else []


def is_low_confidence(segment_ids: list[str], by_id: dict[str, Segment]) -> bool:
    return any(by_id[i].is_low_confidence for i in segment_ids if i in by_id)


def verified(segment_ids: list[str], quote: str, segments: list[Segment]) -> Evidence:
    """The cited evidence if it checks out; the model often cites the wrong id, so a quote
    found in exactly one segment is accepted too. Anything else is empty evidence."""
    by_id = index_by_id(segments)
    ids = [i for i in segment_ids if isinstance(i, str)]
    if not verify(ids, quote, by_id):
        ids = locate(quote, segments)
    if ids and verify(ids, quote, by_id):
        return Evidence(segment_ids=ids, quote=quote)
    return Evidence()

