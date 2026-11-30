from nikshaynavigator.ingest.chunk import (
    ChunkData,
    TextBlock,
    chunk_fixed,
    chunk_pages,
    chunk_structure,
    estimate_tokens,
    parse_blocks,
    split_large_block,
)
from nikshaynavigator.ingest.parse import ParsedPage


def test_estimate_tokens():
    assert estimate_tokens("a" * 400) == 100


def test_chunk_fixed_preserves_page_metadata():
    pages = [
        ParsedPage(
            page_no=1,
            text="This is a test document. " * 100,
            headings=["Chapter 1", "Introduction"],
        )
    ]

    chunks = chunk_fixed(pages, chunk_tokens=50, overlap=10)

    assert len(chunks) > 1
    assert all(isinstance(chunk, ChunkData) for chunk in chunks)
    assert all(chunk.page_no == 1 for chunk in chunks)
    assert all(chunk.headings == ["Chapter 1", "Introduction"] for chunk in chunks)
    assert [chunk.ordinal for chunk in chunks] == list(range(len(chunks)))


def test_parse_blocks_identifies_markdown_elements():
    text = """# Chapter 1

Introduction paragraph.

| Drug | Duration |
|---|---|
| Bdq | 6 months |

- First item
- Second item
"""

    blocks = parse_blocks(text)

    assert [block.kind for block in blocks] == [
        "heading",
        "paragraph",
        "table",
        "list",
    ]


def test_parse_blocks_preserves_mismatched_code_fence():
    fence = chr(96) * 3
    text = fence + "python\nprint(1)\n~~~\nprint(2)\n" + fence + "\nAfter code"

    blocks = parse_blocks(text)

    assert len(blocks) == 2
    assert blocks[0].kind == "code"
    assert "~~~" in blocks[0].text
    assert blocks[1].kind == "paragraph"
    assert blocks[1].text == "After code"


def test_chunk_structure_creates_parent_child_relationships():
    pages = [
        ParsedPage(
            page_no=1,
            text=(
                "# DR-TB Treatment\n\n"
                "BPaLM is recommended for eligible patients.\n\n"
                "| Drug | Duration |\n"
                "|---|---|\n"
                "| Bdq | 6 months |\n"
            ),
            headings=["DR-TB Treatment"],
        )
    ]

    chunks = chunk_structure(pages)

    parents = [chunk for chunk in chunks if chunk.kind == "parent"]
    children = [chunk for chunk in chunks if chunk.parent_ordinal is not None]

    assert len(parents) >= 1
    assert len(children) >= 1

    parent_ordinals = {chunk.ordinal for chunk in parents}

    for child in children:
        assert child.parent_ordinal in parent_ordinals

    assert any(chunk.kind == "table" for chunk in children)
    assert all(chunk.page_no == 1 for chunk in chunks)


def test_chunk_structure_creates_multiple_parent_groups():
    pages = [
        ParsedPage(
            page_no=1,
            text="\n\n".join(
                f"Section {i}. " + ("Treatment information " * 50) for i in range(4)
            ),
            headings=["Guideline"],
        )
    ]

    chunks = chunk_structure(
        pages,
        chunk_tokens=300,
        overlap=30,
        parent_tokens=400,
    )

    parents = [chunk for chunk in chunks if chunk.kind == "parent"]
    children = [chunk for chunk in chunks if chunk.parent_ordinal is not None]

    assert len(parents) > 1
    assert len(children) == 4

    parent_ordinals = {chunk.ordinal for chunk in parents}

    assert all(child.parent_ordinal in parent_ordinals for child in children)
    assert all(parent.tokens <= 400 for parent in parents)


def test_split_large_block_splits_oversized_paragraph():
    block = TextBlock(
        text="Treatment guidelines " * 200,
        kind="paragraph",
    )

    parts = split_large_block(
        block,
        chunk_tokens=100,
        overlap=20,
    )

    assert len(parts) > 1
    assert all(part.kind == "paragraph" for part in parts)
    assert all(part.text for part in parts)
    assert all(estimate_tokens(part.text) <= 100 for part in parts)


def test_chunk_pages_supports_fixed_strategy():
    pages = [
        ParsedPage(
            page_no=1,
            text="Treatment information. " * 100,
        )
    ]

    chunks = chunk_pages(pages, strategy="fixed")

    assert len(chunks) > 0
    assert all(chunk.kind == "text" for chunk in chunks)


def test_chunk_pages_rejects_invalid_strategy():
    import pytest

    with pytest.raises(ValueError, match="Unsupported chunking strategy"):
        chunk_pages([], strategy="invalid")


def test_chunk_structure_groups_short_paragraphs():
    pages = [
        ParsedPage(
            page_no=1,
            text=(
                "# TB Treatment\n\n"
                "First short paragraph.\n\n"
                "Second short paragraph.\n\n"
                "Third short paragraph."
            ),
            headings=["TB Treatment"],
        )
    ]

    chunks = chunk_structure(
        pages,
        chunk_tokens=100,
        overlap=10,
    )

    children = [chunk for chunk in chunks if chunk.parent_ordinal is not None]

    # Short paragraphs should be combined into a useful child chunk.
    assert len(children) == 1
    assert "First short paragraph." in children[0].text
    assert "Second short paragraph." in children[0].text
    assert "Third short paragraph." in children[0].text


def test_split_large_table_preserves_header():
    from nikshaynavigator.ingest.chunk import TextBlock, split_large_block

    table = TextBlock(
        text=(
            "| Drug | Duration |\n"
            "|---|---|\n"
            + "".join(f"| Medicine{i} | {i} months |\n" for i in range(30))
        ),
        kind="table",
    )

    parts = split_large_block(
        table,
        chunk_tokens=20,
        overlap=2,
    )

    assert len(parts) > 1

    for part in parts:
        assert part.kind == "table"
        assert "| Drug | Duration |" in part.text
        assert "|---|---|" in part.text


def test_chunk_structure_respects_parent_token_limit():
    pages = [
        ParsedPage(
            page_no=1,
            text="Tuberculosis treatment information. " * 100,
            headings=["TB Treatment"],
        )
    ]

    chunks = chunk_structure(
        pages,
        chunk_tokens=100,
        overlap=10,
        parent_tokens=50,
    )

    parents = [chunk for chunk in chunks if chunk.kind == "parent"]

    assert len(parents) > 0
    assert all(parent.tokens <= 50 for parent in parents)
