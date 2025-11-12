## Usage & Quick start

This file explains how to set up, configure and run the MP3 Crawler (CLI and web UI). Commands below assume you are using the repository root and your shell is bash (Windows WSL/git-bash or similar).

### Requirements

- Python 3.7+ (3.8/3.9/3.10 recommended)
- Create a virtual environment and install dependencies from `requirements.txt`.

Example (bash):

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

On Windows PowerShell use:

```powershell
.\.venv\\Scripts\\Activate.ps1
```

### Config

- Edit `config.yaml` to adjust `base_url`, `download_dir`, retry behaviour, rate limiting, bandwidth, duplicate detection and database settings.
- CLI flags override `config.yaml` settings.

Key files produced at runtime:
- `mp3_crawler.log` — runtime log output
- `mp3_crawler.db` — SQLite database with downloads/metadata
- `.crawl_progress.json` — progress/resume file
- `.download_queue.json` — saved queue
- `.file_hashes.json` — duplicate detection DB
- `failed_downloads.json` — failed items

### Run the CLI crawler

Basic run (interactive mode):

```bash
python mp3_crawler.py
```

Specify options:

```bash
# Limit download speed to 5 Mbps
python mp3_crawler.py --max-speed 5

# Change rate limit
python mp3_crawler.py --rate-limit 10

# Disable rate limiting entirely
python mp3_crawler.py --no-rate-limit

# Set worker count explicitly
python mp3_crawler.py --workers 15

# Use a custom config
python mp3_crawler.py --config my_config.yaml
```

Interactive selection flow (when running without force flags):
- Choose speed (Normal / Fast / Maximum)
- View root folders and either browse into a folder, select specific folders (comma-separated) or choose `all`
- Files are downloaded under `downloads/` preserving website hierarchy

### Run the web interface

The repository contains a Flask-based web UI in `web_interface.py`. It exposes a small REST API and real-time updates via Socket.IO.


Start the web UI (Flask + SocketIO):

```bash
python web_interface.py
```

Open `http://localhost:5000` in your browser. The web UI can start/stop the crawler, show live statistics and expose download/metadata queries at endpoints like `/api/status`, `/api/downloads`, `/api/statistics`.

### Useful scripts

- `demo_filters.py` — example script demonstrating filter rules on already-downloaded files.
- `test_features.py` — small test harness for RateLimiter, BandwidthThrottler and configuration loading.

### Sample non-interactive config and example

Create `my_quick_run.yaml` next to `config.yaml` to run a fast, non-interactive crawl with defined settings. Example:

```yaml
base_url: "https://mp3.zemra.org/"
download_dir: "downloads/quick_run"
workers:
	normal: 10
	fast: 20
	maximum: 30
rate_limit:
	enabled: true
	requests_per_second: 8
bandwidth:
	max_speed_mbps: 5
duplicate_detection:
	enabled: true
	algorithm: md5
```

Run the crawler with this config:

```bash
python mp3_crawler.py --config my_quick_run.yaml --workers 20 --max-speed 5
```

Note: the script still may prompt for folder selection depending on how interactive flow is implemented; if you want a fully scripted download of specific folders, create a small wrapper script that imports `MP3Crawler` and passes options directly to `MP3Crawler(config=..., max_workers=...)`.

### Logs & troubleshooting

- Check `mp3_crawler.log` for detailed logs (errors, retries, backoffs).
- If a run stops unexpectedly, restart the crawler; it will resume using `.crawl_progress.json`, `.download_queue.json` and `.file_hashes.json`.
- For persistent failures, inspect `failed_downloads.json` and the DB (`mp3_crawler.db`) via sqlite3 or a GUI browser.

### Example: quick full run (non-interactive)

You can run a non-interactive run by writing a minimal config file that selects the folders to download or by scripting the CLI input:

```bash
# Example: run normally with 20 workers and rate-limit 8 rps
python mp3_crawler.py --workers 20 --rate-limit 8
```

### Notes and legal reminder

- This tool downloads content from the public web. Make sure you have the right to download the target files; respect copyright laws.
- Be polite to the target server: avoid disabling rate limits or setting extremely high worker counts unless you control the server.
