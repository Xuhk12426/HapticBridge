using System.ComponentModel;
using System.Diagnostics;
using HapticBridge.Setup.HidHide;

namespace HapticBridge.Setup.Engine;

public enum SetupRepairState
{
    Configured,
    Planned,
    NeedsAttention,
    Verified,
    Unverified
}

public sealed record SetupRepairItem(string Component, SetupRepairState State, string Detail, string BackupPaths = "")
{
    public bool CanRepairAccess => Component == "HidHide" && State == SetupRepairState.Planned;
    public string Status => State switch
    {
        SetupRepairState.Configured => "Configured",
        SetupRepairState.Planned => "Will apply",
        SetupRepairState.NeedsAttention => "Needs attention",
        SetupRepairState.Verified => "Verified",
        _ => "Unverified"
    };
}

public sealed class SetupRepairPlan
{
    internal SetupRepairPlan(List<SetupRepairItem> items, List<SetupRepairAction> actions, bool includesHidHide = true)
    {
        Items = items.AsReadOnly();
        Actions = actions.AsReadOnly();
        IncludesHidHide = includesHidHide;
    }

    public IReadOnlyList<SetupRepairItem> Items { get; }
    public int ChangeCount => Actions.Count;
    public bool HasHidHideRepair => Actions.Any(action => action.Target.Component == SetupRepairEngine.HidHideComponent);
    internal IReadOnlyList<SetupRepairAction> Actions { get; }
    internal bool IncludesHidHide { get; }
}

internal sealed record SetupRepairTarget(string Component, string Path, string EndpointId = "",
    string EndpointName = "", string FallbackOutput = "", string FallbackOutputId = "", bool Launch = false,
    bool Inverse = false);

internal sealed record SetupRepairAction(SetupRepairTarget Target, Func<SetupRepairItem> Execute);

public sealed class SetupRepairEngine(HidHideAccessService hidHide)
{
    internal const string HidHideComponent = "HidHide";
    private readonly HidHideAccessService? _hidHide = hidHide;
    private readonly object _applyLock = new();

    public IReadOnlyList<SetupRepairItem> Apply(SetupRepairPlan approvedPlan, IProgress<string>? progress = null,
        bool onlyHidHide = true)
    {
        lock (_applyLock)
        {
            var current = InspectHidHide();
            var results = new List<SetupRepairItem>();
            foreach (var approved in approvedPlan.Actions)
            {
                var action = current.Actions.FirstOrDefault(candidate => candidate.Target == approved.Target);
                if (action is null) continue;
                progress?.Report(HidHideComponent);
                try { results.Add(action.Execute()); }
                catch (Exception error) { results.Add(Attention(HidHideComponent, error.Message)); }
            }
            return results.Count > 0 ? results : current.Items;
        }
    }

    public SetupRepairPlan InspectHidHide()
    {
        lock (_applyLock)
        {
            if (_hidHide is null) return new([], []);
            var (item, action) = InspectHidHide(_hidHide);
            return new([item], action is null ? [] : [action]);
        }
    }

    public SetupRepairItem? PrepareNativeControllerAccess()
    {
        lock (_applyLock)
        {
            var plan = InspectHidHide();
            return (plan.HasHidHideRepair ? Apply(plan, onlyHidHide: true) : plan.Items).SingleOrDefault();
        }
    }

    private static (SetupRepairItem, SetupRepairAction?) InspectHidHide(HidHideAccessService hidHide)
    {
        HidHideAccess? access;
        try { access = hidHide.Inspect(); }
        catch (Exception exception) when (exception is Win32Exception or IOException)
        {
            Trace.TraceWarning("HidHide inspection failed: {0}", exception);
            return (Attention(HidHideComponent, $"Could not check HidHide. Close its configuration client and check again. {exception.Message}"), null);
        }

        if (access is null) return (Configured(HidHideComponent, "HidHide is optional. Its driver is not present."), null);
        if (!access.HidingEnabled) return (Configured(HidHideComponent, "HidHide device hiding is off."), null);
        if (access.CanReadHiddenDevices)
            return (Configured(HidHideComponent, "HidHide allows this executable to read hidden controllers."), null);

        var target = new SetupRepairTarget(HidHideComponent, hidHide.ApplicationPath, Inverse: access.Inverse);
        return Planned(target, "Allow this executable to read the Apollo controller through HidHide.", () =>
        {
            var (verified, backup) = hidHide.AllowAccess(target.Inverse);
            return verified
                ? Verified(HidHideComponent, "HidHide now allows this executable to read hidden controllers.", backup)
                : Unverified(HidHideComponent, "Could not verify the HidHide application list. Check again before retrying.", backup);
        });
    }

    private static (SetupRepairItem, SetupRepairAction) Planned(SetupRepairTarget target, string detail, Func<SetupRepairItem> action) =>
        (new SetupRepairItem(target.Component, SetupRepairState.Planned, detail), new SetupRepairAction(target, action));

    private static SetupRepairItem Configured(string component, string detail) => new(component, SetupRepairState.Configured, detail);
    private static SetupRepairItem Attention(string component, string detail, string backups = "") => new(component, SetupRepairState.NeedsAttention, detail, backups);
    private static SetupRepairItem Verified(string component, string detail, string backups = "") => new(component, SetupRepairState.Verified, detail, backups);
    private static SetupRepairItem Unverified(string component, string detail, string backups) => new(component, SetupRepairState.Unverified, detail, backups);
 }
