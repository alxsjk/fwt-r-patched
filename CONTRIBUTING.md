# Contributing to FWT Reborn Patch

Thank you for your interest in **FWT Reborn Patch**.

This repository is strictly maintainer-controlled (**authorial / BDFL model**): **`@alxsjk`** is the sole code owner and final reviewer for all changes. For contributors, direct pushes to `main` are gated by the `Restrict Rules` ruleset: every change must come through a Pull Request referencing an approved issue, with explicit approval from `@alxsjk` and passing CI checks before merging.

**Maintainer exception (ruleset bypass).** As the repository owner, `@alxsjk` may push release commits, documentation syncs and other authorial changes directly to `main`. GitHub records such pushes as `Bypassed rule violations` for the `pull_request` rule and the `PR Policy (Approved Issue)` status check — that check only runs on pull requests, so it does not exist on a direct push. The four CI `test (...)` jobs (Ubuntu / Windows x Python 3.12 / 3.13) still run on the pushed commit and are expected to pass. This exception does not extend to external contributors, who must always use the approved-issue + PR flow.

---

## Contribution Rules

1. **Open an issue first and wait for `approved`**
   Every external Pull Request must reference an **open issue** carrying the maintainer-only **`approved`** label (`Closes #<number>`). Opening an issue automatically adds **`needs-triage`** and posts workflow guidance; please wait for `@alxsjk` to review the design and apply the `approved` label before opening a PR. External PRs without an approved open issue fail the required **`PR Policy (Approved Issue)`** status check (with an explanatory comment) and cannot be merged.

2. **Fork & branch off `main`**
   Keep every PR focused on a single logical change. One feature or fix per PR.

3. **Follow project architecture & technical rules**
   Review [`docs/PATCH_SPEC.md`](docs/PATCH_SPEC.md), [`docs/CODE_CAVES.md`](docs/CODE_CAVES.md), and [`docs/DEV_BUILD.md`](docs/DEV_BUILD.md) before proposing changes:
   - Never renumber or reuse Feature IDs in [`docs/FEATURE_CATALOG.md`](docs/FEATURE_CATALOG.md) or [`gui/feature_catalog.py`](gui/feature_catalog.py), and keep GUI/CLI/`validate_patch_options()`/`core/patch_inspector.py` parity synchronized.
   - Always translate ELF virtual addresses dynamically per `PT_LOAD` segment (`core/elf_mapping.py`).
   - Preserve Android 16 alignment (`.so` stored uncompressed, `PT_LOAD p_align >= 16384`, `zipalign -f 16384`).
   - Keep `--dev` builds strictly separated from release packaging (`tools/create_distribution_zip.py`, `tools/register_release.py`).
   - Never pass `shell=True` when invoking external binaries.

4. **Strict copyright, secrets & privacy hygiene**
   - **Never commit or attach** original game binaries (`*.apk`, `*.so`, `*.dex`, `*.dat`, `source/`), signing keystores (`keystore/`, `*.jks`), save files (`backups/`), `.env`, AES cipher keys, downloaded jars (`tools/*.jar`), or personal emails/paths/IPs.
   - Use only generic placeholders in examples and docs.

5. **English-only repository**
   - All Issues, Pull Requests, tracked code, comments, docstrings, CLI messages, tests, scripts, GitHub workflows, and documentation MUST be written in **English**.

6. **AI coding assistants**
   - If you use an AI coding agent, follow [`AGENTS.md`](AGENTS.md), [`.specify/memory/constitution.md`](.specify/memory/constitution.md), and the project skills under `.agents/skills/fwt-*`.

---

## Local Development Setup

```bash
python -m venv .venv
# Activate .venv, then:
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Set your local `ANDROID_HOME`, `JAVA_HOME`, and required `FWT_DATATABLE_CRYPT_KEY` / `FWT_DATATABLE_CRYPT_IV` values inside `.env` (`.env` is gitignored).

---

## Release Version Parity

`APP_VERSION` in `core/version.py` is the single source of truth. Whenever it is
bumped, update these files together and verify none is stale:

- `pyproject.toml` (`project.version`)
- `README.md` (header, example APK/ZIP filenames, and `android:versionName`)
- `docs/FEATURE_CATALOG.md` (header)
- `CHANGELOG.md` (new `## [x.y.z]` entry)
- `output/releases.json` / `output/RELEASES.md` via `tools/register_release.py`

Verify with `.venv/bin/python -c "import core.version as v; print(v.APP_VERSION)"`
and a repository-wide search for the previous version string; stale example
filenames are the most commonly missed. Tag every published release with
`git tag -a v<x.y.z> <release-commit>` and push the tag. The CHANGELOG lists
early versions that predate the current squashed history, so do not backfill
tags for those without a verified commit SHA.

## Required Verification Before Opening a PR

Run all checks inside `.venv` after your final edit:

```bash
python -m compileall -q core gui tools tests fwt_patcher.py
ruff check .
mypy core gui fwt_patcher.py tools tests
pytest -q -m "not integration and not slow" --cov=core
```

*(Integration tests marked `@pytest.mark.integration` require a locally supplied authorized reference APK under `source/` and datatable credentials in `.env`; CI skips them automatically when `source/` is absent.)*

---

## Pull Request Process

1. Confirm your linked issue is **open** and carries the **`approved`** label from `@alxsjk`.
2. Ensure all local checks pass cleanly.
3. Fill out the entire [`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md), including the linked approved issue (`Closes #<number>`).
4. Wait for **`PR Policy (Approved Issue)`**, CI checks, and `@alxsjk`'s Code Owner approval.
5. Keep commits clean and focused; do not commit `.coverage` or temporary outputs.
