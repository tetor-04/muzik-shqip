# MP3 Crawler for mp3.zemra.org

A high-performance Python script that automatically crawls https://mp3.zemra.org/ and downloads MP3 files while preserving the website's folder hierarchy.

## Features

### Core Features
- **Interactive Mode**: Browse and select specific folders before downloading
- **Parallel Downloads**: Download multiple files and folders simultaneously for maximum speed
- **Progress Bars with ETA**: Real-time progress bars showing download speed, ETA, and completion percentage
- **Download Size Estimation**: Estimates total download size before starting (samples first 10 folders)
- **Overall Progress Tracking**: Shows total files downloaded out of estimated total count
- **Resume Capability**: Automatically tracks and resumes interrupted downloads via JSON progress file
- **Recursive Crawling**: Automatically discovers and navigates through all directories
- **Folder Hierarchy Preservation**: Creates local folders matching the website structure
- **Smart Downloading**: Skips already downloaded files to avoid re-downloading

### Configuration & Control
- **Configuration File**: Centralized YAML config file (`config.yaml`) for all settings
- **Command Line Arguments**: Override any config setting via CLI flags
- **Rate Limiting**: Configurable requests per second to be respectful to the server (default: 5 req/sec)
- **Bandwidth Throttling**: Limit download speed in Mbps for background downloads or shared connections
- **Speed Options**: Choose between Normal (10 workers), Fast (20 workers), or Maximum (30 workers) speed

### Reliability & Recovery
- **Error Recovery**: Exponential backoff retry mechanism with intelligent error categorization
- **Failed Downloads Tracking**: Persistent JSON file tracking all failed downloads with error details
- **Retry Statistics**: Shows successful retries and failed downloads summary by error type
- **Thread-Safe**: Uses locks for safe concurrent operations
- **Connection Pooling**: Optimized HTTP connections for faster downloads

### Advanced Features (v6.0)
- **Duplicate Detection**: Checksum-based duplicate file detection
  - MD5 or SHA256 hashing algorithms
  - Automatic duplicate handling (skip, rename, or delete)
  - Persistent hash database for cross-session tracking
  - Saves disk space and bandwidth
- **Download Queue Management**: Advanced queue control
  - Pause/resume downloads at any time
  - Priority queue support for important files
  - Queue persistence across sessions
  - Graceful shutdown with state preservation

### Other Features
- **Duplicate Filtering**: Automatically filters out sorting parameter links
- **Logging**: Maintains a detailed log file (`mp3_crawler.log`) of all operations

## Requirements

- Python 3.7 or higher
- Required packages (see `requirements.txt`):
  - `requests` - HTTP library for downloads
  - `beautifulsoup4` - HTML parsing
  - `lxml` - XML/HTML parser
  - `tqdm` - Progress bars with ETA
  - `pyyaml` - Configuration file support

## Installation

1. Install the required Python packages:
```bash
pip install -r requirements.txt
```

2. (Optional) Customize `config.yaml` to adjust settings like download speed, rate limits, workers, etc.

## Usage

### Basic Usage

Run the script with default settings:
```bash
python mp3_crawler.py
```

### Command Line Options

```bash
# Limit download speed to 5 Mbps (useful for background downloads)
python mp3_crawler.py --max-speed 5

# Change rate limit to 10 requests per second
python mp3_crawler.py --rate-limit 10

# Disable rate limiting entirely (use with caution!)
python mp3_crawler.py --no-rate-limit

# Override worker count
python mp3_crawler.py --workers 15

# Use custom configuration file
python mp3_crawler.py --config my_config.yaml

# Combine multiple options
python mp3_crawler.py --max-speed 10 --rate-limit 8 --workers 20
```

### Available CLI Arguments

- `--config` / `-c`: Path to configuration file (default: `config.yaml`)
- `--max-speed` / `-s`: Maximum download speed in Mbps (0 = unlimited)
- `--rate-limit` / `-r`: Maximum requests per second
- `--no-rate-limit`: Disable rate limiting entirely
- `--workers` / `-w`: Number of parallel download workers
- `--help` / `-h`: Show all options with examples

