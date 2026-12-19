using System.Buffers.Binary;
using System.Diagnostics;
using System.Globalization;
using System.Text;

namespace HapticBridge.Audio.Wasapi;

/// <summary>Bounded, opt-in traces. All values on the wire are monotonic nanoseconds.</summary>
public sealed class WirelessLatency
{
    internal const string Protocol = "hb-latency-1";
    internal const int Fields = 26;
    internal const int Bytes = Fields * sizeof(long);
    internal const int Data = 4;
    public const int Input = 1, Haptic = 2;
    internal const long EventTimestampUncertainty = 1_000_000;
    private const int Capacity = 128;
    public static long Now => Stopwatch.GetElapsedTime(0, Stopwatch.GetTimestamp()).Ticks * 100;
    private readonly object _gate = new();
    private readonly Dictionary<string, StageWindow> _rows = new();
    private long _resetAt;
    private long? _androidResetCutoff;
    internal long ResetAt => Volatile.Read(ref _resetAt);
    private long _collected;
    private int _selected;
    public int Selected { get => Volatile.Read(ref _selected); set => Volatile.Write(ref _selected, value & 3); }
    private long _session;
    internal int Remote;
    internal WirelessInputTiming? CompletedInput;
    public bool IsMeasuring(int path) => Enabled(path);
    internal bool Enabled(int path) => ((Selected | Volatile.Read(ref Remote)) & path) != 0;
    internal int Profile;
    internal volatile string? Renderer;
    public bool MeasurementAvailable => Connected && PeerSupported;
    public bool CanMeasureInput => MeasurementAvailable && InputAvailable;
    public string MeasurementState => !MeasurementAvailable ? "Measurement unavailable"
        : Selected != 0 ? "Measurement running"
        : Volatile.Read(ref Remote) != 0 ? "Mobile measurement running" : "Measurement stopped";
    private long _lastReceipt;

    internal volatile bool Connected;
    internal volatile bool InputAvailable;
    internal volatile bool PeerSupported;
    private readonly record struct Row(string Stage, long Id, long Ns, long Uncertainty, long LoggedAt);
    // Keep the raw export bounded independently of the full accepted measurement.
    private sealed class StageWindow
    {
        internal readonly Queue<Row> Rows = new(Capacity);
        private readonly int[] _bins = new int[1490];
        private long _count, _min = long.MaxValue, _max, _uncertainty;
        private double _sum;

        internal long Latest { get; private set; }

        internal void Add(Row row)
        {
            if (Rows.Count == Capacity) Rows.Dequeue();
            Rows.Enqueue(row);
            Latest = row.LoggedAt;
            long ns = row.Ns;
            int bin = ns < 128_000_000 ? (int)(ns / 250_000) :
                ns < 512_000_000 ? 512 + (int)((ns - 128_000_000) / 1_000_000) :
                896 + (int)((ns - 512_000_000) / 16_000_000);
            _bins[bin]++;
            _count++;
            _sum += ns;
            _min = Math.Min(_min, ns);
            _max = Math.Max(_max, ns);
            _uncertainty = Math.Max(_uncertainty, row.Uncertainty);
        }

        internal StageStatistics Snapshot() => new(_count, _sum / _count, _min, _max, _uncertainty,
            Rows.Last().Ns, Percentile(.50), Percentile(.95), Percentile(.99));

        private long Percentile(double quantile)
        {
            long rank = (long)Math.Ceiling(quantile * _count);
            for (int i = 0; i < _bins.Length; i++)
            {
                rank -= _bins[i];
                if (rank > 0) continue;
                long center = i < 512 ? i * 250_000L + 125_000 :
                    i < 896 ? 128_000_000 + (i - 512) * 1_000_000L + 500_000 :
                    512_000_000 + (i - 896) * 16_000_000L + 8_000_000;
                return Math.Clamp(center, _min, _max);
            }
            return _max;
        }
    }

