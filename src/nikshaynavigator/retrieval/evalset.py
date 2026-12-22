"""Load retrieval evaluation questions and calculate ranking metrics."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExpectedPlace:
    doc: str
    page: int | None = None


@dataclass(frozen=True)
class EvalCase:
    q: str
    expect: list[ExpectedPlace]

    @property
    def answerable(self) -> bool:
        return bool(self.expect)


def load_cases(path: Path) -> list[EvalCase]:
    """Load JSONL cases, skipping unfinished TODO entries."""
    cases = []

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue

        item = json.loads(line)

        if "TODO" in item["q"].upper():
            continue

        expected = item.get("expect", [])

        if any("TODO" in place["doc"].upper() for place in expected):
            continue

        cases.append(
            EvalCase(
                q=item["q"],
                expect=[
                    ExpectedPlace(
                        doc=place["doc"],
                        page=place.get("page"),
                    )
                    for place in expected
                ],
            )
        )

    return cases


def first_hit(case: EvalCase, results: list[dict]) -> int | None:
    """Return the 1-based rank of the first relevant result."""
    for rank, result in enumerate(results, start=1):
        document = " ".join(
            str(result.get(field, "") or "")
            for field in ("document", "document_title", "path", "url")
        ).casefold()

        page_no = result.get("page_no")
        page_end = result.get("page_end") or page_no

        for expected in case.expect:
            if expected.doc.casefold() not in document:
                continue

            if expected.page is not None:
                if page_no is None or page_end is None:
                    continue
                if not page_no <= expected.page <= page_end:
                    continue

            return rank

    return None


def summarise(ranks: list[int | None], k: int = 5) -> dict[str, float]:
    """Calculate Hit@k and Mean Reciprocal Rank."""
    if k < 1:
        raise ValueError("k must be at least 1")

    if not ranks:
        return {"hit": 0.0, "mrr": 0.0}

    hits = sum(rank is not None and rank <= k for rank in ranks)
    reciprocal_ranks = [1.0 / rank if rank is not None else 0.0 for rank in ranks]

    return {
        "hit": hits / len(ranks),
        "mrr": sum(reciprocal_ranks) / len(ranks),
    }


def multi_document_recall_at_k(
    case: EvalCase,
    results: list[dict],
    k: int = 5,
) -> float:
    """Calculate the fraction of expected document/page targets found in top-k."""
    if k < 1:
        raise ValueError("k must be at least 1")

    if not case.expect:
        return 0.0

    retrieved = results[:k]
    found = 0

    for expected in case.expect:
        for result in retrieved:
            document = " ".join(
                str(result.get(field, "") or "")
                for field in ("document", "document_title", "path", "url")
            ).casefold()

            if expected.doc.casefold() not in document:
                continue

            page_no = result.get("page_no")
            page_end = result.get("page_end") or page_no

            if expected.page is not None:
                if page_no is None or page_end is None:
                    continue
                if not page_no <= expected.page <= page_end:
                    continue

            found += 1
            break

    return found / len(case.expect)
