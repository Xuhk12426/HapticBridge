"""Matched scheduling sensitivity test. Time is integer microseconds.

Capture and polling are identical between arms. Complete before polling on
ties, then enqueue the current input. Service cost is fixed per input even
after modeled drops. No renderer, audio playback or device interaction.
"""
import argparse
from collections import deque
import hashlib
import io
import json
from pathlib import Path
from time import perf_counter_ns

PERIOD = 5000
BLOCK = 240
PREFIX = 384
HOP = 128


def simulate(service, polls, *, delay=4, capacity=3, epoch_ticks=240):
    if not service or len(service) != len(polls):
        raise ValueError("Provide one service interval per poll")
    if any(type(v) is not int or v < 0 for v in (*service, *polls)):
        raise ValueError("Nonnegative integer microseconds required")
    if any(t < i*PERIOD or (i and polls[i-1] > t) for i, t in enumerate(polls)):
        raise ValueError("Poll before scheduled arrival or inverted order")
    if any(type(v) is not int or v < 1 for v in (capacity, delay, epoch_ticks)):
        raise ValueError("Invalid queue capacity, delay or epoch")
    waiting, replies = deque(), deque()
    ready = set()
    active = None
    previous = -2
    emitted = fallback = dropped = overflow = stale = peak = late = 0
    worst_gap = gap = resets = 0
    choices = hashlib.sha256()
    for tick, now in enumerate(polls):
        while active is not None and active[0] <= now:
            end, job = active
            if job != previous+1 or job % epoch_ticks == 0:
                start = job
                produced = 0
                resets += 1
            previous = job
            # Only completed analysis hops contribute. Discard pre-roll
            # at the beginning and after each gap in accepted input.
            received = BLOCK*(job-start+1)
            available = max(0, (received//HOP)*HOP-PREFIX)//BLOCK
            while produced < available:
                if len(replies) == capacity:
                    overflow += 1
                else:
                    replies.append(start+produced)
                produced += 1
            active = None
            if waiting:
                job = waiting.popleft()
                active = (end+service[job], job)
        epoch_start = tick - tick % epoch_ticks
        target = tick-delay
        if tick == epoch_start:
            ready.clear()
            gap = 0
        while replies:
            block = replies.popleft()
            if block < max(epoch_start, target) or block in ready:
                stale += 1
            else:
                if block >= tick:
                    raise AssertionError("Future reply")
                ready.add(block)
        if target >= epoch_start:
            emitted += 1
            missed = target not in ready
            choices.update(bytes([missed]))
            fallback += missed
            gap = gap+1 if missed else 0
            worst_gap = max(worst_gap, gap)
            ready.discard(target)
            late += now > (tick+1)*PERIOD
        if active is None:
            active = (now+service[tick], tick)
        elif len(waiting) == capacity:
            dropped += 1
        else:
            waiting.append(tick)
        peak = max(peak, len(waiting))
    return dict(emitted=emitted, fallback=fallback, dropped_inputs=dropped,
                output_overflow=overflow, stale=stale, max_waiting=peak,
                longest_fallback_run=worst_gap, processed_resets=resets,
                polls_past_next_tick=late, fallback_sequence_sha256=choices.hexdigest())


def compare(service):
    ideal = [i*PERIOD for i in range(len(service['eager']))]
    burst = []
    for i, scheduled in enumerate(ideal):
        burst.append(max(burst[-1] if burst else 0,
                         scheduled+(20000 if i % 80 == 40 else 0)))
    return {clock: {str(delay): {name: simulate(v, polls, delay=delay)
                                for name, v in service.items()}
                    for delay in (3,4)}
            for clock,polls in [('ideal',ideal),('periodic_20ms_stall',burst)]}


def record(folder):
    import torch
    from causal_separator import Stream
    from renderer_fixture import fixture
    from traced_hop import checked_graph
    from train_preliminary import make_model, canonical, sha

    torch.set_num_threads(1)
    report = json.loads((folder/'subband.json').read_bytes())
    data = (folder/'subband.pt').read_bytes()
    if sha(data) != report['checkpoint']:
        raise ValueError("checkpoint mismatch")
    state = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
    if sha(canonical(report['config'])) != state['config_sha256']:
        raise ValueError("config mismatch")
    model = make_model('subband',16).eval()
    model.load_state_dict(state['model'])
    graph, _ = checked_graph(model)
    streams = dict(eager=Stream(model), traced=Stream(graph))
    pcm = fixture()[0].reshape(2,-1,BLOCK).transpose(0,1).float()/32768
    if len(pcm) != 240:
        raise ValueError("Unexpected fixture length")
    service = {k: [] for k in streams}
    error = 0.
    with torch.inference_mode():
        # Two fresh epochs, reversing the order for each input.
        for epoch in range(2):
            for stream in streams.values():
                stream.reset()
            pending = {k: pcm[0,:,:0] for k in streams}
            for i, x in enumerate(pcm):
                outputs = {}
                for name in sorted(streams, reverse=bool((i+epoch)%2)):
                    t = perf_counter_ns()
                    emitted = streams[name].push(x[None])
                    y = torch.cat((pending[name],emitted.samples[0,2]),dim=-1)
                    chunks = []
                    while y.size(-1) >= BLOCK:
                        chunks.append(y[:,:BLOCK].clone())
                        y = y[:,BLOCK:]
                    pending[name] = y
                    service[name].append((perf_counter_ns()-t+999)//1000)
                    outputs[name] = (emitted.start,emitted.samples)
                a,b = outputs.values()
                if a[0] != b[0] or a[1].shape != b[1].shape:
                    raise ValueError("Output timestamp or shape mismatch")
                if a[1].numel():
                    torch.testing.assert_close(a[1],b[1],atol=2e-6,rtol=0)
                    error = max(error, (a[1]-b[1]).abs().max().item())
    return dict(checkpoint=sha(data),torch=str(torch.__version__),
                max_abs_error=error,service_us=service,results=compare(service))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--record',type=Path)
    modes.add_argument('--verify',type=Path)
    args = parser.parse_args()
    if args.record:
        print(json.dumps(record(args.record),indent=2,allow_nan=False))
    else:
        saved = json.loads(args.verify.read_text())
        if compare(saved['service_us']) != saved['results']:
            raise ValueError("Deterministic replay mismatch")
        print('All eight matched scheduling results reproduced')
