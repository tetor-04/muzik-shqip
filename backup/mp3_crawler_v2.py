#!/usr/bin/env python3
"""
MP3 Crawler for mp3.zemra.org
Downloads MP3 files while preserving the website's folder structure.

DOM Structure:
- Main directories: folders like /Muzik-Shqip-2025/
- Subdirectories: accessed via query params ?dir=./SONG-NAME
- MP3 files: direct links like ./SONG-NAME/file.mp3
"""

import os
import re
import time
import requests
from urllib.parse import urljoin, urlparse, unquote, quote
from bs4 import BeautifulSoup
from pathlib import Path
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('mp3_crawler.log'),
        logging.StreamHandler()
    ]
)

class MP3Crawler:
    def __init__(self, base_url, download_dir='downloads', max_depth=3, max_workers=5):
        """
        Initialize the MP3 crawler.
        
        Args:
            base_url: The base URL to start crawling from
            download_dir: Local directory to save downloaded files
            max_depth: Maximum depth to crawl (default: 3)
            max_workers: Number of parallel download threads (default: 5)
        """
        self.base_url = base_url.rstrip('/')
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(exist_ok=True)
        self.visited_urls = set()
        self.max_depth = max_depth
        self.max_workers = max_workers
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        # Configure connection pooling for better performance
        pool_size = max(20, max_workers + 10)
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=pool_size,
            pool_maxsize=pool_size,
            max_retries=3
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        self.download_lock = threading.Lock()
        self.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
        
    def get_page_content(self, url):
        """Fetch and return the content of a page."""
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            logging.error(f"Error fetching {url}: {e}")
            return None
    
    def extract_links(self, html, current_url):
        """Extract all relevant links from the HTML.
        
        Handles the folder structure:
        1. Main folders: Muzik-Shqip-2025, Valle-Dasmash (end with /)
        2. Song folders: accessed via ?dir=./FOLDER-NAME
        3. MP3 files: direct links to .mp3 files
        """
        soup = BeautifulSoup(html, 'html.parser')
        links = {
            'directories': [],
            'mp3_files': []
        }
        
        # Parse current URL to handle query parameters properly
        parsed_current = urlparse(current_url)
        base_path = parsed_current.scheme + '://' + parsed_current.netloc + parsed_current.path
        
        # Find all links in the page
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            
            # Skip unwanted links (including sorting parameters)
            if any(skip in href.lower() for skip in ['convert', 'download-mp3', 'kerko.php', 'facebook', 'twitter', 
                                                       'freevisitorcounters', 'kthehu mbrapa', 'sort_by=', '&sort_as=']):
                continue
            
            # Type 1: Song folders with query parameters (?dir=./FOLDER-NAME)
            # Example: ?dir=./2TON - DHURATA
            if href.startswith('?dir=./'):
                folder_name = href[7:]  # Remove '?dir=./'
                full_url = base_path.rstrip('/') + '/' + href
                links['directories'].append(full_url)
                logging.debug(f"Found song folder: {folder_name}")
            
            # Type 2: MP3 files (./path/file.mp3)
            # Example: ./2TON - DHURATA/2TON - DHURATA.mp3
            elif href.lower().endswith('.mp3'):
                if href.startswith('./'):
                    # Convert relative path to absolute
                    full_url = base_path.rstrip('/') + '/' + href[2:]  # Remove './' and add to base
                else:
                    full_url = urljoin(base_path, href)
                links['mp3_files'].append(full_url)
                logging.debug(f"Found MP3: {href}")
            
            # Type 3: Main category folders (starting with ./ but not .mp3)
            # Example: ./Muzik-Shqip-2025
            elif href.startswith('./') and not href.lower().endswith('.mp3') and not href.lower().endswith('.zip'):
                folder_name = href[2:]  # Remove './'
                full_url = base_path.rstrip('/') + '/' + folder_name + '/'
                logging.debug(f"Found category folder: {folder_name}")
                links['directories'].append(full_url)
            
            # Type 4: Main category folders (ending with / - legacy check)
            # Example: Muzik-Shqip-2025/
            elif href.endswith('/') and not href.startswith('http') and not href.startswith('?'):
                full_url = urljoin(self.base_url + '/', href)
                logging.debug(f"Checking folder: {href} -> {full_url} (base: {self.base_url}, current: {current_url})")
                if full_url.startswith(self.base_url) and full_url != current_url:
                    links['directories'].append(full_url)
                    logging.debug(f"Found category folder (legacy): {href}")
        
        return links
    
    def get_relative_path(self, url):
        """Convert URL to relative path for local storage.
        
        Handles both regular paths and query-based paths.
        """
        parsed = urlparse(url)
        path = unquote(parsed.path)
        
        # If there's a query parameter with dir, use that for the path
        if parsed.query and 'dir=' in parsed.query:
            # Extract the directory from query parameter
            dir_param = parsed.query.split('dir=')[-1]
            if dir_param.startswith('./'):
                dir_param = dir_param[2:]  # Remove './'
            path = path.rstrip('/') + '/' + dir_param
        
        # Remove leading slash and clean up
        path = path.lstrip('/')
        return path
    
    def download_mp3(self, url, local_path):
        """Download an MP3 file (thread-safe)."""
        try:
            # Check if file already exists
            if local_path.exists():
                with self.download_lock:
                    self.stats['skipped'] += 1
                logging.info(f"File already exists, skipping: {local_path.name}")
                return True
            
            # Create parent directory (thread-safe)
            with self.download_lock:
                local_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Download file
            logging.info(f"Downloading: {url}")
            response = self.session.get(url, stream=True, timeout=60)
            response.raise_for_status()
            
            # Get file size
            total_size = int(response.headers.get('content-length', 0))
            
            # Write to file
            with open(local_path, 'wb') as f:
                downloaded = 0
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
            
            with self.download_lock:
                self.stats['downloaded'] += 1
            logging.info(f"Downloaded: {local_path.name} ({downloaded / 1024 / 1024:.2f} MB)")
            return True
            
        except Exception as e:
            with self.download_lock:
                self.stats['failed'] += 1
            logging.error(f"Error downloading {url}: {e}")
            # Clean up partial download
            if local_path.exists():
                local_path.unlink()
            return False
    

    def crawl_directory(self, url, depth=0):
        """Recursively crawl directories and download MP3 files with parallel downloads."""
        # Check depth limit
        if depth > self.max_depth:
            logging.info(f"{'  ' * depth}Max depth reached, skipping")
            return
            
        # Avoid infinite loops
        if url in self.visited_urls:
            return
        
        self.visited_urls.add(url)
        logging.info(f"{'  ' * depth}[Depth {depth}] Crawling: {url}")
        
        # Get page content
        html = self.get_page_content(url)
        if not html:
            return
        
        # Extract links
        links = self.extract_links(html, url)
        
        mp3_count = len(links['mp3_files'])
        logging.info(f"{'  ' * depth}Found: {len(links['directories'])} subdirs, "
                    f"{mp3_count} MP3 file{'s' if mp3_count != 1 else ''}")
        
        # Download all MP3 files found on this page (in parallel)
        if mp3_count > 0:
            download_tasks = []
            for mp3_url in links['mp3_files']:
                rel_path = self.get_relative_path(mp3_url)
                local_path = self.download_dir / rel_path
                download_tasks.append((mp3_url, local_path))
            
            # Use ThreadPoolExecutor for parallel downloads
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                futures = {executor.submit(self.download_mp3, url, path): url for url, path in download_tasks}
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception as e:
                        logging.error(f"Download task failed: {e}")
        
        # Recursively crawl subdirectories (in parallel if many folders)
        if len(links['directories']) > 3 and depth == 0:
            # For large sets of subdirectories at root level, crawl in parallel
            parallel_crawlers = min(10, len(links['directories']))  # Up to 10 folders at once
            with ThreadPoolExecutor(max_workers=parallel_crawlers) as executor:
                futures = [executor.submit(self.crawl_directory, dir_url, depth + 1) 
                          for dir_url in links['directories']]
                for future in as_completed(futures):
                    try:
                        future.result()
                    except Exception as e:
                        logging.error(f"Subdirectory crawl failed: {e}")
        else:
            # For small sets or deeper levels, crawl sequentially
            for dir_url in links['directories']:
                self.crawl_directory(dir_url, depth + 1)
    
    def fetch_folder_hierarchy(self, url, depth=0, max_depth=2):
        """Fetch folder structure without downloading files.
        
        Returns a list of folder info: {'name': str, 'url': str, 'depth': int}
        """
        if depth > max_depth or url in self.visited_urls:
            return []
        
        self.visited_urls.add(url)
        folders = []
        
        html = self.get_page_content(url)
        if not html:
            return folders
        
        links = self.extract_links(html, url)
        
        # Process subdirectories - these are what we want to show
        for dir_url in links['directories']:
            # Get folder name from URL
            parsed = urlparse(dir_url)
            if '?dir=' in dir_url:
                folder_name = unquote(dir_url.split('?dir=./')[-1])
            else:
                folder_name = parsed.path.rstrip('/').split('/')[-1]
            
            # For each subdirectory, check if it has content
            sub_html = self.get_page_content(dir_url)
            if sub_html:
                sub_links = self.extract_links(sub_html, dir_url)
                
                folders.append({
                    'name': folder_name,
                    'url': dir_url,
                    'depth': depth,
                    'mp3_count': len(sub_links['mp3_files']),
                    'subfolders': len(sub_links['directories'])
                })
                
                # Recursively fetch deeper levels if requested
                if depth < max_depth:
                    subfolders = self.fetch_folder_hierarchy(dir_url, depth + 1, max_depth)
                    folders.extend(subfolders)
            
            time.sleep(0.3)  # Be polite to server
        
        return folders
    
    def print_stats(self):
        """Print download statistics."""
        total = self.stats['downloaded'] + self.stats['skipped'] + self.stats['failed']
        print("\n" + "=" * 60)
        print("Download Statistics:")
        print("-" * 60)
        print(f"Total files processed: {total}")
        print(f"  ✓ Downloaded: {self.stats['downloaded']}")
        print(f"  ⊘ Skipped (already exists): {self.stats['skipped']}")
        print(f"  ✗ Failed: {self.stats['failed']}")
        print("=" * 60)
    
    def start(self):
        """Start the crawling process."""
        logging.info(f"Starting MP3 crawler for {self.base_url}")
        logging.info(f"Download directory: {self.download_dir.absolute()}")
        logging.info(f"Parallel downloads: {self.max_workers} threads")
        
        try:
            self.crawl_directory(self.base_url)
            logging.info("Crawling completed!")
            self.print_stats()
        except KeyboardInterrupt:
            logging.info("\nCrawling interrupted by user")
            self.print_stats()
        except Exception as e:
            logging.error(f"Unexpected error: {e}")
            self.print_stats()


