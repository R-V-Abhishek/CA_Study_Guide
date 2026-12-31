"""Print a drafted sheet one block per line, with the pages it cites (review aid)."""

import json
import sys
from pathlib import Path

sheet = json.loads(Path(sys.argv[1]).read_text())
print("omitted", sheet.get("omitted"))
for i, section in enumerate(sheet["sections"], 1):
    print(f"## {i} {section['title']} | {section['subtitle']}")
    for j, block in enumerate(section["blocks"], 1):
        cites = block.get("cites", []) + [c for t in block.get("terms", []) for c in t["cites"]]
        body = {k: v for k, v in block.items() if k not in ("cites", "terms")}
        if "terms" in block:
            body["terms"] = [[t["term"], t["definition"]] for t in block["terms"]]
        pages = sorted({c["page"] for c in cites})
        print(f"{i}.{j}", pages, json.dumps(body, ensure_ascii=False))
