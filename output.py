from pathlib import Path
from models import SharedDatabase

PROJECT_DIR = Path("project_output")


def save_output(db: SharedDatabase) -> None:
    _save_summary(db)


def _save_summary(db: SharedDatabase) -> None:
    # Show each part's summary and link to its actual files on disk
    parts_html = ""
    for i, part in enumerate(db.parts):
        summary = db.completed_code.get(i, "(no summary)")
        parts_html += f"""
        <div class="part">
            <h3>Part {i + 1}: {part}</h3>
            <p class="summary">{_escape(summary)}</p>
        </div>"""

    files_html = ""
    if PROJECT_DIR.exists():
        for file in sorted(f for f in PROJECT_DIR.rglob("*") if f.is_file()):
            rel = str(file.relative_to(PROJECT_DIR)).replace("\\", "/")
            content = file.read_text(encoding="utf-8")
            files_html += f"""
        <div class="file">
            <h3>{rel}</h3>
            <pre><code>{_escape(content)}</code></pre>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Project Summary</title>
    <style>
        body {{ font-family: monospace; max-width: 900px; margin: 40px auto; color: #222; background: #fafafa; }}
        h1, h2 {{ font-family: Georgia, serif; }}
        .task {{ background: #e8f4fd; padding: 1rem; border-left: 4px solid #2196f3; margin-bottom: 2rem; }}
        .part, .file {{ margin-bottom: 2rem; }}
        .part h3, .file h3 {{ color: #444; }}
        .summary {{ color: #555; font-family: Georgia, serif; }}
        pre {{ background: #1e1e1e; color: #d4d4d4; padding: 1rem; border-radius: 6px; overflow-x: auto; }}
        code {{ font-size: 0.85rem; }}
    </style>
</head>
<body>
    <h1>Web Dev RAG — Project Summary</h1>
    <div class="task"><strong>Task:</strong> {db.task}</div>

    <h2>Parts ({len(db.completed_code)}/{len(db.parts)} completed)</h2>
    {parts_html}

    <h2>Generated Files</h2>
    {files_html if files_html else "<p>No files found in project_output/.</p>"}
</body>
</html>"""

    with open("project_summary.html", "w", encoding="utf-8") as f:
        f.write(html)


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
