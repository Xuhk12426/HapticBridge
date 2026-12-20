using HapticBridge.Integrations.Apollo;
using HapticBridge.UI.ViewModels;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class ApolloSettingsTests
{
    [TestMethod]
    public async Task IntegratedStartupWaitsForResponseAcrossStoppedPolls()
    {
        int starts = 0, probes = 0;
        var host = new ApolloHostStatus(new Uri("https://localhost:48190/"), ApolloAudioMode.Unreachable, true)
            { CanStart = true, IsRunning = false };
        var model = new ApolloSettingsViewModel(() => Task.FromResult(++probes < 4 ? host :
            host with { IsRunning = true, AudioMode = ApolloAudioMode.Available }), _ => {}, () => starts++);
        await model.RefreshAsync();
        var command = (CommunityToolkit.Mvvm.Input.IAsyncRelayCommand)model.StartIntegratedHostCommand;
        var start = command.ExecuteAsync(null);
        Assert.IsTrue(model.Pending);
        Assert.IsFalse(command.CanExecute(null));
        await model.RefreshAsync();
        Assert.AreEqual("Starting Apollo…", model.IntegratedLabel);
        await start.WaitAsync(TimeSpan.FromSeconds(5));
        Assert.AreEqual(1, starts);
        Assert.AreEqual("Apollo ready", model.IntegratedLabel);
        Assert.IsTrue(model.OpenIntegratedPairingCommand.CanExecute(null));
    }

    [TestMethod]
    public void UsesConfiguredBasePortForLoopbackStatusAndBrowser()
    {
        var (serverInfo, webUi) = ApolloHostClient.GetLocalEndpoints("48089");
        Assert.AreEqual("http://127.0.0.1:48089/serverinfo", serverInfo.AbsoluteUri);
        Assert.AreEqual("https://localhost:48090/", webUi.AbsoluteUri);
        Assert.AreEqual(47990, ApolloHostClient.GetLocalEndpoints("65535").WebUi.Port);
        Assert.AreEqual(47990, ApolloHostClient.GetLocalEndpoints("http://other-host").WebUi.Port);
    }

    [TestMethod]
    [DataRow("", 1)]
    [DataRow("<HapticBridgeRemoteInputAudio>disabled</HapticBridgeRemoteInputAudio>", 2)]
    [DataRow("<HapticBridgeRemoteInputAudio>enabled</HapticBridgeRemoteInputAudio>", 3)]
    public void RecognizesTheRunningApolloCapability(string marker, int mode)
    {
        string response = $"""<root status_code="200"><PairStatus>0</PairStatus>{marker}</root>""";
        Assert.AreEqual((ApolloAudioMode)mode, ApolloHostClient.ReadAudioMode(response));
        Assert.AreEqual(ApolloAudioMode.Unreachable, ApolloHostClient.ReadAudioMode("<html />"));
    }

    [TestMethod]
    public void PhoneAddressUsesTheHostPortAndInstalledLaunchUsesWindowsServiceControl()
    {
        var ip = System.Net.IPAddress.Parse("192.168.50.2");
        Assert.AreEqual("192.168.50.2", ApolloHostClient.FormatLanAddress(ip, 47989));
        Assert.AreEqual("192.168.50.2:48189", ApolloHostClient.FormatLanAddress(ip, 48189));
        var launch = ApolloIntegration.CreateStartInfo();
        Assert.AreEqual("start ApolloService", launch.Arguments);
        Assert.AreEqual("runas", launch.Verb);
        Assert.AreEqual(Environment.SystemDirectory, launch.WorkingDirectory);
        Assert.IsTrue(launch.UseShellExecute);
    }

    [TestMethod]
    public async Task CanLaunchStoppedHostAndOpenPairingAfterItResponds()
    {
        var origin = new Uri("https://localhost:48190/");
        var host = new ApolloHostStatus(origin, ApolloAudioMode.Unreachable, true)
        {
            CanStart = true,
            Addresses = ["192.168.50.2:48189"]
        };
        Uri? opened = null;
        ApolloManagementPage? requested = null;
        string? copied = null;
        int starts = 0;
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), uri => opened = uri, () =>
        {
            starts++;
            host = host with { AudioMode = ApolloAudioMode.Enabled, IsRunning = true, UsesDualShock4 = true, HostName = "Test PC" };
        }, address => copied = address);
        model.ManagementRequested += (_, page) => requested = page;

        await model.RefreshAsync();
        Assert.IsTrue(model.StartHostCommand.CanExecute(null));
        Assert.IsFalse(model.OpenPairingCommand.CanExecute(null));
        model.ConnectionMode = ApolloConnectionMode.LocalNetwork;
        model.CopyAddressCommand.Execute(null);
        Assert.AreEqual("192.168.50.2:48189", copied);
        await model.StartHostAsync();
        await model.StartHostAsync();
        Assert.AreEqual(1, starts);
        StringAssert.Contains(model.HostStatus, "Test PC");
        Assert.IsFalse(model.StartHostCommand.CanExecute(null));
        Assert.IsTrue(model.OpenPairingCommand.CanExecute(null));
        model.OpenPairingCommand.Execute(null);
        Assert.AreEqual(ApolloManagementPage.Devices, requested);
        model.StopHostCommand.Execute(null);
        Assert.AreEqual(ApolloManagementPage.Stop, requested);
        Assert.IsNull(opened);
    }

    [TestMethod]
    public async Task FirstTimeSetupConfiguresDualShockBeforeStartingApollo()
    {
        var host = new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Unreachable, true)
        {
            CanStart = true
        };
        var actions = new List<string>();
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), _ => { }, () =>
        {
            actions.Add("start");
            host = host with { IsRunning = true, AudioMode = ApolloAudioMode.Unsupported };
        }, configureHost: (_, restart) =>
        {
            Assert.IsFalse(restart);
            actions.Add("configure");
            host = host with { UsesDualShock4 = true };
        });
        await model.RefreshAsync();
        Assert.AreEqual("Set up Apollo", model.StartHostLabel);
        Assert.IsFalse(model.OpenPairingCommand.CanExecute(null));

        await model.StartHostAsync();
        CollectionAssert.AreEqual(new[] { "configure", "start" }, actions);
        Assert.IsTrue(model.OpenPairingCommand.CanExecute(null));
    }

    [TestMethod]
    public async Task RunningApolloNeedsConfirmationAndVerifiedModeBeforePairing()
    {
        var host = new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Unsupported, true)
        {
            CanStart = true,
            IsRunning = true,
            TrustedInstalledExecutable = @"C:\Program Files\Apollo\sunshine.exe"
        };
        bool confirm = false;
        int changes = 0;
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), _ => { },
            () => Assert.Fail("The configuration action already restarts the running host."), configureHost: (_, restart) =>
            {
                Assert.IsTrue(restart);
                changes++;
                host = host with { UsesDualShock4 = true };
            }, confirmRestart: () => confirm);
        await model.RefreshAsync();
        Assert.IsTrue(model.StartHostCommand.CanExecute(null));
        Assert.IsFalse(model.OpenPairingCommand.CanExecute(null));
        await model.StartHostAsync();
        Assert.AreEqual(0, changes);
        Assert.IsFalse(model.OpenPairingCommand.CanExecute(null));

        confirm = true;
        await model.StartHostAsync();
        Assert.AreEqual(1, changes);
        Assert.IsTrue(model.OpenPairingCommand.CanExecute(null));
    }

    [TestMethod]
    public async Task ReadsAndCopiesOnlyTheSelectedNetworkAndStartsHotspotOnRequest()
    {
        var host = new ApolloHostStatus(new Uri("https://localhost:48190/"), ApolloAudioMode.Unsupported, true)
        {
            Addresses = ["192.0.2.15:48189"]
        };
        int starts = 0;
        string? copied = null;
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), _ => { },
            copy: address => copied = address, startHotspot: () =>
            {
                starts++;
                host = host with { HotspotAddress = "192.168.137.1:48189" };
                return Task.CompletedTask;
            });
        await model.RefreshAsync();
        Assert.AreEqual(ApolloConnectionMode.Auto, model.ConnectionMode);
        model.ConnectionMode = ApolloConnectionMode.PcHotspot;
        Assert.AreEqual(0, starts);
        Assert.IsTrue(model.StartHotspotCommand.CanExecute(null));
        Assert.IsFalse(model.CopyAddressCommand.CanExecute(null));

        await model.StartHotspotAsync();
        Assert.AreEqual(1, starts);
        Assert.AreEqual("192.168.137.1:48189", model.Addresses);
        Assert.IsFalse(model.StartHotspotCommand.CanExecute(null));
        model.CopyAddressCommand.Execute(null);
        Assert.AreEqual("192.168.137.1:48189", copied);

        model.ConnectionMode = ApolloConnectionMode.LocalNetwork;
        Assert.AreEqual("192.0.2.15:48189", model.Addresses);
        model.CopyAddressCommand.Execute(null);
        Assert.AreEqual("192.0.2.15:48189", copied);
        Assert.IsFalse(model.StartHotspotCommand.CanExecute(null));
    }

    [TestMethod]
    public async Task HotspotCredentialsAreReadOnlyOnDemandAndHiddenWhenTheHotspotStops()
    {
        var host = new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Unsupported, true)
        {
            HotspotAddress = "192.168.137.1"
        };
        int reads = 0;
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), _ => { }, readHotspotCredentials: () =>
        {
            reads++;
            return Task.FromResult(("Test hotspot", "test-passphrase"));
        });
        model.ConnectionMode = ApolloConnectionMode.PcHotspot;
        await model.RefreshAsync();
        Assert.IsTrue(model.ToggleHotspotCredentialsCommand.CanExecute(null));
        Assert.AreEqual(0, reads);
        Assert.IsNull(model.HotspotPassword);
        StringAssert.Contains(model.ConnectionInstructions, "Connect your phone to the PC hotspot first");

        await model.ToggleHotspotCredentialsAsync();
        Assert.AreEqual(1, reads);
        Assert.AreEqual("Test hotspot", model.HotspotNetworkName);
        Assert.AreEqual("test-passphrase", model.HotspotPassword);
        Assert.AreEqual("Hide hotspot password", model.HotspotCredentialsButtonText);

        await model.ToggleHotspotCredentialsAsync();
        Assert.AreEqual(1, reads);
        Assert.IsFalse(model.HotspotCredentialsVisible);

        await model.ToggleHotspotCredentialsAsync();
        host = host with { HotspotAddress = null };
        await model.RefreshAsync();
        Assert.IsNull(model.HotspotNetworkName);
        Assert.IsNull(model.HotspotPassword);
        Assert.IsFalse(model.ToggleHotspotCredentialsCommand.CanExecute(null));
    }

    [TestMethod]
    public async Task SwitchingAwayWhileReadingCredentialsDiscardsTheResult()
    {
        var host = new ApolloHostStatus(new Uri("https://localhost:47990/"), ApolloAudioMode.Unsupported, true)
        {
            HotspotAddress = "192.168.137.1"
        };
        var read = new TaskCompletionSource<(string, string)>();
        var model = new ApolloSettingsViewModel(() => Task.FromResult(host), _ => { },
            readHotspotCredentials: () => read.Task);
        model.ConnectionMode = ApolloConnectionMode.PcHotspot;
        await model.RefreshAsync();
        var revealing = model.ToggleHotspotCredentialsAsync();
        model.ConnectionMode = ApolloConnectionMode.LocalNetwork;
        Assert.IsFalse(model.ToggleHotspotCredentialsCommand.CanExecute(null));
        model.ConnectionMode = ApolloConnectionMode.PcHotspot;
        read.SetResult(("Test hotspot", "test-passphrase"));
        await revealing;
        Assert.IsNull(model.HotspotPassword);
    }

    [TestMethod]
    public async Task OpensTheFocusedSettingOnlyOnTheCustomHost()
    {
        var webUi = new Uri("https://localhost:47990/");
        Uri? opened = null;
        ApolloManagementPage? requested = null;
        var current = new ApolloHostStatus(webUi, ApolloAudioMode.Unsupported, IsInstalled: true);
        var model = new ApolloSettingsViewModel(() => Task.FromResult(current), uri => opened = uri);
        model.ManagementRequested += (_, page) => requested = page;
        await model.RefreshAsync();

        Assert.IsFalse(model.OpenModeSettingsCommand.CanExecute(null));
        Assert.IsTrue(model.OpenWebUiCommand.CanExecute(null));
        model.OpenWebUiCommand.Execute(null);
        Assert.AreEqual(webUi, opened);

        current = current with { AudioMode = ApolloAudioMode.Available };
        await model.RefreshAsync();
        Assert.IsTrue(model.OpenModeSettingsCommand.CanExecute(null));
        model.OpenModeSettingsCommand.Execute(null);
        Assert.AreEqual(ApolloManagementPage.Audio, requested);
        Assert.AreEqual(webUi, opened);
    }
}
