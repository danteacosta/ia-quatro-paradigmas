#!/usr/bin/env python3
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
REPORT_MD = REPO_ROOT / "docs" / "report" / "relatorio.md"
REPORT_HTML = REPO_ROOT / "docs" / "report" / "relatorio.html"
REPORT_PDF = REPO_ROOT / "docs" / "report" / "relatorio.pdf"
CHROME_BIN = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

CSS = """
@page {
  size: A4;
  margin: 18mm 16mm 18mm 16mm;
}
* {
  box-sizing: border-box;
}
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.48;
  color: #1a202c;
  max-width: 100%;
}
h1 {
  font-size: 17pt;
  line-height: 1.25;
  color: #111827;
  border-bottom: 2px solid #1f2937;
  padding-bottom: 7px;
  margin-top: 0;
  margin-bottom: 12px;
}
h2 {
  font-size: 13pt;
  color: #1f2937;
  border-bottom: 1px solid #d1d5db;
  padding-bottom: 4px;
  margin-top: 18px;
  margin-bottom: 8px;
  page-break-after: avoid;
}
h3 {
  font-size: 11pt;
  color: #374151;
  margin-top: 13px;
  margin-bottom: 5px;
  page-break-after: avoid;
}
p {
  margin-top: 5px;
  margin-bottom: 8px;
  text-align: left;
  overflow-wrap: anywhere;
}
blockquote {
  background: #f8fafc;
  border-left: 3px solid #2563eb;
  margin: 10px 0;
  padding: 8px 12px;
  font-size: 9.5pt;
}
table {
  width: 100%;
  table-layout: fixed;
  break-inside: avoid-page;
  page-break-inside: avoid;
  border-collapse: collapse;
  margin: 10px 0 14px 0;
  font-size: 8.6pt;
  line-height: 1.35;
}
thead {
  display: table-header-group;
}
tr {
  page-break-inside: avoid;
}
th, td {
  border: 1px solid #cbd5e1;
  padding: 5px 6px;
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
  word-break: break-word;
}
th {
  background: #f1f5f9;
  font-weight: 600;
}
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 8.4pt;
  background: #f1f5f9;
  padding: 1px 3px;
  border-radius: 3px;
  overflow-wrap: anywhere;
  word-break: break-word;
}
ul, ol {
  margin-top: 5px;
  margin-bottom: 9px;
  padding-left: 20px;
}
li {
  margin-bottom: 4px;
}
hr {
  border: none;
  border-top: 1px solid #e2e8f0;
  margin: 12px 0;
}
"""


def main() -> int:
    if not REPORT_MD.exists():
        print(f"Arquivo nao encontrado: {REPORT_MD}", file=sys.stderr)
        return 1

    body_html = subprocess.check_output(
        ["pandoc", str(REPORT_MD), "-f", "gfm", "-t", "html5"],
        text=True,
    )
    full_html = (
        "<!DOCTYPE html>\n<html lang='pt-BR'>\n<head>\n<meta charset='utf-8'>\n"
        "<title>Relatorio - ia-quatro-paradigmas</title>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n{body_html}\n</body>\n</html>\n"
    )
    REPORT_HTML.write_text(full_html, encoding="utf-8")

    if not CHROME_BIN.exists():
        print(f"Google Chrome nao encontrado em {CHROME_BIN}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="chrome-pdf-") as profile_dir:
        subprocess.run(
            [
                str(CHROME_BIN),
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--user-data-dir={profile_dir}",
                f"--print-to-pdf={REPORT_PDF}",
                "--no-pdf-header-footer",
                REPORT_HTML.as_uri(),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    info = subprocess.check_output(["pdfinfo", str(REPORT_PDF)], text=True)
    match = re.search(r"Pages:\s+(\d+)", info)
    pages = int(match.group(1)) if match else -1
    print(f"PDF gerado em: {REPORT_PDF} ({pages} paginas)")
    if pages <= 0 or pages > 10:
        print(f"ERRO: limite maximo de 10 paginas violado (pages={pages})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
