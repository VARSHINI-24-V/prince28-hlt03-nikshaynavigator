"""Week 2 self-check for NikshayNavigator.

Run from the project root:
    uv run python scripts/check_week2.py
    uv run python scripts/check_week2.py https://your-app.onrender.com

Standard-library only. The script reads local files/Git state, runs unit tests,
and optionally performs a small live smoke check (including one model call).
It does not modify project files or Git state.
"""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path.cwd()
OK, BAD, WARN = "  ok ", "  ✗  ", "  !  "
LABELS = {"docs", "personal", "off_topic"}
KEY_SHAPES = r"AIza[0-9A-Za-z_-]{35}|gsk_[0-9A-Za-z]{30,}"
results: list[tuple[str, bool]] = []


def check(
    day: str, label: str, passed: bool, hint: str = "", *, warn_only: bool = False
) -> None:
    mark = OK if passed else (WARN if warn_only else BAD)
    print(f"{mark}{label}" + ("" if passed or not hint else f"\n       → {hint}"))
    if not warn_only:
        results.append((day, passed))


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, check=False)


def exists(path: str) -> bool:
    return (ROOT / path).is_file()


def read_text(path: str) -> str:
    file_path = ROOT / path
    return (
        file_path.read_text(encoding="utf-8", errors="replace")
        if file_path.is_file()
        else ""
    )


