"""Check docs/project-map/data.js against the repository (standard library only).

Run from the repository root:  python3 docs/project-map/check_map.py
Exit code 0 = no problems; 1 = problems listed.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).with_name("data.js")
STATUSES = {"completed", "in_progress", "planned", "blocked"}
PART_STATUSES = STATUSES | {"dropped"}


def js_to_json(text: str) -> str:
    """Turn the object literal in data.js into JSON: drop comments, quote keys, drop trailing commas."""
    body = text[text.index("{"): text.rindex("}") + 1]
    out, i, n = [], 0, len(body)
    while i < n:
        c = body[i]
        if c == '"':                                   # copy a string unchanged
            j = i + 1
            while body[j] != '"':
                j += 2 if body[j] == "\\" else 1
            out.append(body[i:j + 1]); i = j + 1
        elif body.startswith("//", i):
            i = body.index("\n", i)
        elif body.startswith("/*", i):
            i = body.index("*/", i) + 2
        elif c == ",":
            j = i + 1
            while j < n and (body[j].isspace() or body.startswith("//", j)):
                j = body.index("\n", j) if body.startswith("//", j) else j + 1
            if body[j] not in "}]":
                out.append(c)
            i += 1
        else:
            m = re.match(r"([A-Za-z_]\w*)(\s*):", body[i:])
            if m and (not out or not re.match(r"\w", out[-1][-1:])):
                out.append(f'"{m.group(1)}"{m.group(2)}:'); i += m.end()
            else:
                out.append(c); i += 1
    return "".join(out)


def check(data: dict) -> list[str]:
    problems = []
    features = data["features"]
    ids = [f["id"] for f in features]
    by_id = {f["id"]: f for f in features}
    if len(set(ids)) != len(ids):
        problems.append("duplicate feature ids")
    for f in features:
        fid = f["id"]
        if f["status"] not in STATUSES:
            problems.append(f"{fid}: unknown status {f['status']!r}")
        if f["layer"] not in ("built", "proposed"):
            problems.append(f"{fid}: unknown layer {f['layer']!r}")
        if f["layer"] == "proposed":
            if f["status"] != "planned":
                problems.append(f"{fid}: proposed (not built) but status is {f['status']}")
            if f.get("files"):
                problems.append(f"{fid}: proposed but lists source files")
        for p in f.get("parts", []):
            if p["status"] not in PART_STATUSES:
                problems.append(f"{fid}: part {p['name']!r} has unknown status")
        for path, _role in f.get("files", []):
            if not (ROOT / path).exists():
                problems.append(f"{fid}: file not found: {path}")
        ex = f.get("example")
        if ex:
            src = re.split(r"[ ,]", ex["source"])[0]
            if not (ROOT / src).exists():
                problems.append(f"{fid}: example source not found: {src}")
        elif not f.get("exampleNote"):
            problems.append(f"{fid}: no example and no exampleNote")
        for side, other_side in (("from", "to"), ("to", "from")):
            for c in f["connections"][side]:
                target = by_id.get(c["id"])
                if target is None:
                    problems.append(f"{fid}: connection to unknown id {c['id']!r}")
                    continue
                back = [x for x in target["connections"][other_side] if x["id"] == fid]
                if not back:
                    problems.append(f"{fid} -> {c['id']}: missing on the other side ({c['id']}.{other_side})")
                elif back[0]["built"] != c["built"]:
                    problems.append(f"{fid} <-> {c['id']}: built flag differs between the two sides")
                if c["built"] and "proposed" in (f["layer"], target["layer"]):
                    problems.append(f"{fid} <-> {c['id']}: marked built but one side is not built")
    layout = data.get("layout", {})
    for fid in ids:
        if fid not in layout.get("nodes", {}):
            problems.append(f"layout: no position for {fid}")
    for fid in layout.get("nodes", {}):
        if fid not in by_id:
            problems.append(f"layout: position for unknown id {fid!r}")
    wanted = {f"{f['id']}>{c['id']}" for f in features for c in f["connections"]["to"]}
    drawn = set(layout.get("edges", {}))
    for key in sorted(wanted - drawn):
        problems.append(f"layout: connection {key} has no edge")
    for key in sorted(drawn - wanted):
        problems.append(f"layout: edge {key} is not a connection in features")
    walk = data.get("walkthrough", {})
    for k, st in enumerate(walk.get("steps", []), start=1):
        for fid in st.get("focus", []):
            if fid not in by_id:
                problems.append(f"walkthrough step {k}: unknown focus {fid!r}")
            elif by_id[fid]["layer"] != "built":
                problems.append(f"walkthrough step {k}: focus {fid!r} is not built")
        for key in st.get("edges", []):
            if key not in drawn:
                problems.append(f"walkthrough step {k}: edge {key} not in layout")
        if not (ROOT / st.get("source", "")).is_file():
            problems.append(f"walkthrough step {k}: source not found: {st.get('source')}")
    # History: history.js must equal a fresh build from docs/LOG.md; every entry needs a note.
    import build_history
    entries = build_history.parse(build_history.LOG.read_text(encoding="utf-8"))
    hist_file = Path(__file__).with_name("history.js")
    if not hist_file.exists() or hist_file.read_text(encoding="utf-8") != build_history.render(entries):
        problems.append("history.js is out of date: run python3 docs/project-map/build_history.py")
    for m in data.get("milestones", []):
        if m.get("status") not in STATUSES:
            problems.append(f"milestone {m.get('id')!r}: bad status {m.get('status')!r}")
    notes = data.get("historyNotes", {})
    milestones = {m["id"] for m in data.get("milestones", [])}
    headings = {e["heading"] for e in entries}
    for h in sorted(headings - set(notes)):
        problems.append(f"historyNotes: no note for LOG entry {h!r}")
    for h, note in notes.items():
        if h not in headings:
            problems.append(f"historyNotes: no LOG entry for {h!r}")
        if note.get("milestone") not in milestones:
            problems.append(f"historyNotes {h!r}: unknown milestone {note.get('milestone')!r}")
        for fid in note.get("features", []):
            if fid not in by_id:
                problems.append(f"historyNotes {h!r}: unknown feature {fid!r}")
    return problems


def main() -> int:
    data = json.loads(js_to_json(DATA.read_text(encoding="utf-8")))
    problems = check(data)
    for p in problems:
        print("PROBLEM:", p)
    print(f"{len(data['features'])} features, {len(data.get('walkthrough', {}).get('steps', []))} walk-through steps, "
          f"{len(data.get('historyNotes', {}))} history notes, "
          f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
