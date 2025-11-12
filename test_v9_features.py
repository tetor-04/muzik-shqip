#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v9.0 - Advanced Filtering
Tests file size, pattern, regex, and metadata filtering
"""

import unittest
from unittest.mock import Mock
from mp3_crawler import FilterManager, load_config


class TestFilterManager(unittest.TestCase):
    """Test filter manager implementation."""
    
    def setUp(self):
        """Set up test configuration."""
        self.config = {
            'filters': {
                'enabled': True,
                'file_size': {'min_mb': 2, 'max_mb': 10},
                'filename_patterns': {
                    'include': ['*2016*', '*2017*'],
                    'exclude': ['*remix*', '*cover*']
                },
                'regex_patterns': {
                    'include': [],
                    'exclude': [r'(?i)instrumental', r'(?i)live']
                },
                'metadata_filters': {
                    'artists': ['Adelina', '2TON'],
                    'genres': ['Pop'],
                    'years': {'min': 2015, 'max': 2020}
                }
            }
        }
        self.filter_manager = FilterManager(self.config)
    
    def test_file_size_filtering(self):
        """Test file size filters."""
        print("\n=== Testing File Size Filtering ===")
        
        # Too small (1MB < 2MB min)
        passes, reason = self.filter_manager.check_file_size(1 * 1024 * 1024)
        self.assertFalse(passes)
        self.assertIn("too_small", reason)
        print(f"✓ File too small rejected: {reason}")
        
        # Within range (5MB)
        passes, reason = self.filter_manager.check_file_size(5 * 1024 * 1024)
        self.assertTrue(passes)
        self.assertIsNone(reason)
        print("✓ File within range accepted")
        
        # Too large (15MB > 10MB max)
        passes, reason = self.filter_manager.check_file_size(15 * 1024 * 1024)
        self.assertFalse(passes)
        self.assertIn("too_large", reason)
        print(f"✓ File too large rejected: {reason}")
    
    def test_filename_pattern_filtering(self):
        """Test filename pattern filters."""
        print("\n=== Testing Filename Pattern Filtering ===")
        
        # Excluded pattern
        passes, reason = self.filter_manager.check_filename_patterns("Song remix.mp3")
        self.assertFalse(passes)
        self.assertIn("excluded_pattern", reason)
        print(f"✓ Excluded pattern rejected: {reason}")
        
        # Not in include patterns
        passes, reason = self.filter_manager.check_filename_patterns("Song 2020.mp3")
        self.assertFalse(passes)
        self.assertIn("not_in_include_patterns", reason)
        print(f"✓ Not in include patterns rejected: {reason}")
        
        # Matches include pattern
        passes, reason = self.filter_manager.check_filename_patterns("Song 2016.mp3")
        self.assertTrue(passes)
        self.assertIsNone(reason)
        print("✓ Matching include pattern accepted")
    
    def test_regex_filtering(self):
        """Test regex filters."""
        print("\n=== Testing Regex Filtering ===")
        
        # Excluded regex (case insensitive)
        passes, reason = self.filter_manager.check_regex_patterns("Song INSTRUMENTAL.mp3")
        self.assertFalse(passes)
        self.assertIn("excluded_regex", reason)
        print(f"✓ Excluded regex rejected: {reason}")
        
        # Excluded regex (live)
        passes, reason = self.filter_manager.check_regex_patterns("Concert Live 2016.mp3")
        self.assertFalse(passes)
        self.assertIn("excluded_regex", reason)
        print(f"✓ Excluded regex (live) rejected: {reason}")
        
        # No exclude match
        passes, reason = self.filter_manager.check_regex_patterns("Normal Song 2016.mp3")
        self.assertTrue(passes)
        self.assertIsNone(reason)
        print("✓ Normal filename accepted")
    
    def test_metadata_filtering(self):
        """Test metadata filters."""
        print("\n=== Testing Metadata Filtering ===")
        
        # Artist not in filter
        metadata = {'artist': 'Unknown Artist', 'year': '2016', 'genre': 'Pop'}
        passes, reason = self.filter_manager.check_metadata(metadata)
        self.assertFalse(passes)
        self.assertEqual(reason, "artist_not_in_filter")
        print(f"✓ Artist not in filter rejected: {reason}")
        
        # Genre not in filter
        metadata = {'artist': 'Adelina', 'year': '2016', 'genre': 'Rock'}
        passes, reason = self.filter_manager.check_metadata(metadata)
        self.assertFalse(passes)
        self.assertEqual(reason, "genre_not_in_filter")
        print(f"✓ Genre not in filter rejected: {reason}")
        
        # Year too old
        metadata = {'artist': 'Adelina', 'year': '2010', 'genre': 'Pop'}
        passes, reason = self.filter_manager.check_metadata(metadata)
        self.assertFalse(passes)
        self.assertIn("year_too_old", reason)
        print(f"✓ Year too old rejected: {reason}")
        
        # Year too new
        metadata = {'artist': '2TON', 'year': '2025', 'genre': 'Pop'}
        passes, reason = self.filter_manager.check_metadata(metadata)
        self.assertFalse(passes)
        self.assertIn("year_too_new", reason)
        print(f"✓ Year too new rejected: {reason}")
        
        # All filters pass
        metadata = {'artist': 'Adelina', 'year': '2016', 'genre': 'Pop'}
        passes, reason = self.filter_manager.check_metadata(metadata)
        self.assertTrue(passes)
        self.assertIsNone(reason)
        print("✓ Valid metadata accepted")
    
    def test_combined_filtering(self):
        """Test combined filtering logic."""
        print("\n=== Testing Combined Filtering ===")
        
        # File passes all filters
        filename = "Adelina - Song 2016.mp3"
        size = 5 * 1024 * 1024  # 5MB
        metadata = {'artist': 'Adelina', 'year': '2016', 'genre': 'Pop'}
        
        should_download, reason = self.filter_manager.should_download(
            filename, size, metadata
        )
        
        self.assertTrue(should_download)
        self.assertIsNone(reason)
        print("✓ File passing all filters accepted")
        
        # File fails size filter
        filename = "Adelina - Song 2016.mp3"
        size = 1 * 1024 * 1024  # 1MB (too small)
        
        should_download, reason = self.filter_manager.should_download(
            filename, size
        )
        
        self.assertFalse(should_download)
        self.assertIn("too_small", reason)
        print(f"✓ File failing size filter rejected: {reason}")
        
        # File fails pattern filter
        filename = "Song remix 2016.mp3"
        size = 5 * 1024 * 1024
        
        should_download, reason = self.filter_manager.should_download(
            filename, size
        )
        
        self.assertFalse(should_download)
        self.assertIn("excluded_pattern", reason)
        print(f"✓ File failing pattern filter rejected: {reason}")
    
    def test_statistics_tracking(self):
        """Test statistics are tracked correctly."""
        print("\n=== Testing Statistics Tracking ===")
        
        # Create new filter manager for clean stats
        filter_manager = FilterManager(self.config)
        
        # Pass some files
        filter_manager.should_download("Song 2016.mp3", 5 * 1024 * 1024)
        filter_manager.should_download("Track 2017.mp3", 6 * 1024 * 1024)
        
        # Filter some files
        filter_manager.should_download("Song remix 2016.mp3", 5 * 1024 * 1024)  # excluded pattern
        filter_manager.should_download("Track 2016.mp3", 1 * 1024 * 1024)  # too small
        
        stats = filter_manager.get_stats()
        
        print(f"  Total checked: {stats['total_checked']}")
        print(f"  Passed: {stats['passed']}")
        print(f"  Filtered: {stats['filtered']}")
        print(f"  By reason: {stats['filtered_by_reason']}")
        
        self.assertEqual(stats['total_checked'], 4)
        self.assertEqual(stats['passed'], 2)
        self.assertEqual(stats['filtered'], 2)
        self.assertGreater(len(stats['filtered_by_reason']), 0)
        print("✓ Statistics tracked correctly")
    
    def test_disabled_filtering(self):
        """Test that disabled filtering passes all files."""
        print("\n=== Testing Disabled Filtering ===")
        
        config = {'filters': {'enabled': False}}
        filter_manager = FilterManager(config)
        
        # Everything should pass
        should_download, reason = filter_manager.should_download(
            "any_file.mp3", 1, {'artist': 'anyone'}
        )
        
        self.assertTrue(should_download)
        self.assertIsNone(reason)
        print("✓ Disabled filtering passes all files")
    
    def test_active_filters_display(self):
        """Test active filters display."""
        print("\n=== Testing Active Filters Display ===")
        
        active = self.filter_manager.get_active_filters()
        
        print("  Active filters:")
        for f in active:
            print(f"    • {f}")
        
        self.assertGreater(len(active), 0)
        self.assertIn("Min size: 2MB", active)
        self.assertIn("Max size: 10MB", active)
        print("✓ Active filters displayed correctly")


def run_tests():
    """Run all tests and print results."""
    print("=" * 70)
    print("MP3 Crawler v9.0 - Advanced Filtering Test Suite")
    print("=" * 70)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestFilterManager)
    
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
        print("\n✅ All tests passed! Advanced filtering is working correctly.")
    else:
        print("\n❌ Some tests failed. Please review the output above.")
    
    print("=" * 70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_tests()
    exit(0 if success else 1)
