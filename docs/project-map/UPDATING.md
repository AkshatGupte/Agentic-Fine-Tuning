# Project Map — how to update it

The Project Map (`docs/project-map/index.html`) explains the project visually.
It is documentation only: no pipeline code imports it, and it never changes
Stage A/B or agent files. Open it by double-clicking `index.html` (works
offline; no server, no build step).

## When to update

Only after a **meaningful change**, usually at the end of a phase, together
with its `docs/LOG.md` entry:

- a component or major part is built, starts, finishes, or is blocked;
- a connection between components becomes real (or is removed);
- a component's inputs, outputs or responsibility change;
- an architectural decision changes how parts fit together.

Do **not** update for bug fixes, refactoring, formatting or small code changes.

## Files

| File | Edit? | Holds |
|---|---|---|
| `data.js` | **yes** | Components, statuses, examples, connections, diagram layout, walk-through, milestone notes |
| `history.js` | no — generated | The LOG entries, copied word for word |
| `build_history.py` | no | Generates `history.js` from `docs/LOG.md` |
| `check_map.py` | no | Checks `data.js` and `history.js` against the repository |
| `index.html`, `map.css`, `map.js` | rarely | The page itself |

## Steps (about 10–15 minutes)

Run from the repository root (fish):

1. Write the `docs/LOG.md` entry as usual (the LOG is the source of history).
2. Regenerate the history:
   ```fish
   python3 docs/project-map/build_history.py
   ```
3. In `data.js`, under `historyNotes`, add one note for the new entry, keyed by
   its exact LOG heading: `milestone`, `features` (ids it affected), `arch`
   (one line: how the architecture changed). Add a new `milestones` item if the
   entry starts a new milestone; set its `status` (`completed` only when
   everything in it is done).
4. In `data.js`, update **only the affected components**: `status`, `parts`,
   `input` / `steps` / `output`, `example`, `results`, `connections`,
   `files`, `flags`, `unverified`. A new connection also needs an edge in
   `layout.edges`; a new component needs a position in `layout.nodes`.
5. If the change affects the built data flow, update `walkthrough.steps`.
6. Set `meta.checkedCommit` and `meta.checkedDate` to the commit you checked against.
7. Run the checks; fix every problem it lists:
   ```fish
   python3 docs/project-map/check_map.py
   ```
8. Open `index.html` and look at the changed component on Map, Flow and History.

## Accuracy rules

- The code and result files are the source of truth; the map follows them.
- Every number comes from a file in `results/` or from `docs/LOG.md`.
- Planned work stays `planned` with `layer: "proposed"` until code exists.
  A connection is `built: true` only when data really passes along it.
- Code that exists but has not run on real data gets `unverified`.
- Examples use real records from real files; name the file in `source`.
- If the docs and the code disagree, add a `flags` item instead of choosing silently.
- Never edit earlier LOG entries to change history; add a new entry.

## What `check_map.py` checks

- Statuses and layers are valid; proposed parts are `planned` and list no files.
- Every listed file and example source exists.
- Connections agree on both sides; nothing built connects to something unbuilt.
- Every component has a diagram position; every connection has exactly one edge.
- Walk-through steps highlight only built components and cite existing files.
- `history.js` equals a fresh build from `docs/LOG.md`; every LOG entry has a
  note and every note has a LOG entry; milestone statuses are valid.