    private readonly record struct StageStatistics(long Count, double Mean, long Min, long Max,
        long Uncertainty, long Latest, long P50, long P95, long P99);
    private const string StatisticalCoverage =
        "Statistics use all accepted observations per stage since reset. Raw rows retain the newest 128 per stage. " +
        "Percentile bins are 0.25 ms below 128 ms, 1 ms below 512 ms, and 16 ms above. Sampling and contention can omit observations.";

    internal volatile SyncReply? LatestSync;
    internal long ProbeSent;
    internal sealed record SyncReply(long WindowsSend, long AndroidReceive, long AndroidSend, long WindowsReceive,
        WirelessClock Bounds);
    internal WirelessClock Bound(WirelessClock startup) => LatestSync?.Bounds ?? startup;
    internal long AndroidLostPcm, AndroidUnderruns, AndroidCoalesced, AndroidBuffered;

    internal void Begin(long session, bool input, bool supported)
    {
        lock (_gate)
        {
            _session = session;
            _lastReceipt = 0;
            Remote = 0;
            Profile = 0;
            Renderer = null;
            CompletedInput = null;
            LatestSync = null;
            ProbeSent = AndroidLostPcm = AndroidUnderruns = AndroidCoalesced = AndroidBuffered = 0;
            ClearWindow();
            Volatile.Write(ref _resetAt, 0);
            InputAvailable = input;
            PeerSupported = supported;
            Connected = true;
        }
    }

    public void Reset() { lock (_gate) ClearWindow(); }

    private long _displayWindow;
    public long DisplayWindow => Interlocked.Read(ref _displayWindow);

    private void ClearWindow()
    {
        Interlocked.Increment(ref _displayWindow);
        Volatile.Write(ref _resetAt, Now);
        _androidResetCutoff = null;
        _rows.Clear();
        _collected = 0;
    }

    public void Add(long session, string stage, long id, long ns, long uncertainty = 0, long origin = long.MaxValue,
        long? androidOrigin = null)
    {
        if (ns < 0 || ns > 10_000_000_000 || uncertainty < 0 || uncertainty > 10_000_000_000 ||
            !Monitor.TryEnter(_gate)) return;
        try
        {
            if (_session != session || origin < _resetAt) return;
            // A post-reset challenge proves the peer took its timestamp after Reset,
            // even if its clock offset cannot be estimated accurately.
            if (androidOrigin is { } captured && _resetAt != 0)
            {
                if (_androidResetCutoff is null && LatestSync is { } barrier && barrier.WindowsSend >= _resetAt)
                    _androidResetCutoff = barrier.AndroidReceive;
                if (_androidResetCutoff is not { } cutoff || captured < cutoff) return;
            }
            if (!_rows.TryGetValue(stage, out var window)) _rows.Add(stage, window = new());
            window.Add(new(stage, id, ns, uncertainty, Now));
            _collected++;
        }
        finally { Monitor.Exit(_gate); }
    }

