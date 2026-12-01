"""Document chunking utilities for NikshayNavigator."""

import re
from dataclasses import dataclass, field

from nikshaynavigator.ingest.parse import ParsedPage

# Approximate tokenization: 4 characters per token.
CHARS_PER_TOKEN = 4

# Default chunking configuration.
DEFAULT_CHUNK_TOKENS = 400
DEFAULT_CHUNK_OVERLAP = 60

# Structure-aware parent/child configuration.
PARENT_TOKENS = 1200


@dataclass
class ChunkData:
    """Represents a chunk generated from a parsed document."""

    text: str
    ordinal: int
    kind: str
    page_no: int
    page_end: int
    headings: list[str] = field(default_factory=list)
    tokens: int = 0
    parent_ordinal: int | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class TextBlock:
    """Represents a structural block extracted from document text."""

    text: str
    kind: str
    metadata: dict = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Estimate token count using approximately four characters per token."""
    return max(1, (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN)


def parse_blocks(text: str) -> list[TextBlock]:
    """Identify headings, paragraphs, tables, lists and code blocks."""

    lines = text.splitlines()
    blocks = []
    current_lines = []
    current_kind = "paragraph"
    fence_char = None
    fence_length = 0

    def flush():
        if current_lines:
            blocks.append(
                TextBlock(
                    text="\n".join(current_lines).strip(),
                    kind=current_kind,
                )
            )
            current_lines.clear()

    for line in lines:
        stripped = line.strip()

        if fence_char:
            current_lines.append(line)

            closing = re.match(r"^(`+|~+)\s*$", stripped)

            if (
                closing
                and closing.group(1)[0] == fence_char
                and len(closing.group(1)) >= fence_length
            ):
                flush()
                fence_char = None
                fence_length = 0

            continue

        if not stripped:
            flush()
            continue

        fence = re.match(r"^(`{3,}|~{3,})", stripped)

        if fence:
            flush()
            fence_char = fence.group(1)[0]
            fence_length = len(fence.group(1))
            current_kind = "code"
            current_lines.append(line)
            continue

        if re.match(r"^#{1,6}\s+", stripped):
            flush()
            blocks.append(TextBlock(text=stripped, kind="heading"))
            continue

        if stripped.startswith("|"):
            if current_kind != "table":
                flush()
                current_kind = "table"

            current_lines.append(line)
            continue

        is_list = stripped.startswith(("- ", "* ", "+ ")) or (
            len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in ".)"
        )

        if is_list:
            if current_kind != "list":
                flush()
                current_kind = "list"

            current_lines.append(line)
            continue

        if current_kind != "paragraph":
            flush()
            current_kind = "paragraph"

        current_lines.append(line)

    flush()

    return blocks


def split_table_row(
    row: str,
    header: str,
    separator: str,
    chunk_tokens: int,
    row_index: int,
) -> list[TextBlock]:
    """Split oversized table cells while preserving all columns and context."""

    cells = [cell.strip() for cell in row.strip("|").split("|")]

    if len(cells) < 2:
        return [TextBlock(text=f"{header}\n{separator}\n{row}", kind="table")]

    prefix = f"{header}\n{separator}\n"
    row_overhead = 3 * len(cells) + 1
    available = chunk_tokens * CHARS_PER_TOKEN - len(prefix) - row_overhead

    if available <= 0:
        raise ValueError("Table headers exceed the configured chunk budget.")

    # Preserve short cells and split the longest cells first.
    split_indexes = set()
    remaining_size = sum(len(cell) for cell in cells)

    for index in sorted(
        range(len(cells)),
        key=lambda i: len(cells[i]),
        reverse=True,
    ):
        if remaining_size <= available:
            break

        split_indexes.add(index)
        remaining_size -= len(cells[index])

    if not split_indexes:
        return [TextBlock(text=f"{prefix}{row}", kind="table")]

    cell_limit = (available - remaining_size) // len(split_indexes)

    if cell_limit <= 0:
        raise ValueError("Table context exceeds the configured chunk budget.")

    def split_cell(value: str) -> list[str]:
        words = value.split()
        parts = []
        current = ""

        for word in words:
            if len(word) > cell_limit:
                if current:
                    parts.append(current)
                    current = ""

                parts.extend(
                    word[i : i + cell_limit] for i in range(0, len(word), cell_limit)
                )
                continue

            candidate = f"{current} {word}".strip()

            if current and len(candidate) > cell_limit:
                parts.append(current)
                current = word
            else:
                current = candidate

        if current:
            parts.append(current)

        return parts or [""]

    split_cells = {index: split_cell(cells[index]) for index in split_indexes}

    total = max(len(parts) for parts in split_cells.values())
    chunks = []

    for continuation in range(total):
        output_cells = []

        for index, value in enumerate(cells):
            if index in split_cells:
                parts = split_cells[index]
                output_cells.append(
                    parts[continuation] if continuation < len(parts) else ""
                )
            else:
                output_cells.append(value)

        table_row = "| " + " | ".join(output_cells) + " |"

        chunks.append(
            TextBlock(
                text=f"{prefix}{table_row}",
                kind="table",
                metadata={
                    "table_row_index": row_index,
                    "continuation_index": continuation,
                    "continuation_total": total,
                },
            )
        )

    return chunks


def split_table_block(
    text: str,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
) -> list[TextBlock]:
    """Split Markdown tables while preserving headers and row context."""

    lines = [line.strip() for line in text.splitlines() if line.strip()]

    if len(lines) < 3 or not lines[0].startswith("|"):
        return [TextBlock(text=text, kind="table")]

    header, separator = lines[:2]

    if not separator.startswith("|") or "---" not in separator:
        return [TextBlock(text=text, kind="table")]

    chunks = []
    current_rows = []
    current_tokens = estimate_tokens(f"{header}\n{separator}")

    def flush():
        nonlocal current_rows, current_tokens

        if current_rows:
            chunks.append(
                TextBlock(
                    text=f"{header}\n{separator}\n" + "\n".join(current_rows),
                    kind="table",
                )
            )
            current_rows = []
            current_tokens = estimate_tokens(f"{header}\n{separator}")

    for row_index, row in enumerate(lines[2:]):
        row_tokens = estimate_tokens(f"{header}\n{separator}\n{row}")

        if row_tokens > chunk_tokens:
            flush()
            chunks.extend(
                split_table_row(
                    row=row,
                    header=header,
                    separator=separator,
                    chunk_tokens=chunk_tokens,
                    row_index=row_index,
                )
            )
            continue

        if current_rows and current_tokens + estimate_tokens(row) > chunk_tokens:
            flush()

        current_rows.append(row)
        current_tokens += estimate_tokens(row)

    flush()
    return chunks


def split_blocks(
    text: str,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Split text into overlapping blocks using approximate token limits."""

    if chunk_tokens <= 0:
        raise ValueError("chunk_tokens must be positive")

    if overlap < 0 or overlap >= chunk_tokens:
        raise ValueError("overlap must be non-negative and smaller than chunk_tokens")

    words = text.split()

    if not words:
        return []

    max_chars = chunk_tokens * CHARS_PER_TOKEN
    overlap_chars = overlap * CHARS_PER_TOKEN

    chunks = []
    current_words = []
    current_chars = 0

    for word in words:
        added_chars = len(word) + (1 if current_words else 0)

        if current_words and current_chars + added_chars > max_chars:
            chunks.append(" ".join(current_words))

            overlap_words = []
            overlap_size = 0

            for previous_word in reversed(current_words):
                added = len(previous_word) + (1 if overlap_words else 0)

                if overlap_size + added > overlap_chars:
                    break

                overlap_words.insert(0, previous_word)
                overlap_size += added

            current_words = overlap_words
            current_chars = overlap_size

            added_chars = len(word) + (1 if current_words else 0)

        current_words.append(word)
        current_chars += added_chars

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks


