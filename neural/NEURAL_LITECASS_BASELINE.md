# Authoritative N1/N2 reproduction direction (2027-01-01 17:00 Pacific)

**Reproduce what already works. Innovate only where necessary.** Maintainer instruction supersedes earlier experimental N1/N2 objectives, isolated curricula and alternate datasets. Preserve earlier results as historical negative/diagnostic evidence, not as initialization or the new baseline. N3 remains independent.

## Faithful reference

Primary: Guo et al., [LiteCASS: arXiv:2609.23453v1](https://arxiv.org/html/2609.23453v1), specifically Figure 2 and Sections 2–4. Baseline is K8 from fresh initialization, not the previous causal signed-complex experimental architecture. Implement two jointly optimized subband U-Nets operating on stereo magnitude features with real sigmoid masks applied to the complex mixture and estimated non-speech residual. Intermediate residual has its own waveform reconstruction target. Use mean absolute waveform errors with reported speech/music/SFX weights 0.3/1/1; intermediate weight not separately specified in the experiment section, so retain equation's unit coefficient as explicit assumption pending clarification.

- 48 kHz; 2048-point STFT and 512-sample hop; contiguous-fold subbands K=8; Nyquist restore padding.
- Five encoder blocks/four corresponding upsampling blocks with skip connections, 2×2 pooling/upsampling, channels [16,32,64,64,64,64] and separable outer versus ordinary inner convolutions per Figure 2.
- 512 spectral frames per training segment; Adam, 2 epoch warmup to 1e-4, then cosine decay to 1e-6; authors trained 200 epochs with batch64 on A800. Reduced cloud batch or training horizon must be reported exactly and account for exposure and effective batch; 200 updates are not 200 epochs.
- Aligned official DnR v3 only. Independently spatialize the original dialogue/music/effects stems with constant-power pan, Haas delay and M/S widening; role-dependent positions, 48k, one shared peak scale, exact additive mixture. Paper does not disclose numerical ranges, distributions, STFT padding/window specifics, all code-level details, initialization scheme or exact intermediate coefficient. Document faithful implementation assumptions prospectively, do not pretend author-source equivalence. No alternative training corpus or haptic loss.

## Verification and gates

1. Independently compare actual implementation to paper and Figure 2; resolve material discrepancies, explicitly label unspecified choices. Test STFT/fold/inverse geometry, mask ranges, aligned role targets, exact additive stereo mixing, loss weights, gradient propagation including N2→N1 through predicted non-speech, joint optimizer update. Synthetic/controlled fixture QA is engineering only.
2. Original official subset has incomplete acquisition. No actual representative training until authorized exact official DnR source stems, split/family independence and source rights/integrity/alignment are present. Establish a precise minimally sufficient cloud pilot and user-provided file checklist, distinguishing paper-required combined three stems from optional verification constituents. Do not bypass content or access restrictions, require nonexistent material, or silently replace DnR.
3. Actual fresh joint waveform-L1 baseline with independent validation, measured learning curves, source separation and spatial metrics, and scaling; report actual epochs and optimizer steps separately. Published reference K8 result 1.06M parameters, .72G MAC/s, mean SI-SDR9.50dB; not a claim for our implementation. CPU throughput is not actual interactive latency.
4. Only after faithful baseline demonstrates successful learning investigate needed shorter analysis windows, bounded future context, persistent streaming state and renderer integration, compared against the same faithful baseline. Keep original acceptance gates, stereo/quiet/transient/intensity preservation and deterministic renderer/hardware providers. No production-scale training, activation, laptop access, signing or release.

## N3 separate

Continue actual paired physical response and preference learning, distinct source types, uncertainty, independently justified new tactile activation, no blanket native-silence veto or arbitrary gain. Separate NC vs clean lineages. Do not force tactile objectives into N1/N2. Original architecture/engineering requirements remain where compatible with these superseding user directions and the [permanent workflow](../docs/RESEARCH_ENGINEERING_WORKFLOW.md).
