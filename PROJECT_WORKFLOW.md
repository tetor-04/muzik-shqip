## Project workflow — MP3 Crawler (mp3.zemra.org)

This document describes the runtime workflow, main components, data flow and recovery points for the MP3 Crawler project in this repository.

### High-level flow

1. Startup
   - `load_config()` loads `config.yaml` and deep-merges it with defaults in the code.
   - Logging is configured (console + `mp3_crawler.log`).
   - Main components are instantiated (crawler, rate limiter, throttler, DB, queue, duplicate detector, metadata extractor, filters, progress tracker).

2. Crawl discovery
   - The crawler requests an index page from the `base_url` and parses it with BeautifulSoup.
   - `extract_links()` extracts two kinds of targets: directory links (folders) and MP3 file links.
   - Discovered directories are enqueued for recursive crawling up to `max_depth`.

3. Enqueueing downloads
   - When an MP3 file URL is found, the crawler computes a local path (preserving site hierarchy) and adds it to the `DownloadQueue` or directly to the download worker pool depending on config.
   - The queue supports priority, pause/resume, and persistence to `.download_queue.json`.

4. Downloading
   - A ThreadPoolExecutor performs concurrent downloads (workers configurable via CLI or `workers` config).
   - `RateLimiter` is consulted before HTTP requests when rate-limiting is enabled.
   - `BandwidthThrottler` enforces an overall download speed limit when configured.
   - Each download is wrapped by `RetryStrategy` which classifies exceptions (timeout, connection, rate limit, server error, not found) and retries with exponential backoff and jitter according to `retry.strategy`.

5. Post-processing per-file
   - On download completion the file is:
     - Verified (optional size checks) and moved into the `download_dir` structure preserving the remote folder layout.
     - Hash-calculated by `DuplicateDetector` (MD5 or SHA256) and handled according to `duplicate_detection.action` (skip, rename, delete).
     - Metadata extracted via `MetadataExtractor` (mutagen) and optionally persisted to `.metadata.json` and the SQLite DB.
     - DB record updated via `DatabaseManager` (downloads table and file_hashes table).
     - Progress updated in `.crawl_progress.json` and progress trackers.

6. Error handling and tracking
   - Failed downloads are recorded to `failed_downloads.json` with error type, message and retry count.
   - `RetryStrategy` maintains retry statistics and logs backoff/delay events.

7. Graceful shutdown / resume
   - Signal handlers (SIGINT/SIGTERM) set a `shutdown_flag`, save state and exit cleanly.
   - State saved: duplicate hash database, download queue, metadata DB, and SQLite DB connection closed.
   - On restart the crawler loads progress, pending download queue entries and previously computed hashes to resume where it left off.

### Main components (roles)

- MP3Crawler (class)
  - Orchestrates crawling, discovery, download scheduling and worker management.
  - Holds the HTTP session, rate limiter, bandwidth throttler and shutdown handling.

- RateLimiter
  - Token-bucket-like simple rate controller to keep requests per second under the configured threshold.

- BandwidthThrottler
  - Token-bucket implementation to throttle bytes/sec based on `max_speed_mbps`.

- RetryStrategy
  - Error classification and exponential backoff strategy with per-error-type rules.

- DownloadQueue
  - Persistent queue supporting pause/resume, priority and save-on-exit.

- DuplicateDetector
  - Checksum-based duplicate detection, stored in `.file_hashes.json` and optionally mirrored to DB.

- MetadataExtractor
  - Reads/writes ID3 tags (mutagen), extracts artist/title/year from filename as fallback and can reorganize files.

- DatabaseManager (SQLite)
  - Stores downloads, metadata, hashes and statistics for queries and reporting (mp3_crawler.db).

- ProgressTracker
  - Tracks current speeds, ETA, counts of completed/skipped/failed downloads and formats stats for display.

### Data & persistence

- `config.yaml` — runtime configuration with sensible defaults in the code.
- `mp3_crawler.db` — SQLite DB storing downloads, metadata, hashes and statistics.
- `.crawl_progress.json` — straightforward JSON used to resume previously completed URLs.
- `.download_queue.json` — saved queue for pause/resume.
- `.file_hashes.json` — persistent hash database for duplicate detection.
- `failed_downloads.json` — per-run failures for manual inspection.

### Recovery and consistency notes

- All long-lived state is either in files (JSON) or in SQLite; the code performs periodic backups of the DB (`db_file.backup`).
- Signal handling attempts a graceful shutdown; if interrupted hard, the saved JSON files and DB still allow resuming.

### Where to look in the code

- Entry / orchestration: `mp3_crawler.py` (class `MP3Crawler`) and versioned variants `mp3_crawler_v10.py` / `v11.py`.
- Web UI: `web_interface.py` (Flask + SocketIO) provides a REST API and real-time status.
- Config defaults & loader: `load_config()` in the top of the crawler scripts.

---

This file summarizes how the pieces fit together; the `USAGE.md` file contains quick start and command examples next. 
