import json,tempfile,unittest
from pathlib import Path
from local_guard import atomic,digest
from gameplay_capture import allowed_capture_url,capture_gap_intervals,validate_game_source,GAME_SOURCES,instrument_shooter_ui,panel

class GameplayIntegrity(unittest.TestCase):
    def test_route_allowlist(self):
        allowed={'index.html','src/game.js','hb-overlay-1.wav'}
        self.assertTrue(allowed_capture_url('http://127.0.0.1:1234/',1234,allowed))
        self.assertTrue(allowed_capture_url('http://127.0.0.1:1234/src/game.js?v=7',1234,allowed))
        for u in ['https://127.0.0.1:1234/index.html','http://127.0.0.1:4444/index.html',
                  'http://127.0.0.1:1234/%2e%2e/index.html','http://127.0.0.1:1234/unknown.wav',
                  'http://external.example:1234/index.html','http://127.0.0.1:xyz/index.html']:
            self.assertFalse(allowed_capture_url(u,1234,allowed))
    def test_capture_filter_gap_margin(self):
        self.assertEqual(capture_gap_intervals([(100,200)],48000),[(100,200)])
        a,b=capture_gap_intervals([(1000,2000)],44100)[0]
        self.assertLess(a,int(1000*48000/44100));self.assertGreater(b,int(2000*48000/44100))
    def test_pinned_source_detects_modified_file(self):
        # Turbo's legacy evidence has no source hash manifest; test the new
        # verified-fetch invariant without requiring real remote assets.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);repo,rev,names=GAME_SOURCES['turbo']
            for n in names:
                q=p/n;q.parent.mkdir(exist_ok=True,parents=True);q.write_text(n)
            files={x:digest(p/x) for x in names}
            atomic(p/'hb-source.json',dict(repository=repo,revision=rev,files=files))
            self.assertEqual(validate_game_source(p,'turbo'),files)
            (p/names[0]).write_text('changed')
            with self.assertRaisesRegex(ValueError,'pinned game file changed'):validate_game_source(p,'turbo')
            atomic(p/'hb-source.json',dict(repository=repo,revision='wrong',files=files))
            with self.assertRaisesRegex(ValueError,'verified pinned fetch'):validate_game_source(p,'turbo')
    def test_telemetry_requires_known_shapes(self):
        text="""    function noise(dur, vol) {
      power: function () { tone(880, 0.12, 'triangle', 0.12, 1200); },
      wave: function () { tone(660, 0.14, 'triangle', 0.12, 880); },
      over: function () { tone(300, 0.5, 'sawtooth', 0.2, 70); }
"""
        against=instrument_shooter_ui(text.encode()).decode()
        for name in ('power','wave','over'):self.assertIn("hbUi('"+name+"'",against)
        self.assertEqual(text.count('tone('),against.count('tone('))
        with self.assertRaisesRegex(ValueError,'telemetry source mismatch'):instrument_shooter_ui(b'unknown')

if __name__=='__main__':unittest.main()
