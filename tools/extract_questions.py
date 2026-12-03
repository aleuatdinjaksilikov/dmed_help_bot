"""Extract the DATA array from the source test HTML into webapp/questions.json.

Usage:
    python tools/extract_questions.py "path/to/dmed-test.html"

Each question becomes {"q": text, "a": [correct, wrong1, wrong2, wrong3]}
(the first answer is always the correct one; the Mini App shuffles them).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "webapp" / "questions.json"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    html = Path(sys.argv[1]).read_text(encoding="utf-8")
    m = re.search(r"var\s+DATA\s*=\s*(\[.*?\n\]);", html, re.S)
    if not m:
        sys.exit("DATA array not found in HTML")
    rows = json.loads(m.group(1))
    questions = []
    for i, row in enumerate(rows, 1):
        if len(row) != 5:
            sys.exit(f"Row {i}: expected 5 items, got {len(row)}")
        questions.append({"q": row[0], "a": row[1:]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(questions, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Saved {len(questions)} questions -> {OUT}")


if __name__ == "__main__":
    main()
