#!/usr/bin/env python3
"""Demo script for v9.0 advanced filtering."""

from mp3_crawler import FilterManager, load_config
from pathlib import Path

print('=' * 70)
print('MP3 Crawler v9.0 - Advanced Filtering Demo')
print('=' * 70)

# Load config and create filter manager
config = load_config()
filter_manager = FilterManager(config)

# Show active filters
print('\n📋 Active Filters:')
active = filter_manager.get_active_filters()
for f in active:
    print(f'  {f}')

# Test with actual files
print('\n\n🔍 Testing Filters on Existing Files:')
print('-' * 70)

downloads_dir = Path('downloads')
mp3_files = list(downloads_dir.rglob('*.mp3'))[:10]

if mp3_files:
    for i, mp3_file in enumerate(mp3_files, 1):
        filename = mp3_file.name
        size = mp3_file.stat().st_size
        
        # Check if file would be downloaded
        should_download, reason = filter_manager.should_download(filename, size)
        
        status = '✓ PASS' if should_download else '✗ FILTERED'
        print(f'\n{i}. {filename}')
        print(f'   Size: {size / (1024*1024):.1f}MB')
        print(f'   Status: {status}')
        if reason:
            print(f'   Reason: {reason}')
    
    # Show statistics
    print('\n' + '=' * 70)
    print('Filter Statistics:')
    stats = filter_manager.get_stats()
    print(f'  Total checked: {stats["total_checked"]}')
    print(f'  ✓ Passed: {stats["passed"]}')
    print(f'  ✗ Filtered: {stats["filtered"]}')
    
    if stats['filtered_by_reason']:
        print('\n  Filtered by reason:')
        for reason, count in stats['filtered_by_reason'].items():
            print(f'    • {reason}: {count}')
    
    print('=' * 70)
else:
    print('No MP3 files found in downloads directory')
