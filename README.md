# Forward Intelligence Documentation (`fwdi-docs`)

Public Mintlify documentation repository for **Forward Intelligence** (`https://fwdi.ai/docs`, with `https://docs.fwdi.ai` permanently redirecting to `https://fwdi.ai/docs`).

## Architecture (4 Top-Level Tabs)

1. **Guides** (`index.mdx`, `guides/**`): Hand-authored quickstarts, four platform pillars, `$0`-burn `fwdi local` emulator, coding agent setup (`skill.md` + `/mcp`), error contracts, and Kubernetes Operator guides.
2. **CLI Reference** (`cli/**`): Auto-generated one page per command group from `fwdi-ai/fwdi-python` (`build_parser()`) merged with `fwdi-ai/fwdi-rs` (`fwdi _cli-schema` `clap` metadata), showing Python vs. Rust support badges and exit codes (`0` to `9`).
3. **SDK Reference** (`sdk/**`): Auto-generated symbol docs for Python (`fwdi`), TypeScript (`@fwdi/sdk`), and Rust (`fwdi` / `fwdi-client`) with synced multi-language code groups.
4. **API Reference** (`api-reference/**`, `openapi/*.openapi.json`): Sanitized OpenAPI 3.1 specifications synced from `fwdi-ai/fwdi-openapi` with internal and unprovisioned HTTP `501` routes stripped.

## Regenerate Locally

```bash
python3 scripts/sync_all_docs.py \
  --fwdi-python /path/to/fwdi-python \
  --fwdi-rs /path/to/fwdi-rs \
  --fwdi-typescript /path/to/fwdi-typescript \
  --fwdi-openapi /path/to/fwdi-openapi
```

## Preview & Validate Locally

```bash
npx mint@latest dev
npx mint@latest validate
npx mint@latest broken-links
```

## Air-Gapped Export

```bash
npx mint@latest export
```
