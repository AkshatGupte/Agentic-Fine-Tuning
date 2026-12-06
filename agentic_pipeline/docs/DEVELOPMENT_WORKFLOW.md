# Development Workflow (all agents)

## Git

- `main` holds the stable Stage A and Stage B work and the shared
  `agentic_pipeline/` layout.
- One branch per agent: `feature/<component>-agent` (e.g.
  `feature/validation-agent`), started from an up-to-date `main`.
- Commit before switching branches: uncommitted files follow you to the next
  branch.
- Shared files (`agentic_pipeline/README.md`, `CLAUDE.md`, `docs/LOG.md`,
  `.gitignore`) are edited by every branch. Change only your agent's lines to
  avoid merge conflicts.
- An agent that needs another agent's output (e.g. the gatekeeper needs
  validated data) waits for that agent to be merged into `main`, or branches
  from its feature branch.
- Small, focused commits; tests with every change. Merge through a pull
  request only after tests pass.
- Do not commit datasets, databases, model files, `.env` files, or generated
  reports (`validation_reports/` is git-ignored).

```fish
git switch main; git pull
git switch -c feature/<component>-agent
```

## Environments (fish shell)

Each agent has its own virtual environment, `.venv-<component>/`
(git-ignored), installed from `agentic_pipeline/agents/<component>/requirements.txt`.
It is separate from the fine-tuning stack (`requirements.txt` at the root).
Never install packages globally.

Validation Agent (Python 3.11):

```fish
# One-time setup (from the repository root)
uv venv -p 3.11 .venv-validation
uv pip install --python .venv-validation -r agentic_pipeline/agents/validation/requirements.txt

# The question-SQL consistency check needs the WordNet corpus (about 11 MB, once)
.venv-validation/bin/text2sql lexical-data

# Activate in fish
source .venv-validation/bin/activate.fish
```

## Tests

Run from the repository root:

```fish
# One agent's tests
.venv-validation/bin/python -m pytest agentic_pipeline/agents/validation/tests -v

# Existing project tests (run in the fine-tuning environment)
python -m pytest harness train
```

Write tests for passing, failing, and uncertain cases. Tests use small fixture
databases, never real datasets.

## Data and SQL safety

- SQL and dataset files are untrusted input.
- Execute only against a temporary copy of a local benchmark database, never a
  personal or production database.
- Allow only one read-only SELECT/WITH statement, with a timeout.
- Do not send database rows or MIMIC-III data to external services.
