"""Research-only full trained N1→N2 causal stream and digital renderer A/B.

Run the actual benchmark only with dedicated CPU after training. N1/N2 are
exact independently evaluated expanded-Phase1 checkpoints (possibly NO-GO);
their independent selection does NOT imply integrated model quality. No N3,
product route, capture, device output, activation or production training.
"""
import argparse,hashlib,io,json,os,resource,subprocess,tempfile,threading,time
from pathlib import Path
from queue import Queue,Empty,Full

import numpy as np
import torch
import continue_expanded_curriculum as contract
from train_preliminary import renderer_identity
from train_expanded_curriculum import sha
from n1_n2_poc import TwoStageCascade
from causal_separator import Stream,full_sequence,pcm16_checked,FRAME,HOP,MAX_LOOKAHEAD_SAMPLES
from traced_hop import TracedHop
from traced_available_hops import TracedAvailableHops,AvailableHopStream
from audit_actual_streaming import stats_ns,run as eager_run
from audit_available_hops import run_pair
from deadline_replay import Playout
from digital_replay import Renderer
from on_demand_curriculum import SourceBank,OnDemandGenerator,GeneratorConfig,canonical,digest

BLOCK=240;RATE=48000;PERIOD_NS=5_000_000;QUEUE_CAPACITY=3
# Each exact ordered non-multiscale Head has four past hops. N2 sees N1's
# residual, so cascaded history is eight hops. Earliest WOLA window touching
# an output sample also needs FRAME-HOP preceding samples. Round up to whole
# renderer blocks; use aligned raw fallback until that history is rebuilt.
CASCADE_PAST_FRAMES=8
WARMUP_SAMPLES=CASCADE_PAST_FRAMES*HOP+(FRAME-HOP)
def warmup_blocks(phase):
    if not 0<=phase<HOP:raise ValueError('Invalid STFT alignment phase')
    # Earliest model+WOLA frame begins at a global hop boundary and must
    # start after the actual post-gap source sample, not alignment zeros.
    first_eligible=((WARMUP_SAMPLES+phase+HOP-1)//HOP)*HOP-phase
    return (first_eligible+BLOCK-1)//BLOCK

def selection_due(start_ns,index,delay):return start_ns+(index+delay+1)*PERIOD_NS

def prediction_before_deadline(completed_ns,start_ns,index,delay):
    return completed_ns<=selection_due(start_ns,index,delay)


def read_checkpoint(path,expected,stage,dev_plan,base_hashes,renderer_pin):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('Exact checkpoint SHA mismatch')
    state=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
    cfg,_,ev=contract.contract_parent(state,stage,dev_plan.read_bytes(),base_hashes,
                                     contract.source_hashes(),renderer_pin)
    if state['step']!=200:raise ValueError('Expected preregistered evaluated200 checkpoint')
    return state['model'],{'stage':stage,'sha256':expected,'global_step':cfg['parent_step']+state['step'],
        'frozen_original_dev_plan_sha256':state['panel_sha256'],'phase1_component_pass':ev['phase1_component_pass'],
        'phase1_component_checks':ev['phase1_component_checks']}


class Assembler:
    """Convert aligned WOLA outputs to fixed 240-sample source-indexed blocks."""
    def reset(self,source_index,alignment_discard=0):
        if source_index<0 or not 0<=alignment_discard<HOP:raise ValueError('Invalid capture index or alignment discard')
        self.origin=source_index*BLOCK
        self.discard=alignment_discard
        self.emitted_samples=0
        self.pending=None
        self.next_index=source_index

    def push(self,block):
        wave=block.samples[0,2]
        if block.start!=self.emitted_samples or wave.ndim!=2 or wave.size(0)!=2:
            raise ValueError('Unexpected WOLA timestamp/shape')
        drop=max(0,min(wave.size(-1),self.discard-block.start))
        self.emitted_samples+=wave.size(-1)
        wave=wave[...,drop:]
        self.pending=wave.clone() if self.pending is None else torch.cat((self.pending,wave),-1)
        out=[]
        while self.pending.size(-1)>=BLOCK:
            out.append((self.next_index,self.pending[:,:BLOCK].contiguous().clone()))
            self.pending=self.pending[:,BLOCK:]
            self.next_index+=1
        # Bound backing allocation independent of long caller chunk size.
        self.pending=self.pending.clone()
        if self.next_index*BLOCK+self.pending.size(-1)!=self.origin+max(0,self.emitted_samples-self.discard):
            raise ValueError('Reblocking timestamp mismatch')
        return out


def storage_bytes(value):
    """Unique actual tensor backing stores, not model or allocator-reserved RSS."""
    seen={}
    def visit(x):
        if isinstance(x,torch.Tensor):
            s=x.untyped_storage();seen[(str(x.device),s.data_ptr())]=s.nbytes()
        elif isinstance(x,(tuple,list)):
            for y in x:visit(y)
        elif isinstance(x,dict):
            for y in x.values():visit(y)
    visit(value)
    return sum(seen.values())


def stream_storage(stream,assembler):
    return storage_bytes((stream.analysis,stream.ola,stream.den,stream.window,stream.states,assembler.pending))


def allocation_diagnostic(factory,x):
    """Separate 16-callback allocation profiler, excluded from latency timings."""
    st=factory();a=Assembler();a.reset(0)
    for i in range(8):a.push(st.push(x[...,i*BLOCK:(i+1)*BLOCK]))
    max_store=0
    with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU],profile_memory=True) as prof:
        for i in range(8,24):
            a.push(st.push(x[...,i*BLOCK:(i+1)*BLOCK]))
            max_store=max(max_store,stream_storage(st,a))
    events=prof.events()
    # Self accounting avoids inclusive parent/child double attribution. This
    # is profiler-attributed positive bytes/events, not allocator calls or RSS.
    positive=[v.self_cpu_memory_usage for v in events if v.self_cpu_memory_usage>0]
    return {'callbacks':16,'positive_self_cpu_memory_bytes':sum(positive),'positive_self_events':len(positive),
            'largest_positive_self_bytes':max(positive,default=0),'maximum_persistent_stream_tensor_storage_bytes':max_store,
            'scope':'separate PyTorch CPU memory profiler; allocator reserve/Python/.NET/process queue overhead not counted'}


