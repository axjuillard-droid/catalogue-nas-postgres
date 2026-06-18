import os
import unittest
import hashlib
from pathlib import Path
from PIL import Image

class TestThumbnailGeneration(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path("tests/test_files")
        self.test_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir = Path("reports/test_thumbnails")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Create a dummy image
        self.img_path = self.test_dir / "test_image.jpg"
        img = Image.new('RGB', (800, 600), color=(73, 109, 137))
        img.save(self.img_path)

    def tearDown(self):
        if self.img_path.exists():
            self.img_path.unlink()
        for f in self.cache_dir.glob("*.jpg"):
            f.unlink()
        if self.test_dir.exists():
            try:
                self.test_dir.rmdir()
            except:
                pass

    def test_image_thumbnail_generation(self):
        # Simulation de la logique app.py
        path_str = str(self.img_path)
        THUMBNAIL_SIZE = (200, 200)
        cache_key = hashlib.md5(path_str.encode()).hexdigest() + ".jpg"
        cache_path = self.cache_dir / cache_key
        
        with Image.open(path_str) as img:
            img.thumbnail(THUMBNAIL_SIZE)
            img.save(cache_path, "JPEG")
            
        self.assertTrue(cache_path.exists())
        with Image.open(cache_path) as thumb:
            self.assertLessEqual(thumb.width, 200)
            self.assertLessEqual(thumb.height, 200)

if __name__ == "__main__":
    unittest.main()
