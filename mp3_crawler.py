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
import sqlite3
from tqdm import tqdm
import json
import yaml
import argparse
from collections import deque
import hashlib
from datetime import datetime
import signal
import sys
from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3NoHeaderError
from mutagen.mp3 import MP3
import shutil

# Default configuration
DEFAULT_CONFIG = {
    'base_url': 'https://mp3.zemra.org/',
    'download_dir': 'downloads',
    'max_depth': 10,
    'workers': {'normal': 10, 'fast': 20, 'maximum': 30},
    'retry': {
        'max_attempts': 3,
        'base_delay': 1.0,          # Base delay in seconds
        'max_delay': 60.0,          # Maximum delay in seconds
        'exponential_base': 2,      # Exponential backoff multiplier
        'jitter': True,             # Add random jitter to delays
        'retry_on_errors': ['timeout', 'connection', 'rate_limit', 'server_error'],
        'strategy': {
            'timeout': {'max_attempts': 5, 'base_delay': 2.0},
            'connection': {'max_attempts': 5, 'base_delay': 1.0},
            'rate_limit': {'max_attempts': 3, 'base_delay': 10.0},
            'server_error': {'max_attempts': 3, 'base_delay': 5.0},
            'not_found': {'max_attempts': 1, 'base_delay': 0}
        }
    },
    'rate_limit': {'enabled': False, 'requests_per_second': 5, 'delay_between_requests': 0.1},
    'bandwidth': {'max_speed_mbps': 0},
    'connection': {'timeout': 30, 'max_retries': 3, 'pool_connections': 10, 'pool_maxsize': 20},
    'progress': {'save_interval': 10, 'show_progress_bars': True, 'show_eta': True},
    'logging': {'level': 'INFO', 'file': 'mp3_crawler.log', 'max_size_mb': 10, 'backup_count': 3},
    'files': {'skip_existing': True, 'verify_size': True, 'cleanup_failed': True},
    'duplicate_detection': {
        'enabled': True,
        'algorithm': 'md5',  # 'md5' or 'sha256'
        'database_file': '.file_hashes.json',
        'action': 'skip',  # 'skip', 'rename', or 'delete'
        'check_before_download': True
    },
    'queue_management': {
        'enabled': True,
        'queue_file': '.download_queue.json',
        'allow_pause': True,
        'allow_priority': True,
        'save_queue_on_exit': True
    },
    'metadata': {
        'enabled': True,
        'extract_tags': True,
        'auto_organize': False,  # Organize by Artist/Album folders
        'organize_pattern': '{artist}/{album}/{title}',  # File organization pattern
        'fix_encoding': True,
        'add_missing_tags': True,
        'use_filename_as_fallback': True,
        'save_metadata_db': True,
        'metadata_db_file': '.metadata.json'
    },
    'filters': {
        'enabled': True,
        'file_size': {
            'min_mb': 0,           # Minimum file size in MB (0 = no limit)
            'max_mb': 0            # Maximum file size in MB (0 = no limit)
        },
        'filename_patterns': {
            'include': [],         # Include only files matching these patterns (empty = all)
            'exclude': []          # Exclude files matching these patterns
        },
        'regex_patterns': {
            'include': [],         # Include only files matching these regex patterns
            'exclude': []          # Exclude files matching these regex patterns
        },
        'metadata_filters': {
            'artists': [],         # Filter by artist names (empty = all)
            'genres': [],          # Filter by genres (empty = all)
            'years': {
                'min': 0,          # Minimum year (0 = no limit)
                'max': 0           # Maximum year (0 = no limit)
            }
        }
    },
    'database': {
        'enabled': True,
        'db_file': 'mp3_crawler.db',
        'backup_interval': 100,    # Backup every N operations
        'auto_vacuum': True        # Automatically reclaim space
    },
    'progress': {
        'enabled': True,
        'history_size': 100,       # Number of samples to keep in history
        'update_interval': 1.0     # Minimum seconds between updates
    }
}

def load_config(config_path='config.yaml'):
    """Load configuration from YAML file, fallback to defaults."""
    config = DEFAULT_CONFIG.copy()
    if os.path.exists(config_path):
        try:
            with open(config_path, 'r') as f:
                user_config = yaml.safe_load(f)
                if user_config:
                    # Deep merge user config with defaults
                    for key, value in user_config.items():
                        if isinstance(value, dict) and key in config:
                            config[key].update(value)
                        else:
                            config[key] = value
                    logging.info(f"Loaded configuration from {config_path}")
        except Exception as e:
            logging.warning(f"Could not load config file: {e}. Using defaults.")
    return config

# Configure logging (will be reconfigured after loading config)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('mp3_crawler.log'),
        logging.StreamHandler()
    ]
)

class BandwidthThrottler:
    """Token bucket algorithm for bandwidth throttling."""
    
    def __init__(self, max_speed_mbps=0):
        """
        Initialize bandwidth throttler.
        
        Args:
            max_speed_mbps: Maximum download speed in Mbps (0 = unlimited)
        """
        self.max_speed_mbps = max_speed_mbps
        self.max_bytes_per_second = (max_speed_mbps * 1024 * 1024) / 8 if max_speed_mbps > 0 else 0
        self.tokens = self.max_bytes_per_second
        self.last_update = time.time()
        self.lock = threading.Lock()
        
    def consume(self, bytes_count):
        """
        Consume tokens for bytes downloaded. Blocks if necessary to maintain rate.
        
        Args:
            bytes_count: Number of bytes to consume
        """
        if self.max_bytes_per_second == 0:  # Unlimited
            return
            
        with self.lock:
            now = time.time()
            elapsed = now - self.last_update
            
            # Refill tokens based on elapsed time
            self.tokens = min(
                self.max_bytes_per_second,
                self.tokens + (elapsed * self.max_bytes_per_second)
            )
            self.last_update = now
            
            # If not enough tokens, sleep until we have enough
            if bytes_count > self.tokens:
                sleep_time = (bytes_count - self.tokens) / self.max_bytes_per_second
                time.sleep(sleep_time)
                self.tokens = 0
            else:
                self.tokens -= bytes_count

class RateLimiter:
    """Rate limiter to control requests per second."""
    
    def __init__(self, requests_per_second=5, enabled=True):
        """
        Initialize rate limiter.
        
        Args:
            requests_per_second: Maximum number of requests per second
            enabled: Whether rate limiting is enabled
        """
        self.requests_per_second = requests_per_second
        self.enabled = enabled
        self.request_times = deque()
        self.lock = threading.Lock()
        
    def acquire(self):
        """Wait if necessary to maintain the rate limit."""
        if not self.enabled or self.requests_per_second <= 0:
            return
            
        with self.lock:
            now = time.time()
            
            # Remove requests older than 1 second
            while self.request_times and now - self.request_times[0] > 1.0:
                self.request_times.popleft()
            
            # If we've hit the limit, wait
            if len(self.request_times) >= self.requests_per_second:
                sleep_time = 1.0 - (now - self.request_times[0])
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    now = time.time()
                    # Clean up old entries after sleeping
                    while self.request_times and now - self.request_times[0] > 1.0:
                        self.request_times.popleft()
            
            self.request_times.append(now)

class RetryStrategy:
    """Smart retry logic with exponential backoff and per-error-type strategies."""
    
    def __init__(self, config):
        """
        Initialize retry strategy.
        
        Args:
            config: Configuration dictionary with retry settings
        """
        self.max_attempts = config.get('retry', {}).get('max_attempts', 3)
        self.base_delay = config.get('retry', {}).get('base_delay', 1.0)
        self.max_delay = config.get('retry', {}).get('max_delay', 60.0)
        self.exponential_base = config.get('retry', {}).get('exponential_base', 2)
        self.jitter = config.get('retry', {}).get('jitter', True)
        self.retry_on_errors = config.get('retry', {}).get('retry_on_errors', [])
        self.strategies = config.get('retry', {}).get('strategy', {})
        
        # Statistics
        self.stats = {
            'total_retries': 0,
            'retries_by_type': {},
            'successful_retries': 0,
            'failed_after_retries': 0
        }
        self.stats_lock = threading.Lock()
    
    def classify_error(self, exception):
        """
        Classify error type based on exception.
        
        Args:
            exception: The exception object
            
        Returns:
            str: Error type ('timeout', 'connection', 'rate_limit', 'server_error', 'not_found', 'unknown')
        """
        error_str = str(exception).lower()
        
        # Timeout errors
        if isinstance(exception, (requests.exceptions.Timeout, TimeoutError)):
            return 'timeout'
        
        # Connection errors
        if isinstance(exception, (requests.exceptions.ConnectionError, ConnectionError)):
            return 'connection'
        
        # HTTP errors
        if isinstance(exception, requests.exceptions.HTTPError):
            status_code = getattr(exception.response, 'status_code', 0)
            if status_code == 404:
                return 'not_found'
            elif status_code == 429 or status_code == 503:
                return 'rate_limit'
            elif 500 <= status_code < 600:
                return 'server_error'
        
        # Check error message for keywords
        if any(keyword in error_str for keyword in ['timeout', 'timed out']):
            return 'timeout'
        if any(keyword in error_str for keyword in ['connection', 'connect', 'refused']):
            return 'connection'
        if any(keyword in error_str for keyword in ['rate limit', 'too many requests', '429', '503']):
            return 'rate_limit'
        if 'not found' in error_str or '404' in error_str:
            return 'not_found'
        if any(keyword in error_str for keyword in ['server error', '500', '502', '503', '504']):
            return 'server_error'
        
        return 'unknown'
    
    def should_retry(self, error_type, attempt):
        """
        Determine if we should retry based on error type and attempt number.
        
        Args:
            error_type: Type of error
            attempt: Current attempt number (0-based)
            
        Returns:
            bool: True if should retry
        """
        # Check if this error type is in retry list
        if self.retry_on_errors and error_type not in self.retry_on_errors:
            return False
        
        # Get strategy for this error type
        strategy = self.strategies.get(error_type, {})
        max_attempts = strategy.get('max_attempts', self.max_attempts)
        
        return attempt < max_attempts
    
    def calculate_delay(self, error_type, attempt):
        """
        Calculate delay before next retry using exponential backoff.
        
        Args:
            error_type: Type of error
            attempt: Current attempt number (0-based)
            
        Returns:
            float: Delay in seconds
        """
        # Get strategy for this error type
        strategy = self.strategies.get(error_type, {})
        base_delay = strategy.get('base_delay', self.base_delay)
        
        # Calculate exponential backoff
        delay = base_delay * (self.exponential_base ** attempt)
        
        # Cap at maximum delay
        delay = min(delay, self.max_delay)
        
        # Add jitter to avoid thundering herd
        if self.jitter:
            import random
            delay = delay * (0.5 + random.random())  # Random between 50% and 150%
        
        return delay
    
    def execute_with_retry(self, func, *args, **kwargs):
        """
        Execute a function with retry logic.
        
        Args:
            func: Function to execute
            *args: Positional arguments for function
            **kwargs: Keyword arguments for function
            
        Returns:
            The return value of the function
            
        Raises:
            The last exception if all retries fail
        """
        last_exception = None
        attempt = 0
        
        while True:
            try:
                result = func(*args, **kwargs)
                
                # Success - update stats if this was a retry
                if attempt > 0:
                    with self.stats_lock:
                        self.stats['successful_retries'] += 1
                
                return result
                
            except Exception as e:
                last_exception = e
                error_type = self.classify_error(e)
                
                # Update retry statistics
                with self.stats_lock:
                    self.stats['total_retries'] += 1
                    self.stats['retries_by_type'][error_type] = \
                        self.stats['retries_by_type'].get(error_type, 0) + 1
                
                # Check if we should retry
                if not self.should_retry(error_type, attempt):
                    logging.warning(f"Not retrying {error_type} error after {attempt + 1} attempts")
                    with self.stats_lock:
                        self.stats['failed_after_retries'] += 1
                    raise
                
                # Calculate delay and wait
                delay = self.calculate_delay(error_type, attempt)
                logging.info(f"Retry {attempt + 1} after {error_type} error, waiting {delay:.1f}s: {str(e)[:100]}")
                time.sleep(delay)
                
                attempt += 1
        
        # Should never reach here
        raise last_exception
    
    def get_stats(self):
        """Get retry statistics."""
        with self.stats_lock:
            return self.stats.copy()

