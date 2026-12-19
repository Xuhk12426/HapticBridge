using System.Diagnostics;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI.ViewModels;

internal enum ControllerTestSource { None, Generated, WindowsHid }

internal readonly record struct TouchSegment(DiagnosticTouch From, DiagnosticTouch To, long At, int Slot);
internal readonly record struct ControllerTestFrame(DualSenseDiagnosticReport Report, ControllerTestSource Source,
    uint Pressed, byte Directions, int Segments);

/// <summary>Samples the two observers independently. A brief edge remains visible for one display tick.</summary>
internal sealed class ControllerTestDisplayState
{
    internal const int TrailCapacity = 192;
    internal static readonly long TrailLifetime = Stopwatch.Frequency * 85 / 100;
    private static readonly long StaleAfter = Stopwatch.Frequency / 2;
    private readonly object _gate = new();
    private readonly DisplayInput _generated = new();
    private readonly DisplayInput _hid = new();

    internal void Update(ControllerTestSource source, DualSenseDiagnosticReport? report, long at)
    {
        lock (_gate)
        {
            DisplayInput input = source == ControllerTestSource.WindowsHid ? _hid : _generated;
            if (report is not { } state)
            {
                input.Reset();
                return;
            }
            if (input.Ready && at - input.At > StaleAfter) input.Reset();
            input.Add(state, at);
        }
    }

    internal void Reset()
    {
        lock (_gate) { _generated.Reset(); _hid.Reset(); }
    }

    internal ControllerTestFrame Sample(long now, Span<TouchSegment> destination)
    {
        lock (_gate)
        {
            if (_hid.Ready && now - _hid.At > StaleAfter) _hid.Reset();
            if (_generated.Ready && now - _generated.At > StaleAfter) _generated.Reset();
            DisplayInput input = _hid.Ready ? _hid : _generated;
            int count = input.CopyTrail(now, destination);
            var sample = new ControllerTestFrame(input.Report, _hid.Ready ? ControllerTestSource.WindowsHid :
                _generated.Ready ? ControllerTestSource.Generated : ControllerTestSource.None,
                input.Report.Buttons | input.Edges, (byte)(HatDirections(input.Report.Hat) | input.DirectionEdges), count);
            _hid.ClearEdges();
            _generated.ClearEdges();
            return sample;
        }
    }

    internal static byte HatDirections(int hat) => hat switch
    {
        0 => 1, 1 => 3, 2 => 2, 3 => 6, 4 => 4, 5 => 12, 6 => 8, 7 => 9, _ => 0
    };

    private sealed class DisplayInput
    {
        private readonly TouchSegment[] _trail = new TouchSegment[TrailCapacity];
        private int _read, _count;
        internal DualSenseDiagnosticReport Report = DualSenseDiagnosticReport.Neutral;
        internal bool Ready;
        internal long At;
        internal uint Edges;
        internal byte DirectionEdges;

        internal void Add(DualSenseDiagnosticReport report, long at)
        {
            Append(Report.First, report.First, at, 0);
            Append(Report.Second, report.Second, at, 1);
            Edges |= report.Buttons & ~Report.Buttons;
            DirectionEdges |= (byte)(HatDirections(report.Hat) & ~HatDirections(Report.Hat));
            Report = report;
            At = at;
            Ready = true;
        }

        private void Append(DiagnosticTouch from, DiagnosticTouch to, long at, int slot)
        {
            if (!from.Active || !to.Active || from.Id != to.Id || (from.X == to.X && from.Y == to.Y)) return;
            if (_count == _trail.Length)
            {
                _read = (_read + 1) % _trail.Length;
                _count--;
            }
            _trail[(_read + _count++) % _trail.Length] = new(from, to, at, slot);
        }

        internal int CopyTrail(long now, Span<TouchSegment> destination)
        {
            while (_count > 0 && now - _trail[_read].At >= TrailLifetime)
            {
                _read = (_read + 1) % _trail.Length;
                _count--;
            }
            int count = Math.Min(destination.Length, _count);
            for (int i = 0; i < count; i++) destination[i] = _trail[(_read + i) % _trail.Length];
            return count;
        }

        internal void ClearEdges() { Edges = 0; DirectionEdges = 0; }

        internal void Reset()
        {
            Report = DualSenseDiagnosticReport.Neutral;
            Ready = false;
            ClearEdges();
            _read = _count = 0;
        }
    }
}
