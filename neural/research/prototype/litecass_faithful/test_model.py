"""Deterministic non-music numerical fixtures only; no actual source learning."""
from __future__ import annotations
import json, time, os, platform
import torch
from model import *


def fixture(samples: int) -> torch.Tensor:
    """Synthetic independent impulse/noise traces, strictly engineering fixtures."""
    gen = torch.Generator().manual_seed(50217)
    x = torch.randn(1, 3, 2, samples, generator=gen) * 0.007
    x[:, 0, 0, samples // 4] += 0.3
    x[:, 0, 1, samples // 4 + 6] += 0.15
    x[:, 1, 1, samples // 2] -= 0.22
    x[:, 2, 0, samples // 3] += 0.1
    return x


def checks(full_segment: bool = False) -> dict:
    torch.set_num_threads(1)
    torch.manual_seed(4591)
    model = LiteCASSK8()
    checks = {}
    f = torch.arange(CHANNELS * BINS * 16, dtype=torch.float32).reshape(1, CHANNELS, BINS, 16)
    folded = fold_subbands(f)
    assert folded.shape == (1, 16, 128, 16)
    a = unfold_masks(folded[:, None].repeat(1, 2, 1, 1, 1))
    assert torch.equal(a[:, 0, :, :-1], f[:, :, :-1]) and not a[:, :, :, -1].count_nonzero()
    for c in range(2):
        for k in range(8):
            assert torch.equal(folded[:, c*8+k], f[:, c, 128*k:128*(k+1)])
    checks["fold_roundtrip_non_nyquist_exact"] = True
    checks["nyquist_zero_padding"] = True
    model.eval()
    mask = model.stage1(f.abs() / f.max())
    assert mask.shape == (1, 2, 2, 1025, 16)
    assert (mask >= 0).all() and (mask <= 1).all()
    assert not mask[:, :, :, -1].count_nonzero()
    checks["mask_shape_range_nyquist"] = list(mask.shape)
    n = 15 * HOP
    stems = fixture(n)
    mix = stems.sum(dim=1)
    spec = model.stft(mix)
    assert spec.shape == (1, 2, 1025, 16)
    rt = model.istft(spec, n)
    err = (mix-rt).abs().max().item()
    assert err < 1e-6
    checks["stft_istft_full_bin_max_error"] = err
    with torch.no_grad():
        sp, mu, sx, ns = model.spectra(mix)
        sm = model.stage1(spec.abs())
        expected_ns = spec * sm[:, 1]
        mm = model.stage2(expected_ns.abs())
        assert torch.equal(ns, expected_ns)
        assert torch.equal(sp, spec * sm[:, 0])
        assert torch.equal(mu, expected_ns * mm[:, 0])
        assert torch.equal(sx, expected_ns * mm[:, 1])
        assert not torch.equal(ns, spec - sp)
        for estimate, reference in ((sp, spec), (ns, spec), (mu, ns), (sx, ns)):
            cross = estimate * reference.conj()
            assert cross.imag.abs().max().item() < 5e-5
            assert cross.real.min().item() > -5e-5
    checks["actual_predicted_non_speech_cascade_phase_check"] = True

    model.train()
    est = model(mix)
    loss, terms = waveform_loss(est, stems)
    # Independent arithmetic; no source-dependent normalization or haptic loss.
    expected = (0.3 * (est.speech - stems[:, 0]).abs().mean()
                + (est.music - stems[:, 1]).abs().mean()
                + (est.sfx - stems[:, 2]).abs().mean()
                + (est.non_speech - (stems[:, 1] + stems[:, 2])).abs().mean())
    assert torch.equal(loss, expected)
    (terms["music"] + terms["sfx"]).backward(retain_graph=True)
    s1grad = sum(p.grad.abs().sum().item() for p in model.stage1.parameters() if p.grad is not None)
    s2grad = sum(p.grad.abs().sum().item() for p in model.stage2.parameters() if p.grad is not None)
    assert s1grad > 0 and s2grad > 0
    # Stage 1 output masks are independent: only non-speech head receives gradient from second-stage losses.
    g = model.stage1.head.weight.grad
    assert not g[:16].count_nonzero() and g[16:].abs().sum().item() > 0
    checks["stage2_loss_gradient_reaches_stage1"] = s1grad
    checks["stage2_loss_gradient_reaches_stage2"] = s2grad
    model.zero_grad(set_to_none=True)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)
    snapshots = [p.detach().clone() for p in model.parameters()]
    loss.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    optimizer.step()
    changed = [int((p.detach() != q).any()) for p, q in zip(model.parameters(), snapshots)]
    offset = len(list(model.stage1.parameters()))
    assert sum(changed[:offset]) > 0 and sum(changed[offset:]) > 0
    checks["one_synthetic_joint_adam_step_parameter_tensors_changed"] = [sum(changed[:offset]),sum(changed[offset:])]
    checks["one_synthetic_weighted_loss"] = float(loss.detach())
    checks["parameter_count"] = sum(p.numel() for p in model.parameters())
    checks["per_stage_parameter_count"] = [sum(p.numel() for p in m.parameters()) for m in (model.stage1,model.stage2)]
    checks.update(convolution_macs_per_second(model))
    checks["parameter_count_reported_rounded"] = "1.06M"
    checks["reported_macs_per_second_rounded"] = 0.72e9
    if full_segment:
        model.eval()
        stems = fixture(SEGMENT_SAMPLES)
        mix = stems.sum(dim=1)
        start = time.perf_counter()
        with torch.no_grad():
            est = model(mix)
            full_loss, full_terms = waveform_loss(est, stems)
        elapsed = time.perf_counter()-start
        assert model.stft(mix).shape[-1] == SEGMENT_FRAMES
        assert est.stems.shape == stems.shape
        assert torch.isfinite(full_loss)
        checks["full_segment_inference_shape"] = list(est.stems.shape)
        checks["full_segment_frames"] = SEGMENT_FRAMES
        checks["full_segment_seconds"] = SEGMENT_SAMPLES / RATE
        checks["full_segment_inference_wall_seconds_concurrent_cloud_not_benchmark"] = elapsed
        checks["full_segment_loss_finite"] = True
    checks["scope"] = "Engineering tests only. One synthetic optimizer step is not training or semantic qualification."
    checks["torch_version"] = torch.__version__
    checks["python_version"] = platform.python_version()
    return checks


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser();p.add_argument("--full-segment", action="store_true")
    a = p.parse_args()
    print(json.dumps(checks(a.full_segment), sort_keys=True, indent=2))
