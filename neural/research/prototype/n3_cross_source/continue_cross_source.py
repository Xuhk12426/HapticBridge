"""Exact resume from a private N3 cross_source checkpoint.
Use only after independent development evaluation justifies continuation;
do not use sealed test scores. Separate fresh output, no overwrite.
"""
import argparse, pathlib, json, os, numpy as np, torch
import cross_source as x
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--checkpoint',type=pathlib.Path,required=True);p.add_argument('--checkpoint-sha',required=True);p.add_argument('--preflight',type=pathlib.Path,required=True);p.add_argument('--preflight-sha',required=True);p.add_argument('--target-update',type=int,required=True);p.add_argument('--dotnet',default=os.environ.get('HB_N3_DOTNET','dotnet'));p.add_argument('--renderer',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/bin/Release/net10.0/NeuralLab.dll');p.add_argument('--n3',type=pathlib.Path,default=x.REPO/'tests/NeuralN3Lab/bin/Release/net10.0/NeuralN3Lab.dll');p.add_argument('--profile',type=pathlib.Path,default=x.REPO/'tests/NeuralLab/static.json')
 a=p.parse_args();torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.use_deterministic_algorithms(True);a.output.mkdir(mode=0o700,parents=False,exist_ok=False)
 assert x.sha(a.checkpoint.read_bytes())==a.checkpoint_sha and x.sha(a.preflight.read_bytes())==a.preflight_sha
 ck=torch.load(a.checkpoint,weights_only=True,map_location='cpu');step0=ck['step'];assert 0<step0<a.target_update and a.target_update%24==0
 pin=x.identity(a);train=x.collect(a,'train');geo=x.geometry(train);report=dict(renderer=pin,script_sha=x.sha(pathlib.Path(x.__file__).read_bytes()),train_rows=x.serial_rows(train),geometry=geo,scope='Train-only source-specific proxy geometry; no heldout access',bound=x.BOUND)
 assert ck['report']==report and json.loads(a.preflight.read_bytes())==json.loads(json.dumps(report))
 groups={d:{} for d in ('printer','offis')}
 for r in train:
  if r['windows']:groups[r['domain']].setdefault(r['family'],[]).append(r)
 head=x.model();fixed=torch.nn.Parameter(torch.zeros(3));opt=torch.optim.Adam(head.parameters(),lr=.001);fo=torch.optim.Adam([fixed],lr=.001)
 head.load_state_dict(ck['model']);fixed.data.copy_(ck['fixed']);opt.load_state_dict(ck['optimizer']);fo.load_state_dict(ck['fixed_optimizer']);torch.set_rng_state(ck['rng']);losses=ck['losses'];assert [v['step'] for v in losses]==list(range(1,step0+1))
 initial={k:v.detach().clone() for k,v in head.named_parameters()}
 for step in range(step0+1,a.target_update+1):
  opt.zero_grad();fo.zero_grad();l=[];f=[]
  for d,fams in groups.items():
   family=sorted(fams)[(step-1)%len(fams)];r=fams[family][(step-1)//len(fams)%len(fams[family])];e=torch.tensor(r['e'],dtype=torch.float32);ws=r['windows']
   _,_,details=head(e[None],return_details=True);g=details['gain'][0];fg=x.gains_fixed(fixed,e);l.append(x.loss_case(r,e,g,ws));f.append(x.loss_case(r,e,fg,ws))
  ll=torch.stack(l).mean();ff=torch.stack(f).mean();ll.backward();ff.backward()
  if any(v.grad is None or not torch.isfinite(v.grad).all() for v in head.parameters()):raise ValueError('Invalid gradient')
  gn=float(torch.nn.utils.clip_grad_norm_(head.parameters(),5.,error_if_nonfinite=True));opt.step();fo.step();losses.append(dict(step=step,tcn=float(ll.detach()),fixed=float(ff.detach()),grad=gn,domain_losses=[float(z.detach()) for z in l]))
  if step%24==0:
   cp=a.output/f'checkpoint-{step}.pt';part=cp.with_suffix('.partial');torch.save(dict(model=head.state_dict(),optimizer=opt.state_dict(),fixed=fixed.detach(),fixed_optimizer=fo.state_dict(),step=step,losses=losses,rng=torch.get_rng_state(),report=report,parent_checkpoint_sha=a.checkpoint_sha),part);os.chmod(part,0o600);part.rename(cp);print(step,losses[-1],flush=True)
 dev=x.collect(a,'dev');results=[]
 for r in train+dev:
  e=torch.tensor(r['e'],dtype=torch.float32)
  with torch.inference_mode():
   _,_,d=head(e[None],return_details=True);g=d['gain'][0];fg=x.gains_fixed(fixed,e);parts=[];state=None
   for i in range(0,len(e),37):_,state,z=head(e[None,i:i+37],state,True);parts.append(z['gain'])
   parity=float((torch.cat(parts,dim=1)[0]-g).abs().max())
  outputs={}
  for name,gs in [('identity',torch.ones_like(g)),('fixed',fg),('tcn',g)]:
   actual=r['ref'] if name=='identity' else x.run(a,'--continuous-render',x.projection(r['e'],gs.detach().numpy()))
   outputs[name]=dict(digital=x.digital_metric(r['ref'],actual),actual_shape=x.actual_shape_metric(actual,r),evidence_shape_mae=float(np.mean([np.abs(x.shape_pred(e,gs,lo,hi).detach().numpy()[None]-t).mean() for lo,hi,t,q in r['windows']])) if r['windows'] else None,minimum_gain=float(gs.min()),maximum_gain=float(gs.max()))
  results.append(dict(domain=r['domain'],family=r['family'],name=r['name'],split='dev' if any(r is v for v in dev) else 'train',windows=len(r['windows']),parity=parity,outputs=outputs))
 x.write_json(a.output/'result.json',dict(scope='Continuation of exploratory source-specific relative proxy; no calibrated haptic or strict timing claim; test sealed.',parent_checkpoint_sha=a.checkpoint_sha,initial_update=step0,updates=a.target_update,losses=losses,results=results,params_changed={k:bool((v.detach()!=initial[k]).any()) for k,v in head.named_parameters()},renderer=pin))
if __name__=='__main__':main()
