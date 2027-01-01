"""Light fixture tests of objective algebra, plan coverage and leakage guard."""
import hashlib
from unittest.mock import patch

import pytest
import torch

from n1_mixture_objective_audit import clean_mean_role_errors
from train_n1_mixture_fork import normalized_role_errors
from train_n1_easy_objective_fork import build_easy


def test_isolated_energy_objective_and_gradients_exact():
    target=torch.tensor([[[1.,.5,-.25],[0.,0.,0.]],[[0.,0.,0.],[.5,1.,-.5]]])
    x=target.sum(1);p=torch.tensor([[[.8,.6,-.1],[.2,-.1,-.15]],[[.1,.1,.1],[.4,.9,-.6]]],requires_grad=True)
    old=normalized_role_errors(p,target,x.square().sum(1),(2,)).mean()
    new=clean_mean_role_errors(p,target,x.square().sum(1),(2,)).mean()
    assert torch.equal(old,new)
    assert torch.equal(torch.autograd.grad(old,p,retain_graph=True)[0],torch.autograd.grad(new,p)[0])


def test_small_role_and_destructive_cancellation_do_not_diverge():
    t=torch.tensor([[[1.,-.5],[1.e-7,-5.e-8]]]);p=torch.zeros_like(t,requires_grad=True)
    assert float(clean_mean_role_errors(p,t,t.sum(1).square().sum(1),(2,)).mean().detach())<=2.
    # A quiet-source false prediction, not merely zero prediction, triggers
    # the old unbounded inverse-role energy coefficient.
    p2=t.flip(1).clone().requires_grad_(True)
    old=normalized_role_errors(p2,t,t.sum(1).square().sum(1),(2,)).mean()
    new=clean_mean_role_errors(p2,t,t.sum(1).square().sum(1),(2,)).mean()
    assert old>1e10 and new<=2.
    t2=torch.tensor([[[1.,-1.],[-1.,1.]]])
    assert torch.isfinite(clean_mean_role_errors(torch.zeros_like(t2),t2,t2.sum(1).square().sum(1),(2,))).all()


def test_isolated_parity_when_independent_energy_reductions_differ_by_ulps():
    # Reproduce real observed float32 sum discrepancy without relying on FFT
    # backend/layout variation. Legacy absent-role input energy must survive.
    target=torch.tensor([[[1.,.5,-.25],[0.,0.,0.]]])
    energy=target.sum(1).square().sum(1)
    mixed_energy=torch.nextafter(energy,torch.full_like(energy,float('inf')))
    p=torch.tensor([[[.8,.6,-.1],[.2,-.1,-.15]]],requires_grad=True)
    old=normalized_role_errors(p,target,mixed_energy,(2,)).mean()
    new=clean_mean_role_errors(p,target,mixed_energy,(2,)).mean()
    assert torch.equal(old,new)
    assert torch.equal(torch.autograd.grad(old,p,retain_graph=True)[0],torch.autograd.grad(new,p)[0])


def test_equal_level_preserves_mixed_scale_and_arithmetic_harmonic_bound():
    # Complementary residual: both error numerators must be equal. Equal
    # energy old and new match exactly, imbalanced coefficient ratio is
    # 4*E_dx*E_fx/(E_dx+E_fx)^2, here E_fx/E_dx=1/4.
    for f,expected in ((1.,1.),(.5,.64)):
        t=torch.tensor([[[1.,0.],[0.,f]]]);x=t.sum(1)
        err=torch.tensor([[[.25,.125],[-.25,-.125]]])
        pred=(t+err).requires_grad_(True)
        old=normalized_role_errors(pred,t,x.square().sum(1),(2,)).mean()
        new=clean_mean_role_errors(pred,t,x.square().sum(1),(2,)).mean()
        assert float((new/old).detach())==pytest.approx(expected,rel=1e-6)
        if f==1:
            assert torch.equal(old,new)
            assert torch.equal(torch.autograd.grad(old,pred,retain_graph=True)[0],torch.autograd.grad(new,pred)[0])


def fixture():
    def source(role,i):return {'id':f'{role}-{i}','component':f'{role}-{i}','role':role,'gain_db':0}
    d=[{'primary':source('dx',i),'donor':source('fx',i),'pair':{'shared_active_blocks':40},'mixed':True}
       for i in range(8)]
    replay=[{'primary':source(role,i),'target_sha256':f'{role}-replay-{i}','mixed':False}
            for role in ('dx','fx','mx') for i in range(8,16)]
    diag=[{'primary':source('dx',i),'donor':source('fx',i)} for i in range(20,26)]
    return {'realized':{'updates':[
        {'step':1,'mixed':True,'batch':d},
        {'step':2,'mixed':False,'batch':replay}],
        'diagnostic_pairs':diag}}


def remixture_stub(bank,c,ratio):
    h=hashlib.sha256((c['primary']['id']+str(ratio)).encode()).hexdigest()
    return ({**c,'pair':{'requested_ratio_db':ratio},'target_sha256':h,
             'easy_score_support':{'waveform_fx_dx_db':ratio,'spectral_fx_dx_db':ratio}},None)


def test_fixed_plan_equal_exposure_and_replay_no_hard_ratios():
    with patch('train_n1_easy_objective_fork.remixture',side_effect=remixture_stub):
        plan=build_easy({},fixture())
    assert len(plan['updates'])==96
    assert sum(x['mixed'] for x in plan['updates'])==48
    assert set(plan['mixed_case_visits'].values())=={12}
    assert len(plan['mixed_case_visits'])==16
    assert set(c['pair']['requested_ratio_db'] for c in plan['fixed_pairs'])=={0,-6}
    assert plan['isolated_replay_role_counts']=={'dx':96,'fx':84,'mx':12}


def test_historic_excluded_family_rejected_before_replay():
    p=fixture();p['realized']['updates'][0]['batch'][0]['primary']['component']='dx-20'
    with patch('train_n1_easy_objective_fork.remixture',side_effect=remixture_stub):
        with pytest.raises(ValueError,match='holdout leaked'):build_easy({},p)
