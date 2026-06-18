import os
import sqlite3
import unittest
from pathlib import Path

class TestIncrementalCache(unittest.TestCase):
    def setUp(self):
        self.db_path = "test_scan_cache.db"
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
            
    def tearDown(self):
        if os.path.exists(self.db_path):
            try:
                os.remove(self.db_path)
            except OSError:
                pass

    def test_cache_creation_and_insertion(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
        CREATE TABLE file_cache (
            path_hash TEXT PRIMARY KEY,
            full_path TEXT NOT NULL,
            mtime REAL NOT NULL,
            size INTEGER NOT NULL,
            last_seen TEXT NOT NULL,
            source_label TEXT NOT NULL
        )
        """)
        conn.commit()
        
        # Test basic insertion
        conn.execute(
            "INSERT INTO file_cache (path_hash, full_path, mtime, size, last_seen, source_label) VALUES (?, ?, ?, ?, ?, ?)",
            ("123mockhash", "/fake/path/file.txt", 1680000000.0, 1024, "2026-04-12T10:00:00", "TEST_NAS")
        )
        conn.commit()
        
        cur = conn.cursor()
        cur.execute("SELECT * FROM file_cache WHERE path_hash='123mockhash'")
        row = cur.fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], "/fake/path/file.txt")
        self.assertEqual(row[3], 1024)
        
        conn.close()

if __name__ == "__main__":
    unittest.main()