def actual_renderer_parity(renderer,pcm,replies):
    dll,profile,dotnet=renderer
    with tempfile.TemporaryDirectory(prefix='hb-actual-stream-') as t:
        source=Path(t)/'selected.pcm';output=Path(t)/'rendered.pcm'
        source.write_bytes(pcm)
        subprocess.run([dotnet,str(dll),'reference',str(source),str(output),str(profile)],check=True,timeout=45,stdout=subprocess.DEVNULL)
        expected=output.read_bytes()
    if expected!=replies:raise ValueError('Actual selected route pipe/file renderer disagreement')
    return digest(replies)


def paced_run(factory,x,renderer,delay):
    """Fixed synthetic capture clock using actual recorded samples/renderer.

    Producer selects aligned neural or unchanged raw fallback via existing
    Playout. Worker gaps reset causal state, never splice history across loss.
    Synchronous research renderer is on consumer only; measure actual pipe
    response but do not claim a hardware/production callback implementation.
    """
    if x.shape[0:2]!=(1,2) or x.shape[-1]%BLOCK or delay not in (3,4):raise ValueError('Invalid capture geometry/delay')
    play=Playout(delay);inputs=Queue(maxsize=QUEUE_CAPACITY);outputs=Queue(maxsize=QUEUE_CAPACITY)
    done=threading.Event();errors=[];worker_rows=[];main_rows=[]
    counters={'dropped_inputs':0,'output_overflow':0,'stale_or_invalid':0,'worker_resets':0,'peak_input_queue_observed':0,'peak_output_queue_observed':0,'peak_raw_blocks_observed':0,'peak_ready_blocks_observed':0,'scheduled_late_predictions_rejected':0,'startup_cold_predictions_blocked':0,'gap_cold_predictions_blocked':0,'gap_grid_alignment_prefix_samples':0,'max_cold_history_fallback_blocks':0}
    st=factory();asm=Assembler()
    @torch.inference_mode()
    def work():
        previous=None;reset_origin=None;first_reset=True;warm=0
        try:
            while not done.is_set():
                try:item=inputs.get(timeout=.05)
                except Empty:continue
                if item is None:break
                epoch,i,wave,captured=item
                if previous!=(epoch,i-1):
                    st.reset();phase=(i*BLOCK)%HOP;asm.reset(i,phase);counters['worker_resets']+=1
                    reset_origin=i;first_reset=(i==0);warm=warmup_blocks(phase)
                    counters['max_cold_history_fallback_blocks']=max(counters['max_cold_history_fallback_blocks'],warm)
                    if phase:
                        # Advance to the original global STFT grid. No unknown
                        # history is reconstructed; this synthetic alignment
                        # prefix is entirely discarded and cold effects blocked.
                        discarded=asm.push(st.push(wave.new_zeros(1,2,phase)))
                        if discarded:raise ValueError('Unexpected output from gap grid alignment prefix')
                        counters['gap_grid_alignment_prefix_samples']+=phase
                previous=epoch,i
                t=time.perf_counter_ns();blocks=asm.push(st.push(wave[None]));service=time.perf_counter_ns()-t
                for j,out in blocks:
                    if j-reset_origin<warm:
                        counters['startup_cold_predictions_blocked' if first_reset else 'gap_cold_predictions_blocked']+=1
                        continue
                    try:outputs.put_nowait((epoch,j,out,time.perf_counter_ns()))
                    except Full:counters['output_overflow']+=1
                    counters['peak_output_queue_observed']=max(counters['peak_output_queue_observed'],outputs.qsize())
                worker_rows.append({'capture_index':i,'service_ns':service,'worker_start_after_capture_ns':t-captured,'completed_blocks':len(blocks)})
        except Exception as e:errors.append(repr(e));done.set()
    dll,profile,dotnet=renderer
    selected=[];replies=[];emitted=0;next_index=0;ready_completion={}
    with subprocess.Popen([dotnet,str(dll),'reference-pipe',str(profile)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as process:
        pipe=Renderer(process)
        # Startup IPC is outside measurement, reset again at actual first block.
        pipe.exchange(bytes(960),True)
        thread=threading.Thread(target=work,daemon=True);thread.start()
        start=time.perf_counter_ns()
        try:
            for i,offset in enumerate(range(0,x.shape[-1],BLOCK)):
                # Tick is when final sample of newly captured 5 ms block is due.
                due=start+(i+1)*PERIOD_NS
                wait=due-time.perf_counter_ns()
                if wait>0:time.sleep(wait/1e9)
                wake=time.perf_counter_ns()
                if errors:raise ValueError(errors)
                wave=x[0,:,offset:offset+BLOCK].contiguous().clone()
                for _ in range(QUEUE_CAPACITY):
                    try:epoch,j,out,completed=outputs.get_nowait()
                    except Empty:break
                    if not prediction_before_deadline(completed,start,j,delay):
                        counters['scheduled_late_predictions_rejected']+=1
                        continue
                    accepted=play.submit(epoch,j,out)
                    counters['stale_or_invalid']+=int(not accepted)
                    if accepted:ready_completion[j]=completed
                previous_missed=play.missed;result=play.tick(wave)
                try:inputs.put_nowait((play.epoch,i,wave,wake))
                except Full:counters['dropped_inputs']+=1
                counters['peak_input_queue_observed']=max(counters['peak_input_queue_observed'],inputs.qsize())
                counters['peak_raw_blocks_observed']=max(counters['peak_raw_blocks_observed'],len(play.raw))
                counters['peak_ready_blocks_observed']=max(counters['peak_ready_blocks_observed'],len(play.ready))
                row={'capture_index':i,'wake_ns':wake-start,'due_ns':due-start,'wake_lateness_ns':max(0,wake-due)}
                if result is not None:
                    epoch,j,out=result
                    if epoch!=play.epoch or j!=next_index:raise ValueError('Selected route emitted stale/reordered block')
                    fallback=play.missed>previous_missed
                    completed=ready_completion.pop(j,None)
                    if not fallback and (completed is None or not prediction_before_deadline(completed,start,j,delay)):
                        raise ValueError('Neural selection completed after scheduled deadline')
                    if fallback and completed is not None:raise ValueError('Fallback with unexpected ready timestamp')
                    if fallback and not torch.equal(out,x[0,:,j*BLOCK:(j+1)*BLOCK]):raise ValueError('Raw fallback timeline misalignment')
                    t=time.perf_counter_ns();pcm=pcm16_checked(out[None]).numpy().transpose(0,2,1).astype('<i2').tobytes()
                    reply=pipe.exchange(pcm,j==0);end=time.perf_counter_ns()
                    selected.append(pcm);replies.append(reply);emitted+=1;next_index+=1
                    row.update(selected_index=j,fallback=fallback,renderer_conversion_pipe_ns=end-t,
                        first_scheduled_sample_to_reply_ns=end-(start+j*PERIOD_NS),
                        reply_offset_from_selection_due_ns=end-due,reply_after_next_tick=end>due+PERIOD_NS,
                        renderer_active=bool(any(reply)),
                        prediction_completion_from_selection_due_ns=None if completed is None else completed-due)
                row['main_service_ns']=time.perf_counter_ns()-wake;main_rows.append(row)
        finally:
            done.set()
            try:inputs.put_nowait(None)
            except Full:pass
            thread.join(timeout=10)
            process.stdin.close()
        if thread.is_alive() or errors:raise ValueError('Worker termination failure '+str(errors))
        if process.wait(timeout=30):raise ValueError('Actual renderer failed')
    if emitted!=x.shape[-1]//BLOCK-delay:raise ValueError('Capture/selected block accounting drift')
    pcm=b''.join(selected);reply=b''.join(replies)
    parity=actual_renderer_parity(renderer,pcm,reply)
    rr=[r for r in main_rows if 'selected_index' in r]
    return counters|{'ticks':len(main_rows),'selected_blocks':emitted,'neural_blocks':emitted-play.missed,'fallback_blocks':play.missed,
        'discarded_tail_blocks_at_session_end':delay,'scheduled_playout_delay_ms':delay*5,
        'first_sample_capture_plus_fixed_playout_ms':(delay+1)*5,
        'causal_past_frames':CASCADE_PAST_FRAMES,'cold_history_grid_aligned_samples':WARMUP_SAMPLES,'cold_history_fallback_blocks_range':[warmup_blocks(0),max(warmup_blocks(p) for p in range(HOP))],
        'queue_capacity_each':QUEUE_CAPACITY,'bounded_waveform_queue_bytes_each':QUEUE_CAPACITY*BLOCK*2*4,
        'accepted_capture_inputs':len(main_rows)-counters['dropped_inputs'],'completed_worker_inputs':len(worker_rows),
        'accepted_but_unprocessed_at_stop':len(main_rows)-counters['dropped_inputs']-len(worker_rows),
        'uncollected_prediction_blocks_at_stop':outputs.qsize(),
        'worker_service':stats_ns([r['service_ns'] for r in worker_rows]) if worker_rows else {'count':0},
        'worker_start_after_capture':stats_ns([r['worker_start_after_capture_ns'] for r in worker_rows]) if worker_rows else {'count':0},
        'capture_wake_lateness':stats_ns([r['wake_lateness_ns'] for r in main_rows]),
        'main_service':stats_ns([r['main_service_ns'] for r in main_rows]),
        'renderer_conversion_and_pipe':stats_ns([r['renderer_conversion_pipe_ns'] for r in rr]),
        'scheduled_first_sample_to_renderer_reply':stats_ns([r['first_scheduled_sample_to_reply_ns'] for r in rr]),
        'renderer_replies_after_selection_next_tick':sum(r['reply_after_next_tick'] for r in rr),
        'renderer_active_blocks':sum(r['renderer_active'] for r in rr),'actual_selected_pipe_file_parity_sha256':parity,
        'raw_selected_pcm_sha256':digest(pcm),'renderer_selection_records':main_rows,'worker_records':worker_rows,
        'scope':'synthetic paced capture clock on real source audio, actual digital renderer, fixed-delay aligned fallback; no device or transport'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index',type=Path,action='append',required=True)
    for k in ('n1-checkpoint','n2-checkpoint','n1-dev-plan','n2-dev-plan','renderer-dll','renderer-profile','receipt'):
        p.add_argument('--'+k,type=Path,required=True)
    for k in ('n1-sha256','n2-sha256','dotnet'):p.add_argument('--'+k,required=True)
    p.add_argument('--delay',type=int,choices=(3,4),default=3)
    p.add_argument('--validate-only',action='store_true')
    p.add_argument('--allocation-profile',action='store_true')
    p.add_argument('--input-preflight',type=Path);p.add_argument('--input-preflight-sha256')
    p.add_argument('--dedicated-cpu-confirmed',action='store_true',help='Explicitly confirm primary training jobs are no longer active')
    a=p.parse_args()
    if a.receipt.exists() or any(a.receipt.with_name(a.receipt.stem+'.'+v+'.json').exists() for v in ('unpaced','paced-t1','paced-available')):raise ValueError('Fresh immutable receipt and stage checkpoints required')
    if not a.validate_only and not a.dedicated_cpu_confirmed:raise ValueError('Do not run actual tracing/inference while training is active')
    if not a.validate_only and not all((a.input_preflight,a.input_preflight_sha256)):raise ValueError('Exact input-only preflight required for actual benchmark')
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True)
    renderer=(a.renderer_dll.resolve(strict=True),a.renderer_profile.resolve(strict=True),a.dotnet)
    pin=renderer_identity(renderer);base_hashes=[sha(f) for f in a.index]
    n1,b1=read_checkpoint(a.n1_checkpoint,a.n1_sha256,'n1',a.n1_dev_plan,base_hashes,pin)
    n2,b2=read_checkpoint(a.n2_checkpoint,a.n2_sha256,'n2',a.n2_dev_plan,base_hashes,pin)
    model=TwoStageCascade(width=48,multiscale=False,frequency_layout='ordered').eval()
    model.n1.load_state_dict(n1,strict=True);model.n2.load_state_dict(n2,strict=True)
    bank=SourceBank.from_indexes(a.index)
    receipt={'scope':'metadata only, no inference' if a.validate_only else 'independent trained N1/N2 architecture-only actual train-source causal benchmark; not quality qualification',
        'checkpoints':[b1,b2],'source_indexes':bank.indexes,'renderer':pin,'params':sum(k.numel() for k in model.parameters()),
        'torch':str(torch.__version__),'one_torch_thread':True,'frame':FRAME,'hop':HOP,'wola_max_future_samples':MAX_LOOKAHEAD_SAMPLES,
        'renderer_cadence_ms':5,'script_source_files':{k:sha(Path(__file__).with_name(k)) for k in ('audit_trained_cascade_streaming.py','traced_available_hops.py','traced_hop.py','causal_separator.py','n1_n2_poc.py','subband.py','deadline_replay.py','digital_replay.py','on_demand_curriculum.py')}}
    if not a.validate_only:
        sample=OnDemandGenerator(bank,seed=17021,config=GeneratorConfig(context_seconds=(.8,.8),score_seconds=(2.,2.))).sample(
            4,'train',9,roles=('speech','music','effects'),static_stereo=True,diagnostic=True)
        x=torch.from_numpy(sample.mixture.copy()[None]);receipt['sample']=sample.metadata
        source_raw=a.input_preflight.read_bytes()
        if digest(source_raw)!=a.input_preflight_sha256:raise ValueError('Train-source input-only preflight SHA mismatch')
        frozen=json.loads(source_raw)
        if any((frozen['mixture_sha256']!=digest(sample.mixture.tobytes()),frozen['targets_sha256']!=digest(sample.targets.tobytes()),
                frozen['score_start']!=sample.score_start,frozen['score_stop']!=sample.score_stop,
                frozen['samples']!=x.shape[-1],canonical(frozen['metadata'])!=canonical(sample.metadata))):
            raise ValueError('Actual source-only frozen input changed')
        receipt['input_only_preflight_sha256']=a.input_preflight_sha256
        def stage_checkpoint(label):
            dest=a.receipt.with_name(a.receipt.stem+'.'+label+'.json')
            with dest.open('xb') as f:f.write(canonical(receipt))
            dest.chmod(0o600)
            print('stage checkpoint',label,digest(dest.read_bytes()),flush=True)
        with torch.inference_mode():
            t=time.perf_counter_ns();full=full_sequence(model,x);receipt['full_sequence_ns']=time.perf_counter_ns()-t
            mix_error=(full.sum(1)-x).abs().max().item()
            truncated=full_sequence(model,x[...,:sample.score_stop+MAX_LOOKAHEAD_SAMPLES]);prefix_error=(full[...,sample.score_start:sample.score_stop]-truncated[...,sample.score_start:sample.score_stop]).abs().max().item()
            if mix_error>3e-5 or prefix_error>3e-5:raise ValueError('Causal mixture or real-prefix reconstruction mismatch')
            receipt['mixture_consistency_max_abs']=mix_error;receipt['scored_prefix_max_abs']=prefix_error
            t=time.perf_counter_ns();g1=TracedHop(model).eval();t1=time.perf_counter_ns()-t
            t=time.perf_counter_ns();g2=TracedAvailableHops(model).eval();t2=time.perf_counter_ns()-t
            receipt['compile_ns']={'t1':t1,'available':t2}
            factories={'t1':lambda:Stream(g1),'available':lambda:AvailableHopStream(g2)}
            for factory in factories.values():
                st=factory()
                for i in range(16):st.push(x[...,i*BLOCK:(i+1)*BLOCK])
                st.flush()
            receipt['eager']=eager_run(model,x,full)
            receipt['matched_compiled_service']=run_pair(factories['t1'](),factories['available'](),x,full)
            stage_checkpoint('unpaced')
            # Allocation profiler is separate from unpaced/paced service timers.
            receipt['allocation_profile']={}
            if a.allocation_profile:
                for k,f in factories.items():
                    try:receipt['allocation_profile'][k]=allocation_diagnostic(f,x)
                    except Exception as e:receipt['allocation_profile'][k]={'failed':repr(e)}
            else:receipt['allocation_profile']='not executed; bounded waveform queues and process RSS only'
        receipt['paced']={}
        for k,f in factories.items():
            try:receipt['paced'][k]=paced_run(f,x,renderer,a.delay)
            except Exception as e:receipt['paced'][k]={'failed':repr(e)}
            stage_checkpoint('paced-'+k)
        receipt['process_peak_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        receipt['actual_benchmark_complete']=all('failed' not in v for v in receipt['paced'].values()) and (not a.allocation_profile or all('failed' not in v for v in receipt['allocation_profile'].values()))
    with a.receipt.open('xb') as f:f.write(canonical(receipt))
    a.receipt.chmod(0o600)
    print('receipt',digest(a.receipt.read_bytes()),'validate only',a.validate_only)
    if not a.validate_only and not receipt['actual_benchmark_complete']:raise SystemExit(1)
if __name__=='__main__':main()
