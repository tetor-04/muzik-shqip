# MP3 Crawler for mp3.zemra.org

A Python script that automatically crawls https://mp3.zemra.org/ and downloads MP3 files while preserving the website's folder hierarchy.

## Features

- **Recursive crawling**: Automatically discovers and navigates through all directories
- **Folder hierarchy preservation**: Creates local folders matching the website structure
- **Smart downloading**: Skips already downloaded files to resume interrupted downloads
- **Progress tracking**: Shows download progress for each file
- **Logging**: Maintains a detailed log file (`mp3_crawler.log`) of all operations
- **Polite crawling**: Includes delays between requests to avoid overloading the server

## Requirements

- Python 3.7 or higher
- Required packages (see `requirements.txt`)

## Installation

1. Install the required Python packages:
```bash
pip install -r requirements.txt
```

## Usage

Run the script:
```bash
python mp3_crawler.py
```

The script will:
1. Ask for confirmation before starting
2. Create a `downloads` folder in the current directory
3. Start crawling from the base URL
4. Download all MP3 files while recreating the folder structure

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

## Configuration

You can modify these settings in the `main()` function:

- `BASE_URL`: The starting URL to crawl (default: 'https://mp3.zemra.org/')
- `DOWNLOAD_DIR`: Local directory for downloads (default: 'downloads')

## Stopping the Script

Press `Ctrl+C` to safely interrupt the download process at any time. You can resume later, and the script will skip already downloaded files.

## Logs

All operations are logged to `mp3_crawler.log` including:
- URLs visited
- Files downloaded
- Errors encountered

## Important Notes

⚠️ **Copyright Notice**: This tool is provided for educational purposes. Be aware that downloading copyrighted music without permission may be illegal in your jurisdiction. Please respect copyright laws and support artists by purchasing music through legal platforms.

⚠️ **Server Load**: The script includes delays between requests to be respectful to the server. Do not modify these delays to make the script faster.

## Troubleshooting

- **Connection errors**: Check your internet connection and firewall settings
- **Partial downloads**: The script automatically cleans up incomplete files and you can re-run to retry
- **Permission errors**: Ensure you have write permissions in the download directory