### Interactive Workflow

The script will:
1. Ask you to select a download speed (Normal/Fast/Maximum)
2. Show all available root folders (e.g., Muzik-Shqip-2025, Valle-Dasmash, etc.)
3. Present three options:
   - **Option 1**: Browse a single folder to explore subdirectories
   - **Option 2**: Select specific folders to download (comma-separated)
   - **Option 3**: Download all folders at once
4. Create a `downloads` folder in the current directory
5. Download selected content with parallel processing

### Selection Options

**Speed Selection:**
- **1 - Normal**: 10 parallel workers (good for slower connections)
- **2 - Fast**: 20 parallel workers (balanced performance)
- **3 - Maximum**: 30 parallel workers (maximum speed, requires fast internet)

**Folder Selection:**
After seeing the root folders, you can:
- Enter a folder number to explore its contents
- Select multiple folders by comma-separated numbers (e.g., `1,3,5`)
- Choose "all" to download everything
- Type "back" to return when browsing

**Download Modes:**
- Downloads up to 30 files simultaneously within each folder
- Downloads up to 10 folders in parallel
- Shows real-time statistics (downloaded, skipped, failed)

### Example folder structure

```
downloads/
├── Muzik-Shqip-2025/
│   ├── song1.mp3
│   └── song2.mp3
├── Muzik-Shqip-2024/
│   └── ...
├── Valle-Dasmash/
│   └── ...
└── ILAHIJE/
    └── ...
```

## Performance

The crawler is optimized for maximum download speed:

- **Dual-level parallelization**: Files and folders download concurrently
- **HTTP connection pooling**: Maintains persistent connections for efficiency
- **Thread-safe operations**: Uses locks to prevent race conditions
- **Smart retry logic**: Automatically retries failed downloads up to 3 times
- **Duplicate detection**: Filters out sorting parameter links to avoid re-downloading

### Typical Performance
- **Single folder** (400+ songs): 2-3 minutes on fast connections
- **Full category download**: Scales with number of folders (10 folders = ~5-10 minutes)
- **Speed**: ~0.8-1.5 seconds per song average (depending on file size and connection)
- **Progress Display**: Per-file progress bars show download speed (KB/s, MB/s) and ETA
- **Overall Tracking**: See "X/Y files" completed in real-time across all downloads

## Configuration File (`config.yaml`)

The crawler uses a YAML configuration file for easy customization. All settings can be modified without touching the code:

### Main Settings
- `base_url`: Website to crawl (default: `https://mp3.zemra.org/`)
- `download_dir`: Local directory for downloads (default: `downloads`)
- `max_depth`: Maximum crawling depth (default: `10`)
- `workers`: Parallel download counts for Normal/Fast/Maximum modes

### Rate Limiting & Bandwidth
- `rate_limit.enabled`: Enable/disable rate limiting (default: `true`)
- `rate_limit.requests_per_second`: Max requests per second (default: `5`)
- `bandwidth.max_speed_mbps`: Bandwidth limit in Mbps (default: `0` = unlimited)

### Error Recovery
- `retry.max_attempts`: Maximum retry attempts per file (default: `3`)
- `retry.backoff_delays`: Exponential backoff delays in seconds (default: `[1, 2, 4]`)

### Connection & Performance
- `connection.timeout`: Request timeout in seconds (default: `30`)
- `connection.pool_connections`: Connection pool size (default: `10`)
- `connection.pool_maxsize`: Maximum pool size (default: `20`)

### Duplicate Detection & Queue Management (v6.0)
- `duplicate_detection.enabled`: Enable duplicate detection (default: `true`)
- `duplicate_detection.algorithm`: Hash algorithm - 'md5' or 'sha256' (default: `md5`)
- `duplicate_detection.action`: Action for duplicates - 'skip', 'rename', or 'delete' (default: `skip`)
- `duplicate_detection.database_file`: Hash database filename (default: `.file_hashes.json`)
- `queue_management.enabled`: Enable queue management (default: `true`)
- `queue_management.allow_pause`: Allow pause/resume (default: `true`)
- `queue_management.allow_priority`: Enable priority queue (default: `true`)
- `queue_management.queue_file`: Queue persistence file (default: `.download_queue.json`)

