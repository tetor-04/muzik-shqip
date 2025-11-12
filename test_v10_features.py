#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v10.0 - Database Integration
Tests SQLite database operations, queries, and statistics
"""

import unittest
import os
import tempfile
import shutil
from pathlib import Path
from mp3_crawler import DatabaseManager


class TestDatabaseManager(unittest.TestCase):
    """Test database manager implementation."""
    
    def setUp(self):
        """Set up test database."""
        self.test_dir = tempfile.mkdtemp()
        self.db_file = os.path.join(self.test_dir, 'test.db')
        
        self.config = {
            'database': {
                'enabled': True,
                'db_file': self.db_file,
                'backup_interval': 10,
                'auto_vacuum': True
            }
        }
        
        self.db = DatabaseManager(self.config)
    
    def tearDown(self):
        """Clean up test database."""
        self.db.close()
        shutil.rmtree(self.test_dir)
    
    def test_database_initialization(self):
        """Test database is created and initialized."""
        print("\n=== Testing Database Initialization ===")
        
        self.assertTrue(os.path.exists(self.db_file))
        self.assertTrue(self.db.enabled)
        self.assertIsNotNone(self.db.conn)
        print("✓ Database file created")
        print("✓ Connection established")
        
        # Check tables exist
        cursor = self.db.conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        
        expected_tables = ['downloads', 'metadata', 'file_hashes', 
                          'download_queue', 'statistics', 'progress']
        for table in expected_tables:
            self.assertIn(table, tables)
            print(f"✓ Table '{table}' created")
    
    def test_add_download(self):
        """Test adding download records."""
        print("\n=== Testing Add Download ===")
        
        # Add a download
        url = "http://example.com/song.mp3"
        filepath = "/downloads/song.mp3"
        
        download_id = self.db.add_download(url, filepath, status='pending')
        self.assertIsNotNone(download_id)
        print(f"✓ Download added with ID: {download_id}")
        
        # Verify it was added
        downloads = self.db.search_downloads(status='pending')
        self.assertEqual(len(downloads), 1)
        self.assertEqual(downloads[0]['url'], url)
        self.assertEqual(downloads[0]['filepath'], filepath)
        print("✓ Download record verified")
    
    def test_update_download_status(self):
        """Test updating download status."""
        print("\n=== Testing Update Download Status ===")
        
        url = "http://example.com/song2.mp3"
        filepath = "/downloads/song2.mp3"
        
        # Add download
        self.db.add_download(url, filepath, status='pending')
        print("✓ Download added as pending")
        
        # Update to downloading
        self.db.update_download_status(url, 'downloading')
        downloads = self.db.search_downloads(status='downloading')
        self.assertEqual(len(downloads), 1)
        print("✓ Status updated to downloading")
        
        # Update to completed
        self.db.update_download_status(url, 'completed', file_size=3145728, 
                                      download_speed=512000)
        downloads = self.db.search_downloads(status='completed')
        self.assertEqual(len(downloads), 1)
        self.assertEqual(downloads[0]['file_size'], 3145728)
        self.assertIsNotNone(downloads[0]['completed_at'])
        print("✓ Status updated to completed with metadata")
    
    def test_add_metadata(self):
        """Test adding metadata records."""
        print("\n=== Testing Add Metadata ===")
        
        filepath = "/downloads/test_song.mp3"
        metadata = {
            'title': 'Test Song',
            'artist': 'Test Artist',
            'album': 'Test Album',
            'year': '2024',
            'genre': 'Pop',
            'duration': 180,
            'bitrate': 320,
            'file_size': 7200000,
            'artist_from_filename': True,
            'title_cleaned': False
        }
        
        metadata_id = self.db.add_metadata(filepath, metadata)
        self.assertIsNotNone(metadata_id)
        print(f"✓ Metadata added with ID: {metadata_id}")
        
        # Search for metadata
        results = self.db.search_metadata(artist='Test Artist')
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['title'], 'Test Song')
        self.assertEqual(results[0]['year'], '2024')
        print("✓ Metadata record verified")
    
    def test_file_hash_operations(self):
        """Test file hash operations for duplicate detection."""
        print("\n=== Testing File Hash Operations ===")
        
        # Add a file hash
        file_hash = 'abc123def456'
        filepath1 = "/downloads/song1.mp3"
        
        hash_id = self.db.add_file_hash(file_hash, filepath1, 3000000, 'md5')
        self.assertIsNotNone(hash_id)
        print("✓ File hash added")
        
        # Add another file with same hash (duplicate)
        filepath2 = "/downloads/song2.mp3"
        self.db.add_file_hash(file_hash, filepath2, 3000000, 'md5')
        
        # Find duplicates
        duplicates = self.db.find_duplicate_by_hash(file_hash)
        self.assertEqual(len(duplicates), 2)
        print(f"✓ Found {len(duplicates)} files with same hash")
        
        # Verify file paths
        paths = [d['filepath'] for d in duplicates]
        self.assertIn(filepath1, paths)
        self.assertIn(filepath2, paths)
        print("✓ Duplicate detection working")
    
    def test_download_statistics(self):
        """Test download statistics."""
        print("\n=== Testing Download Statistics ===")
        
        # Add multiple downloads with different statuses
        self.db.add_download("http://ex.com/1.mp3", "/d/1.mp3", 'completed', 
                            file_size=3000000)
        self.db.add_download("http://ex.com/2.mp3", "/d/2.mp3", 'completed', 
                            file_size=4000000)
        self.db.add_download("http://ex.com/3.mp3", "/d/3.mp3", 'failed')
        self.db.add_download("http://ex.com/4.mp3", "/d/4.mp3", 'pending')
        
        # Get statistics
        stats = self.db.get_download_stats()
        
        print(f"  Completed: {stats.get('completed', {}).get('count', 0)}")
        print(f"  Failed: {stats.get('failed', {}).get('count', 0)}")
        print(f"  Pending: {stats.get('pending', {}).get('count', 0)}")
        
        self.assertEqual(stats['completed']['count'], 2)
        self.assertEqual(stats['completed']['total_size'], 7000000)
        self.assertEqual(stats['failed']['count'], 1)
        self.assertEqual(stats['pending']['count'], 1)
        print("✓ Statistics calculated correctly")
    
    def test_metadata_statistics(self):
        """Test metadata statistics."""
        print("\n=== Testing Metadata Statistics ===")
        
        # Add multiple metadata records
        self.db.add_metadata("/d/1.mp3", {
            'title': 'Song 1', 'artist': 'Artist A', 'album': 'Album X', 'year': '2020'
        })
        self.db.add_metadata("/d/2.mp3", {
            'title': 'Song 2', 'artist': 'Artist B', 'year': '2021'
        })
        self.db.add_metadata("/d/3.mp3", {
            'title': 'Song 3', 'artist_from_filename': True
        })
        
        # Get statistics
        stats = self.db.get_metadata_stats()
        
        print(f"  Total: {stats.get('total', 0)}")
        print(f"  With artist: {stats.get('with_artist', 0)}")
        print(f"  With album: {stats.get('with_album', 0)}")
        print(f"  With year: {stats.get('with_year', 0)}")
        
        self.assertEqual(stats['total'], 3)
        self.assertEqual(stats['with_artist'], 2)
        self.assertEqual(stats['with_album'], 1)
        self.assertEqual(stats['with_year'], 2)
        print("✓ Metadata statistics calculated correctly")
    
    def test_search_downloads(self):
        """Test searching downloads."""
        print("\n=== Testing Search Downloads ===")
        
        # Add test data
        self.db.add_download("http://ex.com/remix1.mp3", "/d/remix1.mp3", 'completed')
        self.db.add_download("http://ex.com/original.mp3", "/d/original.mp3", 'completed')
        self.db.add_download("http://ex.com/remix2.mp3", "/d/remix2.mp3", 'failed')
        
        # Search by status
        completed = self.db.search_downloads(status='completed')
        self.assertEqual(len(completed), 2)
        print(f"✓ Found {len(completed)} completed downloads")
        
        # Search by filename pattern
        remixes = self.db.search_downloads(filename_pattern='remix')
        self.assertEqual(len(remixes), 2)
        print(f"✓ Found {len(remixes)} files matching 'remix'")
        
        # Combined search
        completed_remixes = self.db.search_downloads(status='completed', filename_pattern='remix')
        self.assertEqual(len(completed_remixes), 1)
        print("✓ Combined search working")
    
    def test_search_metadata(self):
        """Test searching metadata."""
        print("\n=== Testing Search Metadata ===")
        
        # Add test data
        self.db.add_metadata("/d/1.mp3", {'title': 'Song 1', 'artist': 'Adelina', 'year': '2016'})
        self.db.add_metadata("/d/2.mp3", {'title': 'Song 2', 'artist': 'Adelina', 'year': '2017'})
        self.db.add_metadata("/d/3.mp3", {'title': 'Song 3', 'artist': '2TON', 'year': '2016'})
        
        # Search by artist
        adelina_songs = self.db.search_metadata(artist='Adelina')
        self.assertEqual(len(adelina_songs), 2)
        print(f"✓ Found {len(adelina_songs)} songs by Adelina")
        
        # Search by year
        songs_2016 = self.db.search_metadata(year='2016')
        self.assertEqual(len(songs_2016), 2)
        print(f"✓ Found {len(songs_2016)} songs from 2016")
        
        # Combined search
        adelina_2016 = self.db.search_metadata(artist='Adelina', year='2016')
        self.assertEqual(len(adelina_2016), 1)
        print("✓ Combined metadata search working")
    
    def test_concurrent_access(self):
        """Test concurrent database access."""
        print("\n=== Testing Concurrent Access ===")
        
        import threading
        
        def add_downloads(thread_id):
            for i in range(10):
                # Use unique URLs per thread
                self.db.add_download(f"http://ex.com/t{thread_id}_{i}.mp3", 
                                   f"/d/t{thread_id}_{i}.mp3", 'pending')
        
        # Create multiple threads with unique IDs
        threads = [threading.Thread(target=add_downloads, args=(i,)) for i in range(3)]
        
        # Start all threads
        for t in threads:
            t.start()
        
        # Wait for completion
        for t in threads:
            t.join()
        
        # Verify all downloads were added
        stats = self.db.get_download_stats()
        total = stats.get('pending', {}).get('count', 0)
        self.assertEqual(total, 30)  # 3 threads × 10 downloads
        print(f"✓ Concurrent access: {total} records added successfully")


def run_tests():
    """Run all tests and print results."""
    print("=" * 70)
    print("MP3 Crawler v10.0 - Database Integration Test Suite")
    print("=" * 70)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestDatabaseManager)
    
    # Run tests with verbose output
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Print summary
    print("\n" + "=" * 70)
    print("Test Summary:")
    print(f"  Tests run: {result.testsRun}")
    print(f"  Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"  Failures: {len(result.failures)}")
    print(f"  Errors: {len(result.errors)}")
    
    if result.wasSuccessful():
        print("\n✅ All tests passed! Database integration is working correctly.")
    else:
        print("\n❌ Some tests failed. Please review the output above.")
    
    print("=" * 70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_tests()
    exit(0 if success else 1)
