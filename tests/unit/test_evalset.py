from pathlib import Path

import pytest

from nikshaynavigator.retrieval.evalset import (
    EvalCase,
    ExpectedPlace,
    first_hit,
    load_cases,
    multi_document_recall_at_k,
    summarise,
)


def test_first_hit_matches_expected_document():
    case = EvalCase(
        q="What is the TB treatment guideline?",
        expect=[ExpectedPlace(doc="DR-TB Guidelines 2025", page=23)],
    )

    results = [
        {"document": "Other Guideline", "page_no": 10, "page_end": 12},
        {
            "document": "National DR-TB Guidelines 2025",
            "page_no": 20,
            "page_end": 25,
        },
    ]

    assert first_hit(case, results) == 2


def test_first_hit_returns_none_when_document_does_not_match():
    case = EvalCase(
        q="What is TB treatment?",
        expect=[ExpectedPlace(doc="DR-TB Guidelines 2025", page=23)],
    )

    results = [{"document": "Other Guideline", "page_no": 23, "page_end": 23}]

    assert first_hit(case, results) is None


def test_first_hit_checks_expected_page_range():
    case = EvalCase(
        q="What is TB treatment?",
        expect=[ExpectedPlace(doc="DR-TB Guidelines 2025", page=23)],
    )

    results = [
        {
            "document": "DR-TB Guidelines 2025",
            "page_no": 20,
            "page_end": 25,
        }
    ]

    assert first_hit(case, results) == 1


def test_first_hit_rejects_wrong_page():
    case = EvalCase(
        q="What is TB treatment?",
        expect=[ExpectedPlace(doc="DR-TB Guidelines 2025", page=23)],
    )

    results = [
        {
            "document": "DR-TB Guidelines 2025",
            "page_no": 30,
            "page_end": 35,
        }
    ]

    assert first_hit(case, results) is None


def test_first_hit_accepts_any_expected_document():
    case = EvalCase(
        q="Compare DR-TB guidelines",
        expect=[
            ExpectedPlace(doc="DR-TB Guidelines 2021", page=48),
            ExpectedPlace(doc="DR-TB Guidelines 2025", page=40),
        ],
    )

    results = [
        {
            "document": "DR-TB Guidelines 2025",
            "page_no": 40,
            "page_end": 42,
        }
    ]

    # Existing behaviour: either expected document counts as a hit.
    assert first_hit(case, results) == 1


def test_summarise_calculates_hit_at_5_and_mrr():
    ranks = [1, 2, 5, None]

    result = summarise(ranks, k=5)

    assert result["hit"] == pytest.approx(0.75)
    assert result["mrr"] == pytest.approx((1 + 0.5 + 0.2) / 4)


def test_summarise_returns_zero_for_no_hits():
    result = summarise([None, None], k=5)

    assert result["hit"] == 0.0
    assert result["mrr"] == 0.0


def test_summarise_rejects_invalid_k():
    with pytest.raises(ValueError):
        summarise([1, 2], k=0)


def test_load_cases_skips_todo_entries(tmp_path: Path):
    eval_file = tmp_path / "eval.jsonl"
    eval_file.write_text(
        '{"q":"What is TB?","expect":[{"doc":"Guidelines 2025","page":23}]}\n'
        '{"q":"TODO: add another question","expect":[]}\n'
        '{"q":"Another question","expect":[{"doc":"TODO: document"}]}\n',
        encoding="utf-8",
    )

    cases = load_cases(eval_file)

    assert len(cases) == 1
    assert cases[0].q == "What is TB?"
    assert cases[0].answerable is True


def test_unanswerable_case_has_empty_expectations():
    case = EvalCase(q="Has Murugan taken medicine?", expect=[])

    assert case.answerable is False


def test_multi_document_recall_all_documents_found():
    case = EvalCase(
        q="Compare guidelines",
        expect=[
            ExpectedPlace(doc="DR-TB 2021", page=48),
            ExpectedPlace(doc="DR-TB 2025", page=40),
        ],
    )
    results = [
        {"document": "DR-TB 2021", "page_no": 48, "page_end": 50},
        {"document": "DR-TB 2025", "page_no": 40, "page_end": 42},
    ]

    assert multi_document_recall_at_k(case, results, k=5) == 1.0


def test_multi_document_recall_only_one_document_found():
    case = EvalCase(
        q="Compare guidelines",
        expect=[
            ExpectedPlace(doc="DR-TB 2021", page=48),
            ExpectedPlace(doc="DR-TB 2025", page=40),
        ],
    )
    results = [
        {"document": "DR-TB 2021", "page_no": 48, "page_end": 50},
    ]

    assert multi_document_recall_at_k(case, results, k=5) == 0.5


def test_multi_document_recall_no_documents_found():
    case = EvalCase(
        q="Compare guidelines",
        expect=[
            ExpectedPlace(doc="DR-TB 2021", page=48),
            ExpectedPlace(doc="DR-TB 2025", page=40),
        ],
    )
    results = [
        {"document": "Other guideline", "page_no": 10, "page_end": 12},
    ]

    assert multi_document_recall_at_k(case, results, k=5) == 0.0


def test_multi_document_recall_rejects_wrong_page():
    case = EvalCase(
        q="Compare guidelines",
        expect=[ExpectedPlace(doc="DR-TB 2021", page=48)],
    )
    results = [
        {"document": "DR-TB 2021", "page_no": 20, "page_end": 25},
    ]

    assert multi_document_recall_at_k(case, results, k=5) == 0.0


def test_multi_document_recall_rejects_invalid_k():
    case = EvalCase(
        q="Compare guidelines",
        expect=[ExpectedPlace(doc="DR-TB 2021", page=48)],
    )

    with pytest.raises(ValueError):
        multi_document_recall_at_k(case, [], k=0)


def test_multi_document_recall_does_not_count_duplicate_chunks_twice():
    case = EvalCase(
        q="Compare guidelines",
        expect=[
            ExpectedPlace(doc="DR-TB 2021", page=48),
            ExpectedPlace(doc="DR-TB 2025", page=40),
        ],
    )

    results = [
        {"document": "DR-TB 2021", "page_no": 48, "page_end": 50},
        {"document": "DR-TB 2021", "page_no": 48, "page_end": 50},
    ]

    assert multi_document_recall_at_k(case, results, k=5) == 0.5
