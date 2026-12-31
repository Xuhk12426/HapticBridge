"""Paced 5 ms worker replay. No capture, output, OS priority or physical I/O."""
import argparse
import io
import json
from pathlib import Path
from queue import Queue, Empty, Full
import threading
import time
import torch
from causal_separator import Stream
from deadline_replay import Playout
from subband_latency import stats
from train_preliminary import make_model, sha, canonical


def replay(folder, delay=3, traced=False, renderer=None):
    torch.set_num_threads(1)
    report=json.loads((folder/'subband.json').read_bytes())
    data=(folder/'subband.pt').read_bytes()
    if sha(data)!=report['checkpoint']:
        raise ValueError('checkpoint mismatch')
    cp=torch.load(io.BytesIO(data),map_location='cpu',weights_only=True)
    if sha(canonical(report['config']))!=cp['config_sha256']:
        raise ValueError('config mismatch')
    model=make_model('subband',16).eval()
    model.load_state_dict(cp['model'])
    error=None
    if traced:
        from traced_hop import checked_graph
        model,error=checked_graph(model)
    stream=Stream(model)
    play=Playout(delay)
    inputs=Queue(maxsize=3)
    outputs=Queue(maxsize=3)
    done=threading.Event()
    errors=[]
    times=[]
    overflows=0

    @torch.inference_mode()
    def worker():
        nonlocal overflows
        expected=None
        try:
            while not done.is_set():
                item=inputs.get()
                if item is None:
                    break
                epoch,i,x=item
                if (epoch,i)!=expected:
                    stream.reset()
                    pending=x[:,:0]
                    index=i
                expected=(epoch,i+1)
                start=time.perf_counter()
                y=stream.push(x[None]).samples[0,2]
                pending=torch.cat([pending,y],-1)
                while pending.size(-1)>=240:
                    try:
                        outputs.put_nowait((epoch,index,pending[:,:240].clone()))
                    except Full:
                        overflows+=1
                    pending=pending[:,240:]
                    index+=1
                times.append((time.perf_counter()-start)*1000)
        except Exception as exc:
            errors.append(exc)

    torch.manual_seed(41)
    blocks=torch.randn(2000,2,240)*.02
    if renderer is not None:
        from renderer_fixture import fixture
        burst = fixture()[0].reshape(2,-1,240).transpose(0,1).float()/32768
        blocks = burst.repeat(5,1,1)[:1000].repeat(2,1,1)
    thread=threading.Thread(target=worker,daemon=True)
    thread.start()
    start=time.perf_counter()
    dropped=late=peak=emitted=0
    lags=[]
    for i,x in enumerate(blocks):
        due=start+i*.005
        time.sleep(max(0,due-time.perf_counter()))
        lags.append((time.perf_counter()-due)*1000)
        if i==1000:
            play.reset()
            previous=-1
        if i==0:
            previous=-1
        for _ in range(3):
            try:
                item=outputs.get_nowait()
            except Empty:
                break
            late+=int(not play.submit(*item))
        result=play.tick(x)
        if result is not None:
            epoch,index,z=result
            if epoch!=play.epoch or index!=previous+1:
                raise ValueError('stale or repeated output')
            previous=index
            emitted+=1
        try:
            inputs.put_nowait((play.epoch,i%1000,x))
        except Full:
            dropped+=1
        peak=max(peak,inputs.qsize())
        if renderer is not None and result is not None:
            renderer.measure(z,index==0,due-(delay+1)*.005)
        if i==999:
            first_misses=play.missed
    done.set()
    try:
        inputs.put_nowait(None)
    except Full:
        pass
    thread.join(timeout=5)
    if thread.is_alive() or errors:
        raise RuntimeError(errors)
    return dict(traced=traced,graph_max_error=error,checkpoint=report['checkpoint'],ticks=len(blocks),emitted=emitted,
                delay_ms=5*delay,discarded_tail_per_epoch=delay,peak_input_queue=peak,
                dropped_inputs=dropped,output_overflow=overflows,stale_or_invalid=late,
                fallback=first_misses+play.missed,worker_ms=stats(times),wake_ms=stats(lags))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument("--delay",type=int,choices=(3,4),default=3)
    parser.add_argument('--traced',action='store_true')
    args=parser.parse_args()
    print(json.dumps(replay(args.folder,args.delay,args.traced),indent=2))
