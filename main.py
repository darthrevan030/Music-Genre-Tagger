#!/usr/bin/env python3
"""
Last.fm Genre Tagger
Reads FLAC files, queries Last.fm for genre tags, writes them back to the files.
Set your Last.fm API key as the LASTFM_API_KEY environment variable.
"""

import os
import sys
import time
import requests
from pathlib import Path
from mutagen.flac import FLAC
from dotenv import load_dotenv
load_dotenv()  # Load environment variables from .env file if present

# --- Config ---
MUSIC_DIR = r"D:\Music\Songs"       # Change if needed
LASTFM_API_KEY = os.environ.get("LASTFM_API_KEY", "")
MAX_GENRES = 3                       # Max genres to write per track
MIN_TAG_COUNT = 10                   # Minimum Last.fm tag count to consider (filters noise)
SKIP_IF_HAS_GENRE = True            # Skip files that already have a genre tag
RATE_LIMIT_DELAY = 0.25             # Seconds between API calls (4 req/sec max)

LASTFM_API_URL = "https://ws.audioscrobbler.com/2.0/"

# Tags to exclude (Last.fm noise tags)
EXCLUDED_TAGS = {
    "seen live", "favorites", "favourite", "fixme", "owned", "awesome",
    "love", "good", "best", "classic", "my favourite", "amazing",
    "beautiful", "perfect", "great", "favourite songs", "love it",
    "under 2000 listeners", "american", "british", "female vocalist",
    "male vocalist", "guitar", "sexy", "beautiful music", "chill",
    "party", "workout", "driving", "running", "study", "sleep",
}


def get_lastfm_tags(artist, track, api_key):
    """Query Last.fm for top tags for a track."""
    params = {
        "method": "track.getTopTags",
        "artist": artist,
        "track": track,
        "api_key": api_key,
        "format": "json",
        "autocorrect": 1,
    }
    try:
        resp = requests.get(LASTFM_API_URL, params=params, timeout=10)
        data = resp.json()
        
        if "toptags" not in data or "tag" not in data["toptags"]:
            return []
        
        tags = data["toptags"]["tag"]
        if isinstance(tags, dict):
            tags = [tags]
        
        # Filter by count and excluded tags
        filtered = []
        for tag in tags:
            name = tag.get("name", "").lower().strip()
            count = int(tag.get("count", 0))
            if count >= MIN_TAG_COUNT and name not in EXCLUDED_TAGS and len(name) > 1:
                filtered.append(name)
        
        return filtered[:MAX_GENRES]
    
    except Exception as e:
        return []


def get_artist_tags(artist, api_key):
    """Fallback: get tags for artist if track lookup fails."""
    params = {
        "method": "artist.getTopTags",
        "artist": artist,
        "api_key": api_key,
        "format": "json",
        "autocorrect": 1,
    }
    try:
        resp = requests.get(LASTFM_API_URL, params=params, timeout=10)
        data = resp.json()
        
        if "toptags" not in data or "tag" not in data["toptags"]:
            return []
        
        tags = data["toptags"]["tag"]
        if isinstance(tags, dict):
            tags = [tags]
        
        filtered = []
        for tag in tags:
            name = tag.get("name", "").lower().strip()
            count = int(tag.get("count", 0))
            if count >= MIN_TAG_COUNT and name not in EXCLUDED_TAGS and len(name) > 1:
                filtered.append(name)
        
        return filtered[:MAX_GENRES]
    
    except Exception:
        return []


def process_library(music_dir):
    if not LASTFM_API_KEY:
        print("ERROR: LASTFM_API_KEY environment variable not set.")
        print("Set it with: set LASTFM_API_KEY=your_key_here (Windows)")
        print("         or: export LASTFM_API_KEY=your_key_here (Linux/WSL)")
        sys.exit(1)

    flac_files = list(Path(music_dir).rglob("*.flac"))
    total = len(flac_files)
    print(f"Found {total} FLAC files in {music_dir}")
    print(f"Skipping files with existing genre: {SKIP_IF_HAS_GENRE}\n")

    tagged = 0
    skipped = 0
    failed = 0
    no_tags_found = 0

    for i, filepath in enumerate(flac_files, 1):
        try:
            audio = FLAC(filepath)
            
            # Get existing tags
            title = audio.get("title", [None])[0]
            artist = audio.get("artist", [None])[0]
            existing_genre = audio.get("genre", [])

            # Skip if already has genre
            if SKIP_IF_HAS_GENRE and existing_genre:
                skipped += 1
                if i % 100 == 0:
                    print(f"[{i}/{total}] Progress: {tagged} tagged, {skipped} skipped, {failed} failed")
                continue

            if not title or not artist:
                # Try to infer from filename
                stem = filepath.stem
                if " - " in stem:
                    parts = stem.split(" - ", 1)
                    title = parts[0].strip()
                    artist = parts[1].strip()
                else:
                    failed += 1
                    continue

            # Query Last.fm
            genres = get_lastfm_tags(artist, title, LASTFM_API_KEY)
            time.sleep(RATE_LIMIT_DELAY)

            # Fallback to artist tags if no track tags found
            if not genres:
                genres = get_artist_tags(artist, LASTFM_API_KEY)
                time.sleep(RATE_LIMIT_DELAY)

            if genres:
                audio["genre"] = ", ".join(genres)
                audio.save()
                tagged += 1
                print(f"[{i}/{total}] ✓ {artist} - {title}: {', '.join(genres)}")
            else:
                no_tags_found += 1
                if i % 50 == 0 or no_tags_found % 20 == 0:
                    print(f"[{i}/{total}] ✗ No tags found: {artist} - {title}")

        except Exception as e:
            failed += 1
            print(f"[{i}/{total}] ERROR: {filepath.name}: {e}")

    print(f"\n{'='*50}")
    print(f"Done!")
    print(f"  Tagged:        {tagged}")
    print(f"  Skipped:       {skipped} (already had genre)")
    print(f"  No tags found: {no_tags_found}")
    print(f"  Errors:        {failed}")
    print(f"  Total:         {total}")


if __name__ == "__main__":
    process_library(MUSIC_DIR)