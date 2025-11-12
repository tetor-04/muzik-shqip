#!/usr/bin/env python3
"""
MP3 Crawler v12.0 - Web Interface
Flask-based web UI with REST API and WebSocket support for real-time updates.
"""

import os
import json
import time
import threading
from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, jsonify, request, send_from_directory
from flask_cors import CORS
from flask_socketio import SocketIO, emit
import logging

# Import crawler components
from mp3_crawler import MP3Crawler, load_config

app = Flask(__name__)
app.config['SECRET_KEY'] = 'mp3-crawler-secret-key-change-in-production'
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# Global crawler instance
crawler = None
crawler_thread = None
crawler_lock = threading.Lock()

# Background thread for status updates
status_thread = None
stop_status_thread = False


def broadcast_status():
    """Background thread to broadcast crawler status to all connected clients."""
    global stop_status_thread
    
    while not stop_status_thread:
        if crawler and crawler_thread and crawler_thread.is_alive():
            try:
                status = get_crawler_status()
                socketio.emit('status_update', status, namespace='/')
            except Exception as e:
                logging.error(f"Error broadcasting status: {e}")
        
        time.sleep(2)  # Update every 2 seconds


def get_crawler_status():
    """Get current crawler status."""
    if not crawler:
        return {
            'state': 'stopped',
            'message': 'Crawler not initialized'
        }
    
    # Get statistics
    stats = {
        'downloaded': crawler.stats.get('downloaded', 0),
        'skipped': crawler.stats.get('skipped', 0),
        'failed': crawler.stats.get('failed', 0),
        'duplicates': crawler.stats.get('duplicates', 0)
    }
    
    # Get progress tracking stats
    progress_stats = {}
    if hasattr(crawler, 'progress_tracker') and crawler.progress_tracker.enabled:
        progress_stats = crawler.progress_tracker.get_statistics()
    
    # Get database stats
    db_stats = {}
    if hasattr(crawler, 'db_manager') and crawler.db_manager.enabled:
        db_stats = crawler.db_manager.get_download_stats()
    
    # Check if crawler is running
    is_running = crawler_thread is not None and crawler_thread.is_alive()
    
    return {
        'state': 'running' if is_running else 'stopped',
        'is_running': is_running,
        'stats': stats,
        'progress': progress_stats,
        'database': db_stats,
        'base_url': crawler.base_url,
        'download_dir': str(crawler.download_dir),
        'max_workers': crawler.max_workers
    }


# REST API Endpoints

@app.route('/')
def index():
    """Serve the main web interface."""
    return render_template('index.html')


@app.route('/api/status')
def api_status():
    """Get current crawler status."""
    return jsonify(get_crawler_status())


@app.route('/api/start', methods=['POST'])
def api_start():
    """Start the crawler."""
    global crawler, crawler_thread, status_thread, stop_status_thread
    
    with crawler_lock:
        if crawler_thread and crawler_thread.is_alive():
            return jsonify({
                'success': False,
                'message': 'Crawler is already running'
            }), 400
        
        try:
            # Get parameters from request
            data = request.get_json() or {}
            url = data.get('url')
            download_dir = data.get('download_dir')
            max_workers = data.get('max_workers', 5)
            
            # Load config
            config = load_config()
            
            # Override with provided parameters
            if url:
                config['base_url'] = url
            if download_dir:
                config['download_dir'] = download_dir
            config['parallel_downloads'] = max_workers
            
            # Initialize crawler
            crawler = MP3Crawler(
                config['base_url'],
                config['download_dir'],
                max_depth=config.get('max_depth', 10),
                max_workers=max_workers,
                rate_limit=config.get('rate_limit', 1),
                config=config
            )
            
            # Start crawler in background thread
            crawler_thread = threading.Thread(target=crawler.start, daemon=True)
            crawler_thread.start()
            
            # Start status broadcast thread if not already running
            if not status_thread or not status_thread.is_alive():
                stop_status_thread = False
                status_thread = threading.Thread(target=broadcast_status, daemon=True)
                status_thread.start()
            
            return jsonify({
                'success': True,
                'message': 'Crawler started successfully'
            })
            
        except Exception as e:
            logging.error(f"Failed to start crawler: {e}")
            return jsonify({
                'success': False,
                'message': f'Failed to start crawler: {str(e)}'
            }), 500


@app.route('/api/stop', methods=['POST'])
def api_stop():
    """Stop the crawler."""
    global crawler, stop_status_thread
    
    with crawler_lock:
        if not crawler or not crawler_thread or not crawler_thread.is_alive():
            return jsonify({
                'success': False,
                'message': 'Crawler is not running'
            }), 400
        
        try:
            # Signal crawler to stop
            if hasattr(crawler, 'shutdown_flag'):
                crawler.shutdown_flag.set()
            
            # Stop status broadcast
            stop_status_thread = True
            
            return jsonify({
                'success': True,
                'message': 'Crawler stop signal sent'
            })
            
        except Exception as e:
            logging.error(f"Failed to stop crawler: {e}")
            return jsonify({
                'success': False,
                'message': f'Failed to stop crawler: {str(e)}'
            }), 500