def call(
    url: str, body: dict[str, Any] | None = None, timeout: int = 90
) -> tuple[int, Any]:
    """GET, or POST when a body is supplied. Return HTTP status and JSON body."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            try:
                return response.status, json.loads(raw or b"null")
            except ValueError:
                return response.status, None
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw or b"null")
        except ValueError:
            return error.code, None


def main() -> int:
    live = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else None
    if not exists("pyproject.toml"):
        print(
            "Run this script from your project folder (the folder containing pyproject.toml)."
        )
        return 2

    pyproject = tomllib.loads(read_text("pyproject.toml"))
    package = pyproject["project"]["name"].replace("-", "_")
    dependencies = " ".join(pyproject["project"].get("dependencies", [])).lower()
    notes = read_text("NOTES.md")
    readme = read_text("README.md")
    tracked_result = run(["git", "ls-files"])
    tracked = set(tracked_result.stdout.splitlines())
    migrations_dir = ROOT / "migrations" / "versions"
    migration_text = (
        "\n".join(
            path.read_text(encoding="utf-8", errors="replace")
            for path in migrations_dir.glob("*.py")
        )
        if migrations_dir.exists()
        else ""
    )

    print("\nD06 · collecting your corpus  (D06 Build Lab)")
    for path in [
        f"src/{package}/ingest/fetch.py",
        "scripts/fetch.py",
        "DATASET.md",
        "docs/CAPACITY.md",
    ]:
        # Either downloader location is acceptable; the documentation files are required.
        if path in (f"src/{package}/ingest/fetch.py", "scripts/fetch.py"):
            continue
        check("D06", path, exists(path), "missing: see the D06 Build Lab")
    check(
        "D06",
        "a downloader exists",
        exists(f"src/{package}/ingest/fetch.py") or exists("scripts/fetch.py"),
        "expected src/nikshaynavigator/ingest/fetch.py or scripts/fetch.py",
    )
    downloaded = 0
    for line in read_text("data/manifest.jsonl").splitlines():
        with contextlib.suppress(ValueError, TypeError):
            downloaded += json.loads(line).get("status") == "downloaded"
    check(
        "D06",
        f"data/manifest.jsonl lists downloaded files ({downloaded} found)",
        downloaded > 0,
        "run the downloader and commit data/manifest.jsonl",
    )
    raw_files = [path for path in tracked if path.startswith("data/raw/")]
    check(
        "D06",
        "data/raw/ is NOT committed",
        not raw_files,
        "git rm -r --cached data/raw",
    )

    print("\nD07 · parsing  (D07 Build Lab)")
    for path in [
        f"src/{package}/ingest/parse.py",
        f"src/{package}/ingest/store.py",
        "scripts/parse_corpus.py",
    ]:
        check("D07", path, exists(path), "missing: see the D07 Build Lab")
    check(
        "D07",
        "a migration creates parse_failures",
        "parse_failures" in migration_text,
        'uv run alembic revision --autogenerate -m "add page headings and parse_failures"',
    )
    pinned = re.search(r"pymupdf[^\n]*<\s*2", dependencies) is not None
    check(
        "D07", "pymupdf is pinned below version 2", pinned, 'uv add "pymupdf>=1.26,<2"'
    )
    check(
        "D07",
        "NOTES.md has the parser comparison marker",
        "<!-- parsers:start -->" in notes,
        "add <!-- parsers:start --> immediately before the parser comparison section",
    )

    print("\nD08 · LLM gateway  (D08 Build Lab)")
    for path in [f"src/{package}/llm/gateway.py", f"src/{package}/api/routes/chat.py"]:
        check("D08", path, exists(path), "missing: see the D08 Build Lab")
    system_prompt = read_text("prompts/chat_system_v1.md")
    check(
        "D08",
        'prompts/chat_system_v1.md allows "I am not sure"',
        "not sure" in system_prompt.lower(),
        "add a safe uncertainty instruction to prompts/chat_system_v1.md",
    )
    check(
        "D08",
        "a migration creates llm_calls",
        "llm_calls" in migration_text,
        "D08 Milestone 2",
    )
    env_example = read_text(".env.example")
    empty_keys = all(
        re.search(rf"^{name}=[ \t]*$", env_example, flags=re.MULTILINE)
        for name in ("GEMINI_API_KEY", "GROQ_API_KEY")
    )
    check(
        "D08",
        ".env.example names both keys, with empty values",
        empty_keys,
        "set GEMINI_API_KEY= and GROQ_API_KEY= with nothing after the equals sign",
    )
    leaked_result = run(["git", "grep", "-I", "-l", "-E", KEY_SHAPES])
    leaked = leaked_result.stdout.splitlines()
    env_tracked = ".env" in tracked
    check(
        "D08",
        "no model key in any committed file",
        not env_tracked and not leaked,
        f"possible key found in {leaked or ['.env']}; revoke it and create a new key if it is real",
    )
    check(
        "D08",
        "the Dockerfile copies prompts/",
        "prompts ./prompts" in read_text("Dockerfile"),
        "add: COPY --chown=app:app prompts ./prompts",
    )

    print("\nD09 · prompts and structured output  (D09 Build Lab)")
    prompt_dir = ROOT / "prompts"
    classifier_prompts = (
        sorted(path.name for path in prompt_dir.glob("classify_v*.md"))
        if prompt_dir.exists()
        else []
    )
    check(
        "D09",
        f"3+ router prompts in prompts/ ({len(classifier_prompts)} found)",
        len(classifier_prompts) >= 3,
        "create classify_v1.md, classify_v2.md and classify_v3.md",
    )
    unfinished = [
        name for name in classifier_prompts if "TODO" in read_text(f"prompts/{name}")
    ]
    check(
        "D09",
        "no TODO left in the router prompts",
        not unfinished,
        f"finish the examples in {unfinished}",
        warn_only=True,
    )
    rows: list[dict[str, Any]] = []
    todo_count = 0
    for line in read_text("eval/prompt_testset.jsonl").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("label") in LABELS and row.get("question"):
            rows.append(row)
            todo_count += "TODO" in row["question"]
    ready = len(rows) - todo_count
    check(
        "D09",
        f"eval/prompt_testset.jsonl has 20 labelled questions ({ready} ready)",
        ready >= 20,
        f"{todo_count} lines still say TODO"
        if todo_count
        else "use one JSON object per line and the three required labels",
    )
    for path in [f"src/{package}/llm/extract.py", f"src/{package}/llm/doc_meta.py"]:
        check("D09", path, exists(path), "missing: see the D09 Build Lab")
    extract_prompts = (
        list(prompt_dir.glob("extract_v*.md")) if prompt_dir.exists() else []
    )
    check(
        "D09",
        "an extract prompt exists (prompts/extract_v*.md)",
        bool(extract_prompts),
        "D09 Milestone 4",
    )
    check(
        "D09",
        "NOTES.md has the prompt comparison marker",
        "<!-- prompts:start -->" in notes,
        "add <!-- prompts:start --> before the classifier prompt benchmark results",
    )

    print("\nD10 · queue and worker  (D10 Build Lab)")
    for path in [
        f"src/{package}/workers/ingest.py",
        f"src/{package}/api/routes/ingest.py",
    ]:
        check("D10", path, exists(path), "missing: see the D10 Build Lab")
    check(
        "D10",
        "a migration creates ingest_items",
        "ingest_items" in migration_text,
        "D10 Milestone 1",
    )
    compose = read_text("docker-compose.yml")
    check(
        "D10",
        "docker-compose.yml has a worker service",
        re.search(r"^  worker:", compose, flags=re.MULTILINE) is not None,
        "add the worker service in D10 Milestone 6",
    )
    report = read_text("docs/INGEST_REPORT.md")
    report_is_tracked = "docs/INGEST_REPORT.md" in tracked
    check(
        "D10",
        "docs/INGEST_REPORT.md is generated and committed",
        "<!-- generated:start -->" in report and report_is_tracked,
        "update the report generator markers, regenerate the report, then commit both files",
    )
    tags = run(["git", "tag", "--list", "week-2"]).stdout.strip().splitlines()
    check(
        "D10",
        "tag week-2 exists",
        "week-2" in tags,
        "create and push the week-2 tag from main after all checks pass",
    )

    print("\nTests")
    tests = run(["uv", "run", "pytest", "tests/unit"])
    test_output = tests.stdout + "\n" + tests.stderr
    summary = re.search(r"\d+ (?:passed|failed|error)[^\n]*", test_output)
    check(
        "TESTS",
        f"unit tests pass ({summary.group(0) if summary else 'no test summary'})",
        tests.returncode == 0,
        "run uv run poe test and read the FIRST failure",
    )

    readme_url = re.search(r"https://[\w.-]+\.onrender\.com", readme)
    if live or readme_url:
        base = live or readme_url.group(0)
        print(
            f"\nLive · {base}  (the first request may take a minute if Render was asleep)"
        )
        try:
            status, body = call(f"{base}/health")
            version = str(body.get("version"))[:7] if isinstance(body, dict) else "?"
            check(
                "LIVE",
                f"/health → {status}, version {version}",
                status == 200,
                "check Render → Logs",
            )

            status, body = call(
                f"{base}/v1/chat", {"message": "Reply with OK.", "stream": False}
            )
            provider = body.get("provider") if isinstance(body, dict) else None
            check(
                "LIVE",
                f"POST /v1/chat → {status}"
                + (f", answered by {provider}" if provider else ""),
                status == 200 and bool(provider),
                "check provider configuration and Render logs; a fallback provider is acceptable",
            )

            status, body = call(f"{base}/v1/usage")
            calls = body.get("calls", 0) if isinstance(body, dict) else 0
            check(
                "LIVE",
                f"/v1/usage → {status}, {calls} model calls this week",
                status == 200 and calls > 0,
                "check the llm_calls migration and usage endpoint",
            )

            status, _ = call(f"{base}/v1/ingest", {"limit": 1})
            hints = {
                200: "DANGER: unauthenticated ingestion may be enabled; set ADMIN_TOKEN in Render",
                202: "DANGER: unauthenticated ingestion may be enabled; set ADMIN_TOKEN in Render",
                401: "",
                403: "check the endpoint's expected authentication response and ADMIN_TOKEN",
                404: "the ingestion route is not deployed; check the D10 deployment",
            }
            check(
                "LIVE",
                f"POST /v1/ingest without a token → {status}",
                status == 401,
                hints.get(status, "check Render logs"),
            )

            status, body = call(f"{base}/v1/ingest/dead-letter")
            count = body.get("count", "?") if isinstance(body, dict) else "?"
            check(
                "LIVE",
                f"/v1/ingest/dead-letter → {status} ({count} items)",
                status == 200,
                "check D10 dead-letter endpoint",
            )
        except Exception as error:  # noqa: BLE001 - live failures should be reported as a failed check
            check("LIVE", "the live URL answers", False, f"{error}: open Render → Logs")

    total = len(results)
    passed = sum(ok for _, ok in results)
    print(f"\n{passed} of {total} checks passed.")
    for day in ["D06", "D07", "D08", "D09", "D10", "TESTS", "LIVE"]:
        missing = [ok for section, ok in results if section == day and not ok]
        if missing:
            print(
                f"Start with {day}: it has {len(missing)} open item(s). Later days build on it."
            )
            break
    else:
        print("Week 2 is complete. 🚀")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
