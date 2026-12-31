"""Isolated document parsing with wall-clock and POSIX resource limits."""
from __future__ import annotations

import multiprocessing
import os
from pathlib import Path
import time

PARSER_TIMEOUT_SECONDS = 30.0
PARSER_CPU_SECONDS = 15
PARSER_MEMORY_BYTES = 1024 * 1024 * 1024


def _parse_child(connection, path: str) -> None:
    """Run untrusted-format parsers in a disposable child process."""
    try:
        if os.name == "posix":
            import resource

            resource.setrlimit(resource.RLIMIT_CPU, (PARSER_CPU_SECONDS, PARSER_CPU_SECONDS + 1))
            resource.setrlimit(resource.RLIMIT_AS, (PARSER_MEMORY_BYTES, PARSER_MEMORY_BYTES))
            resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        from .ingestion import read_document

        content = read_document(path)
        if len(content) > 2_000_000:
            raise ValueError("Extracted document text exceeds the 2,000,000 character limit")
        connection.send(("ok", content))
    except BaseException as exc:
        try:
            connection.send(("error", type(exc).__name__, str(exc)[:1000]))
        except (BrokenPipeError, EOFError, OSError):
            pass
    finally:
        connection.close()


def read_document_isolated(
    path: str | Path, *, timeout_seconds: float = PARSER_TIMEOUT_SECONDS
) -> str:
    """Parse a document in a child process with a hard wall-clock deadline.

    POSIX children additionally receive CPU, address-space and file-descriptor
    limits. On non-POSIX systems process isolation and the wall-clock deadline
    still apply; OS-level CPU/memory limits must be configured by the operator.
    """
    if timeout_seconds <= 0:
        raise ValueError("Parser timeout must be positive")
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_parse_child, args=(child, str(Path(path))))
    started = time.monotonic()
    try:
        process.start()
        child.close()
        remaining = max(0.0, timeout_seconds - (time.monotonic() - started))
        if not parent.poll(remaining):
            process.terminate()
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=2)
            raise ValueError("Document parsing exceeded the 30-second processing time limit")
        try:
            result = parent.recv()
        except EOFError as exc:
            process.join(timeout=1)
            raise ValueError("Document parser process exited without a result") from exc
        process.join(timeout=2)
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        if result[0] == "ok":
            return result[1]
        _, error_type, message = result
        raise ValueError(f"Document parser rejected the file ({error_type}): {message}")
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=2)
        parent.close()
        child.close()
        process.close()