@app.route('/api/downloads')
def api_downloads():
    """Get list of downloads from database."""
    if not crawler or not hasattr(crawler, 'db_manager') or not crawler.db_manager.enabled:
        return jsonify({
            'success': False,
            'message': 'Database not available'
        }), 400
    
    try:
        # Get filters from query parameters
        status = request.args.get('status')
        filename = request.args.get('filename')
        limit = int(request.args.get('limit', 100))
        
        # Search downloads
        downloads = crawler.db_manager.search_downloads(status, filename, limit)
        
        # Convert to list of dicts
        results = []
        for download in downloads:
            results.append({
                'id': download['id'],
                'url': download['url'],
                'filepath': download['filepath'],
                'filename': download['filename'],
                'status': download['status'],
                'file_size': download['file_size'],
                'download_speed': download['download_speed'],
                'error_message': download['error_message'],
                'started_at': download['started_at'],
                'completed_at': download['completed_at']
            })
        
        return jsonify({
            'success': True,
            'count': len(results),
            'downloads': results
        })
        
    except Exception as e:
        logging.error(f"Failed to get downloads: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to get downloads: {str(e)}'
        }), 500


@app.route('/api/metadata')
def api_metadata():
    """Get metadata from database."""
    if not crawler or not hasattr(crawler, 'db_manager') or not crawler.db_manager.enabled:
        return jsonify({
            'success': False,
            'message': 'Database not available'
        }), 400
    
    try:
        # Get filters from query parameters
        artist = request.args.get('artist')
        year = request.args.get('year')
        limit = int(request.args.get('limit', 100))
        
        # Search metadata
        metadata_list = crawler.db_manager.search_metadata(artist, year, limit)
        
        # Convert to list of dicts
        results = []
        for metadata in metadata_list:
            results.append({
                'id': metadata['id'],
                'filepath': metadata['filepath'],
                'artist': metadata['artist'],
                'album': metadata['album'],
                'title': metadata['title'],
                'year': metadata['year'],
                'genre': metadata['genre'],
                'duration': metadata['duration'],
                'bitrate': metadata['bitrate'],
                'file_size': metadata['file_size']
            })
        
        return jsonify({
            'success': True,
            'count': len(results),
            'metadata': results
        })
        
    except Exception as e:
        logging.error(f"Failed to get metadata: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to get metadata: {str(e)}'
        }), 500


@app.route('/api/statistics')
def api_statistics():
    """Get comprehensive statistics."""
    if not crawler:
        return jsonify({
            'success': False,
            'message': 'Crawler not initialized'
        }), 400
    
    try:
        stats = {
            'basic': crawler.stats,
            'progress': {},
            'database': {},
            'metadata': {},
            'filters': {},
            'retry': {}
        }
        
        # Progress stats
        if hasattr(crawler, 'progress_tracker') and crawler.progress_tracker.enabled:
            stats['progress'] = crawler.progress_tracker.get_statistics()
        
        # Database stats
        if hasattr(crawler, 'db_manager') and crawler.db_manager.enabled:
            stats['database'] = crawler.db_manager.get_download_stats()
            stats['metadata'] = crawler.db_manager.get_metadata_stats()
        
        # Filter stats
        if hasattr(crawler, 'filter_manager') and crawler.filter_manager.enabled:
            stats['filters'] = crawler.filter_manager.get_stats()
        
        # Retry stats
        if hasattr(crawler, 'retry_strategy'):
            stats['retry'] = crawler.retry_strategy.get_stats()
        
        return jsonify({
            'success': True,
            'statistics': stats
        })
        
    except Exception as e:
        logging.error(f"Failed to get statistics: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to get statistics: {str(e)}'
        }), 500


@app.route('/api/config')
def api_config():
    """Get current configuration."""
    try:
        config = load_config()
        
        # Remove sensitive data
        safe_config = {
            'base_url': config.get('base_url', ''),
            'download_dir': config.get('download_dir', ''),
            'max_depth': config.get('max_depth', 10),
            'parallel_downloads': config.get('parallel_downloads', 5),
            'rate_limit': config.get('rate_limit', 1),
            'duplicate_detection': config.get('duplicate_detection', {}).get('enabled', False),
            'metadata_extraction': config.get('metadata_extraction', {}).get('enabled', False),
            'filters': config.get('filters', {}).get('enabled', False),
            'database': config.get('database', {}).get('enabled', False),
            'progress': config.get('progress', {}).get('enabled', False)
        }
        
        return jsonify({
            'success': True,
            'config': safe_config
        })
        
    except Exception as e:
        logging.error(f"Failed to get config: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to get config: {str(e)}'
        }), 500


# WebSocket Events

@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    logging.info('Client connected')
    emit('connected', {'message': 'Connected to MP3 Crawler'})
    
    # Send initial status
    status = get_crawler_status()
    emit('status_update', status)


@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection."""
    logging.info('Client disconnected')


@socketio.on('request_status')
def handle_status_request():
    """Handle status request from client."""
    status = get_crawler_status()
    emit('status_update', status)


def main():
    """Run the web interface."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    print("=" * 70)
    print("MP3 Crawler v12.0 - Web Interface")
    print("=" * 70)
    print("\nStarting web server...")
    print("Access the web interface at: http://localhost:5000")
    print("\nPress Ctrl+C to stop the server")
    print("=" * 70 + "\n")
    
    socketio.run(app, host='0.0.0.0', port=5000, debug=False)


if __name__ == '__main__':
    main()
