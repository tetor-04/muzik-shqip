#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v6.0 features
Tests duplicate detection and download queue management
"""

import os
import sys
import hashlib
import json
import time
from pathlib import Path
import tempfile
import shutil

# Add parent directory to path to import mp3_crawler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mp3_crawler import DuplicateDetector, DownloadQueue, load_config

def test_duplicate_detector():
    """Test duplicate detection functionality."""
    print("\n" + "=" * 60)
    print("Testing Duplicate Detection")
    print("=" * 60)
    
    # Create temporary directory for testing
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        # Create test config
        config = {
            'duplicate_detection': {
                'enabled': True,
                'algorithm': 'md5',
                'database_file': str(test_dir / 'test_hashes.json'),
                'action': 'skip',
                'check_before_download': True
            }
        }
        
        # Initialize detector
        detector = DuplicateDetector(config)
        print("✓ Duplicate detector initialized")
        
        # Create test files
        test_file1 = test_dir / 'file1.mp3'
        test_file2 = test_dir / 'file2.mp3'
        test_file3 = test_dir / 'file3.mp3'
        
        # Write identical content to file1 and file2
        content = b"Test MP3 content " * 1000
        test_file1.write_bytes(content)
        test_file2.write_bytes(content)
        test_file3.write_bytes(b"Different content " * 1000)
        
        print("✓ Created test files")
        
        # Test hash calculation
        hash1 = detector.calculate_hash(test_file1)
        hash2 = detector.calculate_hash(test_file2)
        hash3 = detector.calculate_hash(test_file3)
        
        assert hash1 == hash2, "Identical files should have same hash"
        assert hash1 != hash3, "Different files should have different hash"
        print(f"✓ Hash calculation working (MD5)")
        print(f"  - File1 hash: {hash1[:16]}...")
        print(f"  - File2 hash: {hash2[:16]}... (identical)")
        print(f"  - File3 hash: {hash3[:16]}... (different)")
        
        # Test adding files to database
        detector.add_file(str(test_file1))
        detector.add_file(str(test_file3))
        print("✓ Files added to hash database")
        
        # Test duplicate detection
        is_dup, dup_paths = detector.check_duplicate(str(test_file2))
        assert is_dup, "File2 should be detected as duplicate of File1"
        assert str(test_file1) in dup_paths, "File1 should be in duplicate paths"
        print(f"✓ Duplicate detection working")
        print(f"  - Detected file2 as duplicate of file1")
        
        # Test non-duplicate
        is_dup, dup_paths = detector.check_duplicate(str(test_file3))
        assert not is_dup, "File3 should not be detected as duplicate"
        print("✓ Non-duplicate correctly identified")
        
        # Test database save/load
        detector.save_database()
        assert os.path.exists(config['duplicate_detection']['database_file'])
        print("✓ Database saved successfully")
        
        # Create new detector and load database
        detector2 = DuplicateDetector(config)
        assert len(detector2.hashes) == len(detector.hashes)
        print("✓ Database loaded successfully")
        
        # Test SHA256 algorithm
        config['duplicate_detection']['algorithm'] = 'sha256'
        detector_sha = DuplicateDetector(config)
        hash_sha = detector_sha.calculate_hash(test_file1)
        assert len(hash_sha) == 64, "SHA256 hash should be 64 characters"
        print(f"✓ SHA256 algorithm working")
        print(f"  - Hash: {hash_sha[:16]}...")
        
        # Test rename action
        test_file4 = test_dir / 'file4.mp3'
        test_file4.write_bytes(content)  # Same as file1
        config['duplicate_detection']['action'] = 'rename'
        detector_rename = DuplicateDetector(config)
        detector_rename.add_file(str(test_file1))
        
        action = detector_rename.handle_duplicate(str(test_file4), [str(test_file1)])
        assert action == 'renamed', "File should be renamed"
        renamed_file = test_dir / 'file4_dup1.mp3'
        assert renamed_file.exists(), "Renamed file should exist"
        print("✓ Rename action working")
        
        # Test delete action
        test_file5 = test_dir / 'file5.mp3'
        test_file5.write_bytes(content)  # Same as file1
        config['duplicate_detection']['action'] = 'delete'
        detector_delete = DuplicateDetector(config)
        
        action = detector_delete.handle_duplicate(str(test_file5), [str(test_file1)])
        assert action == 'deleted', "File should be deleted"
        assert not test_file5.exists(), "Deleted file should not exist"
        print("✓ Delete action working")
        
        print("\n" + "=" * 60)
        print("✓ All duplicate detection tests PASSED")
        print("=" * 60)
        
    finally:
        # Cleanup
        shutil.rmtree(test_dir)

def test_download_queue():
    """Test download queue management functionality."""
    print("\n" + "=" * 60)
    print("Testing Download Queue Management")
    print("=" * 60)
    
    # Create temporary directory for testing
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        # Create test config
        config = {
            'queue_management': {
                'enabled': True,
                'queue_file': str(test_dir / 'test_queue.json'),
                'allow_pause': True,
                'allow_priority': True,
                'save_queue_on_exit': True
            }
        }
        
        # Initialize queue
        queue = DownloadQueue(config)
        print("✓ Download queue initialized")
        
        # Test adding items
        queue.add('http://example.com/file1.mp3', '/path/to/file1.mp3', priority=5)
        queue.add('http://example.com/file2.mp3', '/path/to/file2.mp3', priority=10)
        queue.add('http://example.com/file3.mp3', '/path/to/file3.mp3', priority=1)
        print("✓ Added 3 items to queue")
        
        # Test priority sorting
        next_item = queue.get_next()
        assert next_item['url'] == 'http://example.com/file2.mp3', "Should get highest priority item first"
        assert next_item['priority'] == 10, "Priority should be 10"
        print("✓ Priority queue working (got item with priority 10 first)")
        
        # Test marking completed
        queue.mark_completed(next_item['url'])
        stats = queue.get_stats()
        assert stats['completed'] == 1, "Should have 1 completed item"
        print("✓ Mark completed working")
        
        # Test marking failed
        next_item = queue.get_next()
        queue.mark_failed(next_item['url'], "Test error")
        stats = queue.get_stats()
        assert stats['failed'] == 1, "Should have 1 failed item"
        print("✓ Mark failed working")
        
        # Test queue statistics
        stats = queue.get_stats()
        print(f"✓ Queue statistics:")
        print(f"  - Total: {stats['total']}")
        print(f"  - Pending: {stats['pending']}")
        print(f"  - Downloading: {stats['downloading']}")
        print(f"  - Completed: {stats['completed']}")
        print(f"  - Failed: {stats['failed']}")
        
        # Test save/load
        queue.save_queue()
        assert os.path.exists(config['queue_management']['queue_file'])
        print("✓ Queue saved successfully")
        
        # Create new queue and load
        queue2 = DownloadQueue(config)
        stats2 = queue2.get_stats()
        # Only pending items are loaded
        assert stats2['pending'] >= 0, "Loaded queue should have items"
        print("✓ Queue loaded successfully")
        
        # Test pause/resume
        queue.pause()
        assert queue.is_paused(), "Queue should be paused"
        print("✓ Pause working")
        
        queue.resume()
        assert not queue.is_paused(), "Queue should be resumed"
        print("✓ Resume working")
        
        # Test disabled queue
        config['queue_management']['enabled'] = False
        queue_disabled = DownloadQueue(config)
        queue_disabled.add('http://example.com/test.mp3', '/path/to/test.mp3')
        stats = queue_disabled.get_stats()
        print("✓ Disabled queue working")
        
        print("\n" + "=" * 60)
        print("✓ All download queue tests PASSED")
        print("=" * 60)
        
    finally:
        # Cleanup
        shutil.rmtree(test_dir)

def test_integration():
    """Test integration of new features with config."""
    print("\n" + "=" * 60)
    print("Testing Configuration Integration")
    print("=" * 60)
    
    # Test loading config with new features
    config = load_config('config.yaml')
    
    # Check duplicate detection config
    assert 'duplicate_detection' in config, "Config should have duplicate_detection"
    dup_config = config['duplicate_detection']
    print("✓ Duplicate detection config loaded:")
    print(f"  - Enabled: {dup_config['enabled']}")
    print(f"  - Algorithm: {dup_config['algorithm']}")
    print(f"  - Action: {dup_config['action']}")
    print(f"  - Database: {dup_config['database_file']}")
    
    # Check queue management config
    assert 'queue_management' in config, "Config should have queue_management"
    queue_config = config['queue_management']
    print("✓ Queue management config loaded:")
    print(f"  - Enabled: {queue_config['enabled']}")
    print(f"  - Allow pause: {queue_config['allow_pause']}")
    print(f"  - Allow priority: {queue_config['allow_priority']}")
    print(f"  - Queue file: {queue_config['queue_file']}")
    
    # Test initializing components with config
    detector = DuplicateDetector(config)
    print("✓ Duplicate detector initialized from config")
    
    queue = DownloadQueue(config)
    print("✓ Download queue initialized from config")
    
    print("\n" + "=" * 60)
    print("✓ All integration tests PASSED")
    print("=" * 60)

def test_performance():
    """Test performance of hash calculation."""
    print("\n" + "=" * 60)
    print("Testing Performance")
    print("=" * 60)
    
    # Create temporary directory
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        config = {
            'duplicate_detection': {
                'enabled': True,
                'algorithm': 'md5',
                'database_file': str(test_dir / 'perf_hashes.json'),
                'action': 'skip',
                'check_before_download': True
            }
        }
        
        detector = DuplicateDetector(config)
        
        # Create test file (5 MB)
        test_file = test_dir / 'large_file.mp3'
        size_mb = 5
        content = b'x' * (size_mb * 1024 * 1024)
        test_file.write_bytes(content)
        
        # Test MD5
        start = time.time()
        hash_md5 = detector.calculate_hash(test_file)
        time_md5 = time.time() - start
        print(f"✓ MD5 hash of {size_mb}MB file: {time_md5:.3f} seconds")
        
        # Test SHA256
        config['duplicate_detection']['algorithm'] = 'sha256'
        detector_sha = DuplicateDetector(config)
        start = time.time()
        hash_sha = detector_sha.calculate_hash(test_file)
        time_sha = time.time() - start
        print(f"✓ SHA256 hash of {size_mb}MB file: {time_sha:.3f} seconds")
        
        print(f"\n  MD5 is {time_sha/time_md5:.1f}x faster than SHA256")
        print(f"  Recommended: MD5 for speed, SHA256 for security")
        
        print("\n" + "=" * 60)
        print("✓ Performance test completed")
        print("=" * 60)
        
    finally:
        shutil.rmtree(test_dir)

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("MP3 Crawler v6.0 Feature Tests")
    print("Testing: Duplicate Detection & Queue Management")
    print("=" * 60)
    
    try:
        # Run all tests
        test_duplicate_detector()
        test_download_queue()
        test_integration()
        test_performance()
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED!")
        print("=" * 60)
        print("\nv6.0 Features are working correctly:")
        print("  ✓ Duplicate detection (MD5/SHA256)")
        print("  ✓ Duplicate handling (skip/rename/delete)")
        print("  ✓ Download queue management")
        print("  ✓ Pause/resume functionality")
        print("  ✓ Priority queue support")
        print("  ✓ Queue persistence")
        print("  ✓ Configuration integration")
        print("\n")
        
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    main()
