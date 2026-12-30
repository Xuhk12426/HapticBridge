using System.Threading.Channels;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;

namespace HapticBridge.Integrations.VIIPER;

public interface IViiperControllerBridge : IDisposable
{
    bool IsConnected { get; }
    int AudioPort { get; }
    ViiperUsbipPortManager PortManager { get; }
    bool TryConnect(string host = "127.0.0.1", int apiPort = 3242);
    void Disconnect();
    bool SubmitInput(DualsenseInput input);
    bool SubmitDs4Report(Ds4ReportEx report);
}

public sealed class ViiperControllerBridge : IViiperControllerBridge
{
    private readonly object _gate = new();
    private readonly ViiperControllerTest _controller;
    private readonly bool _standard;
    private readonly Channel<Ds4ReportEx> _reports = Channel.CreateBounded<Ds4ReportEx>(16);
    private CancellationTokenSource? _stop;
    private Task? _session;
    private bool _disposed;
    private volatile bool _ready;
    private volatile string _status = "Virtual DualSense stopped";

    public ViiperControllerBridge() : this(new ViiperControllerTest(),false) { }
    public ViiperControllerBridge(bool standardInput) : this(new ViiperControllerTest(),standardInput) { }
    internal ViiperControllerBridge(ViiperControllerTest controller,bool standardInput=false){_controller=controller;_standard=standardInput;}

    public bool IsConnected => _ready;
    public string Status => _status;
    public int AudioPort => 0;
    public ViiperUsbipPortManager PortManager { get; } = new();

    public Task StartAsync()
    {
        lock (_gate)
        {
            ObjectDisposedException.ThrowIf(_disposed, this);
            if (_session is { IsCompleted: false }) return _session;
            _stop?.Dispose();
            var stop = _stop = new CancellationTokenSource();
            ClearReports();
            _last = Ds4ReportEx.CreateDefault();
            _status = _standard?"Starting virtual XInput controller":"Starting virtual DualSense";
            return _session = Task.Run(async () =>
            {
                try
                {
                    var progress=new ProgressSink(update =>
                    {
                        lock (_gate)
                        {
                            if (stop.IsCancellationRequested) return;
                            _status = update.Detail;
                            if (update.Detail.StartsWith(_standard?"Virtual XInput controller connected.":"Virtual DualSense connected.", StringComparison.Ordinal)) _ready = true;
                        }
                    });
                    var result=await (_standard?_controller.RunStandardFromStatesAsync(ReadAsync,progress,stop.Token):_controller.RunFromStatesAsync(ReadAsync,progress,stop.Token)).ConfigureAwait(false);
                    _status = result.Detail;
                }
                catch (OperationCanceledException) when (stop.IsCancellationRequested) { }
                catch (Exception error) { _status = error.Message; }
                finally
                {
                    lock (_gate)
                    {
                        _ready = false;
                        ClearReports();
                    }
                }
            });
        }
    }

    public bool TryConnect(string host = "127.0.0.1", int apiPort = 3242)
    {
        if (host != "127.0.0.1" || apiPort != 3242) return false;
        Task session = StartAsync();
        SpinWait.SpinUntil(() => IsConnected || session.IsCompleted, TimeSpan.FromSeconds(25));
        if (IsConnected) return true;
        Disconnect();
        return false;
    }

    public void Disconnect()
    {
        lock (_gate)
        {
            _ready = false;
            _stop?.Cancel();
            ClearReports();
        }
    }