    public sealed record OverviewReading(string Value, string Statistics, string Boundary)
    {
        public double MedianMs { get; init; }
        public double P95Ms { get; init; }
    }
    public OverviewReading Overview(bool haptic, bool stoppedWindow = false)
    {
        if (!Connected) return new("Inactive", "", "");
        if (!PeerSupported) return new("Unavailable", "Mobile does not support latency telemetry.", "");
        if (!haptic && !InputAvailable) return new("Unavailable", "Controller input is unavailable in this mode.", "");
        if (!stoppedWindow && !Enabled(haptic ? Haptic : Input)) return new("Stopped", "", "");
        // Copy only the newest endpoint's bounded window. Sort outside the producer lock.
        Span<long> samples = stackalloc long[Capacity];
        int count = 0;
        long maxError = 0;
        string? boundary = null;
        lock (_gate)
        {
            StageWindow? latest = null;
            foreach (var (name, stage) in _rows)
            {
                bool match = haptic
                    ? name is "Haptic sample to USB completion" or "Haptic callback to USB completion" or "Cue callback to USB completion"
                    : name is "Android event to VIIPER completion" or "Android callback to VIIPER completion";
                if (!match || latest != null && latest.Latest >= stage.Latest) continue;
                latest = stage;
                boundary = name;
            }
            if (latest is null) return new("Waiting for samples", "", "");
            long end = stoppedWindow ? latest.Latest : Now;
            foreach (var row in latest.Rows)
            {
                if (end - row.LoggedAt > 5_000_000_000) continue;
                samples[count++] = row.Ns;
                maxError = Math.Max(maxError, row.Uncertainty);
            }
        }
        if (count == 0) return new("Samples stale", "", "");
        if (count < 3) return new("Insufficient samples", "", "");
        samples[..count].Sort();
        double median = samples[(count - 1) / 2] / 1e6;
        double p95 = samples[(int)Math.Ceiling(count * .95) - 1] / 1e6;
        double uncertainty = maxError / 1e6;
        return new(FormattableString.Invariant($"{median:F1} ms"),
            FormattableString.Invariant($"Median · P95 {p95:F1} ms · ±{uncertainty:F1} ms max uncertainty"),
            boundary!) { MedianMs = median, P95Ms = p95 };
    }

    public string Headline(bool haptic)
    {
        var reading = Overview(haptic);
        return string.Join("\n", new[] { reading.Value, reading.Statistics, reading.Boundary }
            .Where(value => value.Length > 0));
    }

    public sealed record StageReading(string Stage, string Median, string P95, long Count, string Uncertainty);

    public StageReading[] StageBreakdown()
    {
        KeyValuePair<string, StageStatistics>[] stages;
        lock (_gate) stages = _rows.Select(x => KeyValuePair.Create(x.Key, x.Value.Snapshot())).ToArray();
        return stages.OrderBy(stage => stage.Key, StringComparer.Ordinal).Select(stage => new StageReading(
            stage.Key, (stage.Value.P50 / 1e6).ToString("F1", CultureInfo.InvariantCulture),
            (stage.Value.P95 / 1e6).ToString("F1", CultureInfo.InvariantCulture), stage.Value.Count,
            (stage.Value.Uncertainty / 1e6).ToString("F1", CultureInfo.InvariantCulture))).ToArray();
    }

    public sealed record TimingDetails(string Stage, string Percentiles, string Range, string Context);

    public TimingDetails[] AdvancedTiming()
    {
        KeyValuePair<string, StageStatistics>[] stages;
        lock (_gate) stages = _rows.Select(x => KeyValuePair.Create(x.Key, x.Value.Snapshot())).ToArray();
        return stages.OrderBy(stage => stage.Key, StringComparer.Ordinal).Select(stage =>
        {
            var stat = stage.Value;
            return new TimingDetails(stage.Key,
                FormattableString.Invariant($"Median {stat.P50 / 1e6:F2} · P95 {stat.P95 / 1e6:F2} · P99 {stat.P99 / 1e6:F2} ms"),
                FormattableString.Invariant($"Latest {stat.Latest / 1e6:F2} · Mean {stat.Mean / 1e6:F2} · Range {stat.Min / 1e6:F2}–{stat.Max / 1e6:F2} ms"),
                FormattableString.Invariant($"{stat.Count:N0} samples · ±{stat.Uncertainty / 1e6:F2} ms max uncertainty") +
                (stat.Count < 1000 ? " · Limited samples for P99" : ""));
        }).ToArray();
    }

