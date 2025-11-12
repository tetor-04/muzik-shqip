## Technologies used

This project uses a small set of popular Python libraries and standard modules. Here is a quick map of the technologies and how they are used.

- Python 3.x (3.7+ supported)

- requests
  - HTTP client used for crawling pages and downloading MP3 files. Connection pooling is configured with requests.adapters.HTTPAdapter.

- BeautifulSoup (bs4) + lxml
  - HTML parsing for link discovery and extracting folder/file links from pages.

- tqdm
  - Console progress bars for per-file and overall download progress with ETA and rate display.

- pyyaml
  - Loads user configuration from `config.yaml` which is deep-merged with internal defaults.

- mutagen
  - Reads/writes ID3 tags and extracts audio metadata (title, artist, duration, bitrate).

- sqlite3 (standard lib)
  - Local SQLite database for persistent storage of downloads, metadata, file hashes and queue state (`mp3_crawler.db`).

- threading / concurrent.futures
  - Threading and ThreadPoolExecutor for concurrent downloads and background tasks.

- flask + flask_socketio
  - Optional Web UI in `web_interface.py` providing REST endpoints and real-time status via WebSockets.

- logging (standard lib)
  - Structured logging with file and console handlers and rotated backups (configurable).

- tqdm
  - Progress bars for both individual files and aggregated progress.

- hashlib / json / os / pathlib / signal
  - Standard library modules used for hashing, persistence, path handling, graceful shutdown and more.

Design patterns and notable implementations

- Token-bucket-style throttling: `BandwidthThrottler` and `RateLimiter` implement simple token/refill logic to control throughput and requests-per-second.
- Exponential backoff with jitter: `RetryStrategy` implements per-error-type retry policies to avoid thundering-herd problems when the server throttles or errors.
- Persistence & resume: Several components persist state (queue, progress, hashes, metadata) to JSON files and the SQLite DB so the crawler can resume cleanly.

Where to find versions

- The pinned/minimum dependencies are listed in `requirements.txt`.

Short notes on alternatives

- For very large scale crawls, consider using asyncio + aiohttp for lighter-weight concurrency.
- For more advanced web UIs or multi-user access, a small FastAPI service with an async worker pool would scale better.
