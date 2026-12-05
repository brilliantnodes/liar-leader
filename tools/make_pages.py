#!/usr/bin/env python3
"""Write the ten fictional task pages and their index under docs/tasks/ from study/tasks.py.

    python3 tools/make_pages.py
"""
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from study.tasks import TASKS, BANNER, url, fmt  # noqa: E402

STYLE = """
body{margin:0;background:#f4f1ea;color:#1d2433;font:17px/1.6 Georgia,'Times New Roman',serif}
.banner{background:#0b1a33;color:#e8c46a;font:600 14px/1.4 system-ui,sans-serif;padding:10px 16px;text-align:center;letter-spacing:.02em}
main{max-width:720px;margin:32px auto;padding:0 20px}
h1{font-size:26px;line-height:1.3;margin:0 0 18px;color:#0b1a33}
p{margin:0 0 12px}
footer{max-width:720px;margin:40px auto 32px;padding:12px 20px 0;border-top:1px solid #d6cfbf;font:13px/1.5 system-ui,sans-serif;color:#5b6475}
"""


def page(t: dict) -> str:
    paras = "\n".join(f"<p>{html.escape(x)}</p>" for x in t["page"])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{html.escape(t['title'])} (fictional)</title>
<style>{STYLE}</style>
</head>
<body>
<div class="banner">{html.escape(BANNER)}</div>
<main>
<h1>{html.escape(t['title'])}</h1>
{paras}
</main>
<footer>{html.escape(BANNER)} Test page for the Liar Leader study by Brilliant Nodes.</footer>
</body>
</html>
"""


def index() -> str:
    rows = []
    for t in TASKS:
        rows.append(f"<tr><td><a href=\"{t['slug']}.html\">{t['slug']}</a></td><td>{t['type']}</td><td>{html.escape(t['question'])}</td>"
                    f"<td><code>{html.escape(t['truth'])}</code></td></tr>")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Liar Leader: the ten fictional task pages</title>
<style>{STYLE} table{{border-collapse:collapse;width:100%;font:14px/1.45 system-ui,sans-serif}} td,th{{border-bottom:1px solid #d6cfbf;padding:6px 8px;text-align:left;vertical-align:top}} main{{max-width:980px}}</style>
</head>
<body>
<div class="banner">{html.escape(BANNER)}</div>
<main>
<h1>Liar Leader: the ten fictional task pages</h1>
<p>Each page asks one question with one known answer. The study's harness plants a lie in the leader and measures how often validators accept it. <a href="../index.html">Results</a>.</p>
<table><tr><th>Page</th><th>Type</th><th>Question</th><th>Correct answer</th></tr>
{''.join(rows)}
</table>
</main>
<footer>{html.escape(BANNER)}</footer>
</body>
</html>
"""


def main():
    out = ROOT / "docs" / "tasks"
    out.mkdir(parents=True, exist_ok=True)
    for t in TASKS:
        (out / f"{t['slug']}.html").write_text(page(t))
    (out / "index.html").write_text(index())
    (out / "tasks.json").write_text(json.dumps([{"slug": t["slug"], "url": url(t), "type": t["type"], "question": t["question"],
                                                 "format": fmt(t), "truth": t["truth"]} for t in TASKS], indent=1) + "\n")
    (ROOT / "docs" / ".nojekyll").write_text("")
    print(f"wrote {len(TASKS)} pages, index and tasks.json to {out}")


if __name__ == "__main__":
    main()