    public string Summary(bool export = false)
    {
        Row[] rows;
        long session, collected;
        int retained;
        bool waitingForReset;
        KeyValuePair<string, StageStatistics>[] stages;
        lock (_gate)
        {
            rows = export ? _rows.Values.SelectMany(x => x.Rows).ToArray() : [];
            retained = _rows.Values.Sum(x => x.Rows.Count);
            stages = _rows.Select(x => KeyValuePair.Create(x.Key, x.Value.Snapshot())).ToArray();
            session = _session;
            collected = _collected;
            waitingForReset = _resetAt != 0 && _androidResetCutoff is null &&
                (LatestSync is not { } barrier || barrier.WindowsSend < _resetAt);
        }
        string state = !Connected ? "No active wireless session." : PeerSupported ?
            (InputAvailable ? "Standalone input and haptics." : "Haptics active. No input path in this mode.") :
            "Mobile does not support latency telemetry.";
        string renderer = Renderer ?? (Profile == 0 ? "Unknown" : $"Profile {(char)(64 + Profile)}");
        var output = new StringBuilder("Session and renderer").AppendLine().AppendLine(state).Append("Session ").Append(session)
            .Append(" · Renderer ").AppendLine(renderer).AppendLine();
        output.AppendLine("PCM delivery and input").Append("Android missing/late PCM ").Append(AndroidLostPcm).Append(" · underrun pairs ").AppendLine(AndroidUnderruns.ToString(CultureInfo.InvariantCulture));
        output.Append("Android queued PCM pairs ").AppendLine(AndroidBuffered.ToString(CultureInfo.InvariantCulture));
        output.Append("Android coalesced input ").AppendLine(AndroidCoalesced.ToString(CultureInfo.InvariantCulture));
        output.AppendLine().AppendLine("Measurement retention");
        output.AppendLine(Selected != 0 ? "Local measurement requested." :
            Remote != 0 && Connected ? "Peer measurement requested." : "Measurement stopped.");
        if (waitingForReset && Connected && PeerSupported && InputAvailable && Enabled(Input))
            output.AppendLine("Waiting for a post-reset clock exchange before accepting Android input.");
        if (export) output.Append("Export UTC ").AppendLine(DateTime.UtcNow.ToString("O", CultureInfo.InvariantCulture));
        output.AppendLine($"Stage rows collected {collected} · retained {retained} · evicted {collected - retained}");
        output.AppendLine(StatisticalCoverage);
        if (retained == 0) output.AppendLine("Waiting for measured input or haptic data.");
        output.AppendLine().AppendLine("Timing statistics and uncertainty")
            .AppendLine("USB and VIIPER completion are software measurement boundaries.");
        foreach (var stage in stages)
        {
            var stat = stage.Value;
            output.AppendLine(FormattableString.Invariant(
                $"{stage.Key} · n={stat.Count} · latest {stat.Latest / 1e6:F2} · avg {stat.Mean / 1e6:F2} · min/max {stat.Min / 1e6:F2}/{stat.Max / 1e6:F2} · p50/p95/p99 {stat.P50 / 1e6:F2}/{stat.P95 / 1e6:F2}/{stat.P99 / 1e6:F2} ms"));
            if (stat.Uncertainty > 0)
                output.AppendLine(FormattableString.Invariant($"  Max timing uncertainty {stat.Uncertainty / 1e6:F2} ms"));
            if (stat.Count < 1000) output.AppendLine("  Limited samples for P99");
        }
        if (export)
        {
            output.AppendLine("stage,correlation_id,duration_ns,uncertainty_ns,logged_at_monotonic_ns");
            foreach (var row in rows) output.AppendLine(FormattableString.Invariant($"{row.Stage},{row.Id},{row.Ns},{row.Uncertainty},{row.LoggedAt}"));
        }
        return output.ToString();
    }

