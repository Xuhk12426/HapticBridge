using HapticBridge.Core.Spatial;
using Microsoft.ML.OnnxRuntime;
using System.Diagnostics;

namespace HapticBridge.Neural;

/// <summary>CPU-only ABI 1. Owns pre-bound inputs and outputs for exactly one stream.</summary>
public sealed class OnnxMask : ITactileMask, IDisposable
{
    private readonly InferenceSession session;
    private readonly RunOptions options = new();
    private readonly string[] inputs = ["features"], outputs = ["mask"];
    private readonly float[] input = new float[40*42], output = new float[28];
    private readonly OrtValue[] x, y;
    private readonly AutoResetEvent signal = new(false);
    private readonly Thread? worker;
    private volatile bool stopping, failed;
    private long token, submitted, elapsed;
    private int slot; // 0 free, 1 worker owns, 2 reader owns
    private int disposed;
    public bool Delayed => worker != null;
    public long LastTicks { get; private set; }
    public long Misses { get; private set; }
    public long Hits { get; private set; }
    public bool Failed => failed;
    public bool Closed => stopping;

    public OnnxMask(byte[] bytes, bool live)
    {
        using var settings = new SessionOptions
        {
            IntraOpNumThreads = 1, InterOpNumThreads = 1,
            ExecutionMode = ExecutionMode.ORT_SEQUENTIAL,
            GraphOptimizationLevel = GraphOptimizationLevel.ORT_ENABLE_ALL
        };
        settings.AddSessionConfigEntry("session.intra_op.allow_spinning", "0");
        session = new InferenceSession(bytes, settings);
        try
        {
            static void Verify(IReadOnlyDictionary<string, NodeMetadata> map, string key, int[] shape)
            {
                if (map.Count != 1 || !map.TryGetValue(key, out var m) ||
                    !m.IsTensor || m.ElementType != typeof(float) || !m.Dimensions.SequenceEqual(shape))
                    throw new InvalidDataException("Model ABI mismatch: " + key);
            }
            Verify(session.InputMetadata, "features", [1,40,42]);
            Verify(session.OutputMetadata, "mask", [1,28]);
            x = [OrtValue.CreateTensorValueFromMemory(input, [1,40,42])];
            y = [OrtValue.CreateTensorValueFromMemory(output, [1,28])];
            Infer();
            if (live)
            {
                worker = new Thread(Loop) { Name = "HapticBridge V2 mask", IsBackground = true };
                worker.Start();
            }
        }
        catch
        {
            Release();
            throw;
        }
    }

    private void Infer()
    {
        long start = Stopwatch.GetTimestamp();
        session.Run(options, inputs, x, outputs, y);
        elapsed = Stopwatch.GetTimestamp() - start;
        foreach (float gain in output)
            if (gain is not (>= 0 and <= 1)) throw new InvalidDataException("Invalid neural output");
    }

    private void Loop()
    {
        try
        {
            while (true)
            {
                signal.WaitOne();
                if (stopping) return;
                Infer();
                // A late result may never be applied, even if capture stalls.
                if (Stopwatch.GetElapsedTime(submitted).TotalMilliseconds > 5) token = -1;
                Volatile.Write(ref slot, 2);
            }
        }
        catch (Exception) { failed = true; }
        finally { Release(); }
    }

    public void Submit(long sequence, ReadOnlySpan<float> history)
    {
        if (failed || stopping || Volatile.Read(ref slot) == 1) return;
        // A ready result not consumed by its matching hop is discarded.
        history.CopyTo(input);
        token = sequence;
        submitted = Stopwatch.GetTimestamp();
        if (Delayed)
        {
            Volatile.Write(ref slot, 1);
            signal.Set();
        }
        else
        {
            Infer();
            slot = 2;
        }
    }

    public bool TryGet(long sequence, Span<float> gains)
    {
        if (Volatile.Read(ref slot) != 2 || token != sequence || failed || stopping ||
            (Delayed && Stopwatch.GetElapsedTime(submitted).TotalMilliseconds > 10))
        {
            Misses++;
            return false;
        }
        LastTicks = elapsed;
        output.CopyTo(gains);
        Hits++;
        Volatile.Write(ref slot, 0);
        return true;
    }

    // Called by the stream owner only after capture and event dispatch end.
    public void Dispose()
    {
        if (Interlocked.Exchange(ref disposed, 1) != 0) return;
        stopping = true;
        if (worker == null) Release();
        else
        {
            try { signal.Set(); } catch (ObjectDisposedException) { }
            worker.Join(100);
        }
    }

    private void Release()
    {
        x?[0].Dispose(); y?[0].Dispose();
        session.Dispose(); options.Dispose(); signal.Dispose();
    }
}
