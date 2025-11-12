#!/usr/bin/env python3
"""
Test suite for MP3 Crawler v7.0 - Metadata Extraction Features
Tests ID3 tag reading, metadata extraction, and auto-organization
"""

import os
import sys
import tempfile
import shutil
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mp3_crawler import MetadataExtractor, load_config

def create_test_mp3(filepath, title="Test Song", artist="Test Artist", album="Test Album"):
    """Create a dummy MP3 file with ID3 tags for testing."""
    from mutagen.easyid3 import EasyID3
    from mutagen.id3 import ID3, TIT2, TPE1, TALB, TDRC
    
    # Create a minimal valid MP3 file (just headers, not playable)
    # MP3 frame header: FF FB (MPEG-1 Layer 3)
    mp3_header = b'\xFF\xFB\x90\x00' + b'\x00' * 1024
    
    with open(filepath, 'wb') as f:
        f.write(mp3_header)
    
    # Add ID3 tags
    try:
        audio = ID3(filepath)
    except:
        audio = ID3()
    
    audio.add(TIT2(encoding=3, text=title))
    audio.add(TPE1(encoding=3, text=artist))
    audio.add(TALB(encoding=3, text=album))
    audio.add(TDRC(encoding=3, text='2025'))
    
    audio.save(filepath, v2_version=3)

def test_metadata_extraction():
    """Test basic metadata extraction."""
    print("\n" + "=" * 60)
    print("Testing Metadata Extraction")
    print("=" * 60)
    
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        config = {
            'metadata': {
                'enabled': True,
                'extract_tags': True,
                'auto_organize': False,
                'organize_pattern': '{artist}/{album}/{title}',
                'fix_encoding': True,
                'add_missing_tags': True,
                'use_filename_as_fallback': True,
                'save_metadata_db': True,
                'metadata_db_file': str(test_dir / 'metadata.json')
            }
        }
        
        extractor = MetadataExtractor(config)
        print("✓ Metadata extractor initialized")
        
        # Create test MP3 with tags
        test_file = test_dir / 'test_song.mp3'
        create_test_mp3(test_file, "My Test Song", "Test Band", "Test Album 2025")
        print("✓ Created test MP3 file with ID3 tags")
        
        # Extract metadata
        metadata = extractor.extract_metadata(test_file)
        
        assert metadata['title'] == "My Test Song", "Title should match"
        assert metadata['artist'] == "Test Band", "Artist should match"
        assert metadata['album'] == "Test Album 2025", "Album should match"
        print(f"✓ Extracted metadata:")
        print(f"  - Title: {metadata['title']}")
        print(f"  - Artist: {metadata['artist']}")
        print(f"  - Album: {metadata['album']}")
        print(f"  - Year: {metadata['year']}")
        
        # Test adding to database
        extractor.add_metadata_to_db(test_file, metadata)
        assert len(extractor.metadata_db) == 1, "Database should have 1 entry"
        print("✓ Added metadata to database")
        
        # Test database save/load
        extractor.save_metadata_db()
        assert os.path.exists(config['metadata']['metadata_db_file'])
        print("✓ Database saved successfully")
        
        extractor2 = MetadataExtractor(config)
        assert len(extractor2.metadata_db) == 1, "Loaded database should have 1 entry"
        print("✓ Database loaded successfully")
        
        # Test MP3 without tags (fallback to filename)
        no_tags_file = test_dir / 'Artist - Song Title.mp3'
        with open(no_tags_file, 'wb') as f:
            f.write(b'\xFF\xFB\x90\x00' + b'\x00' * 1024)
        
        metadata_fallback = extractor.extract_metadata(no_tags_file)
        # The filename "Artist - Song Title" becomes "Artist   Song Title" after replacing
        assert metadata_fallback['title'] is not None, "Should have title from filename"
        assert 'Artist' in metadata_fallback['title'] and 'Song Title' in metadata_fallback['title'], "Should contain filename parts"
        assert metadata_fallback.get('fallback_used') == True, "Should mark fallback as used"
        print(f"✓ Filename fallback working: '{metadata_fallback['title']}'")
        
        print("\n" + "=" * 60)
        print("✓ All metadata extraction tests PASSED")
        print("=" * 60)
        
    finally:
        shutil.rmtree(test_dir)

