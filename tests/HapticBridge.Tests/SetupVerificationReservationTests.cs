using HapticBridge.Core.Spatial;
using HapticBridge.Setup.PcSetup;
using HapticBridge.UI;
using HapticBridge.UI.ViewModels;
using CommunityToolkit.Mvvm.Input;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class SetupVerificationReservationTests
{
    [TestMethod]
    public void NativeOrPrimaryOwnershipAndActiveGamePreventAnySetupReservation()
    {
        using var gate = new PlayGate();
        gate.Observe(false);
        var owner = new ControllerModeOwnership();
        foreach (var mode in new[] {ControllerMode.NativeDualSense, ControllerMode.PrimaryGameEffects})
        {
            using var active = owner.TryAcquire(mode);
            Assert.IsNotNull(active);
            Assert.ThrowsException<InvalidOperationException>(() =>
                SetupVerificationReservation.Acquire(gate, owner, () => false));
            Assert.IsFalse(gate.Maintenance, "Failed controller acquisition must release maintenance.");
            Assert.AreEqual(mode, owner.Mode, "Do not modify or stop the actual controller's existing lease.");
        }
        gate.Observe(true);
        Assert.ThrowsException<InvalidOperationException>(() =>
            SetupVerificationReservation.Acquire(gate, owner, () => false));
        Assert.AreEqual(ControllerMode.Idle, owner.Mode);
    }

    [TestMethod]
    public async Task VerificationBlocksNewControllerAndLaunchUntilActualReservationEnds()
    {
        using var gate = new PlayGate();
        gate.Observe(false);
        var owner = new ControllerModeOwnership();
        var probe = SetupVerificationReservation.Acquire(gate, owner, () => false);
        Assert.AreEqual(ControllerMode.SetupVerification, owner.Mode);
        Assert.IsTrue(gate.Maintenance);
        Assert.IsNull(owner.TryAcquire(ControllerMode.NativeDualSense));
        Assert.IsNull(owner.TryAcquire(ControllerMode.PrimaryGameEffects));
        Assert.ThrowsException<MaintenanceInProgressException>(() => gate.RequireLaunchReady());
        Assert.ThrowsException<MaintenanceInProgressException>(() => gate.Profile(_ => Task.CompletedTask));
        var externallyObserved = gate.ObserveAndQuiesce();
        Assert.IsFalse(externallyObserved.IsCompleted, "External game output must wait for actual setup cleanup.");
        probe.Dispose();
        await externallyObserved;
        Assert.IsFalse(gate.Maintenance);
        using var next = owner.TryAcquire(ControllerMode.PrimaryGameEffects);
        Assert.IsNotNull(next);
        probe.Dispose();
        Assert.AreEqual(ControllerMode.PrimaryGameEffects, owner.Mode, "An old lease cannot remove a new owner.");
    }

    [TestMethod]
    public async Task ViewModelNeverRunsProbeWhenLeaseUnavailableAndReleasesAfterFailure()
    {
        using var gate = new PlayGate();
        gate.Observe(false);
        var owner = new ControllerModeOwnership();
        var entered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        int calls = 0;
        var model = new PcSetupViewModel(new InstalledSetup(), async () =>
        {
            Interlocked.Increment(ref calls);
            entered.TrySetResult();
            await release.Task;
            throw new InvalidOperationException("Injected probe failure.");
        });
        model.ReserveVerification = () => SetupVerificationReservation.Acquire(gate, owner, () => false);
        await model.RefreshAsync();
        using (var gameplay = owner.TryAcquire(ControllerMode.PrimaryGameEffects))
        {
            Assert.IsNotNull(gameplay);
            await ((IAsyncRelayCommand)model.Verify).ExecuteAsync(null);
            Assert.AreEqual(0, calls);
            Assert.IsFalse(model.Verifying);
        }
        var running = ((IAsyncRelayCommand)model.Verify).ExecuteAsync(null);
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(5));
        Assert.AreEqual(1, calls);
        Assert.IsTrue(model.Verifying);
        Assert.IsTrue(gate.Maintenance);
        Assert.IsNull(owner.TryAcquire(ControllerMode.NativeDualSense));
        release.TrySetResult();
        await running;
        Assert.IsFalse(model.Verifying);
        Assert.IsFalse(gate.Maintenance);
        Assert.AreEqual(ControllerMode.Idle, owner.Mode);
        StringAssert.Contains(model.Message, "Injected probe failure");
        Assert.IsTrue(model.Required.All(x => x.State == ComponentState.Compatible));
    }

    [TestMethod]
    public async Task VerificationCleanupChecksActualEndpointEvenWhenWorkerFaults()
    {
        int checks = 0;
        var failed = new InvalidOperationException("Worker failed while removing controller.");
        var result = await Assert.ThrowsExceptionAsync<InvalidOperationException>(() =>
            BackendVerification.CompleteCleanupAsync(Task.FromException(failed),
                () => { checks++; return false; }, TimeSpan.FromSeconds(1)));
        Assert.AreSame(failed, result);
        Assert.AreEqual(1, checks);
        await Assert.ThrowsExceptionAsync<TaskCanceledException>(() =>
            BackendVerification.CompleteCleanupAsync(Task.CompletedTask, () => true, TimeSpan.FromMilliseconds(5)));
    }

    private sealed class InstalledSetup : IPcSetupService
    {
        public IReadOnlyList<SetupComponent> Inspect() =>
            [new("viiper", "VIIPER", "test", false, ComponentState.Compatible, ""),
             new("usbip", "USB/IP", "test", false, ComponentState.Compatible, "")];
        public Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default,
            bool repair = false) => throw new AssertFailedException("Probe must not install dependencies");
    }
}
