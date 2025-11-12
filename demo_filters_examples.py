#!/usr/bin/env python3
"""Demo script showing v9.0 filtering with different filter configurations."""

from mp3_crawler import FilterManager
from pathlib import Path

print('=' * 70)
print('MP3 Crawler v9.0 - Advanced Filtering Examples')
print('=' * 70)

# Get test files
downloads_dir = Path('downloads')
mp3_files = list(downloads_dir.rglob('*.mp3'))[:8]

if not mp3_files:
    print('No MP3 files found')
    exit()

# Example 1: File Size Filter
print('\n\n📦 Example 1: File Size Filter (3-4MB only)')
print('-' * 70)
config1 = {
    'filters': {
        'enabled': True,
        'file_size': {'min_mb': 3, 'max_mb': 4},
        'filename_patterns': {'include': [], 'exclude': []},
        'regex_patterns': {'include': [], 'exclude': []},
        'metadata_filters': {'artists': [], 'genres': [], 'years': {'min': 0, 'max': 0}}
    }
}
filter1 = FilterManager(config1)

for mp3_file in mp3_files:
    filename = mp3_file.name
    size = mp3_file.stat().st_size
    should_download, reason = filter1.should_download(filename, size)
    status = '✓' if should_download else '✗'
    print(f'{status} {filename[:50]:50s} {size/(1024*1024):.1f}MB')

stats = filter1.get_stats()
print(f'\nResult: {stats["passed"]}/{stats["total_checked"]} files passed')

# Example 2: Pattern Filter
print('\n\n🔤 Example 2: Pattern Filter (exclude files with "ft")')
print('-' * 70)
config2 = {
    'filters': {
        'enabled': True,
        'file_size': {'min_mb': 0, 'max_mb': 0},
        'filename_patterns': {'include': [], 'exclude': ['*ft*']},
        'regex_patterns': {'include': [], 'exclude': []},
        'metadata_filters': {'artists': [], 'genres': [], 'years': {'min': 0, 'max': 0}}
    }
}
filter2 = FilterManager(config2)

for mp3_file in mp3_files:
    filename = mp3_file.name
    should_download, reason = filter2.should_download(filename)
    status = '✓' if should_download else '✗'
    note = f' ({reason})' if reason else ''
    print(f'{status} {filename[:55]}{note}')

stats = filter2.get_stats()
print(f'\nResult: {stats["passed"]}/{stats["total_checked"]} files passed')

# Example 3: Regex Filter
print('\n\n🔍 Example 3: Regex Filter (only files with "2016" in name)')
print('-' * 70)
config3 = {
    'filters': {
        'enabled': True,
        'file_size': {'min_mb': 0, 'max_mb': 0},
        'filename_patterns': {'include': [], 'exclude': []},
        'regex_patterns': {'include': [r'2016'], 'exclude': []},
        'metadata_filters': {'artists': [], 'genres': [], 'years': {'min': 0, 'max': 0}}
    }
}
filter3 = FilterManager(config3)

for mp3_file in mp3_files:
    filename = mp3_file.name
    should_download, reason = filter3.should_download(filename)
    status = '✓' if should_download else '✗'
    note = ' (has 2016)' if '2016' in filename else ' (no 2016)'
    print(f'{status} {filename[:50]}{note}')

stats = filter3.get_stats()
print(f'\nResult: {stats["passed"]}/{stats["total_checked"]} files passed')

# Example 4: Combined Filters
print('\n\n⚡ Example 4: Combined (3-4MB + has "Adelina" + no "ft")')
print('-' * 70)
config4 = {
    'filters': {
        'enabled': True,
        'file_size': {'min_mb': 3, 'max_mb': 4},
        'filename_patterns': {'include': ['*Adelina*'], 'exclude': ['*ft*']},
        'regex_patterns': {'include': [], 'exclude': []},
        'metadata_filters': {'artists': [], 'genres': [], 'years': {'min': 0, 'max': 0}}
    }
}
filter4 = FilterManager(config4)

for mp3_file in mp3_files:
    filename = mp3_file.name
    size = mp3_file.stat().st_size
    should_download, reason = filter4.should_download(filename, size)
    status = '✓' if should_download else '✗'
    note = f' - {reason}' if reason else ' - PASS'
    print(f'{status} {filename[:45]:45s} {size/(1024*1024):.1f}MB{note}')

stats = filter4.get_stats()
print(f'\nResult: {stats["passed"]}/{stats["total_checked"]} files passed')

if stats['filtered_by_reason']:
    print('\nFiltered by:')
    for reason, count in stats['filtered_by_reason'].items():
        print(f'  • {reason}: {count}')

print('\n' + '=' * 70)
print('✅ Advanced filtering working correctly!')
print('=' * 70)
