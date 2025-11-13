# Repository cleanup plan — muzik-shqip

This file lists candidate files and directories for cleanup, explains why they are safe to remove or archive, and provides safe commands to move them to a single `archive/` folder. Do not delete files until you confirm — this plan moves files to `archive/` so changes are reversible.

## Summary of findings

I scanned the repository and found many legacy copies and backups of the crawler, configuration, and test files. Key categories:

- Multiple historical `mp3_crawler` versions: `mp3_crawler_v8.py`, `mp3_crawler_v9.py`, `mp3_crawler_v10.py`, `mp3_crawler_v11.py` at repo root and several older versions inside `backup/`.
- Multiple `config_*.yaml` files (v8..v11) plus `config.yaml` and legacy configs in `backup/`.
- Duplicate test files `test_v*_features.py` and backups inside `backup/`.
- A `backup/` directory that already groups many older versions and artifacts (zip files, prior requirements, readme).
- A `downloads/` directory with actual downloaded MP3 files (should not be committed).
- SQLite DB files and backups: `mp3_crawler.db` and `mp3_crawler.db.backup`.
- Several helper copies like `mp3_crawler_v5_final.py` and zipped versions under `backup/`.

## Recommended retention policy (conservative)

1. Keep these (essential active files):
   - `mp3_crawler.py` (main current CLI entrypoint)
   - `web_interface.py` (web UI)
   - `requirements.txt`, `README.md`, `USAGE_CLI.md` (new), `CLEANUP_PLAN.md` (this file)
   - `config.yaml` (current config) — if you rely on a specific `config_v*.yaml`, keep the most recent variant you actually use.

2. Archive these (safe, reversible):
   - `mp3_crawler_v8.py`, `mp3_crawler_v9.py`, `mp3_crawler_v10.py`, `mp3_crawler_v11.py` (move to `archive/`)
   - All files under `backup/` that are historical copies and zips (they can remain if you prefer a separate historical folder)
   - Older `config_v*.yaml` files you no longer use (move to `archive/configs/`)
   - Duplicate test files if you want a single `tests/` structure — move extras to `archive/tests/` or consolidate into `tests/`.

3. Remove or exclude from VCS (do not commit these large/generated files):
   - `downloads/` — generated file downloads. Add to `.gitignore` and remove from repo if accidentally committed.
   - `.venv/` (if present in repo root) — add to `.gitignore`.
   - `mp3_crawler.db` and `mp3_crawler.db.backup` — DB files should be kept locally but not in repo; add to `.gitignore` and consider keeping a small sample DB in `tests/` if needed for CI.

## Concrete actions (safe, reversible)

Run these commands from the repository root to archive legacy files (this just moves them into `archive/`):

```bash
# create archive folders
mkdir -p archive/old_crawlers
mkdir -p archive/old_configs
mkdir -p archive/old_tests

# move historical crawler versions
git mv mp3_crawler_v8.py archive/old_crawlers/ || mv mp3_crawler_v8.py archive/old_crawlers/ 2>/dev/null || true
git mv mp3_crawler_v9.py archive/old_crawlers/ || mv mp3_crawler_v9.py archive/old_crawlers/ 2>/dev/null || true
git mv mp3_crawler_v10.py archive/old_crawlers/ || mv mp3_crawler_v10.py archive/old_crawlers/ 2>/dev/null || true
git mv mp3_crawler_v11.py archive/old_crawlers/ || mv mp3_crawler_v11.py archive/old_crawlers/ 2>/dev/null || true

# move old configs
git mv config_v8.yaml archive/old_configs/ || mv config_v8.yaml archive/old_configs/ 2>/dev/null || true
git mv config_v9.yaml archive/old_configs/ || mv config_v9.yaml archive/old_configs/ 2>/dev/null || true
git mv config_v10.yaml archive/old_configs/ || mv config_v10.yaml archive/old_configs/ 2>/dev/null || true
git mv config_v11.yaml archive/old_configs/ || mv config_v11.yaml archive/old_configs/ 2>/dev/null || true

# move extra test files if you want a single tests/ folder
git mv test_v8_features.py archive/old_tests/ || mv test_v8_features.py archive/old_tests/ 2>/dev/null || true
git mv test_v9_features.py archive/old_tests/ || mv test_v9_features.py archive/old_tests/ 2>/dev/null || true

# NOTE: backups already live in 'backup/' — review that folder and move items to 'archive/' if desired.
```

If you prefer to *delete* instead of archive, replace `git mv ...` with `git rm ...` (careful: this is destructive).

## .gitignore recommendation

Add or update `.gitignore` with at least these entries to avoid committing generated files and venv:

```
# Virtualenv
.venv/

# Downloads and generated media
downloads/

# Database files
*.db
*.db.backup

# Local metadata/hashes
.metadata.json
.file_hashes.json
.download_queue.json

# Archive folder (if you keep it)
archive/
```

## Next steps I can perform for you (pick any):

1. Create `.gitignore` with the suggested content. (safe)
2. Move the listed legacy files into `archive/` using git moves (creates safe history). (requires confirmation)
3. Produce a script that deletes large downloads or compresses them.
4. Consolidate tests into a `tests/` folder and update any references.

If you want me to proceed with any of the steps above, tell me which one and I will apply the changes.
