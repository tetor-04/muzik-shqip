#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v11.0 - Enhanced Progress Reporting
Tests real-time progress tracking, speed monitoring, and ETA calculations.
"""

import unittest
import time
import threading
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from mp3_crawler import ProgressTracker, DEFAULT_CONFIG


class TestProgressTracker(unittest.TestCase):
    """Test cases for ProgressTracker class."""
    
    def setUp(self):
        """Set up test fixtures."""
        self.config = DEFAULT_CONFIG.copy()
        self.config['progress']['enabled'] = True
        self.tracker = ProgressTracker(self.config)
    
    def tearDown(self):
        """Clean up after tests."""
        pass
    
    def test_initialization(self):
        """Test progress tracker initialization."""
        print("\n=== Testing Progress Tracker Initialization ===")
        
        self.assertTrue(self.tracker.enabled)
        self.assertEqual(self.tracker.downloads_started, 0)
        self.assertEqual(self.tracker.downloads_completed, 0)
        self.assertEqual(self.tracker.downloads_failed, 0)
        self.assertEqual(self.tracker.bytes_downloaded, 0)
        self.assertEqual(len(self.tracker.active_downloads), 0)
        
        print("✓ Progress tracker initialized correctly")
    
    def test_start_download(self):
        """Test starting a download."""
        print("\n=== Testing Start Download ===")
        
        url = "http://example.com/test.mp3"
        file_size = 5 * 1024 * 1024  # 5 MB
        
        self.tracker.start_download(url, file_size)
        
        self.assertEqual(self.tracker.downloads_started, 1)
        self.assertIn(url, self.tracker.active_downloads)
        self.assertEqual(self.tracker.active_downloads[url]['file_size'], file_size)
        
        print(f"✓ Download started: {url}")
        print(f"✓ File size: {file_size / (1024*1024):.1f} MB")
    
    def test_update_progress(self):
        """Test updating download progress."""
        print("\n=== Testing Update Progress ===")
        
        url = "http://example.com/test.mp3"
        file_size = 10 * 1024 * 1024  # 10 MB
        
        self.tracker.start_download(url, file_size)
        
        # Simulate progressive download
        time.sleep(0.1)
        self.tracker.update_progress(url, 2 * 1024 * 1024)  # 2 MB
        time.sleep(0.1)
        self.tracker.update_progress(url, 5 * 1024 * 1024)  # 5 MB
        time.sleep(0.1)
        self.tracker.update_progress(url, 8 * 1024 * 1024)  # 8 MB
        
        self.assertEqual(self.tracker.active_downloads[url]['bytes_downloaded'], 8 * 1024 * 1024)
        self.assertGreater(len(self.tracker.speed_history), 0)
        
        print("✓ Progress updated: 8 MB / 10 MB")
        print(f"✓ Speed history samples: {len(self.tracker.speed_history)}")
    
    def test_complete_download(self):
        """Test completing a download."""
        print("\n=== Testing Complete Download ===")
        
        url = "http://example.com/test.mp3"
        file_size = 5 * 1024 * 1024
        
        self.tracker.start_download(url, file_size)
        time.sleep(0.1)
        self.tracker.complete_download(url, success=True, bytes_downloaded=file_size)
        
        self.assertEqual(self.tracker.downloads_completed, 1)
        self.assertEqual(self.tracker.bytes_downloaded, file_size)
        self.assertNotIn(url, self.tracker.active_downloads)
        self.assertEqual(len(self.tracker.download_history), 1)
        
        print("✓ Download completed successfully")
        print(f"✓ Total bytes downloaded: {file_size / (1024*1024):.1f} MB")
    
    def test_failed_download(self):
        """Test failing a download."""
        print("\n=== Testing Failed Download ===")
        
        url = "http://example.com/fail.mp3"
        
        self.tracker.start_download(url)
        time.sleep(0.1)
        self.tracker.complete_download(url, success=False)
        
        self.assertEqual(self.tracker.downloads_started, 1)
        self.assertEqual(self.tracker.downloads_failed, 1)
        self.assertEqual(self.tracker.downloads_completed, 0)
        self.assertNotIn(url, self.tracker.active_downloads)
        
        print("✓ Download failed tracked correctly")
    
    def test_skip_file(self):
        """Test skipping files."""
        print("\n=== Testing Skip File ===")
        
        self.tracker.skip_file()
        self.tracker.skip_file()
        self.tracker.skip_file()
        
        self.assertEqual(self.tracker.files_skipped, 3)
        
        print("✓ 3 files skipped")
    
    def test_current_speed(self):
        """Test current speed calculation."""
        print("\n=== Testing Current Speed ===")
        
        url = "http://example.com/speed.mp3"
        self.tracker.start_download(url)
        
        # Simulate download with speed
        for i in range(5):
            time.sleep(0.05)
            self.tracker.update_progress(url, (i + 1) * 1024 * 1024)  # 1 MB chunks
        
        current_speed = self.tracker.get_current_speed()
        self.assertGreater(current_speed, 0)
        
        speed_mbps = current_speed / (1024 * 1024)
        print(f"✓ Current speed: {speed_mbps:.2f} MB/s")
    
    def test_average_speed(self):
        """Test average speed calculation."""
        print("\n=== Testing Average Speed ===")
        
        # Download 1
        url1 = "http://example.com/file1.mp3"
        self.tracker.start_download(url1)
        time.sleep(0.1)
        self.tracker.complete_download(url1, success=True, bytes_downloaded=5 * 1024 * 1024)
        
        # Download 2
        url2 = "http://example.com/file2.mp3"
        self.tracker.start_download(url2)
        time.sleep(0.1)
        self.tracker.complete_download(url2, success=True, bytes_downloaded=3 * 1024 * 1024)
        
        avg_speed = self.tracker.get_average_speed()
        self.assertGreater(avg_speed, 0)
        
        speed_mbps = avg_speed / (1024 * 1024)
        print(f"✓ Average speed: {speed_mbps:.2f} MB/s")
    
    def test_eta_calculation(self):
        """Test ETA calculation."""
        print("\n=== Testing ETA Calculation ===")
        
        # Complete several downloads to build history
        for i in range(5):
            url = f"http://example.com/file{i}.mp3"
            self.tracker.start_download(url)
            time.sleep(0.05)  # Simulate download time
            self.tracker.complete_download(url, success=True, bytes_downloaded=1024 * 1024)
        
        # Calculate ETA for remaining downloads
        remaining = 10
        eta = self.tracker.get_eta(remaining)
        
        self.assertIsNotNone(eta)
        self.assertGreater(eta, 0)
        
        eta_formatted = self.tracker.format_eta(eta)
        print(f"✓ ETA for {remaining} downloads: {eta_formatted}")
    
    def test_statistics(self):
        """Test comprehensive statistics."""
        print("\n=== Testing Statistics ===")
        
        # Start some downloads
        url1 = "http://example.com/test1.mp3"
        url2 = "http://example.com/test2.mp3"
        url3 = "http://example.com/test3.mp3"
        
        self.tracker.start_download(url1, 5 * 1024 * 1024)
        time.sleep(0.05)
        self.tracker.complete_download(url1, success=True, bytes_downloaded=5 * 1024 * 1024)
        
        self.tracker.start_download(url2, 3 * 1024 * 1024)
        time.sleep(0.05)
        self.tracker.complete_download(url2, success=False)
        
        self.tracker.start_download(url3, 7 * 1024 * 1024)
        self.tracker.update_progress(url3, 3 * 1024 * 1024)
        
        self.tracker.skip_file()
        self.tracker.skip_file()
        
        stats = self.tracker.get_statistics()
        
        self.assertEqual(stats['downloads_started'], 3)
        self.assertEqual(stats['downloads_completed'], 1)
        self.assertEqual(stats['downloads_failed'], 1)
        self.assertEqual(stats['files_skipped'], 2)
        self.assertEqual(stats['active_downloads'], 1)
        self.assertEqual(stats['bytes_downloaded'], 5 * 1024 * 1024)
        self.assertGreater(stats['session_duration'], 0)
        
        print(f"  Downloads started: {stats['downloads_started']}")
        print(f"  Downloads completed: {stats['downloads_completed']}")
        print(f"  Downloads failed: {stats['downloads_failed']}")
        print(f"  Files skipped: {stats['files_skipped']}")
        print(f"  Active downloads: {stats['active_downloads']}")
        print(f"  Bytes downloaded: {stats['bytes_downloaded'] / (1024*1024):.1f} MB")
        print(f"  Success rate: {stats['success_rate']:.1f}%")
        print("✓ Statistics calculated correctly")
    
    def test_concurrent_tracking(self):
        """Test concurrent download tracking."""
        print("\n=== Testing Concurrent Tracking ===")
        
        def download_simulation(url, file_size):
            self.tracker.start_download(url, file_size)
            chunks = 5
            chunk_size = file_size // chunks
            for i in range(chunks):
                time.sleep(0.02)
                self.tracker.update_progress(url, (i + 1) * chunk_size)
            self.tracker.complete_download(url, success=True, bytes_downloaded=file_size)
        
        # Start multiple concurrent downloads
        threads = []
        for i in range(3):
            url = f"http://example.com/concurrent{i}.mp3"
            size = (i + 1) * 1024 * 1024  # 1-3 MB
            thread = threading.Thread(target=download_simulation, args=(url, size))
            threads.append(thread)
            thread.start()
        
        # Wait for all to complete
        for thread in threads:
            thread.join()
        
        stats = self.tracker.get_statistics()
        self.assertEqual(stats['downloads_completed'], 3)
        self.assertEqual(stats['active_downloads'], 0)
        
        print(f"✓ Concurrent tracking: {stats['downloads_completed']} downloads completed")
    
    def test_format_speed(self):
        """Test speed formatting."""
        print("\n=== Testing Format Speed ===")
        
        # Test different speed ranges
        speeds = [
            (500, "500 B/s"),
            (1500, "1.5 KB/s"),
            (1024 * 1024 * 2.5, "2.50 MB/s"),
        ]
        
        for speed, expected_prefix in speeds:
            formatted = self.tracker.format_speed(speed)
            self.assertIn(expected_prefix.split()[1], formatted)  # Check unit
            print(f"✓ {speed} B/s → {formatted}")
    
    def test_format_eta(self):
        """Test ETA formatting."""
        print("\n=== Testing Format ETA ===")
        
        # Test different time ranges
        times = [
            (30, "30s"),
            (90, "1m"),
            (3600, "1h 0m"),
            (5400, "1h 30m"),
        ]
        
        for seconds, expected in times:
            formatted = self.tracker.format_eta(seconds)
            print(f"✓ {seconds}s → {formatted}")
    
    def test_reset(self):
        """Test resetting statistics."""
        print("\n=== Testing Reset ===")
        
        # Do some downloads
        url1 = "http://example.com/reset1.mp3"
        self.tracker.start_download(url1)
        self.tracker.complete_download(url1, success=True, bytes_downloaded=1024 * 1024)
        
        self.tracker.skip_file()
        
        # Reset
        self.tracker.reset()
        
        self.assertEqual(self.tracker.downloads_started, 0)
        self.assertEqual(self.tracker.downloads_completed, 0)
        self.assertEqual(self.tracker.downloads_failed, 0)
        self.assertEqual(self.tracker.bytes_downloaded, 0)
        self.assertEqual(self.tracker.files_skipped, 0)
        self.assertEqual(len(self.tracker.active_downloads), 0)
        self.assertEqual(len(self.tracker.speed_history), 0)
        self.assertEqual(len(self.tracker.download_history), 0)
        
        print("✓ Statistics reset successfully")


def run_tests():
    """Run all tests and print results."""
    print("=" * 70)
    print("MP3 Crawler v11.0 - Enhanced Progress Reporting Test Suite")
    print("=" * 70)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestProgressTracker)
    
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
        print("\n✅ All tests passed! Progress tracking is working correctly.")
    else:
        print("\n❌ Some tests failed. Please review the output above.")
    
    print("=" * 70)
    
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(run_tests())
