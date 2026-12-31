"""Reacquire only nonmusic files previously reviewed in three pinned receipts."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import urllib.request
import wave


def verify(data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Unexpected SHA-256 '+digest)
    return data


def manifest(name, digest):
    return json.loads(verify((Path(__file__).parent/name).read_bytes(),digest))


def fetch(url, digest, cache):
    path = cache/digest
    if not path.exists():
        with urllib.request.urlopen(url,timeout=60) as response:
            data = verify(response.read(16*1024**2),digest)
        path.write_bytes(data)
    return verify(path.read_bytes(),digest)


def recover(row, cache):
    text=row['provenance']
    url=re.search(r'https://(?:raw.githubuser|huggingface).*?\.(?:wav|flac)',text)[0]
    crop=re.search(r'crop \[(\d+),(\d+)\)',text)
    if not crop:
        return fetch(url,row['sha256'],cache)
    digest=re.search(r'SHA256 ([a-f0-9]{64})',text)[1]
    source=fetch(url,digest,cache)
    start,end=map(int,crop.groups())
    pcm=subprocess.check_output(['ffmpeg','-loglevel','error','-f','flac','-i','pipe:0',
                                 '-f','s24le','-'],input=source,timeout=40)
    buffer=io.BytesIO()
    with wave.open(buffer,'wb') as w:
        w.setparams((1,3,48000,0,'NONE',''))
        w.writeframes(pcm[start*3:end*3])
    return verify(buffer.getvalue(),row['sha256'])


def main(root):
    panel=manifest('PRELIMINARY_EXPANDED_SOURCE_MANIFEST.json',
                   'bf6d6dc538ef32d38e7201e4df162d664def006ad376617caea87c6ebf005ab6')
    panel['sources']+=manifest('PRELIMINARY_DIALOGUE_MANIFEST.json',
                   '133682e991db63a3040ae25cb0bf9a81e64c72840070ae9313ba44f981c18b76')['sources']
    frozen=manifest('../DNR_FROZEN_PARTIAL_ACQUISITION.json',
                   '14a1f1bf5bae3117411d3f5d7baca239f559c93812619e3291ffbfeebe2cadcd')
    cache=root/'cache'
    cache.mkdir(mode=0o700,exist_ok=True)
    for row in panel['sources']:
        dest=root/row['path']
        if not dest.exists() and row['role']!='mx':
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(recover(row,cache))
        verify(dest.read_bytes(),row['sha256'])
    (root/'panel.json').write_text(json.dumps(panel))
    base='https://huggingface.co/datasets/kwatcharasupat/dnr-v3-multilingual/resolve/'
    for row in frozen['records']:
        dest=root/row['path']
        if not dest.exists():
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(fetch(base+frozen['publisher_revision']+'/'+row['path'],row['sha256'],cache))
        verify(dest.read_bytes(),row['sha256'])
        info=subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(dest)])
        stream,=json.loads(info)['streams']
        if (stream['codec_name'],stream['sample_rate'],stream['channels'],stream['duration_ts'],
            stream['bits_per_raw_sample'])!=('flac','48000',1,2880000,'24'):
            raise ValueError('Unexpected frozen format')
    print(len(panel['sources']),len(frozen['records']))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    main(parser.parse_args().root)
