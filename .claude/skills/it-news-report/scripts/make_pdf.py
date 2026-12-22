"""Render an IT news report (JSON) to a styled PDF using headless Edge/Chrome.

No Python packages needed: builds an HTML page and prints it with the
browser already installed on Windows.

Usage:
  python make_pdf.py --data report.json --out reports/it-news-2026-12-22.pdf

JSON shape:
{
  "date": "2026-12-22 (화)",
  "summary": "오늘 흐름 1~2문장",
  "domestic": [{"title": "...", "body": "...", "why": "...", "source": "언론사", "url": "https://..."}],
  "overseas": [ ...same... ],
  "watch": ["주목 포인트", "..."]
}
"""
import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
* { box-sizing: border-box; }
body { font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
       color: #1f2328; font-size: 10.5pt; line-height: 1.6; margin: 0; }
header { border-bottom: 3px solid #1f4fd1; padding-bottom: 10px; margin-bottom: 16px; }
header h1 { font-size: 22pt; margin: 0; color: #0f2a75; letter-spacing: -0.5px; }
header .date { color: #57606a; font-size: 11pt; margin-top: 2px; }
.summary { background: #eef3ff; border-left: 4px solid #1f4fd1; padding: 10px 14px;
           border-radius: 4px; margin-bottom: 18px; }
.summary b { color: #0f2a75; }
h2 { font-size: 14pt; color: #0f2a75; margin: 20px 0 8px; padding-bottom: 4px;
     border-bottom: 1px solid #d0d7de; }
.item { margin: 0 0 12px; page-break-inside: avoid; break-inside: avoid; }
.item h3 { font-size: 11.5pt; margin: 0 0 3px; }
.item h3 .num { color: #1f4fd1; margin-right: 4px; }
.item p { margin: 0 0 2px; }
.item .why { color: #3d4a5c; }
.item .why::before { content: "→ "; color: #1f4fd1; font-weight: bold; }
.item .src { font-size: 9pt; color: #57606a; }
.item .src a { color: #1f4fd1; text-decoration: none; word-break: break-all; }
ul.watch { margin: 0; padding-left: 18px; }
ul.watch li { margin-bottom: 4px; }
footer { margin-top: 22px; font-size: 8.5pt; color: #8c959f; border-top: 1px solid #d0d7de;
         padding-top: 6px; }
"""


def esc(s):
    return html.escape(str(s or ""))


def render_items(items, start):
    out = []
    for i, it in enumerate(items, start):
        url = it.get("url", "")
        src = esc(it.get("source", "출처"))
        link = f'<a href="{esc(url)}">{src}</a> · <a href="{esc(url)}">{esc(url)}</a>' if url else src
        why = f'<p class="why">{esc(it["why"])}</p>' if it.get("why") else ""
        date = f'{esc(it["date"])} · ' if it.get("date") else ""
        out.append(
            f'<div class="item"><h3><span class="num">{i}.</span>{esc(it.get("title"))}</h3>'
            f'<p>{esc(it.get("body"))}</p>{why}<p class="src">{date}출처: {link}</p></div>'
        )
    return "\n".join(out)


def build_html(d):
    dom, ovs = d.get("domestic", []), d.get("overseas", [])
    parts = [
        f"<!DOCTYPE html><html lang='ko'><head><meta charset='utf-8'><title>IT 브리핑 {esc(d.get('date'))}</title>",
        f"<style>{CSS}</style></head><body>",
        f"<header><h1>📰 오늘의 IT 브리핑</h1><div class='date'>{esc(d.get('date'))}</div></header>",
    ]
    if d.get("note"):
        parts.append(f"<p style='color:#8c959f;font-size:9pt;margin:-8px 0 12px'>{esc(d['note'])}</p>")
    if d.get("summary"):
        parts.append(f"<div class='summary'><b>한줄 총평</b><br>{esc(d['summary'])}</div>")
    if dom:
        parts.append("<h2>📍 국내</h2>" + render_items(dom, 1))
    if ovs:
        parts.append("<h2>🌍 해외</h2>" + render_items(ovs, len(dom) + 1))
    if d.get("watch"):
        lis = "".join(f"<li>{esc(w)}</li>" for w in d["watch"])
        parts.append(f"<h2>👀 주목 포인트</h2><ul class='watch'>{lis}</ul>")
    parts.append("<footer>웹 검색으로 자동 수집·요약한 보고서입니다. 세부 내용은 원문을 확인하세요.</footer>")
    parts.append("</body></html>")
    return "\n".join(parts)


def find_browser():
    for b in BROWSERS:
        if os.path.exists(b):
            return b
    for name in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="report JSON file")
    ap.add_argument("--out", required=True, help="output PDF path")
    ap.add_argument("--keep-html", action="store_true", help="also save the .html next to the PDF")
    a = ap.parse_args()

    data = json.loads(Path(a.data).read_text(encoding="utf-8"))
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    page = build_html(data)

    browser = find_browser()
    if not browser:
        print("ERROR: Edge/Chrome not found; cannot print PDF", file=sys.stderr)
        sys.exit(1)

    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "report.html"
        html_path.write_text(page, encoding="utf-8")
        if a.keep_html:
            out.with_suffix(".html").write_text(page, encoding="utf-8")
        if out.exists():
            out.unlink()
        cmd = [
            browser, "--headless", "--disable-gpu", "--no-first-run",
            f"--user-data-dir={Path(tmp) / 'profile'}",
            "--no-pdf-header-footer", "--print-to-pdf-no-header",
            f"--print-to-pdf={out}", html_path.as_uri(),
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)

    if not out.exists() or out.stat().st_size == 0:
        print("ERROR: PDF was not created", file=sys.stderr)
        sys.exit(1)
    n = len(data.get("domestic", [])) + len(data.get("overseas", []))
    print(f"OK: {out} ({out.stat().st_size // 1024} KB, {n} articles)")


if __name__ == "__main__":
    main()
