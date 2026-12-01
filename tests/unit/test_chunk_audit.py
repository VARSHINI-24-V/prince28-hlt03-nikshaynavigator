from types import SimpleNamespace

from nikshaynavigator.ingest.audit import audit_chunks


def make_chunk(
    *,
    kind="paragraph",
    parent_id=None,
    tokens=100,
    text="Clinical treatment guidance.",
    page_no=1,
    headings=None,
):
    return SimpleNamespace(
        kind=kind,
        parent_id=parent_id,
        tokens=tokens,
        text=text,
        page_no=page_no,
        headings=headings or [],
    )


def test_audit_chunks_reports_quality_issues():
    chunks = [
        make_chunk(tokens=10, text="Short fragment"),
        make_chunk(tokens=500, text="Oversized retrieval chunk"),
        make_chunk(
            kind="parent",
            tokens=1300,
            text="Oversized parent context",
        ),
        make_chunk(page_no=0, text="Invalid page metadata"),
        make_chunk(text="   "),
    ]

    report = audit_chunks(chunks)

    assert report["total_chunks"] == 5
    assert report["small_chunks"] == 1
    assert report["oversized_retrieval_chunks"] == 1
    assert report["oversized_parent_chunks"] == 1
    assert report["invalid_page_chunks"] == 1
    assert report["empty_chunks"] == 1


def test_audit_chunks_accepts_clean_chunks():
    chunks = [
        make_chunk(tokens=200, headings=["DR-TB Treatment"]),
        make_chunk(tokens=300, headings=["Treatment", "Monitoring"]),
    ]

    report = audit_chunks(chunks)

    assert report["total_chunks"] == 2
    assert report["small_chunks"] == 0
    assert report["oversized_retrieval_chunks"] == 0
    assert report["oversized_parent_chunks"] == 0
    assert report["invalid_page_chunks"] == 0
    assert report["empty_chunks"] == 0


def test_audit_chunks_separates_parent_child_and_standalone_duplicates():
    parent = make_chunk(
        kind="parent",
        tokens=200,
        text="Clinical treatment guidance.",
    )

    child = make_chunk(
        parent_id=100,
        tokens=100,
        text="Clinical treatment guidance.",
    )

    duplicate_child = make_chunk(
        parent_id=100,
        tokens=100,
        text="Clinical treatment guidance.",
    )

    standalone = make_chunk(
        tokens=100,
        text="Clinical treatment guidance.",
    )

    report = audit_chunks(
        [
            parent,
            child,
            duplicate_child,
            standalone,
        ]
    )

    assert report["parent_chunks"] == 1
    assert report["child_chunks"] == 2
    assert report["standalone_chunks"] == 1

    assert report["duplicate_parent_chunks"] == 0
    assert report["duplicate_child_chunks"] == 1
    assert report["duplicate_standalone_chunks"] == 0


def test_audit_chunks_calculates_heading_coverage():
    chunks = [
        make_chunk(
            tokens=100,
            headings=["DR-TB Treatment"],
        ),
        make_chunk(
            tokens=120,
            headings=["DR-TB Treatment", "Monitoring"],
        ),
        make_chunk(
            tokens=150,
            headings=[],
        ),
        make_chunk(
            kind="parent",
            tokens=300,
            headings=[],
        ),
    ]

    report = audit_chunks(chunks)

    # Three retrieval chunks; two have heading metadata.
    assert report["heading_coverage_percent"] == 66.67
    assert report["missing_heading_chunks"] == 1
    assert report["parent_chunks"] == 1


def test_parent_headings_do_not_inflate_retrieval_heading_coverage():
    chunks = [
        make_chunk(tokens=100, headings=["Treatment"]),
        make_chunk(tokens=100, headings=[]),
        make_chunk(kind="parent", tokens=200, headings=["Parent heading"]),
    ]

    report = audit_chunks(chunks)

    assert report["retrieval_chunks_with_headings"] == 1
    assert report["missing_heading_chunks"] == 1
    assert report["heading_coverage_percent"] == 50.0
