#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v8.0 - Smart Retry Logic
Tests exponential backoff, error classification, and retry strategies
"""

import unittest
import time
import requests
from unittest.mock import Mock, patch, MagicMock
from mp3_crawler import RetryStrategy, load_config
import random


class TestRetryStrategy(unittest.TestCase):
    """Test retry strategy implementation."""
    
    def setUp(self):
        """Set up test configuration."""
        self.config = {
            'retry': {
                'max_attempts': 3,
                'base_delay': 1.0,
                'max_delay': 60.0,
                'exponential_base': 2,
                'jitter': False,  # Disable jitter for predictable tests
                'retry_on_errors': ['timeout', 'connection', 'rate_limit', 'server_error'],
                'strategy': {
                    'timeout': {'max_attempts': 5, 'base_delay': 2.0},
                    'connection': {'max_attempts': 5, 'base_delay': 1.0},
                    'rate_limit': {'max_attempts': 3, 'base_delay': 10.0},
                    'server_error': {'max_attempts': 3, 'base_delay': 5.0},
                    'not_found': {'max_attempts': 1, 'base_delay': 0}
                }
            }
        }
        self.retry_strategy = RetryStrategy(self.config)
    
    def test_error_classification(self):
        """Test error type classification."""
        print("\n=== Testing Error Classification ===")
        
        # Test timeout errors
        timeout_err = requests.exceptions.Timeout("Connection timed out")
        self.assertEqual(self.retry_strategy.classify_error(timeout_err), 'timeout')
        print("✓ Timeout error classified correctly")
        
        # Test connection errors
        connection_err = requests.exceptions.ConnectionError("Connection refused")
        self.assertEqual(self.retry_strategy.classify_error(connection_err), 'connection')
        print("✓ Connection error classified correctly")
        
        # Test HTTP errors
        response_404 = Mock()
        response_404.status_code = 404
        not_found_err = requests.exceptions.HTTPError()
        not_found_err.response = response_404
        self.assertEqual(self.retry_strategy.classify_error(not_found_err), 'not_found')
        print("✓ 404 error classified correctly")
        
        response_429 = Mock()
        response_429.status_code = 429
        rate_limit_err = requests.exceptions.HTTPError()
        rate_limit_err.response = response_429
        self.assertEqual(self.retry_strategy.classify_error(rate_limit_err), 'rate_limit')
        print("✓ 429 rate limit error classified correctly")
        
        response_500 = Mock()
        response_500.status_code = 500
        server_err = requests.exceptions.HTTPError()
        server_err.response = response_500
        self.assertEqual(self.retry_strategy.classify_error(server_err), 'server_error')
        print("✓ 500 server error classified correctly")
    
    def test_should_retry(self):
        """Test retry decision logic."""
        print("\n=== Testing Retry Decision Logic ===")
        
        # Should retry timeout errors up to 5 times
        self.assertTrue(self.retry_strategy.should_retry('timeout', 0))
        self.assertTrue(self.retry_strategy.should_retry('timeout', 4))
        self.assertFalse(self.retry_strategy.should_retry('timeout', 5))
        print("✓ Timeout retry limits work correctly")
        
        # Should not retry 404 errors (max_attempts=1 means no retries)
        self.assertFalse(self.retry_strategy.should_retry('not_found', 0))
        self.assertFalse(self.retry_strategy.should_retry('not_found', 1))
        print("✓ 404 errors not retried (max_attempts=1)")
        
        # Should not retry unknown errors (not in retry list)
        self.assertFalse(self.retry_strategy.should_retry('unknown', 0))
        print("✓ Unknown errors not retried")
    
    def test_exponential_backoff(self):
        """Test exponential backoff calculation."""
        print("\n=== Testing Exponential Backoff ===")
        
        # Test timeout strategy (base_delay=2.0, exponential_base=2)
        delay_0 = self.retry_strategy.calculate_delay('timeout', 0)
        delay_1 = self.retry_strategy.calculate_delay('timeout', 1)
        delay_2 = self.retry_strategy.calculate_delay('timeout', 2)
        
        self.assertEqual(delay_0, 2.0)   # 2.0 * 2^0 = 2.0
        self.assertEqual(delay_1, 4.0)   # 2.0 * 2^1 = 4.0
        self.assertEqual(delay_2, 8.0)   # 2.0 * 2^2 = 8.0
        print(f"✓ Exponential backoff: {delay_0}s -> {delay_1}s -> {delay_2}s")
        
        # Test max delay cap
        delay_10 = self.retry_strategy.calculate_delay('timeout', 10)
        self.assertEqual(delay_10, 60.0)  # Capped at max_delay
        print(f"✓ Max delay cap works: {delay_10}s (capped at 60s)")
        
        # Test rate limit strategy (base_delay=10.0)
        rate_limit_delay = self.retry_strategy.calculate_delay('rate_limit', 0)
        self.assertEqual(rate_limit_delay, 10.0)
        print(f"✓ Rate limit base delay: {rate_limit_delay}s")
    
    def test_jitter(self):
        """Test jitter adds randomness to delays."""
        print("\n=== Testing Jitter ===")
        
        # Enable jitter
        config_with_jitter = self.config.copy()
        config_with_jitter['retry']['jitter'] = True
        retry_with_jitter = RetryStrategy(config_with_jitter)
        
        # Calculate multiple delays and check they're different
        delays = [retry_with_jitter.calculate_delay('timeout', 0) for _ in range(5)]
        
        # All delays should be different (with high probability)
        self.assertTrue(len(set(delays)) > 1, "Jitter should produce different delays")
        
        # All delays should be between 50% and 150% of base delay
        base_delay = 2.0
        for delay in delays:
            self.assertGreaterEqual(delay, base_delay * 0.5)
            self.assertLessEqual(delay, base_delay * 1.5)
        
        print(f"✓ Jitter produces varied delays: {[f'{d:.2f}s' for d in delays]}")
    
    def test_successful_execution(self):
        """Test successful execution without retries."""
        print("\n=== Testing Successful Execution ===")
        
        call_count = 0
        
        def successful_func():
            nonlocal call_count
            call_count += 1
            return "success"
        
        result = self.retry_strategy.execute_with_retry(successful_func)
        
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 1, "Should only call once on success")
        print("✓ Successful execution without retries")
    
    def test_retry_with_eventual_success(self):
        """Test retry logic with eventual success."""
        print("\n=== Testing Retry with Eventual Success ===")
        
        call_count = 0
        
        def flaky_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise requests.exceptions.Timeout("Timeout")
            return "success"
        
        start_time = time.time()
        result = self.retry_strategy.execute_with_retry(flaky_func)
        elapsed = time.time() - start_time
        
        self.assertEqual(result, "success")
        self.assertEqual(call_count, 3, "Should retry until success")
        
        # Check that delays were applied (should be at least 2 + 4 = 6 seconds for timeout)
        # We use a lower bound because of timing precision
        self.assertGreater(elapsed, 5.0, "Should have applied retry delays")
        
        print(f"✓ Retry succeeded after {call_count} attempts in {elapsed:.1f}s")
        
        # Check statistics
        stats = self.retry_strategy.get_stats()
        self.assertEqual(stats['successful_retries'], 1)
        self.assertEqual(stats['total_retries'], 2)  # 2 failures before success
        print(f"✓ Statistics: {stats}")
    
    def test_retry_exhaustion(self):
        """Test retry exhaustion and failure."""
        print("\n=== Testing Retry Exhaustion ===")
        
        call_count = 0
        
        def always_fail():
            nonlocal call_count
            call_count += 1
            raise requests.exceptions.Timeout("Always timeout")
        
        with self.assertRaises(requests.exceptions.Timeout):
            self.retry_strategy.execute_with_retry(always_fail)
        
        # Should retry 5 times for timeout (max_attempts=5)
        self.assertEqual(call_count, 6, "Should try initial + 5 retries")
        print(f"✓ Exhausted retries after {call_count} attempts")
        
        # Check statistics
        stats = self.retry_strategy.get_stats()
        self.assertEqual(stats['failed_after_retries'], 1)
        print(f"✓ Statistics: {stats}")
    
    def test_no_retry_for_not_found(self):
        """Test that 404 errors are not retried."""
        print("\n=== Testing No Retry for 404 ===")
        
        call_count = 0
        
        def not_found_func():
            nonlocal call_count
            call_count += 1
            response = Mock()
            response.status_code = 404
            err = requests.exceptions.HTTPError()
            err.response = response
            raise err
        
        with self.assertRaises(requests.exceptions.HTTPError):
            self.retry_strategy.execute_with_retry(not_found_func)
        
        # Should only try once (max_attempts=1 for not_found means no retries)
        self.assertEqual(call_count, 1, "Should only try once for 404 (no retries)")
        print(f"✓ 404 error only attempted {call_count} time (no retries)")
    
    def test_statistics_tracking(self):
        """Test statistics are tracked correctly."""
        print("\n=== Testing Statistics Tracking ===")
        
        # Create new strategy for clean stats
        strategy = RetryStrategy(self.config)
        
        # Successful without retry
        strategy.execute_with_retry(lambda: "success")
        
        # Successful after retry
        attempt = 0
        def succeed_on_second():
            nonlocal attempt
            attempt += 1
            if attempt == 1:
                raise requests.exceptions.ConnectionError("Fail once")
            return "success"
        strategy.execute_with_retry(succeed_on_second)
        
        # Failed after retries
        try:
            strategy.execute_with_retry(
                lambda: (_ for _ in ()).throw(requests.exceptions.Timeout("Always fail"))
            )
        except:
            pass
        
        stats = strategy.get_stats()
        print(f"  Total retries: {stats['total_retries']}")
        print(f"  Successful retries: {stats['successful_retries']}")
        print(f"  Failed after retries: {stats['failed_after_retries']}")
        print(f"  By type: {stats['retries_by_type']}")
        
        self.assertGreater(stats['total_retries'], 0)
        self.assertGreater(stats['successful_retries'], 0)
        self.assertGreater(stats['failed_after_retries'], 0)
        print("✓ Statistics tracked correctly")


def run_tests():
    """Run all tests and print results."""
    print("=" * 70)
    print("MP3 Crawler v8.0 - Smart Retry Logic Test Suite")
    print("=" * 70)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(TestRetryStrategy)
    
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
        print("\n✅ All tests passed! Smart retry logic is working correctly.")
    else:
        print("\n❌ Some tests failed. Please review the output above.")
    
    print("=" * 70)
    
    return result.wasSuccessful()


if __name__ == '__main__':
    success = run_tests()
    exit(0 if success else 1)
