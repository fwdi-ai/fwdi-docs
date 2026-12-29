# Working in `fwdi-ai/fwdi-docs`

Public Mintlify documentation repository for **Forward Intelligence** (`https://fwdi.ai/docs`), mounted at **`docs/public`** (`L3-contracts-docs`, public, `branch = .`) inside **`fwdi-ai/workspace`**.

## Repository Topology & Documentation Architecture

- **Four top-level tabs (`docs.json`):**
  1. **Guides** (`index.mdx`, `guides/**`): Quickstarts, platform pillars, local emulator, agent setup, error contracts, and Kubernetes Operator guides.
  2. **CLI Reference** (`cli/**`): Synced from `fwdi-ai/fwdi-rs` (canonical native CLI) and `fwdi-ai/fwdi-python`.
  3. **SDK Reference** (`sdk/**`): Synced symbol docs for Python (`fwdi`), TypeScript (`@fwdi/sdk`), and Rust (`fwdi` / `fwdi-client`).
  4. **API Reference** (`api-reference/**`, `openapi/*.openapi.json`): Sanitized OpenAPI 3.1 specifications synced from `fwdi-ai/fwdi-openapi`.
- **Canonical hosts:** `https://fwdi.ai/docs`, `https://api.fwdi.ai`, `https://bff.fwdi.ai`, `https://auth.fwdi.ai`.
- **Public OSS hygiene (CI-enforced):** Every `.md`, `.mdx`, `.json`, `.py`, and `.yml` file is scanned for internal identifiers, private infrastructure hostnames, and credentials. Never commit internal issue IDs or non-public references.

## Branch & Promotion Policy

- Feature PRs target **`test`** (`--base test`). Start from `fwdi-ai/workspace` with `make branch MODULE=docs-public BRANCH=docs/<topic>` and publish via `uv run python scripts/dev/submodule_pull_request.py --submodule docs-public --title "<conventional title>" --ready`.
- Release PRs promote accepted `test` commits to **`main`** (`--base main`) to publish live documentation.
- Never push directly to `test` or `main` or bypass branch rulesets.

## Planning & Estimation

- Anchor all plans and sequencing to **milestones** and their hierarchy (Initiative → Project → Milestone → Parent issue → Sub-issue) — never calendar days or weeks.

## Local Quality Gate

```bash
python3 -m json.tool docs.json > /dev/null
npx --yes mint@latest validate
npx --yes mint@latest broken-links
```

When regenerating reference docs from sibling checkouts inside `fwdi-ai/workspace`, run:

```bash
python3 scripts/sync_all_docs.py \
  --fwdi-python ../../sdks/python \
  --fwdi-rs ../../sdks/rust \
  --fwdi-typescript ../../sdks/typescript \
  --fwdi-openapi ../../contracts/openapi
```
