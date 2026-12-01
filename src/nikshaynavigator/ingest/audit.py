"""Quality auditing utilities for RAG chunks."""

SMALL_CHUNK_TOKENS = 40
MAX_RETRIEVAL_TOKENS = 400
MAX_PARENT_TOKENS = 1200


def audit_chunks(chunks) -> dict:
    """Return measurable quality issues, separated by chunk role."""

    chunks = list(chunks)

    report = {
        "total_chunks": len(chunks),
        "retrieval_chunks_with_headings": 0,
        "parent_chunks": 0,
        "child_chunks": 0,
        "standalone_chunks": 0,
        "small_chunks": 0,
        "oversized_retrieval_chunks": 0,
        "oversized_parent_chunks": 0,
        "invalid_page_chunks": 0,
        "empty_chunks": 0,
        "missing_heading_chunks": 0,
        "duplicate_child_chunks": 0,
        "duplicate_standalone_chunks": 0,
        "duplicate_parent_chunks": 0,
        "heading_coverage_percent": 0.0,
    }

    seen_hashes = {
        "child": set(),
        "standalone": set(),
        "parent": set(),
    }

    retrieval_chunks = 0
    chunks_with_headings = 0

    for chunk in chunks:
        is_parent = chunk.kind == "parent"
        is_child = chunk.parent_id is not None

        if is_parent:
            role = "parent"
            report["parent_chunks"] += 1
        elif is_child:
            role = "child"
            report["child_chunks"] += 1
        else:
            role = "standalone"
            report["standalone_chunks"] += 1

        if not is_parent:
            retrieval_chunks += 1

            if chunk.tokens < SMALL_CHUNK_TOKENS:
                report["small_chunks"] += 1

            if chunk.tokens > MAX_RETRIEVAL_TOKENS:
                report["oversized_retrieval_chunks"] += 1
        elif chunk.tokens > MAX_PARENT_TOKENS:
            report["oversized_parent_chunks"] += 1

        if chunk.page_no < 1:
            report["invalid_page_chunks"] += 1

        normalized_text = chunk.text.strip()

        if not normalized_text:
            report["empty_chunks"] += 1
            continue

        if not is_parent:
            if chunk.headings:
                chunks_with_headings += 1
                report["retrieval_chunks_with_headings"] += 1
            else:
                report["missing_heading_chunks"] += 1

        text_hash = normalized_text.casefold()

        duplicate_key = f"duplicate_{role}_chunks"

        if text_hash in seen_hashes[role]:
            report[duplicate_key] += 1
        else:
            seen_hashes[role].add(text_hash)

    if retrieval_chunks:
        report["heading_coverage_percent"] = round(
            chunks_with_headings / retrieval_chunks * 100,
            2,
        )

    return report
