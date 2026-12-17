import json
from pathlib import Path
import subprocess
import sys
import unittest

from rsc_payload_lens import MAX_INPUT_BYTES, analyze

ROOT = Path(__file__).resolve().parent


class LensTests(unittest.TestCase):
    def test_offsets_use_bytes_even_on_a_single_line(self):
        head = "<head><title>Résumé</title></head>"
        start = head + "<body><main>Ω"
        main = start + "<H1>Demo</H1></main>"
        report = analyze(main + "</body>")
        self.assertEqual(report.head_bytes, len(head.encode()))
        self.assertEqual(report.first_h1_byte, len(start.encode()))
        self.assertEqual(report.main_end_byte, len(main.encode()))

    def test_crlf_and_quoted_angles(self):
        block = '<STYLE data-test="0 > 1">\r\n.x{color:blue}</STYLE>'
        src = "<!-- keep -->\r\n" + block + "\r\n<h1>Hi</h1>"
        report = analyze(src.encode())
        self.assertEqual(report.style_bytes, len(block))
        self.assertEqual(report.first_h1_byte, src.index("<h1>"))

    def test_next_delivery_wrappers(self):
        init = "<script>(self.__next_f=self.__next_f||[]).push([0])</script>"
        data = '<script nonce="abc">\nself.__next_f.push([1,"雪"])</script>'
        r = analyze(init + data)
        self.assertEqual(r.flight_bytes, len((init + data).encode()))
        self.assertEqual(r.flight_blocks, 2)
        self.assertEqual(r.other_inline_bytes, 0)

    def test_distinguish_data_and_external_scripts(self):
        external = '<script src="/app.js"></script>'
        ld = '<script type="Application/LD+JSON; charset=utf-8">{}</script>'
        other = '''<script>const token="self.__next_f.push(";</script>
<script type="text/plain">self.__next_f.push([1])</script>'''
        result = analyze(external + ld + other)
        self.assertEqual(result.json_ld_bytes, len(ld))
        self.assertEqual(result.external_script_tag_bytes, len(external))
        self.assertEqual(result.flight_bytes, 0)
        self.assertEqual(result.other_inline_bytes, len(other) - 1)

    def test_script_content_cannot_create_elements(self):
        r = analyze('<!-- <h1>no</h1> --><script>const x = "<style></style>"</script>')
        self.assertEqual(r.style_bytes, 0)
        self.assertIsNone(r.first_h1_byte)
        self.assertIsNone(r.main_end_byte)
        self.assertIsNone(r.head_bytes)
        self.assertEqual(r.text_bytes, 0)

    def test_static_text(self):
        data = ("<head><title>ignore</title></head><body><template><h1>template</h1></template>"
                "<p>  Café  &amp;\n <b> tea </b> </p><noscript>ignored</noscript></body>")
        self.assertEqual(analyze(data).text_bytes, len("Café & tea".encode()))
        self.assertIsNone(analyze(data).first_h1_byte)

    def test_bytes_reconcile(self):
        raw = (ROOT / "examples" / "sample.html").read_bytes()
        m = analyze(raw)
        self.assertEqual(m.style_bytes + m.inline_script_bytes +
                         m.external_script_tag_bytes + m.other_html_bytes, len(raw))
        self.assertEqual(m.flight_bytes + m.json_ld_bytes + m.other_inline_bytes,
                         m.inline_script_bytes)
        self.assertEqual(analyze(raw.decode()), m)

    def test_bad_inputs(self):
        for value in [b"\xff", "", "<script>oops", "<style>oops",
                      b"x" * (MAX_INPUT_BYTES + 1)]:
            with self.assertRaises(ValueError):
                analyze(value)
        with self.assertRaises(TypeError):
            analyze(None)

    def invoke(self, src, *flags):
        return subprocess.run([sys.executable, "-B", "-m", "rsc_payload_lens", "--json", *flags],
                              input=src, capture_output=True, cwd=ROOT, check=False)

    def test_budget_equality_and_failure(self):
        raw = b"<style>abc</style>"
        ok = self.invoke(raw, "--max-html-bytes", str(len(raw)))
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout)["exceeded"], [])
        large = self.invoke(raw, "--max-style-bytes", "0", "--max-gzip-bytes", "1")
        self.assertEqual(large.returncode, 1)
        self.assertEqual(json.loads(large.stdout)["exceeded"], ["style_bytes", "gzip_bytes"])

    def test_no_document_or_path_echo(self):
        result = self.invoke(b"<p>synthetic-marker</p>")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn(b"synthetic-marker", result.stdout + result.stderr)
        for case in [self.invoke(b"secret\xff"), self.invoke(b"", "secret-missing.html")]:
            self.assertEqual(case.returncode, 2)
            self.assertNotIn(b"secret", case.stderr + case.stdout)


if __name__ == "__main__":
    unittest.main()
