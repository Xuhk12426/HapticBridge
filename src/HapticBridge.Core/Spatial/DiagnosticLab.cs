using System.Diagnostics;
using System.Runtime.InteropServices;

namespace HapticBridge.Core.Spatial;

public static class DiagnosticLab
{
    public static short[] Wave(string path)
    {
        using var file = File.OpenRead(path);
        if (file.Length > 5_760_512) throw new InvalidDataException("Use a clip under 30 seconds.");
        using var reader = new BinaryReader(file);
        if (reader.ReadUInt32() != 0x46464952) throw new InvalidDataException("Expected RIFF WAV");
        file.Position = 8;
        if (reader.ReadUInt32() != 0x45564157) throw new InvalidDataException("Expected WAVE");
        bool pcm = false;
        while (file.Position + 8 <= file.Length)
        {
            var tag = reader.ReadUInt32(); long size = reader.ReadUInt32();
            long start = file.Position;
            if (start + size > file.Length) break;
            if (tag == 0x20746d66 && size >= 16)
                pcm = reader.ReadUInt16() == 1 && reader.ReadUInt16() == 2 && reader.ReadInt32() == 48000 &&
                    reader.ReadInt32() == 192000 && reader.ReadUInt16() == 4 && reader.ReadUInt16() == 16;
            if (tag == 0x61746164 && pcm && size >= 960 && size % 4 == 0)
                return MemoryMarshal.Cast<byte, short>(reader.ReadBytes((int)size)).ToArray();
            file.Position = start + size + (size & 1);
        }
        throw new InvalidDataException("Use PCM16 stereo 48 kHz WAV.");
    }
    public static short[] Motion(double hz, bool two, bool fullSweep = false)
    {
        if (hz != 0 && hz is not (>= 20 and <= 20000)) throw new ArgumentOutOfRangeException(nameof(hz));
        var data = new short[48000 * 6];
        double phase = 0;
        for (int i = 0; i < data.Length; i += 2)
        {
            double t = i / (double)data.Length;
            double sourceHz = hz == 0 ? (fullSweep ? 20 * Math.Pow(1000, t) : 45 + 160 * t) : hz;
            phase = (phase + Math.Tau * sourceHz / 48000) % Math.Tau;
            double sample = Math.Sin(phase) * 12000 * (.25 + .75 * t);
            data[i] = (short)(sample * (1 - t));
            data[i + 1] = (short)(sample * t + (two ? 7500 * Math.Sin(Math.Tau * 310 * i / 96000) : 0));
        }
        return data;
    }
    public static (int Left, int Right) Peaks(ReadOnlySpan<short> samples)
    {
        int l = 0, r = 0;
        for (int i = 0; i + 1 < samples.Length; i += 2)
        {
            l = Math.Max(l, Math.Abs((int)samples[i]));
            r = Math.Max(r, Math.Abs((int)samples[i + 1]));
        }
        return (l, r);
    }

    public static (short[] Output, string Summary) Render(SpatialProfile profile, short[] source,
        double? cuePan = null, CancellationToken stop = default)
    {
        if (source.Length < 480 || source.Length % 2 != 0 || cuePan is double pan && !(pan >= -1 && pan <= 1))
            throw new InvalidDataException("Expected complete stereo frames and a valid cue projection.");
        var engine = new SpatialEngine(profile);
        short[] output = new short[source.Length];
        int left = 0, right = 0, limits = 0;
        double confidence = 0;
        var watch = Stopwatch.StartNew();
        int blocks = (source.Length + 479) / 480;
        Span<short> padded = stackalloc short[480], rendered = stackalloc short[480];
        for (int i = 0; i < blocks; i++)
        {
            int count = Math.Min(480, source.Length - i * 480);
            var block = output.AsSpan(i * 480, count);
            stop.ThrowIfCancellationRequested();
            Emitter[] events = cuePan.HasValue && i % 100 == 0
                ? [new("cue", i + 1, Phase.Start, i * 5, Sound.Impact, cuePan, 1, .45, "Lab")] : [];
            if (count == 480)
                confidence += engine.Render(source.AsSpan(i * 480, count), block, events, i * 5).Confidence;
            else
            {
                padded.Clear();
                source.AsSpan(i * 480, count).CopyTo(padded);
                confidence += engine.Render(padded, rendered, events, i * 5).Confidence;
                rendered[..count].CopyTo(block);
            }
            for (int j = 0; j < count; j += 2)
            {
                int a = Math.Abs((int)block[j]), b = Math.Abs((int)block[j + 1]);
                left = Math.Max(left, a); right = Math.Max(right, b);
                if (Math.Max(a, b) > 0 && Math.Max(a, b) >= (int)(16000 * profile.Strength)) limits++;
            }
        }
        return (output, $"v{profile.Version} · L {left} R {right} · {limits} limited frames · confidence {confidence / blocks:F2} · {watch.Elapsed.TotalMicroseconds / blocks:F1} µs/block");
    }
}
