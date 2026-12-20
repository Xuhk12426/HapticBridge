using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.UI.ViewModels;

/// <summary>Input observed from the active wireless controller for local haptic tests.</summary>
public sealed class ControllerSessionViewModel : ViewModelBase
{
    private readonly object _gate = new();
    private readonly Queue<DualSenseTestInput?> _pending = new();
    private DualSenseTestInput? _last, _input;
    private bool _scheduled;

    public bool IsRunning => _input.HasValue;
    public bool HasInput => IsRunning;
    public DualSenseTestInput? TestInput => _input;

    internal static DualSenseTestInput? Map(WirelessControllerState state)
    {
        if (!state.Attached) return null;
        var buttons = (DualSenseTestButtons)state.Buttons &
            (DualSenseTestButtons.Square | DualSenseTestButtons.Cross | DualSenseTestButtons.Circle |
             DualSenseTestButtons.Triangle | DualSenseTestButtons.L1 | DualSenseTestButtons.R1 |
             DualSenseTestButtons.L3 | DualSenseTestButtons.R3);
        if (state.LeftTrigger >= 12) buttons |= DualSenseTestButtons.L2;
        if (state.RightTrigger >= 12) buttons |= DualSenseTestButtons.R2;
        return new(buttons, state.LeftTrigger, state.RightTrigger);
    }

    internal void ObserveWireless(WirelessControllerState state)
    {
        var input = Map(state);
        lock (_gate)
        {
            if (_last == input) return;
            _last = input;
            if (_pending.Count == 64) _pending.Dequeue();
            _pending.Enqueue(input);
            if (_scheduled) return;
            _scheduled = true;
        }
        Dispatcher.UIThread.Post(ApplyPending);
    }

    private void ApplyPending()
    {
        for (;;)
        {
            DualSenseTestInput? input;
            lock (_gate)
            {
                if (_pending.Count == 0) { _scheduled = false; return; }
                input = _pending.Dequeue();
            }
            bool wasRunning = IsRunning;
            SetProperty(ref _input, input, nameof(TestInput));
            if (wasRunning != IsRunning)
            {
                OnPropertyChanged(nameof(IsRunning));
                OnPropertyChanged(nameof(HasInput));
            }
        }
    }
}
