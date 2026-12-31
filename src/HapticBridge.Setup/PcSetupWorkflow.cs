namespace HapticBridge.Setup.PcSetup;

/// <summary>Dependency intent is explicit user choice, never a claim that a controller or game route is qualified.</summary>
public enum PcSetupWorkflow { VirtualDualSense, LocalOrDirect }
public enum PcSetupOutcome { Ready, NeedsAttention, RestartRequired, Unsupported }

public static class PcSetupWorkflowPolicy
{
    private static bool Installed(SetupComponent item) =>
        item.State is ComponentState.Compatible or ComponentState.Operational;

    public static bool DefaultSelected(PcSetupWorkflow workflow, SetupComponent item) =>
        workflow == PcSetupWorkflow.VirtualDualSense && !item.Optional && item.CanInstall;

    public static PcSetupOutcome Evaluate(PcSetupWorkflow workflow, IReadOnlyList<SetupComponent> inspected,
        IEnumerable<string> selectedIds)
    {
        // An unavailable or duplicate catalog is not evidence of an app-ready host.
        if (inspected.Count == 0 || inspected.All(x => x.State == ComponentState.Unsupported))
            return PcSetupOutcome.Unsupported;
        if (workflow is not (PcSetupWorkflow.VirtualDualSense or PcSetupWorkflow.LocalOrDirect))
            return PcSetupOutcome.NeedsAttention;
        var found = new Dictionary<string,SetupComponent>(StringComparer.Ordinal);
        foreach (var item in inspected)
            if (!found.TryAdd(item.Id, item)) return PcSetupOutcome.NeedsAttention;
        var relevant = new HashSet<string>(selectedIds, StringComparer.Ordinal);
        if (workflow == PcSetupWorkflow.VirtualDualSense)
        {
            // Exact required package identity, not just the number of rows returned.
            relevant.Add("viiper");
            relevant.Add("usbip");
        }
        if (relevant.Any(id => !found.ContainsKey(id))) return PcSetupOutcome.NeedsAttention;
        var items = relevant.Select(id => found[id]).ToArray();
        if (items.Any(x => x.State == ComponentState.RestartRequired)) return PcSetupOutcome.RestartRequired;
        return items.All(Installed) ? PcSetupOutcome.Ready : PcSetupOutcome.NeedsAttention;
    }

    public static string RequirementLabel(SetupComponent item) =>
        item.Optional ? "Optional" : "Required for virtual DualSense";
}
