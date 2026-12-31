import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo
from check_alpha_stage import safe_entries, content, verify

class StageChecks(unittest.TestCase):
    def archive(self,names):
        data=io.BytesIO()
        with ZipFile(data,"w") as archive:
            for n in names:
                # Preserve the exact archive spelling even on Windows.
                info = ZipInfo(n)
                info.filename = n
                archive.writestr(info, b"fixture")
        return ZipFile(data)
    def test_valid_archive_and_signature_only_metadata(self):
        with self.archive(["classes.dex","META-INF/SAMPLE.RSA"]) as signed,self.archive(["classes.dex"]) as unsigned:
            safe_entries(signed);self.assertEqual(content(signed),content(unsigned))
    def test_reject_traversal_and_duplicate(self):
        for names in (["../outside"],["/absolute"],["a\\b"],["A","a"],["a","a/../b"]):
            with self.archive(names) as archive,self.assertRaises(ValueError):
                safe_entries(archive)
    def test_apk_case_distinct_not_windows_extraction(self):
        with self.archive(["res/2F.xml","res/2f.xml"]) as archive:
            safe_entries(archive,case_sensitive=True)
            with self.assertRaises(ValueError):safe_entries(archive)
    def test_no_windows_signer_bypass_on_linux(self):
        import os
        if os.name!="nt":
            with self.assertRaisesRegex(SystemExit,"native Windows"):
                verify(None)

if __name__=="__main__":
    unittest.main()