class DatabaseManager:
    """SQLite database manager for persistent storage."""
    
    def __init__(self, config):
        """
        Initialize database manager.
        
        Args:
            config: Configuration dictionary with database settings
        """
        self.enabled = config.get('database', {}).get('enabled', True)
        self.db_file = config.get('database', {}).get('db_file', 'mp3_crawler.db')
        self.backup_interval = config.get('database', {}).get('backup_interval', 100)
        self.auto_vacuum = config.get('database', {}).get('auto_vacuum', True)
        
        self.conn = None
        self.lock = threading.Lock()
        self.operation_count = 0
        
        if self.enabled:
            self._init_database()
    
    def _init_database(self):
        """Initialize database and create tables."""
        try:
            self.conn = sqlite3.connect(self.db_file, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row  # Enable column access by name
            
            # Enable WAL mode for better concurrent access
            self.conn.execute('PRAGMA journal_mode=WAL')
            
            if self.auto_vacuum:
                self.conn.execute('PRAGMA auto_vacuum=INCREMENTAL')
            
            # Create tables
            self._create_tables()
            
            logging.info(f"Database initialized: {self.db_file}")
            
        except Exception as e:
            logging.error(f"Failed to initialize database: {e}")
            self.enabled = False
    
    def _create_tables(self):
        """Create database tables if they don't exist."""
        cursor = self.conn.cursor()
        
        # Downloads table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                filepath TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_size INTEGER,
                file_hash TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                download_speed REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                UNIQUE(filepath)
            )
        ''')
        
        # Create index on status and url for faster queries
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_downloads_status 
            ON downloads(status)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_downloads_url 
            ON downloads(url)
        ''')
        
        # Metadata table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS metadata (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filepath TEXT UNIQUE NOT NULL,
                title TEXT,
                artist TEXT,
                album TEXT,
                year TEXT,
                genre TEXT,
                duration INTEGER,
                bitrate INTEGER,
                file_size INTEGER,
                artist_from_filename BOOLEAN DEFAULT 0,
                title_from_filename BOOLEAN DEFAULT 0,
                year_from_filename BOOLEAN DEFAULT 0,
                title_cleaned BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Create indexes for metadata searches
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_metadata_artist 
            ON metadata(artist)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_metadata_year 
            ON metadata(year)
        ''')
        
        # File hashes table (for duplicate detection)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS file_hashes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_hash TEXT NOT NULL,
                filepath TEXT NOT NULL,
                file_size INTEGER,
                algorithm TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(file_hash, filepath)
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_hashes_hash 
            ON file_hashes(file_hash)
        ''')
        
        # Download queue table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS download_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                filepath TEXT NOT NULL,
                priority INTEGER DEFAULT 0,
                status TEXT NOT NULL,
                retry_count INTEGER DEFAULT 0,
                error_message TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_queue_status 
            ON download_queue(status, priority DESC)
        ''')
        
        # Statistics table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS statistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stat_type TEXT NOT NULL,
                stat_key TEXT NOT NULL,
                stat_value TEXT NOT NULL,
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(stat_type, stat_key)
            )
        ''')
        
        # Progress tracking table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT UNIQUE NOT NULL,
                depth INTEGER,
                completed BOOLEAN DEFAULT 0,
                completed_at TIMESTAMP
            )
        ''')
        
        self.conn.commit()
    
    def add_download(self, url, filepath, status='pending', file_size=None, file_hash=None):
        """Add or update a download record."""
        if not self.enabled:
            return None
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                filename = os.path.basename(filepath)
                
                cursor.execute('''
                    INSERT OR REPLACE INTO downloads 
                    (url, filepath, filename, file_size, file_hash, status)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (url, str(filepath), filename, file_size, file_hash, status))
                
                self.conn.commit()
                self._increment_operation_count()
                return cursor.lastrowid
                
            except Exception as e:
                logging.error(f"Failed to add download: {e}")
                return None
    
    def update_download_status(self, url, status, error_message=None, file_size=None, 
                               download_speed=None):
        """Update download status."""
        if not self.enabled:
            return
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                if status == 'completed':
                    cursor.execute('''
                        UPDATE downloads 
                        SET status = ?, error_message = ?, file_size = ?, 
                            download_speed = ?, completed_at = CURRENT_TIMESTAMP
                        WHERE url = ?
                    ''', (status, error_message, file_size, download_speed, url))
                else:
                    cursor.execute('''
                        UPDATE downloads 
                        SET status = ?, error_message = ?, file_size = ?, download_speed = ?
                        WHERE url = ?
                    ''', (status, error_message, file_size, download_speed, url))
                
                self.conn.commit()
                self._increment_operation_count()
                
            except Exception as e:
                logging.error(f"Failed to update download status: {e}")
    
    def add_metadata(self, filepath, metadata):
        """Add or update metadata record."""
        if not self.enabled:
            return None
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                cursor.execute('''
                    INSERT OR REPLACE INTO metadata 
                    (filepath, title, artist, album, year, genre, duration, bitrate, 
                     file_size, artist_from_filename, title_from_filename, 
                     year_from_filename, title_cleaned, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (
                    str(filepath),
                    metadata.get('title'),
                    metadata.get('artist'),
                    metadata.get('album'),
                    metadata.get('year'),
                    metadata.get('genre'),
                    metadata.get('duration'),
                    metadata.get('bitrate'),
                    metadata.get('file_size'),
                    metadata.get('artist_from_filename', False),
                    metadata.get('title_from_filename', False),
                    metadata.get('year_from_filename', False),
                    metadata.get('title_cleaned', False)
                ))
                
                self.conn.commit()
                self._increment_operation_count()
                return cursor.lastrowid
                
            except Exception as e:
                logging.error(f"Failed to add metadata: {e}")
                return None
    
    def add_file_hash(self, file_hash, filepath, file_size, algorithm='md5'):
        """Add file hash for duplicate detection."""
        if not self.enabled:
            return None
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                cursor.execute('''
                    INSERT OR IGNORE INTO file_hashes 
                    (file_hash, filepath, file_size, algorithm)
                    VALUES (?, ?, ?, ?)
                ''', (file_hash, str(filepath), file_size, algorithm))
                
                self.conn.commit()
                self._increment_operation_count()
                return cursor.lastrowid
                
            except Exception as e:
                logging.error(f"Failed to add file hash: {e}")
                return None
    
    def find_duplicate_by_hash(self, file_hash):
        """Find files with the same hash."""
        if not self.enabled:
            return []
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                cursor.execute('''
                    SELECT filepath, file_size, created_at 
                    FROM file_hashes 
                    WHERE file_hash = ?
                    ORDER BY created_at
                ''', (file_hash,))
                
                return [dict(row) for row in cursor.fetchall()]
                
            except Exception as e:
                logging.error(f"Failed to find duplicates: {e}")
                return []
    
    def get_download_stats(self):
        """Get download statistics."""
        if not self.enabled:
            return {}
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                cursor.execute('''
                    SELECT 
                        status,
                        COUNT(*) as count,
                        SUM(file_size) as total_size
                    FROM downloads
                    GROUP BY status
                ''')
                
                stats = {}
                for row in cursor.fetchall():
                    stats[row['status']] = {
                        'count': row['count'],
                        'total_size': row['total_size'] or 0
                    }
                
                return stats
                
            except Exception as e:
                logging.error(f"Failed to get download stats: {e}")
                return {}
    
    def search_downloads(self, status=None, filename_pattern=None, limit=100):
        """Search downloads with filters."""
        if not self.enabled:
            return []
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                query = 'SELECT * FROM downloads WHERE 1=1'
                params = []
                
                if status:
                    query += ' AND status = ?'
                    params.append(status)
                
                if filename_pattern:
                    query += ' AND filename LIKE ?'
                    params.append(f'%{filename_pattern}%')
                
                query += ' ORDER BY created_at DESC LIMIT ?'
                params.append(limit)
                
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
                
            except Exception as e:
                logging.error(f"Failed to search downloads: {e}")
                return []
    
    def search_metadata(self, artist=None, year=None, limit=100):
        """Search metadata with filters."""
        if not self.enabled:
            return []
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                query = 'SELECT * FROM metadata WHERE 1=1'
                params = []
                
                if artist:
                    query += ' AND artist LIKE ?'
                    params.append(f'%{artist}%')
                
                if year:
                    query += ' AND year = ?'
                    params.append(str(year))
                
                query += ' ORDER BY created_at DESC LIMIT ?'
                params.append(limit)
                
                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]
                
            except Exception as e:
                logging.error(f"Failed to search metadata: {e}")
                return []
    
    def get_metadata_stats(self):
        """Get metadata statistics."""
        if not self.enabled:
            return {}
        
        with self.lock:
            try:
                cursor = self.conn.cursor()
                
                cursor.execute('''
                    SELECT 
                        COUNT(*) as total,
                        COUNT(artist) as with_artist,
                        COUNT(album) as with_album,
                        COUNT(year) as with_year,
                        SUM(CASE WHEN artist_from_filename = 1 THEN 1 ELSE 0 END) as artist_from_filename,
                        SUM(CASE WHEN title_from_filename = 1 THEN 1 ELSE 0 END) as title_from_filename
                    FROM metadata
                ''')
                
                row = cursor.fetchone()
                return dict(row) if row else {}
                
            except Exception as e:
                logging.error(f"Failed to get metadata stats: {e}")
                return {}
    
    def _increment_operation_count(self):
        """Increment operation count and trigger backup if needed."""
        self.operation_count += 1
        if self.operation_count % self.backup_interval == 0:
            self._backup_database()
    
    def _backup_database(self):
        """Create a backup of the database."""
        try:
            backup_file = f"{self.db_file}.backup"
            backup_conn = sqlite3.connect(backup_file)
            self.conn.backup(backup_conn)
            backup_conn.close()
            logging.debug(f"Database backed up to {backup_file}")
        except Exception as e:
            logging.error(f"Failed to backup database: {e}")
    
    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
            logging.info("Database connection closed")

class ProgressTracker:
    """Real-time progress tracking with speed monitoring and ETA calculations."""
    
    def __init__(self, config):
        """
        Initialize progress tracker.
        
        Args:
            config: Configuration dictionary with progress settings
        """
        self.enabled = config.get('progress', {}).get('enabled', True)
        self.history_size = config.get('progress', {}).get('history_size', 100)
        self.update_interval = config.get('progress', {}).get('update_interval', 1.0)
        
        # Current session statistics
        self.session_start = time.time()
        self.downloads_started = 0
        self.downloads_completed = 0
        self.downloads_failed = 0
        self.bytes_downloaded = 0
        self.files_skipped = 0
        
        # Real-time tracking
        self.active_downloads = {}  # url -> {start_time, bytes_downloaded, file_size}
        self.speed_history = []  # [(timestamp, bytes_per_second)]
        self.download_history = []  # [(timestamp, url, duration, bytes, success)]
        
        # Statistics lock
        self.lock = threading.Lock()
        
        # Last update time
        self.last_update = time.time()
    
    def start_download(self, url, file_size=None):
        """
        Mark download as started.
        
        Args:
            url: Download URL
            file_size: Expected file size in bytes (optional)
        """
        if not self.enabled:
            return
        
        with self.lock:
            self.downloads_started += 1
            self.active_downloads[url] = {
                'start_time': time.time(),
                'bytes_downloaded': 0,
                'file_size': file_size,
                'last_update': time.time()
            }
    
    def update_progress(self, url, bytes_downloaded):
        """
        Update download progress.
        
        Args:
            url: Download URL
            bytes_downloaded: Total bytes downloaded so far
        """
        if not self.enabled or url not in self.active_downloads:
            return
        
        with self.lock:
            now = time.time()
            download_info = self.active_downloads[url]
            
            # Calculate speed for this download
            time_delta = now - download_info['last_update']
            if time_delta > 0:
                bytes_delta = bytes_downloaded - download_info['bytes_downloaded']
                speed = bytes_delta / time_delta
                
                # Add to speed history
                self.speed_history.append((now, speed))
                
                # Trim history
                if len(self.speed_history) > self.history_size:
                    self.speed_history.pop(0)
            
            # Update download info
            download_info['bytes_downloaded'] = bytes_downloaded
            download_info['last_update'] = now
            
            self.last_update = now
    
    def complete_download(self, url, success=True, bytes_downloaded=0):
        """
        Mark download as completed.
        
        Args:
            url: Download URL
            success: Whether download succeeded
            bytes_downloaded: Total bytes downloaded
        """
        if not self.enabled:
            return
        
        with self.lock:
            if url in self.active_downloads:
                download_info = self.active_downloads[url]
                duration = time.time() - download_info['start_time']
                
                # Add to history
                self.download_history.append((
                    time.time(),
                    url,
                    duration,
                    bytes_downloaded,
                    success
                ))
                
                # Trim history
                if len(self.download_history) > self.history_size:
                    self.download_history.pop(0)
                
                # Update stats
                if success:
                    self.downloads_completed += 1
                    self.bytes_downloaded += bytes_downloaded
                else:
                    self.downloads_failed += 1
                
                # Remove from active
                del self.active_downloads[url]
            else:
                # Download wasn't tracked, just update counts
                if success:
                    self.downloads_completed += 1
                    self.bytes_downloaded += bytes_downloaded
                else:
                    self.downloads_failed += 1
    
    def skip_file(self):
        """Increment skipped files counter."""
        if not self.enabled:
            return
        
        with self.lock:
            self.files_skipped += 1
    
    def get_current_speed(self):
        """
        Calculate current download speed.
        
        Returns:
            Average speed in bytes per second over recent history
        """
        if not self.enabled:
            return 0
        
        with self.lock:
            if not self.speed_history:
                return 0
            
            # Use recent samples (last 10 seconds)
            now = time.time()
            recent_samples = [
                speed for timestamp, speed in self.speed_history
                if now - timestamp <= 10
            ]
            
            if not recent_samples:
                return 0
            
            return sum(recent_samples) / len(recent_samples)
    
    def get_average_speed(self):
        """
        Calculate average download speed for the session.
        
        Returns:
            Average speed in bytes per second
        """
        if not self.enabled:
            return 0
        
        with self.lock:
            elapsed = time.time() - self.session_start
            if elapsed > 0 and self.bytes_downloaded > 0:
                return self.bytes_downloaded / elapsed
            return 0
    
    def get_eta(self, remaining_downloads):
        """
        Calculate estimated time to completion.
        
        Args:
            remaining_downloads: Number of downloads remaining
        
        Returns:
            Estimated seconds to completion, or None if cannot estimate
        """
        if not self.enabled or remaining_downloads <= 0:
            return None
        
        with self.lock:
            if not self.download_history:
                return None
            
            # Calculate average download time from recent history
            recent_history = self.download_history[-20:]  # Last 20 downloads
            successful = [
                duration for _, _, duration, _, success in recent_history
                if success
            ]
            
            if not successful:
                return None
            
            avg_duration = sum(successful) / len(successful)
            return avg_duration * remaining_downloads
    
    def get_statistics(self):
        """
        Get comprehensive progress statistics.
        
        Returns:
            Dictionary with current progress statistics
        """
        if not self.enabled:
            return {}
        
        with self.lock:
            elapsed = time.time() - self.session_start
            current_speed = self.get_current_speed()
            avg_speed = self.get_average_speed()
            
            stats = {
                'session_duration': elapsed,
                'downloads_started': self.downloads_started,
                'downloads_completed': self.downloads_completed,
                'downloads_failed': self.downloads_failed,
                'files_skipped': self.files_skipped,
                'active_downloads': len(self.active_downloads),
                'bytes_downloaded': self.bytes_downloaded,
                'current_speed': current_speed,
                'average_speed': avg_speed,
                'success_rate': (
                    self.downloads_completed / self.downloads_started * 100
                    if self.downloads_started > 0 else 0
                )
            }
            
            # Add active download details
            if self.active_downloads:
                active_details = []
                for url, info in self.active_downloads.items():
                    detail = {
                        'url': url,
                        'duration': time.time() - info['start_time'],
                        'bytes_downloaded': info['bytes_downloaded']
                    }
                    if info['file_size']:
                        detail['file_size'] = info['file_size']
                        detail['progress_percent'] = (
                            info['bytes_downloaded'] / info['file_size'] * 100
                        )
                    active_details.append(detail)
                stats['active_downloads_details'] = active_details
            
            return stats
    
    def format_speed(self, bytes_per_second):
        """
        Format speed for display.
        
        Args:
            bytes_per_second: Speed in bytes per second
        
        Returns:
            Formatted string (e.g., "1.5 MB/s")
        """
        if bytes_per_second < 1024:
            return f"{bytes_per_second:.0f} B/s"
        elif bytes_per_second < 1024 * 1024:
            return f"{bytes_per_second / 1024:.1f} KB/s"
        else:
            return f"{bytes_per_second / (1024 * 1024):.2f} MB/s"
    
    def format_eta(self, seconds):
        """
        Format ETA for display.
        
        Args:
            seconds: Seconds remaining
        
        Returns:
            Formatted string (e.g., "2h 15m")
        """
        if seconds is None:
            return "Unknown"
        
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            minutes = int(seconds / 60)
            return f"{minutes}m"
        else:
            hours = int(seconds / 3600)
            minutes = int((seconds % 3600) / 60)
            return f"{hours}h {minutes}m"
    
    def reset(self):
        """Reset all statistics."""
        if not self.enabled:
            return
        
        with self.lock:
            self.session_start = time.time()
            self.downloads_started = 0
            self.downloads_completed = 0
            self.downloads_failed = 0
            self.bytes_downloaded = 0
            self.files_skipped = 0
            self.active_downloads.clear()
            self.speed_history.clear()
            self.download_history.clear()
            self.last_update = time.time()

class FilterManager:
    """Advanced filtering for downloads with size, pattern, and metadata filters."""
    
    def __init__(self, config):
        """
        Initialize filter manager.
        
        Args:
            config: Configuration dictionary with filters settings
        """
        self.enabled = config.get('filters', {}).get('enabled', True)
        
        # File size filters
        size_config = config.get('filters', {}).get('file_size', {})
        self.min_size_mb = size_config.get('min_mb', 0)
        self.max_size_mb = size_config.get('max_mb', 0)
        
        # Filename pattern filters
        pattern_config = config.get('filters', {}).get('filename_patterns', {})
        self.include_patterns = pattern_config.get('include', [])
        self.exclude_patterns = pattern_config.get('exclude', [])
        
        # Regex filters
        regex_config = config.get('filters', {}).get('regex_patterns', {})
        self.include_regex = regex_config.get('include', [])
        self.exclude_regex = regex_config.get('exclude', [])
        
        # Compile regex patterns for efficiency
        self.compiled_include_regex = [re.compile(pattern) for pattern in self.include_regex]
        self.compiled_exclude_regex = [re.compile(pattern) for pattern in self.exclude_regex]
        
        # Metadata filters
        metadata_config = config.get('filters', {}).get('metadata_filters', {})
        self.filter_artists = metadata_config.get('artists', [])
        self.filter_genres = metadata_config.get('genres', [])
        year_config = metadata_config.get('years', {})
        self.min_year = year_config.get('min', 0)
        self.max_year = year_config.get('max', 0)
        
        # Statistics
        self.stats = {
            'total_checked': 0,
            'passed': 0,
            'filtered': 0,
            'filtered_by_reason': {}
        }
        self.stats_lock = threading.Lock()
    
    def check_file_size(self, size_bytes):
        """
        Check if file size is within limits.
        
        Args:
            size_bytes: File size in bytes
            
        Returns:
            tuple: (passes_filter, reason)
        """
        if not self.enabled:
            return True, None
        
        size_mb = size_bytes / (1024 * 1024)
        
        # Check minimum size
        if self.min_size_mb > 0 and size_mb < self.min_size_mb:
            return False, f"too_small ({size_mb:.1f}MB < {self.min_size_mb}MB)"
        
        # Check maximum size
        if self.max_size_mb > 0 and size_mb > self.max_size_mb:
            return False, f"too_large ({size_mb:.1f}MB > {self.max_size_mb}MB)"
        
        return True, None
    
    def check_filename_patterns(self, filename):
        """
        Check if filename matches include/exclude patterns.
        
        Args:
            filename: Name of the file
            
        Returns:
            tuple: (passes_filter, reason)
        """
        if not self.enabled:
            return True, None
        
        import fnmatch
        
        # Check exclude patterns first
        for pattern in self.exclude_patterns:
            if fnmatch.fnmatch(filename.lower(), pattern.lower()):
                return False, f"excluded_pattern ({pattern})"
        
        # Check include patterns (if any specified)
        if self.include_patterns:
            matched = False
            for pattern in self.include_patterns:
                if fnmatch.fnmatch(filename.lower(), pattern.lower()):
                    matched = True
                    break
            if not matched:
                return False, "not_in_include_patterns"
        
        return True, None
    
    def check_regex_patterns(self, filename):
        """
        Check if filename matches regex include/exclude patterns.
        
        Args:
            filename: Name of the file
            
        Returns:
            tuple: (passes_filter, reason)
        """
        if not self.enabled:
            return True, None
        
        # Check exclude regex first
        for pattern in self.compiled_exclude_regex:
            if pattern.search(filename):
                return False, f"excluded_regex ({pattern.pattern})"
        
        # Check include regex (if any specified)
        if self.compiled_include_regex:
            matched = False
            for pattern in self.compiled_include_regex:
                if pattern.search(filename):
                    matched = True
                    break
            if not matched:
                return False, "not_in_include_regex"
        
        return True, None
    
    def check_metadata(self, metadata):
        """
        Check if metadata matches filters.
        
        Args:
            metadata: Dictionary with artist, genre, year, etc.
            
        Returns:
            tuple: (passes_filter, reason)
        """
        if not self.enabled or not metadata:
            return True, None
        
        # Check artist filter
        if self.filter_artists:
            artist = metadata.get('artist', '').lower()
            if not any(filter_artist.lower() in artist for filter_artist in self.filter_artists):
                return False, "artist_not_in_filter"
        
        # Check genre filter
        if self.filter_genres:
            genre = metadata.get('genre', '').lower()
            if not any(filter_genre.lower() in genre for filter_genre in self.filter_genres):
                return False, "genre_not_in_filter"
        
        # Check year filter
        if self.min_year > 0 or self.max_year > 0:
            try:
                year = int(metadata.get('year', 0))
                if self.min_year > 0 and year < self.min_year:
                    return False, f"year_too_old ({year} < {self.min_year})"
                if self.max_year > 0 and year > self.max_year:
                    return False, f"year_too_new ({year} > {self.max_year})"
            except (ValueError, TypeError):
                # If year is not valid, skip year filtering
                pass
        
        return True, None
    
    def should_download(self, filename, size_bytes=None, metadata=None):
        """
        Check if file should be downloaded based on all filters.
        
        Args:
            filename: Name of the file
            size_bytes: File size in bytes (if known)
            metadata: Metadata dictionary (if available)
            
        Returns:
            tuple: (should_download, reason)
        """
        with self.stats_lock:
            self.stats['total_checked'] += 1
        
        if not self.enabled:
            with self.stats_lock:
                self.stats['passed'] += 1
            return True, None
        
        # Check file size
        if size_bytes is not None:
            passes, reason = self.check_file_size(size_bytes)
            if not passes:
                self._record_filtered(reason)
                return False, reason
        
        # Check filename patterns
        passes, reason = self.check_filename_patterns(filename)
        if not passes:
            self._record_filtered(reason)
            return False, reason
        
        # Check regex patterns
        passes, reason = self.check_regex_patterns(filename)
        if not passes:
            self._record_filtered(reason)
            return False, reason
        
        # Check metadata filters
        if metadata:
            passes, reason = self.check_metadata(metadata)
            if not passes:
                self._record_filtered(reason)
                return False, reason
        
        # Passed all filters
        with self.stats_lock:
            self.stats['passed'] += 1
        
        return True, None
    
    def _record_filtered(self, reason):
        """Record that a file was filtered."""
        with self.stats_lock:
            self.stats['filtered'] += 1
            self.stats['filtered_by_reason'][reason] = \
                self.stats['filtered_by_reason'].get(reason, 0) + 1
    
    def get_stats(self):
        """Get filter statistics."""
        with self.stats_lock:
            return self.stats.copy()
    
    def get_active_filters(self):
        """Get list of active filters for display."""
        active = []
        
        if not self.enabled:
            return ["Filtering disabled"]
        
        if self.min_size_mb > 0:
            active.append(f"Min size: {self.min_size_mb}MB")
        if self.max_size_mb > 0:
            active.append(f"Max size: {self.max_size_mb}MB")
        if self.include_patterns:
            active.append(f"Include patterns: {', '.join(self.include_patterns)}")
        if self.exclude_patterns:
            active.append(f"Exclude patterns: {', '.join(self.exclude_patterns)}")
        if self.include_regex:
            active.append(f"Include regex: {len(self.include_regex)} pattern(s)")
        if self.exclude_regex:
            active.append(f"Exclude regex: {len(self.exclude_regex)} pattern(s)")
        if self.filter_artists:
            active.append(f"Artists: {', '.join(self.filter_artists)}")
        if self.filter_genres:
            active.append(f"Genres: {', '.join(self.filter_genres)}")
        if self.min_year > 0:
            active.append(f"Min year: {self.min_year}")
        if self.max_year > 0:
            active.append(f"Max year: {self.max_year}")
        
        return active if active else ["No filters active"]

class DuplicateDetector:
    """Detects duplicate files using checksums."""
    
    def __init__(self, config):
        """
        Initialize duplicate detector.
        
        Args:
            config: Configuration dictionary with duplicate_detection settings
        """
        self.enabled = config.get('duplicate_detection', {}).get('enabled', True)
        self.algorithm = config.get('duplicate_detection', {}).get('algorithm', 'md5')
        self.database_file = config.get('duplicate_detection', {}).get('database_file', '.file_hashes.json')
        self.action = config.get('duplicate_detection', {}).get('action', 'skip')
        self.check_before_download = config.get('duplicate_detection', {}).get('check_before_download', True)
        
        self.hashes = {}  # {hash: [file_paths]}
        self.lock = threading.Lock()
        self.load_database()
        
    def load_database(self):
        """Load existing hash database from file."""
        if os.path.exists(self.database_file):
            try:
                with open(self.database_file, 'r') as f:
                    data = json.load(f)
                    self.hashes = data.get('hashes', {})
                    logging.info(f"Loaded {len(self.hashes)} file hashes from {self.database_file}")
            except Exception as e:
                logging.warning(f"Could not load hash database: {e}")
                self.hashes = {}
    
    def save_database(self):
        """Save hash database to file."""
        if not self.enabled:
            return
            
        try:
            with open(self.database_file, 'w') as f:
                json.dump({
                    'hashes': self.hashes,
                    'last_updated': datetime.now().isoformat()
                }, f, indent=2)
        except Exception as e:
            logging.error(f"Could not save hash database: {e}")
    
    def calculate_hash(self, filepath):
        """
        Calculate file hash.
        
        Args:
            filepath: Path to file
            
        Returns:
            str: Hex digest of file hash
        """
        hash_func = hashlib.md5() if self.algorithm == 'md5' else hashlib.sha256()
        
        try:
            with open(filepath, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    hash_func.update(chunk)
            return hash_func.hexdigest()
        except Exception as e:
            logging.error(f"Error calculating hash for {filepath}: {e}")
            return None
    
    def check_duplicate(self, filepath):
        """
        Check if file is a duplicate.
        
        Args:
            filepath: Path to file to check
            
        Returns:
            tuple: (is_duplicate, duplicate_paths)
        """
        if not self.enabled:
            return False, []
            
        file_hash = self.calculate_hash(filepath)
        if not file_hash:
            return False, []
        
        with self.lock:
            if file_hash in self.hashes:
                duplicate_paths = [p for p in self.hashes[file_hash] if p != filepath and os.path.exists(p)]
                if duplicate_paths:
                    return True, duplicate_paths
            
        return False, []
    
    def add_file(self, filepath):
        """
        Add file to hash database.
        
        Args:
            filepath: Path to file to add
        """
        if not self.enabled:
            return
            
        file_hash = self.calculate_hash(filepath)
        if not file_hash:
            return
        
        with self.lock:
            if file_hash not in self.hashes:
                self.hashes[file_hash] = []
            if filepath not in self.hashes[file_hash]:
                self.hashes[file_hash].append(filepath)
    
    def handle_duplicate(self, filepath, duplicate_paths):
        """
        Handle duplicate file according to configured action.
        
        Args:
            filepath: Path to duplicate file
            duplicate_paths: List of existing file paths with same content
            
        Returns:
            str: Action taken ('skipped', 'renamed', 'deleted', or 'kept')
        """
        if not self.enabled or self.action == 'skip':
            return 'skipped'
        
        if self.action == 'delete':
            try:
                os.remove(filepath)
                logging.info(f"Deleted duplicate: {filepath}")
                return 'deleted'
            except Exception as e:
                logging.error(f"Could not delete duplicate {filepath}: {e}")
                return 'kept'
        
        elif self.action == 'rename':
            base, ext = os.path.splitext(filepath)
            counter = 1
            new_path = f"{base}_dup{counter}{ext}"
            while os.path.exists(new_path):
                counter += 1
                new_path = f"{base}_dup{counter}{ext}"
            
            try:
                os.rename(filepath, new_path)
                logging.info(f"Renamed duplicate: {filepath} -> {new_path}")
                # Update hash database with new path
                with self.lock:
                    for hash_val, paths in self.hashes.items():
                        if filepath in paths:
                            paths.remove(filepath)
                            paths.append(new_path)
                            break
                return 'renamed'
            except Exception as e:
                logging.error(f"Could not rename duplicate {filepath}: {e}")
                return 'kept'
        
        return 'kept'

class DownloadQueue:
    """Manages download queue with pause/resume and priority support."""
    
    def __init__(self, config):
        """
        Initialize download queue.
        
        Args:
            config: Configuration dictionary with queue_management settings
        """
        self.enabled = config.get('queue_management', {}).get('enabled', True)
        self.queue_file = config.get('queue_management', {}).get('queue_file', '.download_queue.json')
        self.allow_pause = config.get('queue_management', {}).get('allow_pause', True)
        self.allow_priority = config.get('queue_management', {}).get('allow_priority', True)
        self.save_on_exit = config.get('queue_management', {}).get('save_queue_on_exit', True)
        
        self.queue = []  # List of {url, local_path, priority, status, added_time}
        self.paused = False
        self.lock = threading.Lock()
        self.pause_event = threading.Event()
        self.pause_event.set()  # Not paused initially
        
        self.load_queue()
    
    def load_queue(self):
        """Load queue from file."""
        if os.path.exists(self.queue_file):
            try:
                with open(self.queue_file, 'r') as f:
                    data = json.load(f)
                    self.queue = data.get('queue', [])
                    # Only load pending items
                    self.queue = [item for item in self.queue if item.get('status') == 'pending']
                    logging.info(f"Loaded {len(self.queue)} pending items from queue")
            except Exception as e:
                logging.warning(f"Could not load queue: {e}")
                self.queue = []
    
    def save_queue(self):
        """Save queue to file."""
        if not self.enabled or not self.save_on_exit:
            return
            
        try:
            with open(self.queue_file, 'w') as f:
                json.dump({
                    'queue': self.queue,
                    'last_updated': datetime.now().isoformat()
                }, f, indent=2)
        except Exception as e:
            logging.error(f"Could not save queue: {e}")
    
    def add(self, url, local_path, priority=0):
        """
        Add item to queue.
        
        Args:
            url: URL to download
            local_path: Local file path
            priority: Priority (higher = more important)
        """
        with self.lock:
            self.queue.append({
                'url': url,
                'local_path': local_path,
                'priority': priority,
                'status': 'pending',
                'added_time': datetime.now().isoformat()
            })
            
            # Sort by priority if enabled
            if self.allow_priority:
                self.queue.sort(key=lambda x: x.get('priority', 0), reverse=True)
    
    def get_next(self):
        """
        Get next item from queue.
        
        Returns:
            dict: Queue item or None
        """
        # Wait if paused
        self.pause_event.wait()
        
        with self.lock:
            for item in self.queue:
                if item.get('status') == 'pending':
                    item['status'] = 'downloading'
                    return item
        return None
    
    def mark_completed(self, url):
        """Mark item as completed."""
        with self.lock:
            for item in self.queue:
                if item['url'] == url:
                    item['status'] = 'completed'
                    item['completed_time'] = datetime.now().isoformat()
                    break
    
    def mark_failed(self, url, error):
        """Mark item as failed."""
        with self.lock:
            for item in self.queue:
                if item['url'] == url:
                    item['status'] = 'failed'
                    item['error'] = str(error)
                    item['failed_time'] = datetime.now().isoformat()
                    break
    
    def pause(self):
        """Pause queue processing."""
        if self.allow_pause:
            self.paused = True
            self.pause_event.clear()
            logging.info("Download queue paused")
    
    def resume(self):
        """Resume queue processing."""
        if self.allow_pause:
            self.paused = False
            self.pause_event.set()
            logging.info("Download queue resumed")
    
    def is_paused(self):
        """Check if queue is paused."""
        return self.paused
    
    def get_stats(self):
        """Get queue statistics."""
        with self.lock:
            total = len(self.queue)
            pending = sum(1 for item in self.queue if item.get('status') == 'pending')
            downloading = sum(1 for item in self.queue if item.get('status') == 'downloading')
            completed = sum(1 for item in self.queue if item.get('status') == 'completed')
            failed = sum(1 for item in self.queue if item.get('status') == 'failed')
            
            return {
                'total': total,
                'pending': pending,
                'downloading': downloading,
                'completed': completed,
                'failed': failed
            }

class MetadataExtractor:
    """Extracts and manages MP3 file metadata (ID3 tags)."""
    
    def __init__(self, config):
        """
        Initialize metadata extractor.
        
        Args:
            config: Configuration dictionary with metadata settings
        """
        self.enabled = config.get('metadata', {}).get('enabled', True)
        self.extract_tags = config.get('metadata', {}).get('extract_tags', True)
        self.auto_organize = config.get('metadata', {}).get('auto_organize', False)
        self.organize_pattern = config.get('metadata', {}).get('organize_pattern', '{artist}/{album}/{title}')
        self.fix_encoding = config.get('metadata', {}).get('fix_encoding', True)
        self.add_missing_tags = config.get('metadata', {}).get('add_missing_tags', True)
        self.use_filename_fallback = config.get('metadata', {}).get('use_filename_as_fallback', True)
        self.save_db_enabled = config.get('metadata', {}).get('save_metadata_db', True)
        self.metadata_db_file = config.get('metadata', {}).get('metadata_db_file', '.metadata.json')
        
        self.metadata_db = {}
        self.lock = threading.Lock()
        self.load_metadata_db()
    
    def load_metadata_db(self):
        """Load metadata database from file."""
        if os.path.exists(self.metadata_db_file):
            try:
                with open(self.metadata_db_file, 'r', encoding='utf-8') as f:
                    self.metadata_db = json.load(f)
                    logging.info(f"Loaded metadata for {len(self.metadata_db)} files")
            except Exception as e:
                logging.warning(f"Could not load metadata database: {e}")
                self.metadata_db = {}
    
    def save_metadata_db(self):
        """Save metadata database to file."""
        if not self.enabled or not self.save_db_enabled:
            return
        
        try:
            with open(self.metadata_db_file, 'w', encoding='utf-8') as f:
                json.dump(self.metadata_db, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Could not save metadata database: {e}")
    
    def extract_metadata(self, filepath):
        """
        Extract metadata from MP3 file.
        
        Args:
            filepath: Path to MP3 file
            
        Returns:
            dict: Metadata dictionary with title, artist, album, year, genre
        """
        if not self.enabled or not self.extract_tags:
            return {}
        
        metadata = {
            'title': None,
            'artist': None,
            'album': None,
            'year': None,
            'genre': None,
            'duration': None,
            'bitrate': None
        }
        
        try:
            # Try to read ID3 tags
            try:
                audio = EasyID3(filepath)
                metadata['title'] = audio.get('title', [None])[0]
                metadata['artist'] = audio.get('artist', [None])[0]
                metadata['album'] = audio.get('album', [None])[0]
                metadata['year'] = audio.get('date', [None])[0]
                metadata['genre'] = audio.get('genre', [None])[0]
            except ID3NoHeaderError:
                logging.debug(f"No ID3 tags found in {os.path.basename(filepath)}")
            
            # Get audio properties (duration, bitrate)
            try:
                audio_info = MP3(filepath)
                metadata['duration'] = int(audio_info.info.length) if audio_info.info.length else None
                metadata['bitrate'] = int(audio_info.info.bitrate / 1000) if audio_info.info.bitrate else None
            except Exception as e:
                logging.debug(f"Could not read audio properties: {e}")
            
            # Detect and clean placeholder/watermark tags
            placeholder_patterns = [
                'www.zemra.org', 'zemra.org', 'mp3.zemra.org',
                'www.', 'mp3skull', 'youtube', 'unknown', 'various'
            ]
            
            def is_placeholder(value):
                """Check if a tag value is a placeholder/watermark."""
                if not value:
                    return False
                value_lower = str(value).lower()
                return any(pattern in value_lower for pattern in placeholder_patterns)
            
            # Clean placeholder tags
            if is_placeholder(metadata['artist']):
                logging.debug(f"Detected placeholder artist tag: {metadata['artist']}")
                metadata['artist'] = None
                metadata['artist_was_placeholder'] = True
            
            if is_placeholder(metadata['album']):
                logging.debug(f"Detected placeholder album tag: {metadata['album']}")
                metadata['album'] = None
                metadata['album_was_placeholder'] = True
            
            # Parse filename for artist and title if tags are missing/placeholder
            filename = os.path.splitext(os.path.basename(filepath))[0]
            
            # Try to parse "Artist - Title" or "Artist ft. Someone - Title" format
            if self.use_filename_fallback and (not metadata['artist'] or not metadata['title']):
                # Common patterns: "Artist - Title", "Artist ft. Someone - Title"
                if ' - ' in filename:
                    parts = filename.split(' - ', 1)
                    if len(parts) == 2:
                        artist_part = parts[0].strip()
                        title_part = parts[1].strip()
                        
                        # Extract year from title if present (e.g., "Title 2016")
                        import re
                        year_match = re.search(r'\s+(\d{4})$', title_part)
                        if year_match and not metadata['year']:
                            extracted_year = year_match.group(1)
                            metadata['year'] = extracted_year
                            metadata['year_from_filename'] = True
                            logging.debug(f"Extracted year from filename: {extracted_year}")
                        
                        # Remove year from title
                        title_part = re.sub(r'\s+\d{4}$', '', title_part)
                        
                        # Remove common extras like "(Official Video HD)", "(Official Video)", etc.
                        title_part = re.sub(r'\s*\([^)]*[Vv]ideo[^)]*\)', '', title_part)
                        title_part = re.sub(r'\s*\([Oo]fficial\)', '', title_part)
                        title_part = title_part.strip()
                        
                        if not metadata['artist']:
                            metadata['artist'] = artist_part
                            metadata['artist_from_filename'] = True
                        
                        if not metadata['title']:
                            metadata['title'] = title_part
                            metadata['title_from_filename'] = True
                        else:
                            # If we extracted artist from filename but title came from tag,
                            # clean the title by removing the artist name if it's duplicated
                            if metadata.get('artist_from_filename') and metadata['title']:
                                # Remove artist name from beginning of title if present
                                if metadata['title'].lower().startswith(artist_part.lower()):
                                    cleaned_title = metadata['title'][len(artist_part):].strip()
                                    # Remove leading separator (-, |, etc.)
                                    cleaned_title = re.sub(r'^[\s\-–—|]+', '', cleaned_title)
                                    # Remove extras like "(Official Video HD)"
                                    cleaned_title = re.sub(r'\s*\([^)]*[Vv]ideo[^)]*\)', '', cleaned_title)
                                    cleaned_title = re.sub(r'\s*\([Oo]fficial\)', '', cleaned_title)
                                    if cleaned_title:
                                        metadata['title'] = cleaned_title.strip()
                                        metadata['title_cleaned'] = True
                        
                        metadata['fallback_used'] = True
                        logging.debug(f"Extracted from filename: {artist_part} - {title_part}")
            
            # If still no title, use whole filename
            if self.use_filename_fallback and not metadata['title']:
                metadata['title'] = filename.replace('_', ' ')
                metadata['fallback_used'] = True
            
            # Fix encoding issues
            if self.fix_encoding:
                for key in ['title', 'artist', 'album', 'genre']:
                    if metadata[key]:
                        try:
                            # Try to fix common encoding issues
                            metadata[key] = metadata[key].encode('latin1').decode('utf-8')
                        except (UnicodeDecodeError, UnicodeEncodeError):
                            pass  # Keep original if conversion fails
            
            return metadata
            
        except Exception as e:
            logging.error(f"Error extracting metadata from {filepath}: {e}")
            return metadata
    
    def add_metadata_to_db(self, filepath, metadata):
        """
        Add metadata to database.
        
        Args:
            filepath: Path to file
            metadata: Metadata dictionary
        """
        if not self.enabled or not self.save_db_enabled:
            return
        
        with self.lock:
            self.metadata_db[str(filepath)] = {
                **metadata,
                'added_time': datetime.now().isoformat(),
                'file_size': os.path.getsize(filepath) if os.path.exists(filepath) else None
            }
    
    def organize_file(self, filepath, metadata):
        """
        Organize file into artist/album folder structure based on metadata.
        
        Args:
            filepath: Current file path
            metadata: Metadata dictionary
            
        Returns:
            str: New file path if moved, original path otherwise
        """
        if not self.enabled or not self.auto_organize:
            return filepath
        
        try:
            # Get base directory
            base_dir = os.path.dirname(os.path.dirname(filepath))
            filename = os.path.basename(filepath)
            
            # Build new path from pattern
            artist = metadata.get('artist', 'Unknown Artist')
            album = metadata.get('album', 'Unknown Album')
            title = metadata.get('title', os.path.splitext(filename)[0])
            year = metadata.get('year', '')
            
            # Clean up invalid characters for filesystem
            def clean_path(s):
                if not s:
                    return 'Unknown'
                # Remove invalid characters
                invalid_chars = '<>:"|?*'
                for char in invalid_chars:
                    s = s.replace(char, '')
                return s.strip()
            
            artist = clean_path(artist)
            album = clean_path(album)
            title = clean_path(title)
            
            # Build new path using pattern
            if self.organize_pattern == '{artist}/{album}/{title}':
                if year and album != 'Unknown Album':
                    new_dir = os.path.join(base_dir, artist, f"{album} ({year})")
                else:
                    new_dir = os.path.join(base_dir, artist, album)
                new_filename = f"{title}.mp3"
            else:
                # Default pattern
                new_dir = os.path.join(base_dir, artist, album)
                new_filename = filename
            
            new_path = os.path.join(new_dir, new_filename)
            
            # Don't move if already in correct location
            if os.path.normpath(filepath) == os.path.normpath(new_path):
                return filepath
            
            # Create directory if needed
            os.makedirs(new_dir, exist_ok=True)
            
            # Handle duplicate filenames
            if os.path.exists(new_path):
                base, ext = os.path.splitext(new_path)
                counter = 1
                while os.path.exists(f"{base}_{counter}{ext}"):
                    counter += 1
                new_path = f"{base}_{counter}{ext}"
            
            # Move file
            shutil.move(filepath, new_path)
            logging.info(f"Organized: {filename} -> {os.path.relpath(new_path, base_dir)}")
            
            return new_path
            
        except Exception as e:
            logging.error(f"Error organizing file {filepath}: {e}")
            return filepath
    
    def get_stats(self):
        """Get metadata extraction statistics."""
        with self.lock:
            total = len(self.metadata_db)
            with_artist = sum(1 for m in self.metadata_db.values() if m.get('artist'))
            with_album = sum(1 for m in self.metadata_db.values() if m.get('album'))
            fallback_used = sum(1 for m in self.metadata_db.values() if m.get('fallback_used'))
            
            return {
                'total_files': total,
                'with_artist': with_artist,
                'with_album': with_album,
                'fallback_used': fallback_used
            }

class MP3Crawler:
    def __init__(self, config=None, max_workers=5, max_speed_mbps=0):
        """
        Initialize the MP3 crawler.
        
        Args:
            config: Configuration dictionary (default: load from config.yaml)
            max_workers: Number of parallel download threads (overrides config)
            max_speed_mbps: Maximum download speed in Mbps (overrides config, 0 = unlimited)
        """
        # Load configuration
        if config is None:
            config = load_config()
        self.config = config
        
        # Core settings
        self.base_url = config['base_url'].rstrip('/')
        self.download_dir = Path(config['download_dir'])
        self.download_dir.mkdir(exist_ok=True)
        self.visited_urls = set()
        self.max_depth = config['max_depth']
        self.max_workers = max_workers
        
        # Rate limiting and bandwidth throttling
        rate_config = config['rate_limit']
        self.rate_limiter = RateLimiter(
            requests_per_second=rate_config['requests_per_second'],
            enabled=rate_config['enabled']
        )
        
        # Use CLI override if provided, otherwise use config
        bandwidth_limit = max_speed_mbps if max_speed_mbps > 0 else config['bandwidth']['max_speed_mbps']
        self.bandwidth_throttler = BandwidthThrottler(max_speed_mbps=bandwidth_limit)
        
        # HTTP session setup
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        
        # Configure connection pooling
        conn_config = config['connection']
        pool_size = max(conn_config['pool_maxsize'], max_workers + 10)
        adapter = requests.adapters.HTTPAdapter(
            pool_connections=conn_config['pool_connections'],
            pool_maxsize=pool_size,
            max_retries=conn_config['max_retries']
        )
        self.session.mount('http://', adapter)
        self.session.mount('https://', adapter)
        
        # Threading and statistics
        self.download_lock = threading.Lock()
        self.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0, 'retried': 0, 'duplicates': 0}
        
        # Progress tracking
        self.progress_file = self.download_dir / '.crawl_progress.json'
        self.failed_downloads_file = self.download_dir / 'failed_downloads.json'
        self.completed_urls = self.load_progress()
        self.failed_downloads = self.load_failed_downloads()
        self.overall_progress_bar = None
        self.total_files_to_download = 0
        
        # Smart retry logic (v8.0)
        self.retry_strategy = RetryStrategy(config)
        
        # Duplicate detection
        self.duplicate_detector = DuplicateDetector(config)
        
        # Download queue management
        self.download_queue = DownloadQueue(config)
        
        # Metadata extraction
        self.metadata_extractor = MetadataExtractor(config)
        
        # Advanced filtering (v9.0)
        self.filter_manager = FilterManager(config)
        
        # Database integration (v10.0)
        self.db_manager = DatabaseManager(config)
        
        # Enhanced progress reporting (v11.0)
        self.progress_tracker = ProgressTracker(config)
        
        # Signal handler for graceful shutdown
        self.shutdown_flag = threading.Event()
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully."""
        print("\n\n⚠️  Shutdown signal received. Saving state...")
        self.shutdown_flag.set()
        self.duplicate_detector.save_database()
        self.download_queue.save_queue()
        self.metadata_extractor.save_metadata_db()
        self.db_manager.close()
        print("✓ State saved. Exiting...")
        sys.exit(0)
        
    def load_progress(self):
        """Load previously completed URLs from progress file."""
        if self.progress_file.exists():
            try:
                with open(self.progress_file, 'r') as f:
                    data = json.load(f)
                    return set(data.get('completed_urls', []))
            except Exception as e:
                logging.warning(f"Could not load progress file: {e}")
        return set()
    
    def save_progress(self, url):
        """Save completed URL to progress file."""
        try:
            with self.download_lock:
                self.completed_urls.add(url)
                with open(self.progress_file, 'w') as f:
                    json.dump({'completed_urls': list(self.completed_urls)}, f)
        except Exception as e:
            logging.warning(f"Could not save progress: {e}")
    
    def load_failed_downloads(self):
        """Load failed downloads from JSON file."""
        if self.failed_downloads_file.exists():
            try:
                with open(self.failed_downloads_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logging.warning(f"Could not load failed downloads file: {e}")
        return {}
    
    def save_failed_download(self, url, local_path, error_type, error_msg, retry_count):
        """Save failed download to JSON file for later review."""
        try:
            with self.download_lock:
                self.failed_downloads[url] = {
                    'local_path': str(local_path),
                    'error_type': error_type,
                    'error_message': str(error_msg),
                    'retry_count': retry_count,
                    'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
                }
                with open(self.failed_downloads_file, 'w') as f:
                    json.dump(self.failed_downloads, f, indent=2)
        except Exception as e:
            logging.warning(f"Could not save failed download: {e}")
    
    def categorize_error(self, exception):
        """Categorize error type for better handling and reporting."""
        error_str = str(exception).lower()
        error_type = type(exception).__name__
        
        # Network errors
        if 'connection' in error_str or 'timeout' in error_str or 'network' in error_str:
            return 'network', 'Network connection issue'
        elif 'ssl' in error_str or 'certificate' in error_str:
            return 'network', 'SSL/Certificate error'
        elif '404' in error_str or 'not found' in error_str:
            return 'server', 'File not found (404)'
        elif '403' in error_str or 'forbidden' in error_str:
            return 'server', 'Access forbidden (403)'
        elif '500' in error_str or '502' in error_str or '503' in error_str:
            return 'server', 'Server error (5xx)'
        # Filesystem errors
        elif 'permission' in error_str or 'access denied' in error_str:
            return 'filesystem', 'Permission denied'
        elif 'disk' in error_str or 'space' in error_str:
            return 'filesystem', 'Disk space issue'
        elif 'ioerror' in error_type.lower() or 'oserror' in error_type.lower():
            return 'filesystem', 'File system error'
        else:
            return 'unknown', f'{error_type}: {str(exception)[:100]}'
    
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
    
    def get_file_size(self, url):
        """Get file size using HEAD request."""
        try:
            response = self.session.head(url, timeout=10)
            size = int(response.headers.get('content-length', 0))
            return size
        except Exception:
            return 0
    
    def estimate_download_size(self, url, depth=0):
        """Estimate total download size for a directory (in bytes)."""
        if depth > self.max_depth or url in self.visited_urls:
            return 0
        
        total_size = 0
        files_to_download = []
        
        html = self.get_page_content(url)
        if not html:
            return 0
        
        links = self.extract_links(html, url)
        folders = links['directories']
        mp3_files = links['mp3_files']
        
        # Get sizes of MP3 files
        for mp3_url in mp3_files:
            local_path = self.download_dir / self.get_relative_path(mp3_url)
            # Only count files that don't exist
            if not local_path.exists():
                size = self.get_file_size(mp3_url)
                if size > 0:
                    total_size += size
                    files_to_download.append((mp3_url, size))
        
        # Recursively check subdirectories (limit to avoid too much delay)
        if depth < 2:  # Only go 2 levels deep for estimation
            for folder_url in folders[:10]:  # Limit to first 10 folders
                total_size += self.estimate_download_size(folder_url, depth + 1)
        
        return total_size
    
    def download_mp3(self, url, local_path, show_progress=True, retry_count=0):
        """Download an MP3 file with progress bar, rate limiting, bandwidth throttling, and smart retry logic (thread-safe)."""
        # Check if file already exists
        if local_path.exists():
            with self.download_lock:
                self.stats['skipped'] += 1
                # Update overall progress bar if it exists
                if self.overall_progress_bar:
                    self.overall_progress_bar.update(1)
            self.progress_tracker.skip_file()
            logging.info(f"File already exists, skipping: {local_path.name}")
            return True
        
        # Create parent directory (thread-safe)
        with self.download_lock:
            local_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Get file size for progress tracking
        file_size = None
        try:
            head_response = self.session.head(url, timeout=10, allow_redirects=True)
            if head_response.status_code == 200:
                file_size = int(head_response.headers.get('content-length', 0))
        except:
            pass
        
        # Add to database as pending
        self.db_manager.add_download(url, local_path, status='pending', file_size=file_size)
        
        # Start progress tracking
        self.progress_tracker.start_download(url, file_size)
        
        # Apply rate limiting before making request
        self.rate_limiter.acquire()
        
        # Update database status to downloading
        self.db_manager.update_download_status(url, 'downloading')
        
        # Use smart retry strategy to download
        try:
            result = self.retry_strategy.execute_with_retry(
                self._download_file_internal, url, local_path, show_progress
            )
            # Progress completion is handled in _download_file_internal
            return result
        except Exception as e:
            error_type = self.retry_strategy.classify_error(e)
            logging.error(f"Failed to download {local_path.name} after all retries: {error_type} - {str(e)[:100]}")
            
            # Update database with failure
            self.db_manager.update_download_status(url, 'failed', error_message=str(e))
            
            # Update progress tracker
            self.progress_tracker.complete_download(url, success=False)
            
            # Save to failed downloads file
            self.save_failed_download(url, local_path, error_type, str(e), 
                                     self.retry_strategy.max_attempts)
            
            with self.download_lock:
                self.stats['failed'] += 1
                if self.overall_progress_bar:
                    self.overall_progress_bar.update(1)
            
            # Clean up partial download
            if local_path.exists():
                local_path.unlink()
            return False
    
    def _download_file_internal(self, url, local_path, show_progress):
        """Internal download method called by retry strategy."""
        download_start = time.time()
        response = self.session.get(url, stream=True, timeout=60)
        response.raise_for_status()
        
        # Get file size
        total_size = int(response.headers.get('content-length', 0))
        
        # Write to file with progress bar, bandwidth throttling (includes ETA automatically)
        with open(local_path, 'wb') as f:
            if show_progress and total_size > 0:
                with tqdm(total=total_size, unit='B', unit_scale=True, unit_divisor=1024,
                         desc=local_path.name[:40], leave=False, 
                         disable=not show_progress, miniters=1) as pbar:
                    downloaded = 0
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            # Apply bandwidth throttling
                            self.bandwidth_throttler.consume(len(chunk))
                            f.write(chunk)
                            downloaded += len(chunk)
                            pbar.update(len(chunk))
                            # Update progress tracker
                            self.progress_tracker.update_progress(url, downloaded)
            else:
                downloaded = 0
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        # Apply bandwidth throttling
                        self.bandwidth_throttler.consume(len(chunk))
                        f.write(chunk)
                        downloaded += len(chunk)
                        # Update progress tracker
                        self.progress_tracker.update_progress(url, downloaded)
        
        # Check for duplicates
        is_duplicate, duplicate_paths = self.duplicate_detector.check_duplicate(local_path)
        if is_duplicate:
            with self.download_lock:
                self.stats['duplicates'] += 1
            logging.warning(f"Duplicate detected: {local_path.name} (matches: {duplicate_paths[0]})")
            
            # Handle duplicate according to configuration
            action = self.duplicate_detector.handle_duplicate(local_path, duplicate_paths)
            if action == 'deleted':
                logging.info(f"Deleted duplicate: {local_path.name}")
            elif action == 'renamed':
                logging.info(f"Renamed duplicate: {local_path.name}")
            elif action == 'skipped':
                # File already downloaded, just add to hash database
                self.duplicate_detector.add_file(local_path)
        else:
            # Add to hash database
            self.duplicate_detector.add_file(local_path)
        
        # Extract metadata from downloaded file
        metadata = self.metadata_extractor.extract_metadata(local_path)
        if metadata:
            self.metadata_extractor.add_metadata_to_db(local_path, metadata)
            # Also save to database
            self.db_manager.add_metadata(local_path, metadata)
            logging.debug(f"Extracted metadata: {metadata.get('artist', 'Unknown')} - {metadata.get('title', 'Unknown')}")
            
            # Organize file if enabled
            if self.metadata_extractor.auto_organize:
                new_path = self.metadata_extractor.organize_file(local_path, metadata)
                if new_path != local_path:
                    local_path = Path(new_path)
        
        # Calculate download speed
        download_duration = time.time() - download_start
        download_speed = downloaded / download_duration if download_duration > 0 else 0
        
        # Update database with completion
        file_hash = self.duplicate_detector.calculate_hash(local_path) if not is_duplicate else None
        self.db_manager.update_download_status(
            url, 
            'completed', 
            file_size=downloaded,
            download_speed=download_speed
        )
        
        # Update progress tracker
        self.progress_tracker.complete_download(url, success=True, bytes_downloaded=downloaded)
        
        with self.download_lock:
            self.stats['downloaded'] += 1
            # Update overall progress bar if it exists
            if self.overall_progress_bar:
                self.overall_progress_bar.update(1)
        
        logging.info(f"Downloaded: {local_path.name} ({downloaded / 1024 / 1024:.2f} MB)")
        return True

    def crawl_directory(self, url, depth=0):
        """Recursively crawl directories and download MP3 files with parallel downloads."""
        # Check depth limit
        if depth > self.max_depth:
            logging.info(f"{'  ' * depth}Max depth reached, skipping")
            return
            
        # Skip if already completed
        if url in self.completed_urls:
            logging.info(f"{'  ' * depth}Already completed, skipping: {url}")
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
                
                # Apply filename filters before adding to download queue
                filename = local_path.name
                should_download, filter_reason = self.filter_manager.should_download(filename)
                
                if not should_download:
                    logging.info(f"Filtered out: {filename} - {filter_reason}")
                    with self.download_lock:
                        self.stats['skipped'] += 1
                    continue
                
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
        
        # Mark this URL as completed
        self.save_progress(url)
    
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
    
    def count_total_files(self, url, depth=0):
        """Count total MP3 files to download (for progress tracking)."""
        if depth > self.max_depth or url in self.visited_urls:
            return 0
        
        self.visited_urls.add(url)
        total = 0
        
        html = self.get_page_content(url)
        if not html:
            return 0
        
        links = self.extract_links(html, url)
        
        # Ensure we got a dictionary with the expected keys
        if not isinstance(links, dict) or 'mp3_files' not in links or 'directories' not in links:
            logging.error(f"Invalid links structure returned for {url}: {type(links)}")
            return 0
        
        total += len(links['mp3_files'])
        
        # Recursively count in subdirectories
        if isinstance(links['directories'], list):
            for dir_url in links['directories']:
                if isinstance(dir_url, str):
                    total += self.count_total_files(dir_url, depth + 1)
        
        return total
    
    def print_stats(self):
        """Print download statistics with retry information."""
        total = self.stats['downloaded'] + self.stats['skipped'] + self.stats['failed']
        print("\n" + "=" * 60)
        print("Download Statistics:")
        print("-" * 60)
        print(f"Total files processed: {total}")
        print(f"  ✓ Downloaded: {self.stats['downloaded']}")
        duplicates_count = self.stats.get('duplicates', 0)
        if duplicates_count > 0:
            print(f"    🔄 Duplicates found: {duplicates_count}")
        print(f"  ⊘ Skipped (already exists): {self.stats['skipped']}")
        print(f"  ✗ Failed: {self.stats['failed']}")
        
        # Show retry statistics (v8.0)
        retry_stats = self.retry_strategy.get_stats()
        if retry_stats['total_retries'] > 0:
            print("\n" + "-" * 60)
            print("Smart Retry Statistics (v8.0):")
            print(f"  Total retry attempts: {retry_stats['total_retries']}")
            print(f"  • Successful retries: {retry_stats['successful_retries']}")
            print(f"  • Failed after retries: {retry_stats['failed_after_retries']}")
            if retry_stats['retries_by_type']:
                print("  Retries by error type:")
                for error_type, count in sorted(retry_stats['retries_by_type'].items()):
                    print(f"    - {error_type}: {count}")
        
        # Show queue statistics if enabled
        if self.download_queue.enabled:
            queue_stats = self.download_queue.get_stats()
            if queue_stats['total'] > 0:
                print("\n" + "-" * 60)
                print("Queue Statistics:")
                print(f"  Total items: {queue_stats['total']}")
                print(f"  • Completed: {queue_stats['completed']}")
                print(f"  • Pending: {queue_stats['pending']}")
                print(f"  • Failed: {queue_stats['failed']}")
        
        # Show failed downloads summary if any exist
        if self.stats['failed'] > 0 and self.failed_downloads:
            print("\n" + "-" * 60)
            print("Failed Downloads Summary:")
            error_types = {}
            for url, info in self.failed_downloads.items():
                error_type = info['error_type']
                error_types[error_type] = error_types.get(error_type, 0) + 1
            
            for error_type, count in sorted(error_types.items()):
                print(f"  • {error_type.capitalize()}: {count} file(s)")
            
            print(f"\n💾 Details saved to: {self.failed_downloads_file.name}")
            print("   You can review and manually retry these downloads later.")
        
        # Show duplicate detection summary if enabled
        if self.duplicate_detector.enabled and duplicates_count > 0:
            print("\n" + "-" * 60)
            print("Duplicate Detection:")
            print(f"  Algorithm: {self.duplicate_detector.algorithm.upper()}")
            print(f"  Action: {self.duplicate_detector.action}")
            print(f"  Total duplicates: {duplicates_count}")
            print(f"  Database: {self.duplicate_detector.database_file}")
        
        # Show metadata extraction summary if enabled
        if self.metadata_extractor.enabled:
            metadata_stats = self.metadata_extractor.get_stats()
            if metadata_stats['total_files'] > 0:
                print("\n" + "-" * 60)
                print("Metadata Extraction:")
                print(f"  Total files analyzed: {metadata_stats['total_files']}")
                print(f"  • With artist tag: {metadata_stats['with_artist']}")
                print(f"  • With album tag: {metadata_stats['with_album']}")
                if metadata_stats['fallback_used'] > 0:
                    print(f"  • Filename fallback used: {metadata_stats['fallback_used']}")
                if self.metadata_extractor.auto_organize:
                    print(f"  Organization: Artist/Album folders")
                print(f"  Database: {self.metadata_extractor.metadata_db_file}")
        
        # Show filter statistics (v9.0)
        if self.filter_manager.enabled:
            filter_stats = self.filter_manager.get_stats()
            if filter_stats['total_checked'] > 0:
                print("\n" + "-" * 60)
                print("Advanced Filtering (v9.0):")
                print(f"  Files checked: {filter_stats['total_checked']}")
                print(f"  • Passed filters: {filter_stats['passed']}")
                print(f"  • Filtered out: {filter_stats['filtered']}")
                
                if filter_stats['filtered'] > 0 and filter_stats['filtered_by_reason']:
                    print("  Filtered by reason:")
                    for reason, count in sorted(filter_stats['filtered_by_reason'].items()):
                        print(f"    - {reason}: {count}")
                
                # Show active filters
                active_filters = self.filter_manager.get_active_filters()
                if active_filters and active_filters != ["No filters active"]:
                    print("  Active filters:")
                    for f in active_filters:
                        print(f"    • {f}")
        
        # Show database statistics (v10.0)
        if self.db_manager.enabled:
            db_stats = self.db_manager.get_download_stats()
            if db_stats:
                print("\n" + "-" * 60)
                print("Database Statistics (v10.0):")
                total_in_db = sum(s['count'] for s in db_stats.values())
                print(f"  Total downloads tracked: {total_in_db}")
                for status, data in sorted(db_stats.items()):
                    size_mb = data['total_size'] / (1024 * 1024) if data['total_size'] else 0
                    print(f"  • {status.capitalize()}: {data['count']} files ({size_mb:.1f} MB)")
                
                metadata_stats = self.db_manager.get_metadata_stats()
                if metadata_stats and metadata_stats.get('total', 0) > 0:
                    print(f"\n  Metadata records: {metadata_stats['total']}")
                    print(f"  • With artist: {metadata_stats.get('with_artist', 0)}")
                    print(f"  • With year: {metadata_stats.get('with_year', 0)}")
                
                print(f"  Database: {self.db_manager.db_file}")
        
        # Show progress tracking statistics (v11.0)
        if self.progress_tracker.enabled:
            progress_stats = self.progress_tracker.get_statistics()
            if progress_stats.get('downloads_started', 0) > 0:
                print("\n" + "-" * 60)
                print("Progress Tracking (v11.0):")
                
                # Session duration
                duration = progress_stats['session_duration']
                hours = int(duration / 3600)
                minutes = int((duration % 3600) / 60)
                seconds = int(duration % 60)
                if hours > 0:
                    duration_str = f"{hours}h {minutes}m {seconds}s"
                elif minutes > 0:
                    duration_str = f"{minutes}m {seconds}s"
                else:
                    duration_str = f"{seconds}s"
                
                print(f"  Session duration: {duration_str}")
                print(f"  Downloads: {progress_stats['downloads_completed']}/{progress_stats['downloads_started']} completed")
                
                if progress_stats['files_skipped'] > 0:
                    print(f"  Files skipped: {progress_stats['files_skipped']}")
                
                # Speed information
                current_speed = progress_stats.get('current_speed', 0)
                avg_speed = progress_stats.get('average_speed', 0)
                
                if current_speed > 0 or avg_speed > 0:
                    print(f"\n  Speed:")
                    if current_speed > 0:
                        print(f"  • Current: {self.progress_tracker.format_speed(current_speed)}")
                    if avg_speed > 0:
                        print(f"  • Average: {self.progress_tracker.format_speed(avg_speed)}")
                
                # Data transferred
                bytes_dl = progress_stats.get('bytes_downloaded', 0)
                if bytes_dl > 0:
                    mb_dl = bytes_dl / (1024 * 1024)
                    gb_dl = bytes_dl / (1024 * 1024 * 1024)
                    if gb_dl >= 1:
                        print(f"  Data transferred: {gb_dl:.2f} GB")
                    else:
                        print(f"  Data transferred: {mb_dl:.1f} MB")
                
                # Success rate
                success_rate = progress_stats.get('success_rate', 0)
                if success_rate > 0:
                    print(f"  Success rate: {success_rate:.1f}%")
                
                # Active downloads
                active = progress_stats.get('active_downloads', 0)
                if active > 0:
                    print(f"\n  Active downloads: {active}")
                    if 'active_downloads_details' in progress_stats:
                        for detail in progress_stats['active_downloads_details'][:3]:  # Show first 3
                            filename = detail['url'].split('/')[-1]
                            duration = detail['duration']
                            print(f"    • {filename[:40]} ({int(duration)}s)")
                            if 'progress_percent' in detail:
                                print(f"      Progress: {detail['progress_percent']:.1f}%")
        
        print("=" * 60)
    
    def start(self):
        """Start the crawling process."""
        logging.info(f"Starting MP3 crawler for {self.base_url}")
        logging.info(f"Download directory: {self.download_dir.absolute()}")
        logging.info(f"Parallel downloads: {self.max_workers} threads")
        
        try:
            # Count total files for overall progress tracking
            print("\nCounting files...")
            self.total_files_to_download = self.count_total_files(self.base_url)
            print(f"Found {self.total_files_to_download} MP3 files to process")
            
            # Reset visited URLs for actual crawl
            self.visited_urls.clear()
            
            # Create overall progress bar with ETA
            if self.total_files_to_download > 0:
                self.overall_progress_bar = tqdm(
                    total=self.total_files_to_download,
                    desc="Overall Progress",
                    unit="files",
                    position=0,
                    leave=True
                )
            
            self.crawl_directory(self.base_url)
            
            # Close overall progress bar
            if self.overall_progress_bar:
                self.overall_progress_bar.close()
            
            # Save duplicate database, queue, and metadata
            self.duplicate_detector.save_database()
            self.download_queue.save_queue()
            self.metadata_extractor.save_metadata_db()
            
            logging.info("Crawling completed!")
            self.print_stats()
        except KeyboardInterrupt:
            if self.overall_progress_bar:
                self.overall_progress_bar.close()
            
            # Save state on interrupt
            self.duplicate_detector.save_database()
            self.download_queue.save_queue()
            self.metadata_extractor.save_metadata_db()
            
            logging.info("\nCrawling interrupted by user")
            self.print_stats()
        except Exception as e:
            if self.overall_progress_bar:
                self.overall_progress_bar.close()
            
            # Save state on error
            self.duplicate_detector.save_database()
            self.download_queue.save_queue()
            self.metadata_extractor.save_metadata_db()
            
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
            # Get configuration and CLI overrides
            config = globals().get('GLOBAL_CONFIG', load_config())
            cli_max_speed = globals().get('CLI_MAX_SPEED', 0)
            cli_workers = globals().get('CLI_WORKERS')
            workers = cli_workers if cli_workers else MAX_WORKERS
            
            # Create crawler and fetch root page
            crawler = MP3Crawler(config=config, max_workers=workers, max_speed_mbps=cli_max_speed)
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
                    # Estimate size before downloading
                    print(f"\n⏳ Estimating download size for '{selected['name']}'...")
                    total_size = crawler.estimate_download_size(selected['url'])
                    
                    if total_size > 0:
                        size_mb = total_size / (1024 * 1024)
                        size_gb = size_mb / 1024
                        if size_gb >= 1:
                            print(f"📊 Estimated size: ~{size_gb:.2f} GB")
                        else:
                            print(f"📊 Estimated size: ~{size_mb:.0f} MB")
                    
                    confirm = input("\nProceed with download? (yes/no): ").strip().lower()
                    if confirm in ['yes', 'y']:
                        print(f"\nDownloading '{selected['name']}' and all its contents...")
                        crawler.visited_urls.clear()
                        crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                        crawler.crawl_directory(selected['url'], depth=0)
                        crawler.print_stats()
                        print("\nDownload completed!")
                    else:
                        print("Cancelled.")
                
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
                
                # Estimate download size
                print("\n⏳ Estimating download size...")
                total_size = 0
                for folder in to_download[:5]:  # Sample first 5 folders to avoid long delay
                    size = crawler.estimate_download_size(folder['url'])
                    total_size += size
                
                if total_size > 0:
                    size_mb = total_size / (1024 * 1024)
                    size_gb = size_mb / 1024
                    if size_gb >= 1:
                        print(f"📊 Estimated size: ~{size_gb:.2f} GB (sampled from first few folders)")
                    else:
                        print(f"📊 Estimated size: ~{size_mb:.0f} MB (sampled from first few folders)")
                
                confirm = input("\nProceed? (yes/no): ").strip().lower()
                if confirm in ['yes', 'y']:
                    # Download all folders in parallel for maximum speed
                    print(f"\n⚡ Downloading {len(to_download)} folders in parallel...")
                    crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                    crawler.visited_urls.clear()  # Reset for fresh estimation
                    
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
                
                # Estimate download size (sample first few folders)
                print("\n⏳ Estimating download size...")
                total_size = 0
                for folder in root_folders[:3]:  # Sample first 3 folders
                    size = crawler.estimate_download_size(folder['url'])
                    total_size += size
                
                if total_size > 0:
                    size_mb = total_size / (1024 * 1024)
                    size_gb = size_mb / 1024
                    if size_gb >= 1:
                        print(f"📊 Estimated size (sampled): ~{size_gb:.2f} GB per folder category")
                    else:
                        print(f"📊 Estimated size (sampled): ~{size_mb:.0f} MB per folder category")
                    print(f"💡 Total for all {len(root_folders)} folders may be several GB")
                
                confirm = input("\nThis will download everything. Proceed? (yes/no): ").strip().lower()
                if confirm in ['yes', 'y']:
                    # Download all folders in parallel for maximum speed
                    print(f"\n⚡ Downloading ALL {len(root_folders)} folders in parallel...")
                    crawler.stats = {'downloaded': 0, 'skipped': 0, 'failed': 0}
                    crawler.visited_urls.clear()  # Reset for fresh crawl
                    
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
    
    # Get configuration and CLI overrides
    config = globals().get('GLOBAL_CONFIG', load_config())
    cli_max_speed = globals().get('CLI_MAX_SPEED', 0)
    cli_workers = globals().get('CLI_WORKERS')
    workers = cli_workers if cli_workers else MAX_WORKERS
    
    # Create and start crawler
    crawler = MP3Crawler(config=config, max_workers=workers, max_speed_mbps=cli_max_speed)
    crawler.start()


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='MP3 Crawler - Download MP3 files from mp3.zemra.org with rate limiting and bandwidth control',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use default settings from config.yaml
  python mp3_crawler.py
  
  # Limit download speed to 5 Mbps
  python mp3_crawler.py --max-speed 5
  
  # Use custom config file
  python mp3_crawler.py --config my_config.yaml
  
  # Disable rate limiting
  python mp3_crawler.py --no-rate-limit
  
  # Limit to 10 requests per second
  python mp3_crawler.py --rate-limit 10
        """
    )
    
    parser.add_argument(
        '--config', '-c',
        type=str,
        default='config.yaml',
        help='Path to configuration file (default: config.yaml)'
    )
    
    parser.add_argument(
        '--max-speed', '-s',
        type=float,
        default=0,
        help='Maximum download speed in Mbps (0 = unlimited, overrides config)'
    )
    
    parser.add_argument(
        '--rate-limit', '-r',
        type=int,
        help='Maximum requests per second (overrides config)'
    )
    
    parser.add_argument(
        '--no-rate-limit',
        action='store_true',
        help='Disable rate limiting entirely'
    )
    
    parser.add_argument(
        '--workers', '-w',
        type=int,
        help='Number of parallel download workers (overrides speed selection)'
    )
    
    return parser.parse_args()


if __name__ == '__main__':
    # Parse command line arguments
    args = parse_arguments()
    
    # Load configuration
    config = load_config(args.config)
    
    # Apply CLI overrides
    if args.rate_limit is not None:
        config['rate_limit']['requests_per_second'] = args.rate_limit
    
    if args.no_rate_limit:
        config['rate_limit']['enabled'] = False
        print("⚠️  Rate limiting disabled - please be respectful to the server!")
    
    # Store config globally for use in main()
    globals()['GLOBAL_CONFIG'] = config
    globals()['CLI_MAX_SPEED'] = args.max_speed
    globals()['CLI_WORKERS'] = args.workers
    
    # Display configuration info
    if args.max_speed > 0:
        print(f"🚦 Bandwidth limit: {args.max_speed} Mbps")
    if config['rate_limit']['enabled']:
        print(f"⏱️  Rate limit: {config['rate_limit']['requests_per_second']} requests/second")
    
    main()
