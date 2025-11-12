#!/usr/bin/env python3
"""
Test script for new features: configuration, rate limiting, and bandwidth throttling
"""

import time
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mp3_crawler import load_config, RateLimiter, BandwidthThrottler

def test_config_loading():
    """Test configuration loading."""
    print("Testing Configuration Loading...")
    print("-" * 50)
    
    config = load_config('config.yaml')
    
    print(f"✓ Base URL: {config['base_url']}")
    print(f"✓ Download dir: {config['download_dir']}")
    print(f"✓ Max workers (fast): {config['workers']['fast']}")
    print(f"✓ Retry attempts: {config['retry']['max_attempts']}")
    print(f"✓ Rate limit enabled: {config['rate_limit']['enabled']}")
    print(f"✓ Requests/second: {config['rate_limit']['requests_per_second']}")
    print(f"✓ Bandwidth limit: {config['bandwidth']['max_speed_mbps']} Mbps")
    print()

def test_rate_limiter():
    """Test rate limiting."""
    print("Testing Rate Limiter...")
    print("-" * 50)
    
    # Test with 5 requests per second
    limiter = RateLimiter(requests_per_second=5, enabled=True)
    
    print("Making 10 requests with 5 req/sec limit...")
    start = time.time()
    
    for i in range(10):
        limiter.acquire()
        elapsed = time.time() - start
        print(f"  Request {i+1} at {elapsed:.2f}s")
    
    total_time = time.time() - start
    print(f"✓ Total time: {total_time:.2f}s (expected ~2s for 10 requests at 5/sec)")
    print()

def test_bandwidth_throttler():
    """Test bandwidth throttling."""
    print("Testing Bandwidth Throttler...")
    print("-" * 50)
    
    # Test with 1 Mbps limit (1,048,576 bits/sec = 131,072 bytes/sec)
    throttler = BandwidthThrottler(max_speed_mbps=1)
    
    print("Downloading simulated 256 KB with 1 Mbps limit...")
    start = time.time()
    
    chunk_size = 8192  # 8 KB chunks
    total_bytes = 256 * 1024  # 256 KB
    chunks = total_bytes // chunk_size
    
    for i in range(chunks):
        throttler.consume(chunk_size)
        if (i + 1) % 8 == 0:  # Every 64 KB
            elapsed = time.time() - start
            downloaded = (i + 1) * chunk_size / 1024
            print(f"  Downloaded {downloaded:.0f} KB in {elapsed:.2f}s")
    
    total_time = time.time() - start
    expected_time = total_bytes / (1024 * 1024 / 8)  # bytes / (Mbps to bytes/sec)
    print(f"✓ Total time: {total_time:.2f}s (expected ~{expected_time:.2f}s)")
    print()

def test_unlimited_throttler():
    """Test unlimited bandwidth (no throttling)."""
    print("Testing Unlimited Bandwidth...")
    print("-" * 50)
    
    throttler = BandwidthThrottler(max_speed_mbps=0)
    
    print("Simulating download with unlimited bandwidth...")
    start = time.time()
    
    chunk_size = 8192
    for i in range(32):  # 256 KB
        throttler.consume(chunk_size)
    
    total_time = time.time() - start
    print(f"✓ Total time: {total_time:.4f}s (should be nearly instant)")
    print()

if __name__ == '__main__':
    print()
    print("=" * 50)
    print("MP3 Crawler - Feature Tests")
    print("=" * 50)
    print()
    
    test_config_loading()
    test_rate_limiter()
    test_bandwidth_throttler()
    test_unlimited_throttler()
    
    print("=" * 50)
    print("All tests completed successfully! ✓")
    print("=" * 50)