    internal void CaptureHaptic(ReadOnlySpan<byte> packet, WirelessClock clock)
    {
        long sent = Read(packet, 20);
        if (sent != 0 && sent == Volatile.Read(ref ProbeSent) && sent != LatestSync?.WindowsSend)
        {
            long aReceive = Read(packet, 21), aSend = Read(packet, 22), wReceive = Now;
            WirelessClock bounds = default(WirelessClock).Choose(clock.Session, sent, aReceive, aSend, wReceive);
            if (bounds.WindowsAt != 0) LatestSync = new(sent, aReceive, aSend, wReceive, bounds);
        }
        AndroidLostPcm = Read(packet, 18);
        AndroidUnderruns = Read(packet, 19);
        AndroidCoalesced = Read(packet, 23);
        AndroidBuffered = Read(packet, 25);
        clock = Bound(clock);
        long key = Read(packet, 5);
        long complete = Read(packet, 16);
        if (!Enabled(Haptic) || key <= 0 || complete <= _lastReceipt) return;
        _lastReceipt = complete;
        long id = key - 1;
        string prefix = Read(packet, 17) != 0 ? "Cue " : "Haptic ";
        long source = Read(packet, 7), capture = Read(packet, 8), queued = Read(packet, 9), send = Read(packet, 10);
        long receive = Read(packet, 11), decoded = Read(packet, 12), dequeue = Read(packet, 13);
        long processed = Read(packet, 14), submit = Read(packet, 15);
        long origin = source != 0 ? Math.Min(source, capture) : capture;
        var (offset, error) = clock.At(send) ?? (0L, -1L);
        if (source != 0) Add(clock.Session, prefix + "sample age at frame assembly", id, queued - source, origin: origin);
        Add(clock.Session, prefix + "capture/PCM assembly", id, queued - capture, origin: origin);
        Add(clock.Session, prefix + "Windows send queue", id, send - queued, origin: origin);
        Add(clock.Session, prefix + "Android decode/resample", id, decoded - receive, origin: origin);
        Add(clock.Session, prefix + "Android PCM residence", id, dequeue - decoded, origin: origin);
        Add(clock.Session, prefix + "Android limiter/dequeue", id, processed - dequeue, origin: origin);
        Add(clock.Session, prefix + "USB scheduler wake lateness", id, Read(packet, 24), origin: origin);
        Add(clock.Session, prefix + "USB packet encoding", id, submit - processed, origin: origin);
        Add(clock.Session, prefix + "USB transfer", id, complete - submit, origin: origin);
        if (error >= 0) Estimate("TCP/TLS delivery", receive, send, offset, error);
        long totalOrigin = source != 0 ? source : capture;
        if (clock.At(totalOrigin) is { } totalBound)
            Estimate(source != 0 ? "sample to USB completion" : "callback to USB completion",
                complete, totalOrigin, totalBound.Offset, totalBound.Error);
        void Estimate(string stage, long end, long start, long shift, long error)
        {
            long value = end - start - shift;
            if (value < -error) return;
            var (center, radius) = NonnegativeEstimate(value, error);
            Add(clock.Session, prefix + stage, id, center, radius, origin);
        }
    }

    internal static (long Center, long Radius) NonnegativeEstimate(long value, long error)
    {
        if (value >= error) return (value, error);
        long high = value + error;
        return (high / 2, (high + 1) / 2);
    }

    internal static long Read(ReadOnlySpan<byte> bytes, int slot) => BinaryPrimitives.ReadInt64BigEndian(bytes[(slot * 8)..]);
    internal static void Write(Span<byte> bytes, int slot, long value) => BinaryPrimitives.WriteInt64BigEndian(bytes[(slot * 8)..], value);

    internal static async Task<WirelessClock> SynchronizeAsync(Stream stream, CancellationToken stop)
    {
        byte[] packet = new byte[32];
        WirelessClock best = default;
        long session = Now;
        for (int i = 0; i < 4; i++)
        {
            long send = Now;
            Write(packet, 0, session);
            Write(packet, 1, send);
            await stream.WriteAsync(packet.AsMemory(0, 16), stop).ConfigureAwait(false);
            await stream.ReadExactlyAsync(packet.AsMemory(16, 16), stop).ConfigureAwait(false);
            long receive = Now;
            best = best.Choose(session, send, Read(packet, 2), Read(packet, 3), receive);
            Write(packet, 0, receive);
            await stream.WriteAsync(packet.AsMemory(0, 8), stop).ConfigureAwait(false);
        }
        return best with { Session = session };
    }
}

