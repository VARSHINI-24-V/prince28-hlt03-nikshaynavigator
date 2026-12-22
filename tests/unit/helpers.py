from nikshaynavigator.retrieval.vector import Hit


def make_hit(
    *,
    chunk_id: int = 1,
    document_id: int = 10,
    document: str = "NTEP Guidelines 2025",
    page_no: int = 12,
    kind: str = "guideline",
    text: str = "NTEP recommends a molecular diagnostic test.",
    score: float = 0.87,
    metadata: dict | None = None,
) -> Hit:
    """Build a predictable search hit for API tests."""
    return Hit(
        chunk_id=chunk_id,
        document_id=document_id,
        document=document,
        url="https://tbcindia.mohfw.gov.in/guidelines/",
        page_no=page_no,
        page_end=page_no,
        headings=["Diagnosis", "Testing"],
        kind=kind,
        text=text,
        score=score,
        metadata=metadata or {"doc_kind": "guideline", "year": 2025},
    )
