using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class PcSetupLiveTests
{
    [TestMethod]
    public async Task VirtualDualSenseAndProductionCapture()
    {
        if (Environment.GetEnvironmentVariable("HB_LIVE_PC_SETUP") != "1")
            Assert.Inconclusive("Opt-in configured Windows PC test.");
        await HapticBridge.UI.BackendVerification.RunAsync();
    }
}
