"""Benchmark a synthetic capture clock through the real digital renderer.
Synchronous IPC is confined to the research harness. Never a product callback.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from renderer_fixture import fixture
from causal_separator import pcm16_checked
from paced_replay import replay
from subband_latency import stats


class Renderer:
    def __init__(self, process):
        self.process = process
        self.roundtrip = []
        self.latency = []
        self.active = 0

    def exchange(self, pcm, reset):
        if len(pcm) != 960:
            raise ValueError('Expected a complete stereo block')
        self.process.stdin.write(bytes([int(reset)]) + pcm)
        self.process.stdin.flush()
        reply = self.process.stdout.read(960)
        if len(reply) != 960:
            raise IOError('Incomplete renderer response')
        return reply

    def measure(self, z, reset, first_sample):
        start = time.perf_counter()
        pcm = pcm16_checked(z[None]).numpy().transpose(0,2,1).astype('<i2').tobytes()
        reply = self.exchange(pcm, reset)
        end = time.perf_counter()
        self.active += int(any(reply))
        self.roundtrip.append(1000*(end-start))
        self.latency.append(1000*(end-first_sample))

    def verify(self, dll, profile):
        # Compare two fresh epochs with the independent file command.
        pcm = fixture()[0].T.contiguous().numpy().astype('<i2').tobytes()
        blocks = [pcm[i:i+960] for i in range(0,len(pcm),960)]
        with tempfile.TemporaryDirectory() as root:
            src, dst = Path(root)/'input', Path(root)/'output'
            src.write_bytes(b''.join(blocks))
            subprocess.run(['dotnet',dll,'reference',src,dst,profile],check=True,
                           timeout=30,stdout=subprocess.DEVNULL)
            expected = dst.read_bytes()
        if not any(expected):
            raise ValueError('Silent renderer fixture')
        for _ in range(2):
            actual = b''.join(self.exchange(b,i==0) for i,b in enumerate(blocks))
            if actual != expected:
                raise ValueError('Renderer stream/reset mismatch')


def run(folder, dll, profile, traced):
    with subprocess.Popen(['dotnet',dll,'reference-pipe',profile],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as process:
        renderer = Renderer(process)
        renderer.verify(dll,profile)
        result = replay(folder,4,traced,renderer)
        process.stdin.close()
        if process.wait(timeout=10) or len(renderer.latency) != result['emitted']:
            raise RuntimeError('Renderer completion mismatch')
    result.update(reference_parity_blocks=480,active=renderer.active,
                  conversion_and_pipe_ms=stats(renderer.roundtrip),
                  scheduled_first_sample_to_reply_ms=stats(renderer.latency),
                  over_next_tick=sum(t>30 for t in renderer.latency))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for key in ('folder','dll','profile'):
        parser.add_argument(key,type=Path)
    parser.add_argument('--traced',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(**vars(args)),indent=2))
