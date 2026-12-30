import tempfile
import unittest
from pathlib import Path
from prepare_cloud_native_baseline import configure

class StageTests(unittest.TestCase):
    def test_refuses_unprepared_tree_and_leaves_it_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            gradle = root / "app/build.gradle"
            gradle.parent.mkdir()
            gradle.write_text("original")
            with self.assertRaisesRegex(ValueError, "prepared combined-source"):
                configure(root, root/"missing", root, "2.6.4", 84, root/"java", root)
            self.assertEqual(gradle.read_text(), "original")

    def test_refuses_unknown_native_build_structure_without_modification(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"HapticBridge-source-revisions.txt").write_text("fixture")
            gradle = root/"app/build.gradle"
            gradle.parent.mkdir()
            gradle.write_text("unknown upstream build")
            with self.assertRaisesRegex(ValueError, "Unexpected pinned Gradle"):
                configure(root, root/"missing", root, "2.6.4", 84, root/"java", root)
            self.assertEqual(gradle.read_text(), "unknown upstream build")
            self.assertFalse((root/"app/src/main/jniLibs").exists())

    def test_refuses_existing_jni_directory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"HapticBridge-source-revisions.txt").write_text("fixture")
            gradle = root/"app/build.gradle"
            gradle.parent.mkdir()
            gradle.write_text("original")
            existing = root/"app/src/main/jniLibs/existing.bin"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"unchanged")
            with self.assertRaisesRegex(ValueError, "existing native inputs"):
                configure(root, root/"missing", root, "2.6.4", 84, root/"java", root)
            self.assertEqual(existing.read_bytes(), b"unchanged")

if __name__ == "__main__":
    unittest.main()
