using System.Collections.ObjectModel;
using System.ComponentModel;
using HapticBridge.Setup.PcSetup;

namespace HapticBridge.UI.ViewModels;

public sealed class PcSetupViewModel : ViewModelBase
{
    private readonly IPcSetupService service;
    private bool busy, checking, verifying;
    private readonly Func<Task> verifyBackend;
    internal Func<IDisposable>? ReserveVerification { get; set; }
    internal bool Verifying => verifying;
    private string message = "Checking virtual DualSense dependencies…";
    private string[] pending = [];
    private bool repairing;
    public ObservableCollection<SetupComponent> Required { get; } = [];
    public ObservableCollection<SetupComponent> Optional { get; } = [];
    public bool Busy { get => busy || checking; }
    public bool NeedsSetup => Required.Any(x => x.State is not (ComponentState.Compatible or ComponentState.Operational));
    public string Message { get => message; private set => SetProperty(ref message, value); }
    internal void ShowError(string text) => Message = text;
    private CancellationTokenSource? active;
    public bool ApprovalVisible => pending.Length > 0;
    public string ApprovalText => $"{(repairing ? "Repair" : "Install")} {string.Join(", ", pending.Select(id => Required.Concat(Optional).First(x => x.Id == id).Name))}? Windows may request administrator approval." + (pending.Contains("apollo") ? " Apollo is unsigned. Review Windows warnings." : "");
    public IRelayCommand Verify { get; }
    public IRelayCommand Refresh { get; }
    public IRelayCommand InstallRequired { get; }
    public IRelayCommand<SetupComponent> Install { get; }
    public IRelayCommand<SetupComponent> Repair { get; }
    public IRelayCommand Confirm { get; }
    public IRelayCommand Cancel { get; }

    public PcSetupViewModel() : this(new PcSetupService()) { }

    internal PcSetupViewModel(IPcSetupService service, Func<Task>? verifyBackend = null)
    {
        this.service = service;
        this.verifyBackend = verifyBackend ?? BackendVerification.RunAsync;
        Verify = Track(new AsyncRelayCommand(VerifyAsync, () => !Busy && !ApprovalVisible && Required.Count == 2 && !NeedsSetup));
        Refresh = Track(new AsyncRelayCommand(RefreshAsync, () => !Busy));
        InstallRequired = Track(new RelayCommand(() => Request(Required.Where(x => x.CanInstall).Select(x => x.Id).ToArray(), false),
            () => !Busy && Required.Any(x => x.CanInstall)));
        Install = Track(new RelayCommand<SetupComponent>(x => Request([x!.Id], false), x => !Busy && x?.CanInstall == true));
        Repair = Track(new RelayCommand<SetupComponent>(x => Request([x!.Id], true), x => !Busy && x?.CanRepair == true));
        Confirm = Track(new AsyncRelayCommand(ConfirmAsync, () => !Busy && ApprovalVisible));
        Cancel = Track(new RelayCommand(() => { if (active != null) active.Cancel(); else ClearApproval(); }, () => active != null || ApprovalVisible));
    }
    private async Task VerifyAsync()
    {
        if (Busy || ApprovalVisible || Required.Count != 2 || NeedsSetup) return;
        IDisposable reservation;
        try
        {
            // The main window supplies the same exclusive gates used by real
            // local/wireless game output. Never start a probe without them.
            reservation = ReserveVerification?.Invoke() ??
                throw new InvalidOperationException("Controller ownership is unavailable. Reopen PC Setup from the main window.");
        }
        catch (Exception ex)
        {
            Message = ex.Message;
            return;
        }
        verifying = busy = true;
        OnPropertyChanged(nameof(Verifying));
        Notify();
        Message = "Testing virtual DualSense attachment and WASAPI capture…";
        try
        {
            await Task.Run(verifyBackend);
            for (int i = 0; i < Required.Count; i++)
                Required[i] = Required[i] with { State = ComponentState.Operational };
            Message = "Virtual DualSense, WASAPI capture and endpoint removal passed.";
        }
        catch (Exception ex)
        {
            try { await InspectAsync(); } catch { }
            Message = "Verification failed. " + ex.Message + " Check USB/IP and close competing controller tools.";
        }
        finally
        {
            // BackendVerification has already completed its controller and
            // endpoint cleanup (or reported failure) before releasing the gates.
            reservation.Dispose();
            verifying = busy = false;
            OnPropertyChanged(nameof(Verifying));
            Notify();
        }
    }

    private void Notify()
    {
        OnPropertyChanged(nameof(Busy)); OnPropertyChanged(nameof(NeedsSetup));
        OnPropertyChanged(nameof(ApprovalVisible)); OnPropertyChanged(nameof(ApprovalText));
        RefreshCommands();
    }
    private void Request(string[] ids, bool repair)
    {
        pending = ids; repairing = repair; Notify();
    }
    private void ClearApproval() { pending = []; Notify(); }
    public async Task RefreshAsync()
    {
        if (Busy) return;
        pending = []; checking = true; Notify();
        try { await InspectAsync(); }
        catch (Exception ex) { Message = $"Could not check components. {ex.Message}"; }
        finally { checking = false; Notify(); }
    }
    private async Task InspectAsync()
    {
        var items = await Task.Run(service.Inspect);
        Required.Clear(); Optional.Clear();
        foreach (var item in items) (item.Optional ? Optional : Required).Add(item);
        Message = NeedsSetup ? "Virtual DualSense dependencies need attention. Nonvirtual haptics have separate game and controller readiness checks."
            : "Virtual DualSense dependencies detected. Run the virtual DualSense test to verify audio.";
    }
    private async Task ConfirmAsync()
    {
        if (Busy || !ApprovalVisible) return;
        var ids = pending; bool repair = repairing;
        using var cancellation = new CancellationTokenSource();
        active = cancellation; pending = []; busy = true; Notify();
        try
        {
            await service.InstallAsync(ids, new Progress<string>(s => { if (active == cancellation) Message = s; }), cancellation.Token, repair: repair);
            await InspectAsync();
        }
        catch (Exception ex)
        {
            try { await InspectAsync(); } catch { }
            Message = ex is OperationCanceledException ? "Setup canceled. Refresh and retry." : ex is System.ComponentModel.Win32Exception { NativeErrorCode: 1223 }
                ? "Administrator approval was canceled." : $"Setup stopped. {ex.Message} Check connectivity and refresh to retry.";
        }
        finally { active = null; busy = false; Notify(); }
    }
}
