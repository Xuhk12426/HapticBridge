import json
import unittest

from inspect_metadata import reassemble, validate


def metadata():
    return {
        "DeviceName": "Synthetic V3 Pro metadata fixture",
        "Version": "fixture version",
        "Manufacturer": "Razer",
        "StreamBodyType": 1,
        "NumberBodyPart": 2,
        "Bodypart": [
            {"BodypartID": grip, "StreamCharacteristics": {"Bands": 3, "Points": 4, "Transients": 2},
             "Characteristics": {"ValueReport": [{"FrequencyMin": 30, "FrequencyMax": 400,
                                                   "FrequencyResonance": 59}], "FutureField": [1, 2]}}
            for grip in (216, 116)
        ],
    }


def response(command, payload):
    return (bytes((1, len(payload) + 4, 0, 1, command)) + payload).ljust(64, b"\0")


def reports(content):
    replies = [response(0x90, len(content).to_bytes(2, "big"))]
    for i in range(0, len(content), 50):
        part = content[i:i + 50]
        replies.append(response(0x91, i.to_bytes(2, "big") + bytes([len(part)]) + part))
    return replies


class MetadataTests(unittest.TestCase):
    def test_metadata_and_reports_preserve_unrecognized_fields(self):
        expected = metadata()
        content = json.dumps(expected, indent=2).encode() + b"\0"
        self.assertEqual(content, reassemble(reports(content)))
        self.assertEqual(expected, validate(content))

    def test_missing_chunks_overlap_and_reply_bounds(self):
        content = json.dumps(metadata()).encode()
        reply = reports(content)
        for malformed in (reply[:-1], [reply[0], reply[2], *reply[1:]],
                          [reply[0], reply[1], *reply[1:]], [reply[0][:-60], *reply[1:]],
                          [response(0x90, b"\x10\x01"), *reply[1:]]):
            with self.subTest(reports=len(malformed)), self.assertRaises(ValueError):
                reassemble(malformed)

    def test_wrong_layout_report_and_invalid_json(self):
        content = json.dumps(metadata()).encode()
        for original, replacement in ((b'"Points": 4', b'"Points": 5'), (b'"Bands": 3', b'"Bands": 2'),
                                      (b'"Transients": 2', b'"Transients": 1'), (b'"BodypartID": 216', b'"BodypartID": 116'),
                                      (b'400', b'401'), (b'"StreamBodyType": 1', b'"StreamBodyType": true'),
                                      (b'"Points": 4', b'"Points": 4, "Points": 4'), (b'400', b'NaN')):
            with self.subTest(change=replacement), self.assertRaises(ValueError):
                validate(content.replace(original, replacement, 1))
        for malformed in (b"null", b"[]", b"", b"\xff", content + bytes(4097)):
            with self.assertRaises(ValueError):
                validate(malformed)


if __name__ == "__main__":
    unittest.main()
