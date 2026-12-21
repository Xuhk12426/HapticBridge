using HapticBridge.Setup.PcSetup;
using HapticBridge.UI.ViewModels;
using CommunityToolkit.Mvvm.Input;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class PcSetupTests
{
    [TestMethod]
    public void BackendVersionMustMatchExactly()
    {
        const string version = "0.1.9-rc4.6.6";
        Assert.IsTrue(PcSetupService.IsExactVersion("v" + version, version));
        Assert.IsFalse(PcSetupService.IsExactVersion("0.1.9", version));
        Assert.IsFalse(PcSetupService.IsExactVersion("0.1.9-rc4.6.7", version));
        Assert.IsFalse(PcSetupService.IsExactVersion(null, version));
    }

    [TestMethod]
    public void PackageHashMustMatch()
    {
        string hash = new('a', 64);
        Assert.IsTrue(PcSetupService.HashMatches(hash.ToUpperInvariant(), hash));
        Assert.IsFalse(PcSetupService.HashMatches(new string('b', 64), hash));
        Assert.IsFalse(PcSetupService.HashMatches("abc", "abc"));
    }

    [TestMethod]
    public void OnlyMissingComponentsOfferInstallation()
    {
        foreach (var state in Enum.GetValues<ComponentState>())
        {
            var item = new SetupComponent("viiper", "VIIPER", "test", false, state, "");
            Assert.AreEqual(state == ComponentState.Missing, item.CanInstall);
            Assert.IsFalse(item.CanRepair);
        }
    }

    [TestMethod]
    public async Task SetupRequiresApprovalAndRefreshesAfterInstall()
    {
        var service = new FakeSetup();
        var model = new PcSetupViewModel(service);
        await model.RefreshAsync();
        Assert.IsTrue(model.NeedsSetup);
        model.InstallRequired.Execute(null);
        Assert.IsTrue(model.ApprovalVisible);
        Assert.AreEqual(0, service.Calls);
        model.Cancel.Execute(null);
        Assert.IsFalse(model.ApprovalVisible);
        model.InstallRequired.Execute(null);
        await ((IAsyncRelayCommand)model.Confirm).ExecuteAsync(null);
        Assert.AreEqual(1, service.Calls);
        Assert.IsFalse(model.NeedsSetup);
    }

    [TestMethod]
    public async Task CanceledInstallerLeavesStatusUnchanged()
    {
        var service = new FakeSetup { Fail = true };
        var model = new PcSetupViewModel(service);
        await model.RefreshAsync();
        model.InstallRequired.Execute(null);
        await ((IAsyncRelayCommand)model.Confirm).ExecuteAsync(null);
        Assert.IsTrue(model.NeedsSetup);
        StringAssert.Contains(model.Message, "canceled");
        Assert.IsFalse(model.Busy);
    }

    [TestMethod]
    public async Task DownloadFailureLeavesSetupAvailable()
    {
        var service = new FakeSetup { DownloadFailure = true };
        var model = new PcSetupViewModel(service);
        await model.RefreshAsync();
        model.InstallRequired.Execute(null);
        await ((IAsyncRelayCommand)model.Confirm).ExecuteAsync(null);
        Assert.IsTrue(model.NeedsSetup);
        StringAssert.Contains(model.Message, "integrity");
        Assert.IsFalse(model.Busy);
    }

    [TestMethod]
    public async Task CancelActiveDownloadAndRetryWithAnotherComponentBlocked()
    {
        var service = new FakeSetup { Delay = true };
        var model = new PcSetupViewModel(service);
        await model.RefreshAsync();
        model.Required.Add(new("usbip", "USB/IP", "other", false, ComponentState.Unverified, ""));
        Assert.IsTrue(model.InstallRequired.CanExecute(null));
        model.InstallRequired.Execute(null);
        var running = ((IAsyncRelayCommand)model.Confirm).ExecuteAsync(null);
        Assert.IsTrue(model.Cancel.CanExecute(null));
        model.Cancel.Execute(null);
        await running;
        Assert.IsFalse(model.Busy);
        StringAssert.Contains(model.Message, "canceled");
        service.Delay = false;
        model.InstallRequired.Execute(null);
        await ((IAsyncRelayCommand)model.Confirm).ExecuteAsync(null);
        Assert.AreEqual(2, service.Calls);
        Assert.IsFalse(model.NeedsSetup);
    }

    private sealed class FakeSetup : IPcSetupService
    {
        public int Calls;
        public bool Fail;
        public bool Delay;
        public bool DownloadFailure;
        private bool installed;
        public IReadOnlyList<SetupComponent> Inspect() =>
            [new("viiper", "VIIPER", "test", false, installed ? ComponentState.Compatible : ComponentState.Missing, "")];
        public Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default, bool repair = false)
        {
            Calls++;
            if (Delay) return Task.Delay(TimeSpan.FromSeconds(10), token);
            if (Fail) throw new System.ComponentModel.Win32Exception(1223);
            if (DownloadFailure) throw new InvalidDataException("Package integrity check failed.");
            installed = true;
            return Task.CompletedTask;
        }
    }
}
