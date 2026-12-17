"""Offline HTML byte accounting for React Server Components and static pages."""

from __future__ import annotations

import argparse
from array import array
from dataclasses import asdict, dataclass
import gzip
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

__version__ = "1.0.0"
MAX_INPUT_BYTES = 16 * 1024 * 1024
# Match a delivery envelope at the beginning of an executable inline script.
# Never evaluate, decode, or return the contents of a Flight frame.
_PUSH = re.compile(
    r"^\s*(?:self\.__next_f|\(\s*self\.__next_f\s*=\s*self\.__next_f\s*"
    r"\|\|\s*\[\s*\]\s*\))\s*\.push\s*\("
)
_JS = {"", "module", "text/javascript", "application/javascript",
       "text/ecmascript", "application/ecmascript"}
_TEXT_EXCLUDE = {"head", "script", "style", "template", "title", "noscript"}


@dataclass(frozen=True)
class Report:
    html_bytes: int
    gzip_bytes: int
    head_bytes: int | None
    main_end_byte: int | None
    first_h1_byte: int | None
    text_bytes: int
    style_bytes: int
    inline_script_bytes: int
    external_script_tag_bytes: int
    flight_bytes: int
    flight_blocks: int
    json_ld_bytes: int
    other_inline_bytes: int
    other_html_bytes: int


class _Inspector(HTMLParser):
    def __init__(self, source: str):
        super().__init__(convert_charrefs=True)
        self.source = source
        self.lines = array('I', [0])
        self.lines.extend(m.end() for m in re.finditer("\n", source))
        self.open_block: tuple[str, int, int, dict] | None = None
        self.suppressed: list[str] = []
        self.head_start = self.head_size = self.main_end = self.h1 = None
        self.inline = self.external = self.flight = self.blocks = 0
        self.styles = self.structured = self.text = 0
        self.seen_text = self.pending_space = False

    def index(self) -> int:
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def size(self, start: int, end: int) -> int:
        return len(self.source[start:end].encode("utf-8"))

    def handle_starttag(self, tag, attrs):
        if tag in _TEXT_EXCLUDE:
            self.suppressed.append(tag)
        if tag == "h1" and self.h1 is None and not self.suppressed:
            self.h1 = self.size(0, self.index())
        if tag == "head" and self.head_start is None:
            self.head_start = self.index()
        if tag in {"script", "style"}:
            start = self.index()
            self.open_block = (tag, start, start + len(self.get_starttag_text()), dict(attrs))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        if self.suppressed or not data:
            return
        # Collapse whitespace across inline tags without retaining body text.
        normalized = " ".join(data.split())
        if normalized:
            if self.seen_text and (self.pending_space or data[0].isspace()):
                self.text += 1
            self.seen_text = True
            self.text += len(normalized.encode("utf-8"))
        self.pending_space = data[-1].isspace()

    def handle_endtag(self, tag):
        if tag in _TEXT_EXCLUDE and self.suppressed and self.suppressed[-1] == tag:
            self.suppressed.pop()
        if tag not in {"script", "style", "main", "head"}:
            return
        start = self.index()
        stop = self.source.find(">", start) + 1
        if tag == "head" and self.head_start is not None and self.head_size is None:
            self.head_size = self.size(self.head_start, stop)
        if tag == "main" and self.main_end is None and not self.suppressed:
            self.main_end = self.size(0, stop)
        if not self.open_block or self.open_block[0] != tag:
            return
        _, left, content, attrs = self.open_block
        self.open_block = None
        span = self.size(left, stop)
        if tag == "style":
            self.styles += span
        elif "src" in attrs:
            self.external += span
        else:
            self.inline += span
            mime = (attrs.get("type") or "").partition(";")[0].strip().lower()
            if mime == "application/ld+json":
                self.structured += span
            elif mime in _JS and _PUSH.match(self.source[content:start]):
                self.flight += span
                self.blocks += 1


def analyze(html: str | bytes) -> Report:
    """Inspect one UTF-8 document. Sizes include tag markup. No network access."""
    if not isinstance(html, (bytes, str)):
        raise TypeError("Expected a string or bytes")
    if len(html) > MAX_INPUT_BYTES:
        raise ValueError("Input exceeds 16 MiB")
    raw = html.encode("utf-8") if isinstance(html, str) else html
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Input exceeds 16 MiB")
    if not raw.strip():
        raise ValueError("Empty input")
    inspector = _Inspector(raw.decode("utf-8"))
    inspector.feed(inspector.source)
    inspector.close()
    if inspector.open_block is not None:
        raise ValueError("Incomplete script or style block")
    return Report(
        html_bytes=len(raw),
        gzip_bytes=len(gzip.compress(raw, compresslevel=6, mtime=0)),
        head_bytes=inspector.head_size,
        main_end_byte=inspector.main_end,
        first_h1_byte=inspector.h1,
        text_bytes=inspector.text,
        style_bytes=inspector.styles,
        inline_script_bytes=inspector.inline,
        external_script_tag_bytes=inspector.external,
        flight_bytes=inspector.flight,
        flight_blocks=inspector.blocks,
        json_ld_bytes=inspector.structured,
        other_inline_bytes=inspector.inline - inspector.flight - inspector.structured,
        other_html_bytes=len(raw) - inspector.styles - inspector.inline - inspector.external,
    )


_LIMITS = ("html_bytes", "flight_bytes", "style_bytes", "gzip_bytes")


def _limit(value: str) -> int:
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("Expected a non-negative integer")
    return n


def main(argv=None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", nargs="?", default="-", help="UTF-8 file or - for stdin")
    cli.add_argument("--json", action="store_true", help="Emit machine-readable totals")
    cli.add_argument("--version", action="version", version=__version__)
    for key in _LIMITS:
        cli.add_argument("--max-" + key.replace("_", "-"), type=_limit, metavar="N")
    args = cli.parse_args(argv)
    try:
        if args.input == "-":
            raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        else:
            path = Path(args.input)
            if not path.is_file():
                raise ValueError("Expected a regular file")
            with path.open("rb") as handle:
                raw = handle.read(MAX_INPUT_BYTES + 1)
        metrics = asdict(analyze(raw))
    except (OSError, ValueError, AssertionError, OverflowError):
        print("Cannot inspect input. Check file access, UTF-8, size and closed tags.", file=sys.stderr)
        return 2
    limits = {k: getattr(args, "max_" + k) for k in _LIMITS}
    failed = [k for k in _LIMITS if limits[k] is not None and metrics[k] > limits[k]]
    if args.json:
        print(json.dumps({"version": __version__, "metrics": metrics, "exceeded": failed},
                         sort_keys=True))
    else:
        for key, value in metrics.items():
            print(f"{key:28s} {value if value is not None else 'unknown'}")
        if failed:
            print("Exceeded " + ", ".join(failed), file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
