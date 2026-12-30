import unittest
from io import BytesIO
from zipfile import ZipFile
from stage_unsigned_android import verify_badging, verify_existing_assets

VALID = """package: name='dev.hapticbridge.artemislab.noirdebug' versionCode='85' versionName='2.6.5-alpha.1'
minSdkVersion:'29'
targetSdkVersion:'34'
native-code: 'arm64-v8a'
application-label:'HapticBridge'
launchable-activity: name='dev.hapticbridge.Main' label='' icon=''
"""

class IdentityTests(unittest.TestCase):
    def test_expected_release_identity(self):
        verify_badging(VALID, "2.6.5-alpha.1", 85, "arm64-v8a")
    def test_reject_wrong_application_id(self):
        with self.assertRaises(ValueError):
            verify_badging(VALID.replace("noirdebug", "noir"), "2.6.5-alpha.1", 85, "arm64-v8a")
    def test_reject_debuggable(self):
        with self.assertRaises(ValueError):
            verify_badging(VALID+"application-debuggable\n", "2.6.5-alpha.1", 85, "arm64-v8a")
    def test_reject_wrong_version(self):
        with self.assertRaises(ValueError):
            verify_badging(VALID, "3.0.0-alpha.1", 86, "arm64-v8a")
    def test_reject_missing_or_wrong_runtime_asset(self):
        for entries in ({}, {"assets/midas-midas-v2-w8a8.tflite": b"incorrect"}):
            data = BytesIO()
            with ZipFile(data, "w") as archive:
                for name, content in entries.items():
                    archive.writestr(name, content)
            with ZipFile(data) as archive, self.assertRaises(ValueError):
                verify_existing_assets(archive)
    def test_reject_wrong_sdk_or_abi(self):
        for invalid in (VALID.replace("29", "28"), VALID.replace("arm64-v8a", "x86")):
            with self.assertRaises(ValueError):
                verify_badging(invalid, "2.6.5-alpha.1", 85, "arm64-v8a")

if __name__ == "__main__":
    unittest.main()
