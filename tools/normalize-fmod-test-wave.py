#!/usr/bin/env python3
"""Private qualification tool: repair the one exactly observed four-byte RIFF
length discrepancy from FMOD WAVWRITER 2.02.18, without changing samples.
Do not relax the actual application WAV parser or overwrite the source file.
"""
import argparse, hashlib, struct
from pathlib import Path


def normalize(data):
    data=bytearray(data)
    if len(data)<68 or data[:4]!=b'RIFF' or data[8:12]!=b'WAVE':raise ValueError('not the tested FMOD container')
    if struct.unpack_from('<I',data,4)[0]!=len(data)-12 or data[12:16]!=b'fmt ' or struct.unpack_from('<I',data,16)[0]!=40:
        raise ValueError('not the exact observed length discrepancy')
    if data[60:64]!=b'data' or struct.unpack_from('<I',data,64)[0]!=len(data)-68 or (len(data)-68)%4:
        raise ValueError('data length does not match complete stereo frames')
    if struct.unpack_from('<HHIIHH',data,20)!=(1,2,48000,192000,4,16):
        raise ValueError('not tested stereo PCM16 48 kHz')
    struct.pack_into('<I',data,4,len(data)-8)
    return data

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.source.stat().st_size>12_000_000:raise ValueError('bounded test clip only')
    raw=a.source.read_bytes();fixed=normalize(raw)
    with a.output.open('xb') as f:f.write(fixed)
    assert raw[68:]==fixed[68:]
    print('PCM SHA-256',hashlib.sha256(fixed[68:]).hexdigest())