def split_large_block(
    block: TextBlock,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[TextBlock]:
    """Split oversized blocks while preserving their original type."""

    if estimate_tokens(block.text) <= chunk_tokens:
        return [block]

    if block.kind == "table":
        return split_table_block(
            block.text,
            chunk_tokens=chunk_tokens,
        )

    parts = split_blocks(
        block.text,
        chunk_tokens=chunk_tokens,
        overlap=overlap,
    )

    return [TextBlock(text=part, kind=block.kind) for part in parts]


def chunk_fixed(
    pages: list[ParsedPage],
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[ChunkData]:
    """Create fixed-size chunks from parsed document pages."""

    chunks = []
    ordinal = 0

    for page in pages:
        page_chunks = split_blocks(
            page.text,
            chunk_tokens=chunk_tokens,
            overlap=overlap,
        )

        for text in page_chunks:
            chunks.append(
                ChunkData(
                    text=text,
                    ordinal=ordinal,
                    kind="text",
                    page_no=page.page_no,
                    page_end=page.page_no,
                    headings=page.headings.copy(),
                    tokens=estimate_tokens(text),
                )
            )

            ordinal += 1

    return chunks


def group_child_blocks(
    blocks: list[TextBlock],
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
) -> list[TextBlock]:
    """Combine related blocks toward the configured child chunk budget."""

    if chunk_tokens <= 0:
        raise ValueError("chunk_tokens must be positive")

    grouped = []
    current_blocks = []
    current_tokens = 0

    def flush():
        nonlocal current_blocks, current_tokens

        if not current_blocks:
            return

        grouped.append(
            TextBlock(
                text="\n\n".join(item.text for item in current_blocks),
                kind=(
                    current_blocks[0].kind if len(current_blocks) == 1 else "content"
                ),
            )
        )

        current_blocks = []
        current_tokens = 0

    for block in blocks:
        # Keep tables and code blocks as independent structural chunks.
        if block.kind in {"table", "code"}:
            flush()
            grouped.append(block)
            continue

        block_tokens = estimate_tokens(block.text)

        if current_blocks and current_tokens + block_tokens > chunk_tokens:
            flush()

        current_blocks.append(block)
        current_tokens += block_tokens

        # Flush only when the target budget is reached.
        if current_tokens >= chunk_tokens:
            flush()

    flush()

    return grouped


def chunk_structure(
    pages: list[ParsedPage],
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
    parent_tokens: int = PARENT_TOKENS,
) -> list[ChunkData]:
    """Create structure-aware parent and child chunks."""

    if chunk_tokens <= 0:
        raise ValueError("chunk_tokens must be positive")

    if parent_tokens <= 0:
        raise ValueError("parent_tokens must be positive")

    if overlap < 0 or overlap >= chunk_tokens:
        raise ValueError("overlap must be non-negative and smaller than chunk_tokens")

    # A child must never exceed the parent token budget.
    effective_chunk_tokens = min(chunk_tokens, parent_tokens)

    # Keep overlap valid when the effective chunk size is reduced.
    effective_overlap = min(overlap, effective_chunk_tokens - 1)

    chunks = []
    ordinal = 0

    for page in pages:
        blocks = parse_blocks(page.text)

        # Split blocks using the effective child token limit.
        child_blocks = []

        for block in blocks:
            child_blocks.extend(
                split_large_block(
                    block,
                    chunk_tokens=effective_chunk_tokens,
                    overlap=effective_overlap,
                )
            )

        if not child_blocks:
            continue

        # Combine short structural blocks into meaningful child chunks.
        child_blocks = group_child_blocks(
            child_blocks,
            chunk_tokens=effective_chunk_tokens,
        )

        # Group related blocks into parent chunks.
        parent_groups = []
        current_group = []
        current_tokens = 0

        for block in child_blocks:
            block_tokens = estimate_tokens(block.text)

            if current_group and current_tokens + block_tokens > parent_tokens:
                parent_groups.append(current_group)
                current_group = []
                current_tokens = 0

            current_group.append(block)
            current_tokens += block_tokens

            # Defensive flush: do not allow a parent to exceed its limit.
            if current_tokens >= parent_tokens:
                parent_groups.append(current_group)
                current_group = []
                current_tokens = 0

        if current_group:
            parent_groups.append(current_group)

        # Create one parent and its children.
        for group in parent_groups:
            parent_text = "\n\n".join(block.text for block in group)

            current_parent_ordinal = ordinal

            chunks.append(
                ChunkData(
                    text=parent_text,
                    ordinal=ordinal,
                    kind="parent",
                    page_no=page.page_no,
                    page_end=page.page_no,
                    headings=page.headings.copy(),
                    tokens=estimate_tokens(parent_text),
                    metadata={},
                )
            )

            ordinal += 1

            for block in group:
                chunks.append(
                    ChunkData(
                        text=block.text,
                        ordinal=ordinal,
                        kind=block.kind,
                        page_no=page.page_no,
                        page_end=page.page_no,
                        headings=page.headings.copy(),
                        tokens=estimate_tokens(block.text),
                        parent_ordinal=current_parent_ordinal,
                        metadata=block.metadata.copy(),
                    )
                )

                ordinal += 1

    return chunks


def chunk_pages(
    pages: list[ParsedPage],
    strategy: str = "structure",
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[ChunkData]:
    """Generate document chunks using the selected strategy."""

    if strategy == "fixed":
        return chunk_fixed(
            pages,
            chunk_tokens=chunk_tokens,
            overlap=overlap,
        )

    if strategy == "structure":
        return chunk_structure(
            pages,
            chunk_tokens=chunk_tokens,
            overlap=overlap,
        )

    raise ValueError(f"Unsupported chunking strategy: {strategy}")