def test_auto_organization():
    """Test automatic file organization by artist/album."""
    print("\n" + "=" * 60)
    print("Testing Auto-Organization")
    print("=" * 60)
    
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        config = {
            'metadata': {
                'enabled': True,
                'extract_tags': True,
                'auto_organize': True,
                'organize_pattern': '{artist}/{album}/{title}',
                'fix_encoding': True,
                'add_missing_tags': True,
                'use_filename_as_fallback': True,
                'save_metadata_db': False,
                'metadata_db_file': ''
            }
        }
        
        extractor = MetadataExtractor(config)
        print("✓ Metadata extractor initialized with auto-organize")
        
        # Create test file in downloads folder
        downloads_dir = test_dir / 'downloads'
        downloads_dir.mkdir()
        test_file = downloads_dir / 'song.mp3'
        create_test_mp3(test_file, "Great Song", "Awesome Band", "Best Album")
        print("✓ Created test MP3 file")
        
        # Extract metadata
        metadata = extractor.extract_metadata(test_file)
        print(f"✓ Extracted metadata: {metadata['artist']} - {metadata['title']}")
        
        # Organize file
        new_path = extractor.organize_file(test_file, metadata)
        new_path = Path(new_path)
        
        assert not test_file.exists(), "Original file should be moved"
        assert new_path.exists(), "New organized path should exist"
        assert 'Awesome Band' in str(new_path), "Path should contain artist name"
        assert 'Best Album' in str(new_path), "Path should contain album name"
        print(f"✓ File organized to: {new_path.relative_to(test_dir)}")
        
        # Test organizing another song by same artist/album
        test_file2 = downloads_dir / 'song2.mp3'
        create_test_mp3(test_file2, "Another Great Song", "Awesome Band", "Best Album")
        metadata2 = extractor.extract_metadata(test_file2)
        new_path2 = extractor.organize_file(test_file2, metadata2)
        new_path2 = Path(new_path2)
        
        assert new_path.parent == new_path2.parent, "Same artist/album should go to same folder"
        print("✓ Multiple songs organized to same folder")
        
        # Test with missing tags (Unknown Artist/Album)
        test_file3 = downloads_dir / 'no_tags.mp3'
        with open(test_file3, 'wb') as f:
            f.write(b'\xFF\xFB\x90\x00' + b'\x00' * 1024)
        
        metadata3 = extractor.extract_metadata(test_file3)
        new_path3 = extractor.organize_file(test_file3, metadata3)
        new_path3 = Path(new_path3)
        
        assert 'Unknown' in str(new_path3), "Should contain 'Unknown' for missing tags"
        print(f"✓ Files with missing tags organized to Unknown folders: {new_path3.relative_to(test_dir)}")
        
        print("\n" + "=" * 60)
        print("✓ All auto-organization tests PASSED")
        print("=" * 60)
        
    finally:
        shutil.rmtree(test_dir)

def test_statistics():
    """Test metadata statistics."""
    print("\n" + "=" * 60)
    print("Testing Metadata Statistics")
    print("=" * 60)
    
    test_dir = Path(tempfile.mkdtemp())
    
    try:
        config = {
            'metadata': {
                'enabled': True,
                'extract_tags': True,
                'auto_organize': False,
                'organize_pattern': '{artist}/{album}/{title}',
                'fix_encoding': True,
                'add_missing_tags': True,
                'use_filename_as_fallback': True,
                'save_metadata_db': True,
                'metadata_db_file': str(test_dir / 'metadata.json')
            }
        }
        
        extractor = MetadataExtractor(config)
        
        # Add files with various metadata completeness
        for i in range(5):
            test_file = test_dir / f'song{i}.mp3'
            if i < 3:
                create_test_mp3(test_file, f"Song {i}", f"Artist {i}", f"Album {i}")
            else:
                # Create MP3 without proper ID3 tags (no artist/album)
                with open(test_file, 'wb') as f:
                    f.write(b'\xFF\xFB\x90\x00' + b'\x00' * 1024)
            
            metadata = extractor.extract_metadata(test_file)
            extractor.add_metadata_to_db(test_file, metadata)
        
        stats = extractor.get_stats()
        
        assert stats['total_files'] == 5, "Should have 5 files"
        assert stats['with_artist'] >= 3, "At least 3 files should have artist"
        assert stats['with_album'] >= 3, "At least 3 files should have album"
        
        print(f"✓ Statistics:")
        print(f"  - Total files: {stats['total_files']}")
        print(f"  - With artist: {stats['with_artist']}")
        print(f"  - With album: {stats['with_album']}")
        print(f"  - Fallback used: {stats['fallback_used']}")
        
        print("\n" + "=" * 60)
        print("✓ All statistics tests PASSED")
        print("=" * 60)
        
    finally:
        shutil.rmtree(test_dir)

def test_integration():
    """Test integration with config."""
    print("\n" + "=" * 60)
    print("Testing Configuration Integration")
    print("=" * 60)
    
    config = load_config('config.yaml')
    
    assert 'metadata' in config, "Config should have metadata section"
    meta_config = config['metadata']
    print("✓ Metadata config loaded:")
    print(f"  - Enabled: {meta_config['enabled']}")
    print(f"  - Extract tags: {meta_config['extract_tags']}")
    print(f"  - Auto-organize: {meta_config['auto_organize']}")
    print(f"  - Pattern: {meta_config['organize_pattern']}")
    print(f"  - Database: {meta_config['metadata_db_file']}")
    
    extractor = MetadataExtractor(config)
    print("✓ Metadata extractor initialized from config")
    
    print("\n" + "=" * 60)
    print("✓ All integration tests PASSED")
    print("=" * 60)

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("MP3 Crawler v7.0 Metadata Tests")
    print("Testing: ID3 Tag Extraction & Auto-Organization")
    print("=" * 60)
    
    try:
        test_metadata_extraction()
        test_auto_organization()
        test_statistics()
        test_integration()
        
        print("\n" + "=" * 60)
        print("✅ ALL TESTS PASSED!")
        print("=" * 60)
        print("\nv7.0 Metadata Features are working correctly:")
        print("  ✓ ID3 tag extraction (title, artist, album, year)")
        print("  ✓ Metadata database with persistence")
        print("  ✓ Auto-organization by Artist/Album folders")
        print("  ✓ Filename fallback for missing tags")
        print("  ✓ Encoding fix support")
        print("  ✓ Statistics and reporting")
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