### Other Settings
- `progress.save_interval`: Save progress every N files (default: `10`)
- `logging.level`: Log level - DEBUG, INFO, WARNING, ERROR (default: `INFO`)
- `files.skip_existing`: Skip already downloaded files (default: `true`)

See `config.yaml` for all available options and detailed comments.

## Stopping the Script

Press `Ctrl+C` to safely interrupt the download process at any time. **v6.0 Enhancement**: The script now gracefully handles interruptions:
- Automatically saves duplicate detection database
- Preserves download queue state for resume
- Saves progress tracking information
- Clean exit without data loss
- Resume from exactly where you left off

## Logs and Progress Tracking

### Log File (`mp3_crawler.log`)
All operations are logged including:
- URLs visited and crawled
- Files downloaded with sizes
- Files skipped (already exist)
- Download statistics
- Errors encountered with stack traces
- Retry attempts and outcomes

### Progress File (`.crawl_progress.json`)
Automatic resume capability via JSON progress tracking:
- Saves downloaded file paths and timestamps
- Automatically loads on startup to resume interrupted downloads
- Prevents re-downloading already completed files
- Hidden file (starts with `.`) to avoid clutter

### Failed Downloads File (`failed_downloads.json`)
Tracks all failed downloads for manual review:
- URL and local path of failed downloads
- Error type (network, server, filesystem, unknown)
- Detailed error message
- Number of retry attempts made
- Timestamp of last failure
- Useful for identifying patterns and troubleshooting persistent issues

### Hash Database File (`.file_hashes.json`) - v6.0
Duplicate detection database:
- Maps file hashes to file paths
- Supports MD5 and SHA256 algorithms
- Enables cross-session duplicate detection
- Automatically updated as files are downloaded
- Helps save disk space and bandwidth

### Download Queue File (`.download_queue.json`) - v6.0
Queue persistence for pause/resume:
- Tracks pending, downloading, completed, and failed items
- Preserves queue state across sessions
- Supports priority-based ordering
- Automatically saved on exit or interrupt
- Enables graceful shutdown and resume

## Statistics

At the end of each run, the script displays:
- ✓ **Downloaded**: Number of new files downloaded
- ⊘ **Skipped**: Number of files already present (not re-downloaded)
- ✗ **Failed**: Number of download failures (after all retry attempts)
- ↻ **Successfully Retried**: Number of files that succeeded after retrying
- 🔄 **Duplicates Found**: Number of duplicate files detected (v6.0)
- **Total**: Total files processed
- **Queue Statistics**: Pending, completed, and failed queue items (v6.0)
- **Failed Downloads Summary**: Breakdown of failures by error type (network, server, filesystem, unknown)
- **Duplicate Detection Summary**: Hash algorithm, action taken, and database location (v6.0)
- **Reference**: Points to `failed_downloads.json` for detailed failure information

## Important Notes

⚠️ **Copyright Notice**: This tool is provided for educational purposes. Be aware that downloading copyrighted music without permission may be illegal in your jurisdiction. Please respect copyright laws and support artists by purchasing music through legal platforms.

⚠️ **Server Load**: The script includes delays between requests to be respectful to the server. Do not modify these delays to make the script faster.

## Version History

### v6.0 (Current) - November 2025
**Duplicate Detection & Queue Management:**
- 🔍 **Duplicate Detection System**: Intelligent duplicate file detection
  - Checksum-based detection using MD5 or SHA256 algorithms
  - Persistent hash database (`.file_hashes.json`) for cross-session tracking
  - Configurable actions: skip, rename, or delete duplicates
  - Automatic duplicate detection after each download
  - Performance tested: MD5 ~0.034s per 5MB file, SHA256 ~0.039s per 5MB file
  - Saves disk space and bandwidth by avoiding duplicate downloads
