# Physical paired audio/vibration source: University of Parma motor
Official data DOI 10.5281/zenodo.11221063, CC BY 4.0.
Creators: Daniel Pinardi, Andrea Toscani, Marco Bassani, Carlo Concari (University of Parma).
Paper: https://www.mdpi.com/2079-9292/13/17/3442
Data: https://zenodo.org/records/11221063
Archive checksum MD5 96e1a9a9c1afb959f34cded6f67512b3 (published but not whole-file verified for select extraction).
Official range access downloaded 37,040,786 B of 821,375,634 B; exact member CRC32 + SHA256 in motor-acquisition.json.
Actual Python soundfile decode: first record 980992 frames, last 741376 frames, 48000 Hz, 7 channels WAVEX float32. Both all finite, clip count zero. Total 35.8826667 sec.
First RMS channels [0.02310238,0.01338165,0.02073931,0.00190197,0.04181152,0.03918032,0.04154154], peak [0.07882619,0.06176138,0.10144794,0.00348532,0.09097064,0.08373523,0.08182251].
Last RMS channels [0.02353016,0.01453847,0.02194142,0.00183782,0.04125170,0.03855248,0.04109021], peak [0.08251321,0.06565499,0.10518396,0.00396001,0.09227550,0.08221102,0.08225369].
Channels 1-3 Dytran acceleration XYZ; channel4 Brüel & Kjær 4189 microphone; 5-7 current UVW. Paper describes synchronized A2B bus with 50 µs deterministic latency and 48kHz sampling; accel nominal 1000mV/g, ±5g, but paper specifically lists 6 channels of vibration/current vs data's 7 including mic. Exact WAV float to physical Pa and accel conversion, mic placement and gain unconfirmed. First 1s FFT largest non-DC peak ~771 Hz for all three axes + mic in first record, last 771 Hz X/Z/mic and 1564 Hz Y; publisher XLSX headings 771,782,793 Hz. Confirms plausible paired physical recording, not independent calibrated controller target. Two same motor, speed, session samples correlated, never count as independent test families. Train-only candidate for relative motor texture supervision. No inference or optimizer invoked; native wave amplitudes preserved as supplied, no normalization. Do not infer controller actuator targets or spatial L/R from sensor axes.

## Reproduction
Install requests, py7zr==1.1.5, numpy and soundfile in the research environment. From the repository root run:

```sh
python neural/research/prototype/n3_cross_source/acquire_motor.py --output /private/external/n3-motor
# Existing records: no network, verify exact SHA/CRC/decoded dimensions/values.
python neural/research/prototype/n3_cross_source/acquire_motor.py --output /private/external/n3-motor --verify-only
```

Keep actual audio and workbook outside Git; the workbook contains publisher metadata not needed for model training. Relative sensor evidence only, no calibration or actual-renderer qualification. The selective archive path is a standard supported HTTP Range + py7zr extraction, not the whole-file checksum claim.
