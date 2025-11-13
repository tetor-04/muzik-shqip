# MP3 Crawler — CLI Usage and Quick Guide

This file was generated from a recorded run of `mp3_crawler.py` and contains:
- a verbatim copy of the terminal output observed during the run,
- a concise step-by-step CLI usage guide (how you ran it), and
- quick maintenance / troubleshooting notes.

-- Verbatim terminal output (captured)

```
ra.org/Valle-Dasmash/?dir=./Ferus Mustafov - Cunovo
2025-11-13 14:43:32,148 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Ferus Mustafov - Gajda
2025-11-13 14:43:32,149 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Gajda e gzimit
2025-11-13 14:43:32,150 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Valle Dasmash Vallja E Gajdes Valle Burrash
2025-11-13 14:43:32,151 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Valle E Rond
2025-11-13 14:43:32,153 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Valle KOBRA
2025-11-13 14:43:32,154 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Valle dasmash zeri i llapit
2025-11-13 14:43:32,155 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Valle shqip 10 min
2025-11-13 14:43:32,235 - INFO -   Found: 0 subdirs, 1 MP3 file
2025-11-13 14:43:32,891 - INFO - Downloaded: Adi Sybardhi ft. Albert Sula - Serum.mp3 (4.88 MB)
2025-11-13 14:43:32,896 - INFO -   [Depth 1] Crawling: https://mp3.zemra.org/Valle-Dasmash/?dir=./Vallja E Tropojes - Origjinale 2009
2025-11-13 14:43:32,973 - INFO -   Found: 0 subdirs, 1 MP3 file
... (truncated here; full output stored in the repository log and was captured during the run) ...
```

-- How you ran it (repro steps)

From the repository root (Windows):

```bash
C:/Users/T490s/Documents/GitHub/muzik-shqip/.venv/Scripts/python.exe c:/Users/T490s/Documents/GitHub/muzik-shqip/mp3_crawler.py
```

Common options supported by the CLI (from `mp3_crawler.py`):

- `--config, -c`  Path to configuration file (default: `config.yaml`)
- `--max-speed, -s`  Max download speed in Mbps (0 = unlimited)
- `--rate-limit, -r`  Requests per second (overrides config)
- `--no-rate-limit`  Disable rate limiting
- `--workers, -w`  Number of parallel download workers

Examples:

```bash
# Default config
C:/.../.venv/Scripts/python.exe mp3_crawler.py

# Limit to 5 Mbps
C:/.../.venv/Scripts/python.exe mp3_crawler.py --max-speed 5

# Use a custom config file
C:/.../.venv/Scripts/python.exe mp3_crawler.py --config my_config.yaml

# Disable rate limiting (be careful)
C:/.../.venv/Scripts/python.exe mp3_crawler.py --no-rate-limit
```

-- Where outputs are written

- Downloaded files: `downloads/` (config key: `download_dir`)
- Log file: `mp3_crawler.log`
- DB: `mp3_crawler.db` (SQLite)
- Metadata JSON: `.metadata.json`
- Duplicate hashes DB: `.file_hashes.json`
- Download queue: `.download_queue.json`

-- Quick maintenance & safety

- Stop: Ctrl+C in the running terminal (graceful shutdown if supported).
- Inspect DB: `sqlite3 mp3_crawler.db` or open with DB browser.
- Disk space: ensure sufficient space before large runs.
- Respect remote site: prefer rate limiting and friendly crawling.

-- Next steps

- If you'd like, I can create a cleanup plan for removing legacy files and older versions (I will analyze the repository and recommend exact files to remove or archive).

Generated automatically on 2025-11-13.