- 📋 **Download Queue Management**: Advanced queue control features
  - Pause/resume functionality during downloads (Ctrl+C gracefully saves state)
  - Priority queue support for important files
  - Queue persistence across sessions (`.download_queue.json`)
  - Automatic state preservation on shutdown or interruption
  - Queue statistics tracking (pending, downloading, completed, failed)
  - Thread-safe queue operations
- 🛡️ **Graceful Shutdown**: Signal handlers for safe interruption
  - Catches SIGINT (Ctrl+C) and SIGTERM signals
  - Automatically saves duplicate database and queue state
  - Preserves all progress for seamless resume
  - Clean exit without data loss
- 📊 **Enhanced Statistics**: Additional reporting for v6.0 features
  - Duplicate count with hash algorithm and action details
  - Queue statistics in final summary
  - Separate section for duplicate detection info
- 🧪 **Comprehensive Test Suite**: Full test coverage for new features
  - Duplicate detection tests (hash calculation, detection, actions)
  - Queue management tests (add, priority, pause/resume, persistence)
  - Integration tests with configuration
  - Performance benchmarks for hash algorithms
  - All tests passing ✓
- ⚙️ **Configuration Updates**: New config sections for v6.0
  - `duplicate_detection`: Control hash algorithm, action, and database
  - `queue_management`: Enable pause/resume, priority, and persistence

### v5.0-final - November 2025
**Stable Release - Performance Optimized:**
- ✅ **Optimized Configuration**: Rate limiting disabled by default for maximum performance
  - Full-speed downloads out of the box (300-500+ KB/s)
  - Rate limiting and bandwidth throttling available via config or CLI when needed
  - Default config prioritizes performance while remaining configurable
- 🔧 **Progress Tracking Cleanup**: Added utility to clean completed URLs from progress file
  - Allows re-downloading deleted content
  - Resolves skip issues when folders are removed
- 📦 **Comprehensive Backup**: v5_final backup created with performance configuration
  - `backup/mp3_crawler_v5_final.py`: Crawler with optimized defaults
  - `backup/config_v5_final.yaml`: Performance-focused configuration
  - `backup/mp3_crawler_v5_final.zip`: Compressed archive
- 🚀 **Production Ready**: All features tested and verified stable
  - Configuration system: ✓
  - Rate limiting (optional): ✓
  - Bandwidth throttling (optional): ✓
  - Command line arguments: ✓
  - Performance optimization: ✓
  - Progress tracking: ✓

### v5.0 - November 2025
**Configuration, Rate Limiting & Bandwidth Control:**
- ⚙️ **Configuration File Support**: Centralized `config.yaml` for all settings
  - Easy customization without editing code
  - Deep merge of user config with sensible defaults
  - Categories: website, download, performance, retry, rate limiting, bandwidth, connection, progress, logging, files
- 🎛️ **Command Line Arguments**: Override any config setting via CLI
  - `--config`: Custom config file path
  - `--max-speed`: Bandwidth limit in Mbps
  - `--rate-limit`: Requests per second limit
  - `--no-rate-limit`: Disable rate limiting
  - `--workers`: Override worker count
  - Informative startup messages showing active limits
- ⏱️ **Rate Limiting**: Respectful server interaction
  - Token bucket algorithm for precise control
  - Default: 5 requests per second (configurable)
  - Prevents overwhelming the server
  - Thread-safe implementation
  - Can be disabled if needed
- 🚦 **Bandwidth Throttling**: Control download speed
  - Limit bandwidth in Mbps for background downloads
  - Token bucket algorithm for smooth throttling
  - Useful for shared connections or bandwidth management
  - Zero overhead when unlimited (default)
  - Per-chunk throttling for accurate limiting
- 🧪 **Test Suite**: Comprehensive feature validation
  - Config loading verification
  - Rate limiter accuracy tests
  - Bandwidth throttler performance tests
  - All features verified working correctly

### v4.0 - November 2025
**Error Recovery & Reliability:**
- 🔄 **Exponential Backoff Retry**: Automatic retry with increasing delays (1s → 2s → 4s)
  - Maximum 3 retry attempts per file
  - Smart retry logic for transient failures