internal readonly record struct WirelessClock(long Session, long Midpoint, long HalfWidth, long WindowsAt)
{
    internal WirelessClock Choose(long session, long wSend, long aReceive, long aSend, long wReceive)
    {
        if (wReceive < wSend || aSend < aReceive || wReceive - wSend > 2_000_000_000 ||
            aSend - aReceive > wReceive - wSend) return this;
        long width = wReceive - wSend - (aSend - aReceive);
        long low = aSend - wReceive;
        return WindowsAt == 0 || width < HalfWidth * 2 ?
            new(session, low + width / 2, (width + 1) / 2, wReceive) : this;
    }

    // The bound includes a conservative 500 ppm drift allowance. Refresh it only on
    // a fresh exchange; after one minute, report local samples without one-way estimates.
    internal (long Offset, long Error)? At(long windowsNs)
    {
        long age = Math.Abs(windowsNs - WindowsAt);
        return WindowsAt == 0 || age > 60_000_000_000 ? null : (Midpoint, HalfWidth + age / 2000 + 100);
    }
}

public sealed class WirelessInputTiming
{
    private readonly WirelessLatency _trace;
    internal readonly WirelessClock Clock;
    internal WirelessInputTiming(WirelessLatency trace, WirelessClock clock, long id, long eventAge,
        long callback, long enqueue, long dequeue, long send, long received, long decoded)
    {
        _trace = trace; Clock = clock; Id = id; EventAge = eventAge; Callback = callback; Received = received; Decoded = decoded; Send = send;
        if (callback != 0)
        {
            if (eventAge is >= 0 and <= 10_000_000_000)
                Record("Android event to callback", eventAge, WirelessLatency.EventTimestampUncertainty);
            Record("Android acquisition / queue-in", enqueue - callback);
        }
        if (enqueue != 0) Record("Android input queue", dequeue - enqueue);
        Record("Android report serialization", send - dequeue);
        Record("Windows validation/decode", decoded - received);
        if (Clock.At(received) is { } bound)
            Estimate("input TCP/TLS delivery", received - send + bound.Offset, bound.Error);
    }
    public long Id { get; }
    public long Callback { get; }
    internal long EventAge { get; }
    public long Received { get; }
    internal long Send { get; }
    public long Decoded { get; }
    public long Queued { get; set; }
    public long Dequeued { get; set; }
    public long Submitted { get; private set; }
    public long Completed { get; private set; }
    public void Complete(long submitted, long completed)
    {
        Submitted = submitted; Completed = completed;
        Record("Windows publish / queue-in", Queued - Decoded);
        Record("Windows VIIPER queue", Dequeued - Queued);
        Record("VIIPER report encoding", submitted - Dequeued);
        Record("VIIPER stream submission", completed - submitted);
        Record("Windows receive to VIIPER completion", completed - Received);
        if (Callback != 0 && Clock.At(completed) is { } bound)
        {
            long callbackTotal = completed - Callback + bound.Offset;
            Estimate("Android callback to VIIPER completion", callbackTotal, bound.Error);
            if (EventAge is >= 0 and <= 10_000_000_000)
                Estimate("Android event to VIIPER completion", callbackTotal + EventAge,
                    bound.Error + WirelessLatency.EventTimestampUncertainty);
        }
        Volatile.Write(ref _trace.CompletedInput, this);
    }
    private long AndroidOrigin => EventAge is >= 0 and <= 10_000_000_000 && Callback != 0
        ? Callback - EventAge - WirelessLatency.EventTimestampUncertainty : Callback;

    private void Record(string stage, long ns, long uncertainty = 0) =>
        _trace.Add(Clock.Session, stage, Id, ns, uncertainty, origin: Received, androidOrigin: AndroidOrigin);
    private void Estimate(string stage, long ns, long error)
    {
        if (ns < -error) return;
        var (center, radius) = WirelessLatency.NonnegativeEstimate(ns, error);
        _trace.Add(Clock.Session, stage, Id, center, radius, Received, AndroidOrigin);
    }
}
