"""Tiny numerical diagnostics only; no real DnR, CUDA or full model forward."""
import unittest,torch
from diagnose_device_parity import l1_cotangents,targets,sign_disagreement,fp64_adam_coordinate,quantiles,gradient_summary
from model import Estimates,waveform_loss

class DiagnosticTests(unittest.TestCase):
    def test_weighted_l1_cotangent_matches_autograd_including_fourth_output(self):
        stems=torch.tensor([[[[1.,0.]],[[2.,1.]],[[3.,-1.]]]]).expand(1,3,2,2).clone()
        ref=targets(stems);outs={k:(v+torch.tensor([[[.5,0.]]])).clone().requires_grad_(True) for k,v in ref.items()};est=Estimates(*[outs[k] for k in ('speech','music','sfx','non_speech')]);loss,_=waveform_loss(est,stems);loss.backward();cot=l1_cotangents(outs,stems)
        for k in outs:self.assertTrue(torch.equal(outs[k].grad,cot[k]),k)
    def test_sign_crossing_within_actual_discrepancy(self):
        stems=torch.zeros(1,3,1,3);a={k:torch.tensor([[[-.1,0.,.3]]]) for k in ('speech','music','sfx','non_speech')};b={k:torch.tensor([[[.1,.1,.31]]]) for k in a};r=sign_disagreement(a,b,stems)
        for row in r.values():self.assertEqual(row['sign_disagreements'],2);self.assertEqual(row['strict_sign_reversals'],1);self.assertEqual(row['one_zero_disagreements'],1);self.assertEqual(row['cpu_residual_outside_actual_forward_discrepancy_count'],0);self.assertEqual(row['gpu_residual_outside_actual_forward_discrepancy_count'],0)
    def test_scalar_adam_fp64_reconstruction_with_actual_fp32_updates(self):
        p=torch.nn.Parameter(torch.tensor([.5,-.25]));opt=torch.optim.Adam([p],lr=1e-4,foreach=False,fused=False);p.grad=torch.tensor([.1,-.2]);opt.step();theta=p.detach().clone();m=opt.state[p]['exp_avg'].clone();v=opt.state[p]['exp_avg_sq'].clone();grad=torch.tensor([.2,-.1]);p.grad=grad;opt.step()
        for i in range(2):
            r=fp64_adam_coordinate(float(theta[i]),float(m[i]),float(v[i]),float(grad[i]),2,1e-4,.9,.999,1e-8,float(p.detach()[i]),float(opt.state[p]['exp_avg'][i]),float(opt.state[p]['exp_avg_sq'][i]));self.assertTrue(r['rounding_explained']);self.assertLessEqual(r['reconstruction_abs_error'],r['allowed_abs_error'])
    def test_gradient_summary_reports_stage_and_layers(self):
        a={'stage1.w':torch.tensor([1.,2.]),'stage2.w':torch.tensor([3.])};b={k:v.clone() for k,v in a.items()};self.assertTrue(gradient_summary(a,b)['strict_gradient_limits_pass']);b['stage2.w']+=.1;self.assertFalse(gradient_summary(a,b)['strict_gradient_limits_pass'])

if __name__=='__main__':unittest.main()