- 📝 **Failed Downloads Tracker**: Persistent `failed_downloads.json` file tracking:
  - Failed download URLs and local paths
  - Error types and detailed messages
  - Retry counts and timestamps
  - Failed downloads summary grouped by error type
- 🏷️ **Error Categorization**: Intelligent error classification:
  - **Network errors**: Connection issues, timeouts, SSL/certificate problems
  - **Server errors**: 404 not found, 403 forbidden, 5xx server errors
  - **Filesystem errors**: Permission denied, disk space, I/O errors
  - **Unknown errors**: Catch-all with exception details
- 📊 **Enhanced Statistics**: Improved reporting with:
  - Retry success count
  - Failed downloads summary by error type
  - Reference to failed_downloads.json for manual review
- 🐛 **Bug Fixes**: 
  - Fixed KeyError in statistics printing using defensive .get() method
  - Improved error handling robustness

### v3.0 - November 2025
**Major enhancements:**
- ✨ **Progress Bars with ETA**: Real-time tqdm progress bars for each download showing:
  - Download speed (KB/s, MB/s with proper units)
  - Time remaining (ETA)
  - Percentage completion
  - File size progress (e.g., "2.5M/4.2M")
- 📊 **Overall Progress Tracking**: Shows total files downloaded (e.g., "338/405 files")
- 📏 **Download Size Estimation**: Estimates total download size before starting
  - Samples first 10 folders up to depth 2
  - Uses HEAD requests to get file sizes without downloading
  - Displays estimated size in MB/GB
- 💾 **Resume Capability**: Automatic progress persistence via `.crawl_progress.json`
  - Tracks all downloaded files with timestamps
  - Automatically resumes interrupted downloads
  - Prevents duplicate downloads across sessions
- 🐛 **Bug Fixes**: Fixed dictionary unpacking issue in size estimation

### v2.0 - November 2025
- Added parallel downloads with configurable worker counts
- Interactive mode with folder browsing
- Speed selection (Normal/Fast/Maximum)
- Multi-folder selection capability
- Enhanced statistics and logging

### v1.0 - Initial Release
- Basic recursive crawler with sequential downloads

**Backups:** All previous versions stored in `backup/` folder with zip archives.

## Troubleshooting

- **Connection errors**: Check your internet connection and firewall settings. The script will automatically retry with exponential backoff.
- **Too many workers**: If downloads fail frequently, try a lower speed setting or use `--workers` to reduce parallel downloads
- **Partial downloads**: The script automatically cleans up incomplete files and you can re-run to retry
- **Permission errors**: Ensure you have write permissions in the download directory
- **Slow downloads**: Ensure nothing else is using your bandwidth; try Maximum speed mode or remove `--max-speed` limit
- **Memory issues**: Lower the worker count or download folders individually using `--workers 5`
- **Progress bars overlap**: This is normal during parallel downloads; final statistics will be accurate
- **Size estimation slow**: Only samples first 10 folders; skip this step if needed (press Ctrl+C during estimation)
- **Persistent failures**: Check `failed_downloads.json` for detailed error information and patterns
- **Network timeouts**: Script automatically retries with 1s, 2s, then 4s delays between attempts
- **Server errors (5xx)**: These are logged and the script will retry; check if server is experiencing issues
- **Rate limiting issues**: If downloads are too slow, increase with `--rate-limit 10` or disable with `--no-rate-limit`
- **Bandwidth throttling**: If set too low, downloads will be very slow. Adjust with `--max-speed` or set to `0` in config for unlimited
- **Configuration errors**: Check `config.yaml` syntax. Use `--config` to specify a different config file or delete it to use defaults
- **Duplicate detection issues** (v6.0): Check `.file_hashes.json` for database integrity. Delete file to rebuild from scratch
- **Queue not resuming** (v6.0): Verify `.download_queue.json` exists and is valid JSON. Delete to start fresh queue
- **Graceful shutdown not working** (v6.0): Ensure signal handlers are not being blocked by antivirus or system tools
