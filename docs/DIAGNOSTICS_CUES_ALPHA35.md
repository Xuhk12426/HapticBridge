# Gameplay-style Diagnostics cues in Mobile 2.5.0 Alpha 3.5

Left grip, Right grip, Stereo and Pulse now use original short, gameplay-style waveforms. Swing and Scan are new built-in selections in the existing Diagnostics panel. Sweep and Test frequency retain their technical signals. These cues are calibrated synthetic signals authored from aggregate measurements. The APK contains no Horizon captures or Microsoft demonstration media.

## Source design

The primary reference was a private eight-second 48 kHz stereo WASAPI capture from the Horizon Forbidden West DualSense endpoint. The capture contains the rear actuator lanes before Apollo downmix. Its source peak was 31,802 per grip, left/right maximum 100 ms RMS was 17,337/20,584, and its largest 10 ms envelope rise was 16,935 codes. Dominant bands near 172/195 Hz carried much of the impact energy, with lower-frequency body and higher-frequency texture. The isolated and broader swings supplied single-impact and mixed-strength comparisons. The scan and verified Microsoft haptic-endpoint samples supplied texture and impact comparisons. These aggregate measurements informed the cue recipes. The cues use independently authored duration, timing, strength and oscillator values.

- **Left / Right** route the same two-event waveform to one grip. A short impact starts after 80 ms of lead-in, falls in pitch and decays, with a quieter tail event. The other channel is zero.
- **Stereo** has distinct events for both grips, with separately timed impacts, quieter texture, and overlap. It covers stereo routing and relative strength in the same retained clip.
- **Swing** has a lighter onset, staggered impacts and two quieter decay details. The stronger right impact uses the highest peak of the library.
- **Scan** is a softer environmental-style series of overlapping textured bursts with a gradual tail. Its amplitude is lower and the larger share of higher-frequency content distinguishes it from the impact cues.
- **Pulse** is a brief staggered pair of strong transients. **Sweep** is the unchanged 65–300 Hz technical sweep. **Test frequency** still runs the existing low-level 50 ms single-frequency pulses at 65, 120, 170, 240 or 300 Hz.

The generator works at 12 kHz stereo PCM16 so the same unprocessed source is used by A–E. Attack and tail edges use a smooth ramp. Each event has a downward-sweeping carrier, a low-frequency body component and higher-frequency texture. Envelope decay controls each event at authoring time. The strongest new source peak is 29,614 and its strongest 100 ms RMS is 13,064. These are shorter and less sustained than the archived Horizon reference. No new gain controller or playback limiter was added. `GameplayCue.source` produces a deterministic clip and `MainActivity.playLocal` keeps and reuses it across profile changes. The displayed gain describes the actual scalar for A, D and E, and the variable block gain plus strength for B/C.

## Before and after at the source

Levels are signed PCM16 code magnitudes. Left/right entries use a slash. RMS includes silence in the shown duration. The 10 ms rise is the largest increase between consecutive 10 ms windows across both grips. The 50–300 Hz column is the estimated energy fraction in that band from a windowed FFT. Source rail hits were zero for every new cue.

| Cue | s | Peak | RMS | Max 100 ms RMS | Dominant Hz | 50–300 Hz % | 10 ms rise |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Left, Alpha 3.4 | 8.00 | 7884/0 | 4410/0 | 5586/0 | 242/0 | 100/0 | 2609 |
| Left, Alpha 3.5 | 0.48 | 28943/0 | 6131/0 | 12567/0 | 203/0 | 84/0 | 10231 |
| Right, Alpha 3.4 | 8.00 | 0/7884 | 0/4410 | 0/5586 | 0/242 | 0/100 | 2609 |
| Right, Alpha 3.5 | 0.48 | 0/28943 | 0/6131 | 0/12567 | 0/203 | 0/84 | 10231 |
| Stereo, Alpha 3.4 | 8.00 | 7884/7884 | 3486/3486 | 5586/5586 | 242/242 | 100/100 | 2609 |
| Stereo, Alpha 3.5 | 0.98 | 27625/29203 | 4079/4910 | 11928/12892 | 188/242 | 84/86 | 10435 |
| Pulse, Alpha 3.4 | 0.35 | 4000/4000 | 947/947 | 1772/1772 | 172/172 | 100/100 | 1872 |
| Pulse, Alpha 3.5 | 0.44 | 24470/25822 | 3463/3863 | 7265/8102 | 203/227 | 82/82 | 6356 |
| Swing, Alpha 3.4 | — | — | — | — | — | — | — |
| Swing, Alpha 3.5 | 0.72 | 26747/29614 | 4664/5424 | 11596/13064 | 203/227 | 84/85 | 9601 |
| Scan, Alpha 3.4 | — | — | — | — | — | — | — |
| Scan, Alpha 3.5 | 1.40 | 16022/13253 | 2367/2294 | 6663/5280 | 180/195 | 78/79 | 3319 |
| Sweep, unchanged | 2.25 | 3999/3999 | 1875/1875 | 2856/2856 | 125/117 | 100/100 | 1618 |

