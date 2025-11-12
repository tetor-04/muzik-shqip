# MP3 Crawler v12.0 – CLI Documentation

## Overview
MP3 Crawler v12.0 is a Python command-line tool for automated MP3 discovery and downloading from web sources. It features advanced duplicate detection, metadata extraction, smart retry logic, persistent SQLite database tracking, and real-time progress reporting.

---

## Features

- **Automated MP3 Downloading:**
  - Crawls web directories for MP3 files
  - Supports parallel downloads (configurable thread count)
  - Rate limiting and bandwidth throttling

- **Duplicate Detection:**
  - Uses file hashes to prevent redundant downloads
  - Handles duplicates by skipping, renaming, or deleting

- **Metadata Extraction:**
  - Extracts artist, album, title, year, genre, and technical info
  - Organizes files into folders based on metadata

- **Smart Retry Logic:**
  - Implements retry strategies for failed downloads
  - Tracks error types and retry statistics

- **SQLite Database Integration:**
  - Stores downloads, metadata, file hashes, queue, statistics, and progress
  - Enables fast queries, statistics aggregation, and persistent state

- **Real-Time Progress Tracking:**
  - Tracks active downloads, speed, ETA, and success rate
  - Displays live statistics and download history in the terminal

---

## Configuration

Edit `config.yaml` to set options:

```yaml
base_url: "http://example.com/music/"   # Root URL to crawl for MP3s
download_dir: "./downloads"              # Local directory for downloads
parallel_downloads: 5                     # Number of threads
rate_limit:
  enabled: true
  requests_per_second: 2
filters:
  enabled: true
  file_size:
    min_mb: 1
    max_mb: 20
  filename_patterns:
    include: ["remix", "live"]
    exclude: ["demo"]
database:
  enabled: true
  db_file: "mp3_crawler.db"
  backup_interval: 100
progress:
  enabled: true
  history_size: 100
  update_interval: 1.0
```

---

## How to Run

1. **Activate your virtual environment:**
   ```bash
   source .venv/Scripts/activate  # Windows
   # or
   source .venv/bin/activate      # Linux/Mac
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   # Or manually:
   pip install tqdm pyyaml
   ```

3. **Run the crawler:**
   ```bash
   .venv/Scripts/python.exe mp3_crawler.py
   # Or
   python mp3_crawler.py
   ```

---

## CLI Usage & Options

- **Start the crawler:**
  ```bash
  python mp3_crawler.py
  ```

- **Monitor progress:**
  - Real-time statistics printed to the terminal
  - Includes download counts, skipped files, failures, duplicates, speed, and ETA

- **Stop the crawler:**
  - Press `Ctrl+C` to gracefully stop and save state

- **Database & Metadata:**
  - All downloads, metadata, and hashes are tracked in SQLite (`mp3_crawler.db`)
  - Use built-in CLI options or scripts to query/download stats

---

## Example CLI Output

```
============================================================
Download Statistics:
------------------------------------------------------------
Total files processed: 120
  ✓ Downloaded: 100
  ⊘ Skipped (already exists): 15
  ✗ Failed: 5
Smart Retry Statistics (v8.0):
  Total retry attempts: 12
  • Successful retries: 10
  • Failed after retries: 2
Progress Tracking (v11.0):
  Session duration: 12m 30s
  Downloads: 100/120 completed
  Files skipped: 15
  Speed:
    • Current: 2.5 MB/s
    • Average: 2.1 MB/s
  Data transferred: 1.2 GB
  Success rate: 83.3%
============================================================
```

---

## Database Schema

- **downloads**: Tracks each download (url, filepath, status, file_size, hash, timestamps)
- **metadata**: Stores extracted MP3 metadata (artist, album, title, year, genre, etc.)
- **file_hashes**: Used for duplicate detection
- **download_queue**: Manages pending downloads
- **statistics**: Aggregates stats for reporting
- **progress**: Tracks progress and history

---

## Technologies Used

- **Python 3.12**
- **SQLite3** (built-in)
- **Threading/Locks** for concurrency
- **TQDM** for progress bars
- **YAML** for configuration

---

## Troubleshooting

- **Missing dependencies:**
  - Run `pip install tqdm pyyaml` if you see import errors
- **Database issues:**
  - Delete or backup `mp3_crawler.db` if schema changes
- **Network errors:**
  - Check your base URL and internet connection

---

## Interview Highlights

- CLI-first design for automation and scripting
- Robust error handling and graceful shutdown
- Persistent, queryable database for all operations
- Easily extensible for new CLI options or batch operations
- Demonstrates advanced Python: OOP, threading, database, error handling, config management

---

## Contact

For questions or demo, contact: [your.email@example.com]
