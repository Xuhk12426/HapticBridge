using System.Collections.ObjectModel;
using System.ComponentModel;
using HapticBridge.Setup.PcSetup;

namespace HapticBridge.UI.ViewModels;

public sealed class PcSetupViewModel : ViewModelBase
{
    private readonly IPcSetupService service;
    private bool busy, checking;
    private string message = "Checking required components…";
    private string[] pending = [];
    private bool repairing;
    public ObservableCollection<SetupComponent> Required { get; } = [];
    public ObservableCollection<SetupComponent> Optional { get; } = [];
    public bool Busy { get => busy || checking; }
    public bool NeedsSetup => Required.Any(x => x.State != ComponentState.Compatible);
    public string Message { get => message; private set => SetProperty(ref message, value); }
    internal void ShowError(string text) => Message = text;
    public bool ApprovalVisible => pending.Length > 0;
    public string ApprovalText => $"{(repairing ? "Repair" : "Install")} {string.Join(", ", pending.Select(id => Required.Concat(Optional).First(x => x.Id == id).Name))}? Windows may request administrator approval.";
    public IRelayCommand Refresh { get; }
    public IRelayCommand InstallRequired { get; }
    public IRelayCommand<SetupComponent> Install { get; }
    public IRelayCommand<SetupComponent> Repair { get; }
    public IRelayCommand Confirm { get; }
    public IRelayCommand Cancel { get; }

    public PcSetupViewModel() : this(new PcSetupService()) { }

    internal PcSetupViewModel(IPcSetupService service)
    {
        this.service = service;
        Refresh = Track(new AsyncRelayCommand(RefreshAsync, () => !Busy));
        InstallRequired = Track(new RelayCommand(() => Request(Required.Where(x => x.CanInstall).Select(x => x.Id).ToArray(), false),
            () => !Busy && Required.Any(x => x.CanInstall) && !Required.Any(x => x.State is ComponentState.Incompatible or ComponentState.RepairRequired or ComponentState.RestartRequired)));
        Install = Track(new RelayCommand<SetupComponent>(x => Request([x!.Id], false), x => !Busy && x?.CanInstall == true));
        Repair = Track(new RelayCommand<SetupComponent>(x => Request([x!.Id], true), x => !Busy && x?.CanRepair == true));
        Confirm = Track(new AsyncRelayCommand(ConfirmAsync, () => !Busy && ApprovalVisible));
        Cancel = Track(new RelayCommand(ClearApproval, () => !Busy && ApprovalVisible));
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
        checking = true; Notify();
        try { await InspectAsync(); }
        catch (Exception ex) { Message = $"Could not check components. {ex.Message}"; }
        finally { checking = false; Notify(); }
    }
    private async Task InspectAsync()
    {
        var items = await Task.Run(service.Inspect);
        Required.Clear(); Optional.Clear();
        foreach (var item in items) (item.Optional ? Optional : Required).Add(item);
        Message = NeedsSetup ? "Required components need attention. Controller testing and PC haptic capture may be unavailable."
            : "Required components are available.";
    }
    private async Task ConfirmAsync()
    {
        if (Busy || !ApprovalVisible) return;
        var ids = pending; bool repair = repairing;
        pending = []; busy = true; Notify();
        try
        {
            await service.InstallAsync(ids, new Progress<string>(s => Message = s), repair: repair);
            await InspectAsync();
        }
        catch (Exception ex)
        {
            try { await InspectAsync(); } catch { }
            Message = ex is System.ComponentModel.Win32Exception { NativeErrorCode: 1223 }
                ? "Administrator approval was canceled." : $"Setup stopped. {ex.Message}";
        }
        finally { busy = false; Notify(); }
    }
}