def main():
    """Main function to run the crawler."""
    print("=" * 60)
    print("MP3 Crawler for mp3.zemra.org")
    print("=" * 60)
    
    # Configuration options
    print("\nOptions:")
    print("1. Crawl entire site (will take a VERY long time)")
    print("2. Crawl a specific category (e.g., Muzik-Shqip-2025)")
    print("3. Test mode (crawl first 5 songs from a category)")
    print("4. Interactive mode - Browse and select folders to download")
    
    choice = input("\nSelect option (1-4): ").strip()
    
    BASE_URL = 'https://mp3.zemra.org/'
    DOWNLOAD_DIR = 'downloads'
    MAX_DEPTH = 3
    
    # Ask user for speed preference
    print("\nDownload Speed Options:")
    print("1. Normal speed (10 parallel downloads)")
    print("2. Fast speed (20 parallel downloads)")
    print("3. Maximum speed (30 parallel downloads - uses full bandwidth)")
    
    speed_choice = input("Select speed (1-3, default=2): ").strip() or "2"
    
    if speed_choice == "1":
        MAX_WORKERS = 10
    elif speed_choice == "3":
        MAX_WORKERS = 30
        print("⚡ Maximum speed mode - using full bandwidth!")
    else:
        MAX_WORKERS = 20
    
    if choice == '4':
        # Interactive folder selection mode
        print("\n" + "=" * 60)
        print("Interactive Folder Selection Mode")
        print("=" * 60)
        print("\nFetching folders from root...")
        
        try:
            # Create crawler and fetch root page
            crawler = MP3Crawler(BASE_URL, DOWNLOAD_DIR, max_depth=MAX_DEPTH, max_workers=MAX_WORKERS)
            html = crawler.get_page_content(BASE_URL)
            
            if not html:
                print("Error: Could not fetch the main page.")
                return
            
            # Extract folders from root
            links = crawler.extract_links(html, BASE_URL)
            
            if not links['directories']:
                print("Error: No folders found at root level.")
                return
            
            # Build folder list
            root_folders = []
            for dir_url in links['directories']:
                parsed = urlparse(dir_url)
                folder_name = parsed.path.rstrip('/').split('/')[-1]
                root_folders.append({'name': folder_name, 'url': dir_url})
            
            # Display folders
            print("\n" + "=" * 60)
            print("Folders found at root level:")
            print("-" * 60)
            for idx, folder in enumerate(root_folders, 1):
                print(f"{idx:3d}. {folder['name']}")
            
            print("\n" + "=" * 60)
            print("What would you like to do?")
            print("-" * 60)
            print("1. Select a folder to explore further")
            print("2. Download specific folder(s)")
            print("3. Download all folders")
            print("0. Cancel")
            
            action = input("\nYour choice (1-3): ").strip()
            
            if action == '0':
                print("Cancelled.")
                return
            
            elif action == '1':
                # Select and explore a folder
                folder_num = input(f"\nEnter folder number (1-{len(root_folders)}): ").strip()
                folder_idx = int(folder_num) - 1
                
                if not (0 <= folder_idx < len(root_folders)):
                    print("Invalid folder number.")
                    return
                
                selected = root_folders[folder_idx]
                print(f"\nYou selected: {selected['name']}")
                print("Fetching contents...")
                
                # Fetch contents of selected folder
                html = crawler.get_page_content(selected['url'])
                if not html:
                    print("Error: Could not fetch folder contents.")
                    return
                
                links = crawler.extract_links(html, selected['url'])
                
                # Show what's inside
                print(f"\nInside '{selected['name']}':")
                print("-" * 60)
                
                subfolders = []
                if links['directories']:
                    print(f"Subfolders found: {len(links['directories'])}")
                    for i, dir_url in enumerate(links['directories'][:10], 1):
                        if '?dir=' in dir_url:
                            name = unquote(dir_url.split('?dir=./')[-1])
                        else:
                            name = urlparse(dir_url).path.rstrip('/').split('/')[-1]
                        subfolders.append({'name': name, 'url': dir_url})
                        print(f"  {i}. {name}")
                    
                    # Add remaining subfolders to list (even if not displayed)
                    for dir_url in links['directories'][10:]:
                        if '?dir=' in dir_url:
                            name = unquote(dir_url.split('?dir=./')[-1])
                        else:
                            name = urlparse(dir_url).path.rstrip('/').split('/')[-1]
                        subfolders.append({'name': name, 'url': dir_url})
                    
                    if len(links['directories']) > 10:
                        print(f"  ... and {len(links['directories']) - 10} more")
                
                if links['mp3_files']:
                    print(f"\nMP3 files found: {len(links['mp3_files'])}")
                
                print("\nOptions:")
                print("D       - Download this entire folder (all subfolders)")
                print("<num>   - Download specific subfolder(s) (e.g., 1 or 1,3,5)")
                print("C       - Cancel")
                
                choice = input("\nYour choice: ").strip().upper()
                
                if choice == 'D':
                    print(f"\nDownloading '{selected['name']}' and all its contents...")
                    crawler.visited_urls.clear()
                    crawler.crawl_directory(selected['url'], depth=0)
                    print("\nDownload completed!")
                
                elif choice == 'C':
                    print("Cancelled.")
                
                else:
                    # Try to parse as subfolder selection
                    try:
                        # Parse comma-separated numbers
                        indices = [int(x.strip()) - 1 for x in choice.split(',')]
                        
                        to_download = []
                        for idx in indices:
                            if 0 <= idx < len(subfolders):
                                to_download.append(subfolders[idx])
                            else:
                                print(f"Invalid subfolder number: {idx + 1}")
                        
                        if not to_download:
                            print("No valid subfolders selected.")
                            return
                        
                        print("\nWill download:")
                        for folder in to_download:
                            print(f"  - {folder['name']}")
                        
                        confirm = input("\nProceed? (yes/no): ").strip().lower()
                        if confirm in ['yes', 'y']:
                            # Download all folders in parallel for maximum speed
                            print(f"\n⚡ Downloading {len(to_download)} folders in parallel...")
                            crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                            
                            with ThreadPoolExecutor(max_workers=min(10, len(to_download))) as executor:
                                futures = []
                                for folder in to_download:
                                    future = executor.submit(crawler.crawl_directory, folder['url'], 0)
                                    futures.append(future)
                                
                                # Wait for all downloads to complete
                                for future in as_completed(futures):
                                    try:
                                        future.result()
                                    except Exception as e:
                                        logging.error(f"Folder download failed: {e}")
                            
                            crawler.print_stats()
                        else:
                            print("Cancelled.")
                    
                    except ValueError:
                        print("Invalid input. Use D, C, or folder numbers (e.g., 1,3,5)")
            
            elif action == '2':
                # Download specific folders
                selection = input(f"\nEnter folder numbers (comma-separated, e.g., 1,3,5): ").strip()
                indices = [int(x.strip()) - 1 for x in selection.split(',')]
                
                to_download = []
                for idx in indices:
                    if 0 <= idx < len(root_folders):
                        to_download.append(root_folders[idx])
                
                if not to_download:
                    print("No valid folders selected.")
                    return
                
                print("\nWill download:")
                for folder in to_download:
                    print(f"  - {folder['name']}")
                
                confirm = input("\nProceed? (yes/no): ").strip().lower()
                if confirm in ['yes', 'y']:
                    # Download all folders in parallel for maximum speed
                    print(f"\n⚡ Downloading {len(to_download)} folders in parallel...")
                    crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                    
                    with ThreadPoolExecutor(max_workers=min(10, len(to_download))) as executor:
                        futures = []
                        for folder in to_download:
                            future = executor.submit(crawler.crawl_directory, folder['url'], 0)
                            futures.append(future)
                        
                        # Wait for all downloads to complete
                        for future in as_completed(futures):
                            try:
                                future.result()
                            except Exception as e:
                                logging.error(f"Folder download failed: {e}")
                    
                    crawler.print_stats()
                else:
                    print("Cancelled.")
            
            elif action == '3':
                # Download all
                print("\nWill download ALL folders:")
                for folder in root_folders:
                    print(f"  - {folder['name']}")
                
                confirm = input("\nThis will download everything. Proceed? (yes/no): ").strip().lower()
                if confirm in ['yes', 'y']:
                    # Download all folders in parallel for maximum speed
                    print(f"\n⚡ Downloading ALL {len(root_folders)} folders in parallel...")
                    crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                    
                    with ThreadPoolExecutor(max_workers=min(10, len(root_folders))) as executor:
                        futures = []
                        for folder in root_folders:
                            future = executor.submit(crawler.crawl_directory, folder['url'], 0)
                            futures.append(future)
                        
                        # Wait for all downloads to complete
                        for future in as_completed(futures):
                            try:
                                future.result()
                            except Exception as e:
                                logging.error(f"Folder download failed: {e}")
                    
                    crawler.print_stats()
                else:
                    print("Cancelled.")
            
            else:
                print("Invalid choice.")
        
        except ValueError as e:
            print(f"Invalid input: {e}")
        except KeyboardInterrupt:
            print("\n\nCancelled by user.")
        
        return
    
    elif choice == '2':
        category = input("Enter category name (e.g., Muzik-Shqip-2025): ").strip()
        BASE_URL = f'https://mp3.zemra.org/{category}/'
        print(f"\nWill crawl: {BASE_URL}")
    elif choice == '3':
        category = input("Enter category name (e.g., Muzik-Shqip-2025): ").strip()
        BASE_URL = f'https://mp3.zemra.org/{category}/'
        print(f"\nTest mode: Will crawl first 5 songs from: {BASE_URL}")
        MAX_DEPTH = 1
    else:
        print(f"\nWill crawl entire site: {BASE_URL}")
        print("Warning: This will take many hours and download gigabytes of data!")
    
    print(f"Download directory: {DOWNLOAD_DIR}")
    print(f"Max crawl depth: {MAX_DEPTH}")
    print("\nPress Ctrl+C to stop at any time.\n")
    
    # Ask for confirmation
    response = input("Do you want to continue? (yes/no): ").strip().lower()
    if response not in ['yes', 'y']:
        print("Cancelled.")
        return
    
    # Create and start crawler
    crawler = MP3Crawler(BASE_URL, DOWNLOAD_DIR, max_depth=MAX_DEPTH, max_workers=MAX_WORKERS)
    crawler.start()


if __name__ == '__main__':
    main()
