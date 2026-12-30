using HapticBridge.Core.Spatial;

/// <summary>
/// Experimental N3 boundary, NOT a product renderer or a trained model.
/// 'observedSeparated' must be actual ObserveTactile evidence from the aligned
/// separated physical-effect stereo signal, not candidate/model-provided pan.
/// Retains only a common attenuation per band. No energy redistribution or
/// inferred new direction; asymmetrical attenuation may conservatively lose
/// useful information. Existing default V2/Bound behavior is not changed.
/// </summary>
internal static class SeparatedEvidenceGuard
{
    public static void Apply(ReadOnlySpan<double> predicted,
        ReadOnlySpan<double> observedSeparated, Span<double> output)
    {
        // Reuse established shape/range/alias checks, strict per-side caps,
        // symmetric/antiphase veto and existing timing evidence bound.
        TactileEvidence.Bound(predicted, observedSeparated, output);
        bool bilateral = false;
        for (int band = 0; band < TactileEvidence.Bands; band++)
        {
            var v = output.Slice(band*TactileEvidence.Fields, TactileEvidence.Fields);
            var m = observedSeparated.Slice(band*TactileEvidence.Fields, TactileEvidence.Fields);
            if ((v[0] == 0 && v[1] == 0) || (m[0] == 0 && m[1] == 0))
            {
                v.Clear();
                continue;
            }

            // A candidate cannot change the measured per-band L/R intensity
            // ratio, even by selectively attenuating one grip. Choose the
            // largest common gain within both observed and proposed caps.
            double gain = 1;
            if (m[0] > 0) gain = Math.Min(gain, v[0]/m[0]);
            if (m[1] > 0) gain = Math.Min(gain, v[1]/m[1]);
            if (gain <= 0)
            {
                v.Clear();
                continue;
            }
            // Math.Min also guards floating-point roundoff against the
            // already-established strict per-side bound.
            v[0] = Math.Min(v[0], m[0]*gain);
            v[1] = Math.Min(v[1], m[1]*gain);
            v[2] = Math.Min(v[2], Math.Min(v[0], m[2]*gain));
            v[3] = Math.Min(v[3], Math.Min(v[1], m[3]*gain));
            v[6] = Math.Min(v[6], Math.Min(m[6]*gain, Math.Sqrt(v[0]*v[0]+v[1]*v[1])));

            if ((v[0] == 0 && v[1] == 0) ||
                (m[0] > 0 && m[1] > 0 && (v[0] == 0 || v[1] == 0)))
            {
                // Even numerical underflow must not turn originally
                // bilateral evidence into a fabricated one-sided source.
                v.Clear();
                continue;
            }
            // The pan/correlation fields are smoothed observations, not an
            // instantaneous energy formula. Preserve the actual covariance
            // measurement, never the candidate's invented sign or confidence.
            // If only one physical grip has supported energy, use that side
            // and avoid asserting bilateral correlation.
            if (v[0] == 0 || v[1] == 0)
            {
                v[4] = v[0] == 0 ? 1 : -1;
                v[5] = 0;
            }
            else
            {
                v[4] = m[4];
                v[5] = m[5];
                bilateral = true;
            }
        }
        // Bound already requires exact observed lag and confidence. Retain it
        // only while some bilateral evidence survives; never introduce a new
        // timing cue on silent or exclusively unilateral evidence. Candidate
        // timing confidence may only decrease the measured confidence.
        if (!bilateral || output[^1] <= .4)
            output[^2] = output[^1] = 0;
    }
}