Stereo and Swing have L/R waveform cosine near zero and independent grip events. The previous Stereo interleaved the same carrier and had a cosine of 0.400. The new stereo result intentionally exaggerates spatial separation for a channel test. Scan is stereo by design so its texture also serves as a routing check. Whole-file crest factors for the six new cues range from 4.7 to 7.1 on active grips. The larger crest figures in the eight-second Horizon archives include longer silence. Envelope rises and shorter-window RMS are better comparisons for impact intensity here.

## Serialized USB evidence

These are peaks measured by decoding the actual payloads from the production packet writer with a simulated USB sink. A, B, C and D columns use 100% on their respective sliders. D 25% and E 25% show the on-screen defaults. E 100% is the measured unity case. Each row includes maximum 100 ms RMS in parentheses. B and C wrote byte-identical PCM under the matched 66/33 configuration. All A–E paths consume the same source. A uses 12 kHz and nominal 1 ms, and B–E use 4 kHz and nominal 3 ms.

| Cue | A 100% | B and C 100% | D 100% | D 25% | E 25% | E 100% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Left, Alpha 3.4 | 7816/0 (5519/0) | 7847/0 (5543/0) | 6317/0 (4475/0) | 1579/0 (1119/0) | 1975/0 (1399/0) | 7901/0 (5598/0) |
| Left, Alpha 3.5 | 8500/0 (3756/0) | 8500/0 (5982/0) | 8500/0 (3763/0) | 2125/0 (940/0) | 7205/0 (3147/0) | 28819/0 (12589/0) |
| Right, Alpha 3.4 | 0/7816 (0/5519) | 0/7847 (0/5543) | 0/6317 (0/4475) | 0/1579 (0/1119) | 0/1975 (0/1399) | 0/7901 (0/5598) |
| Right, Alpha 3.5 | 0/8500 (0/3756) | 0/8500 (0/5982) | 0/8500 (0/3763) | 0/2125 (0/940) | 0/7205 (0/3147) | 0/28819 (0/12589) |
| Stereo, Alpha 3.4 | 7816/7816 (5519/5519) | 7847/7847 (5543/5543) | 6324/6324 (4480/4480) | 1581/1581 (1120/1120) | 1975/1975 (1399/1399) | 7901/7901 (5598/5598) |
| Stereo, Alpha 3.5 | 7992/8500 (3510/3804) | 8500/8500 (6000/5935) | 8003/8500 (3472/3753) | 2000/2125 (868/938) | 6916/7231 (2987/3229) | 27666/28925 (11948/12915) |
| Pulse, Alpha 3.4 | 3935/3948 (1630/1623) | 3971/3971 (1757/1756) | 3555/3555 (1575/1574) | 888/888 (393/393) | 1001/1001 (444/444) | 4006/4006 (1775/1775) |
| Pulse, Alpha 3.5 | 7994/8500 (2434/2717) | 8500/8500 (4673/5056) | 7971/8500 (2400/2676) | 1992/2125 (600/669) | 6055/6465 (1819/2029) | 24221/25860 (7277/8116) |
| Swing, Alpha 3.5 | 7658/8500 (3376/3809) | 8500/8500 (5970/5895) | 7715/8500 (3371/3798) | 1928/2125 (842/949) | 6582/7368 (2904/3272) | 26327/29472 (11616/13086) |
| Scan, Alpha 3.5 | 8500/6796 (3430/2721) | 8500/8500 (5323/4728) | 8500/6965 (3559/2821) | 2125/1741 (889/705) | 4011/3286 (1668/1322) | 16045/13146 (6673/5288) |
| Sweep, unchanged | 3959/3959 (2806/2806) | 3991/3991 (2818/2818) | 3819/3819 (2722/2722) | 954/954 (680/680) | 1002/1002 (714/714) | 4008/4008 (2857/2857) |

Higher source level will still encounter the existing A–D conditioning. At the default E 25%, the sharpest cue peaks can remain below B/C's 8,500 peak. At E 100%, amplitude reflects unity after anti-alias conversion. Firmware and physical actuator response remain separate from PCM evidence.

## Test on the phone

Install over Alpha 3.4 and open Diagnostics with the Kishi attached. Use **Match A–E firmware settings (66 / 33)** to compare the same source. Select Left grip and Right grip for isolation, then **Stereo** to check separation. Use **Swing** for the impact comparison and **Scan** for the lower sustained cue. Use **Next profile and replay** to retain the exact same source. Record the slider value, actual gain and firmware requests from the local report. For E, compare the visible 25% default with 100% for the selected short cue. Physical punchiness and perceived equivalence with gameplay are pending.