    public bool SubmitInput(DualsenseInput input)
    {
        if (input.DPad > 8) return false;
        int buttons = input.DPad;
        if (input.ButtonSquare) buttons |= 0x10;
        if (input.ButtonCross) buttons |= 0x20;
        if (input.ButtonCircle) buttons |= 0x40;
        if (input.ButtonTriangle) buttons |= 0x80;
        if (input.ButtonL1) buttons |= 0x100;
        if (input.ButtonR1) buttons |= 0x200;
        if (input.ButtonL2) buttons |= 0x400;
        if (input.ButtonR2) buttons |= 0x800;
        if (input.ButtonCreate) buttons |= 0x1000;
        if (input.ButtonOptions) buttons |= 0x2000;
        if (input.ButtonL3) buttons |= 0x4000;
        if (input.ButtonR3) buttons |= 0x8000;
        return SubmitDs4Report(new Ds4ReportEx
        {
            Buttons = (ushort)buttons,
            ThumbLX = input.ThumbLX, ThumbLY = input.ThumbLY, ThumbRX = input.ThumbRX, ThumbRY = input.ThumbRY,
            TriggerL = input.TriggerL2, TriggerR = input.TriggerR2,
            SpecialButtons = (byte)((input.ButtonPs ? 1 : 0) | (input.ButtonTouchpadClick ? 2 : 0)),
            GyroX = input.GyroX, GyroY = input.GyroY, GyroZ = input.GyroZ,
            AccelX = input.AccelX, AccelY = input.AccelY, AccelZ = input.AccelZ,
            Touch1Active = input.Touch1Active, Touch1X = input.Touch1X, Touch1Y = input.Touch1Y,
            Touch2Active = input.Touch2Active, Touch2X = input.Touch2X, Touch2Y = input.Touch2Y
        });
    }

    public bool SubmitDs4Report(Ds4ReportEx report)
    {
        if (report.DPad > 8 || (report.SpecialButtons & ~3) != 0) return false;
        lock (_gate)
        {
            if (report.Timing is { } timing) timing.Queued = WirelessLatency.Now;
            return _ready && _reports.Writer.TryWrite(report.Snapshot());
        }
    }

    public void ApplyWirelessState(WirelessControllerState state)
    {
        lock (_gate)
        {
            if (!state.Attached)
            {
                ClearReports();
                if (_ready) _reports.Writer.TryWrite(Ds4ReportEx.CreateDefault());
                return;
            }
            if (!_ready) return;
            if (!SubmitDs4Report(new Ds4ReportEx
            {
                Timing = state.Timing,
                Buttons = (ushort)(state.Buttons | state.Hat),
                SpecialButtons = state.SpecialButtons,
                ThumbLX = state.LeftX, ThumbLY = state.LeftY, ThumbRX = state.RightX, ThumbRY = state.RightY,
                TriggerL = state.LeftTrigger, TriggerR = state.RightTrigger,
                Touch1X = state.Touch1.X, Touch1Y = state.Touch1.Y, Touch1Active = state.Touch1.Active,
                Touch1TrackingId = state.Touch1.Id,
                Touch2X = state.Touch2.X, Touch2Y = state.Touch2.Y, Touch2Active = state.Touch2.Active,
                Touch2TrackingId = state.Touch2.Id,
                GyroX = state.Gyroscope.X, GyroY = state.Gyroscope.Y, GyroZ = state.Gyroscope.Z,
                AccelX = state.Accelerometer.X, AccelY = state.Accelerometer.Y, AccelZ = state.Accelerometer.Z
            })) throw new IOException("The virtual DualSense input queue is full.");
        }
    }

    private Ds4ReportEx _last = Ds4ReportEx.CreateDefault();

    private async ValueTask<Ds4ReportEx> ReadAsync(CancellationToken stop)
    {
        using var keepAlive = CancellationTokenSource.CreateLinkedTokenSource(stop);
        keepAlive.CancelAfter(100);
        try
        {
            var next = await _reports.Reader.ReadAsync(keepAlive.Token).ConfigureAwait(false);
            if (next.Timing is { } timing) timing.Dequeued = WirelessLatency.Now;
            _last = next.Timing is null ? next : next.Snapshot();
            _last.Timing = null;
            return next;
        }
        catch (OperationCanceledException) when (!stop.IsCancellationRequested) { return _last; }
    }

    private void ClearReports()
    {
        while (_reports.Reader.TryRead(out _)) { }
    }

    public void Dispose()
    {
        lock (_gate)
        {
            if (_disposed) return;
            _disposed = true;
            Disconnect();
            if (_stop is { } stop)
            {
                if (_session is { } task)
                    _ = task.ContinueWith(_ => stop.Dispose(), TaskScheduler.Default);
                else stop.Dispose();
            }
        }
    }

    private sealed class ProgressSink(Action<ViiperTestUpdate> report) : IProgress<ViiperTestUpdate>
    {
        public void Report(ViiperTestUpdate value) => report(value);
    }
}
