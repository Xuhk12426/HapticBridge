using HapticBridge.Setup.PcSetup;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using System.Runtime.InteropServices;

namespace HapticBridge.Tests;

[TestClass]
public sealed class PcSetupWorkflowTests
{
    private static SetupComponent Component(string id, ComponentState state, bool optional = false, bool repair = false) =>
        new(id, id, "test", optional, state, "") { CanRepair = repair };

    private static IReadOnlyList<SetupComponent> Catalog(ComponentState viiper, ComponentState usbip,
        ComponentState apollo = ComponentState.Missing, ComponentState hide = ComponentState.Missing) =>
        [Component("viiper", viiper), Component("usbip", usbip), Component("apollo", apollo, true),
            Component("hidhide", hide, true)];

    [TestMethod]
    public void DefaultSelectionsPreserveVirtualIntentButDirectNeverPreselectsComponents()
    {
        foreach (var state in Enum.GetValues<ComponentState>())
        {
            var required = Component("viiper", state, repair: state == ComponentState.RepairRequired);
            var optional = Component("apollo", state, true);
            Assert.AreEqual(state == ComponentState.Missing,
                PcSetupWorkflowPolicy.DefaultSelected(PcSetupWorkflow.VirtualDualSense, required));
            Assert.IsFalse(PcSetupWorkflowPolicy.DefaultSelected(PcSetupWorkflow.VirtualDualSense, optional));
            Assert.IsFalse(PcSetupWorkflowPolicy.DefaultSelected(PcSetupWorkflow.LocalOrDirect, required));
            Assert.IsFalse(PcSetupWorkflowPolicy.DefaultSelected(PcSetupWorkflow.LocalOrDirect, optional));
        }
    }

    [TestMethod]
    public void DirectWorkflowDefersVirtualProblemsWithoutClaimingTheyAreInstalled()
    {
        foreach (var state in Enum.GetValues<ComponentState>())
        {
            var items = Catalog(state, state);
            Assert.AreEqual(PcSetupOutcome.Ready, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, items, []));
            Assert.IsTrue(items.Take(2).All(x => x.State == state));
            var expected = state switch {
                ComponentState.Compatible or ComponentState.Operational => PcSetupOutcome.Ready,
                ComponentState.RestartRequired => PcSetupOutcome.RestartRequired,
                _ => PcSetupOutcome.NeedsAttention
            };
            Assert.AreEqual(expected, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense, items, []), state.ToString());
        }
        Assert.AreEqual(PcSetupOutcome.NeedsAttention, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense,
            Catalog(ComponentState.Compatible, ComponentState.Missing), []));
    }

    [TestMethod]
    public void RestartOnlyBlocksRelevantOrExplicitlySelectedPackages()
    {
        var items = Catalog(ComponentState.Compatible, ComponentState.Operational, ComponentState.RestartRequired);
        Assert.AreEqual(PcSetupOutcome.Ready, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense, items, []));
        Assert.AreEqual(PcSetupOutcome.Ready, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, items, []));
        Assert.AreEqual(PcSetupOutcome.RestartRequired,
            PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, items, ["apollo"]));
        Assert.AreEqual(PcSetupOutcome.RestartRequired,
            PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense, items, ["apollo"]));
        Assert.AreEqual(PcSetupOutcome.RestartRequired,
            PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect,
                Catalog(ComponentState.RestartRequired, ComponentState.Missing), ["viiper"]));
        Assert.AreEqual(PcSetupOutcome.NeedsAttention,
            PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, items, ["hidhide"]));
    }

    [TestMethod]
    public void UnknownDuplicateAndUnsupportedCatalogsFailClosed()
    {
        var items = Catalog(ComponentState.Compatible, ComponentState.Compatible);
        Assert.AreEqual(PcSetupOutcome.NeedsAttention, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, items, ["unknown"]));
        Assert.AreEqual(PcSetupOutcome.NeedsAttention, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense,
            [Component("viiper", ComponentState.Compatible)], []));
        Assert.AreEqual(PcSetupOutcome.NeedsAttention, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect,
            [Component("viiper", ComponentState.Compatible), Component("viiper", ComponentState.Missing)], []));
        var unsupported = items.Select(x => x with { State = ComponentState.Unsupported }).ToArray();
        Assert.AreEqual(PcSetupOutcome.Unsupported, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.LocalOrDirect, unsupported, []));
        Assert.AreEqual(PcSetupOutcome.Unsupported, PcSetupWorkflowPolicy.Evaluate(PcSetupWorkflow.VirtualDualSense, [], []));
    }

    [TestMethod]
    public async Task PlatformGuardPrecedesWindowsRegistryOrPackageOperations()
    {
        Assert.IsTrue(PcSetupService.SupportsAutomaticSetup(true, Architecture.X64));
        Assert.IsFalse(PcSetupService.SupportsAutomaticSetup(true, Architecture.Arm64));
        Assert.IsFalse(PcSetupService.SupportsAutomaticSetup(false, Architecture.X64));
        if (!OperatingSystem.IsWindows() || RuntimeInformation.OSArchitecture != Architecture.X64)
        {
            var service = new PcSetupService();
            var items = service.Inspect();
            Assert.AreEqual(4, items.Count);
            Assert.IsTrue(items.All(x => x.State == ComponentState.Unsupported && !x.CanInstall && !x.CanRepair));
            await Assert.ThrowsExceptionAsync<NotSupportedException>(() => service.InstallAsync(["viiper"], new Progress<string>()));
        }
    }
}
