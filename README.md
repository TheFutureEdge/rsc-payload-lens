# RSC Payload Lens

Find out how much of a saved HTML response is inline React Server Components
data, CSS or other markup. Give each part its own byte budget in CI.
The Python module and command run offline with no runtime dependencies.

A page can be small after gzip yet carry megabytes of decoded markup.
This tool measures both. Its Flight counter recognizes Next.js inline
delivery scripts. It does not inspect the contents of a frame.

## Try the example

Use Python 3.11 or newer. Run from this checkout with no installation.

```sh
python -m rsc_payload_lens examples/sample.html
python -m rsc_payload_lens --json --max-html-bytes 1000 < examples/sample.html
python -m rsc_payload_lens examples/sample.html --max-flight-bytes 0
```

The [synthetic orchard](examples/sample.html) includes two Flight blocks.
The first budget passes. The last command exits 1 because the page includes
inline Flight data. To use the installed command, download the wheel from
[the release](https://github.com/TheFutureEdge/rsc-payload-lens/releases/tag/v1.0.0).

```sh
python -m pip install --no-deps ./rsc_payload_lens-1.0.0-py3-none-any.whl
rsc-payload-lens --json --max-html-bytes 1500000 --max-style-bytes 200000 page.html
```

Use a saved UTF-8 HTML response after HTTP decompression. Omit the path
or supply a single dash for standard input. For machine output, read the
`metrics` object and the `exceeded` list. The output includes the version.

| Exit | Meaning |
| --- | --- |
| 0 | All configured limits passed, including equality. |
| 1 | At least one budget was exceeded. |
| 2 | Invalid option, unreadable input, invalid UTF-8, empty or oversized document, or an unclosed script or style block. |

The four optional limits are `--max-html-bytes`, `--max-gzip-bytes`,
`--max-flight-bytes` and `--max-style-bytes`. Select limits for your pages.
They are project guardrails and do not predict search rankings.

## Read the numbers

| Metric | Interpretation |
| --- | --- |
| `html_bytes`, `gzip_bytes` | Input length in UTF-8 and a local gzip level 6 estimate. Actual wire compression can differ. |
| `head_bytes` | First explicit head including both tags. |
| `first_h1_byte`, `main_end_byte` | Zero-based byte offset of the first H1 and exclusive end of the first closing main tag. Absent boundaries are null. |
| `text_bytes` | UTF-8 size of whitespace-normalized text nodes outside head, title, template, script, style and noscript. Character references are decoded. No layout or CSS visibility inference. |
| `style_bytes` | All inline style elements, including their tags. Linked files and style attributes are excluded. |
| `external_script_tag_bytes` | Script elements with a src attribute. External file bodies are never loaded. |
| `inline_script_bytes` | All remaining script elements, including their tags. |
| `flight_blocks`, `flight_bytes` | Count and full size of inline JavaScript blocks beginning with a self.__next_f.push call or its bootstrap form. |
| `json_ld_bytes`, `other_inline_bytes` | JSON-LD elements and the remaining inline scripts. |
| `other_html_bytes` | Everything outside script and style elements. |

Add style, external script tags, inline scripts and other HTML to recover
the input size. Flight, JSON-LD and other inline sizes partition the inline
total. Head, text and offsets overlap those measures. Do not add them again.

## Use in Python

```python
from pathlib import Path
from rsc_payload_lens import analyze

report = analyze(Path("examples/sample.html").read_bytes())
assert report.flight_blocks == 2
print(report.flight_bytes, report.html_bytes)
```

`analyze` accepts bytes or a string and returns an immutable report. A
missing main or H1 is allowed. Keep the same Python version for comparisons.
Capture the same variant, locale and access state before comparing releases.

## Limits and development

Use well-formed server HTML up to 16 MiB. Python's HTML parser can interpret
malformed markup differently from a browser. The envelope heuristic counts
whole script blocks, including the wrapper. Custom bundlers, inline scripts
with leading statements, external Flight responses and client fetches can
fall outside its scope. This tool cannot measure rendering speed, hydration
cost or user experience. Pair the report with a browser trace.

Developed for public page checks at [iPulse AI](https://ipulseai.com/open-source).
Only the synthetic fixture is included. Run `python -m unittest -v` for tests.
See [security and contribution guidance](SECURITY.md). MIT licensed.
