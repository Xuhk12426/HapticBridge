using System.IO.Compression;
using HapticBridge.Setup.PcSetup;
using HapticBridge.Integrations.VIIPER;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class SetupRecoveryTests
{
    [TestMethod]
    public void ExtractRepairCorruptManagedFolder() => CheckManagedFolder(false);

    [TestMethod]
    public void ExtractRepairCorruptAndLockedManagedFolder()
    {
        if(!OperatingSystem.IsWindows()) Assert.Inconclusive("Windows file-sharing semantics required.");
        CheckManagedFolder(true);
    }

    private static void CheckManagedFolder(bool checkWindowsLock)
    {
        var dir = Directory.CreateTempSubdirectory("HB setup é ");
        try
        {
            string root = Path.Combine(dir.FullName, "VIIPER");
            string package = Path.Combine(dir.FullName, "fixture.zip");
            string binary = typeof(PcSetupService).Assembly.Location;
            string version = System.Diagnostics.FileVersionInfo.GetVersionInfo(binary).ProductVersion!;
            using (var zip = ZipFile.Open(package, ZipArchiveMode.Create))
            {
                foreach (var name in PcSetupService.ManagedFiles) zip.CreateEntryFromFile(binary, name);
                zip.CreateEntry("../escape");
            }
            void Install() => PcSetupService.InstallViiperAt(package, version, root);
            Install();
            Assert.IsTrue(PcSetupService.Complete(root));
            Assert.IsFalse(File.Exists(Path.Combine(dir.FullName, "escape")));
            string exe = Path.Combine(root, "viiper.exe");
            File.Delete(exe);
            Assert.IsFalse(PcSetupService.Complete(root));
            Install();
            File.WriteAllText(Path.Combine(root, "licenses.txt"), "damaged");
            Assert.IsFalse(PcSetupService.Complete(root));
            Assert.ThrowsException<InvalidDataException>(() => PcSetupService.InstallViiperAt(package, "wrong", root));
            if(checkWindowsLock)
            {
                using (File.OpenRead(exe)) Assert.ThrowsException<IOException>(Install);
                Assert.IsTrue(File.Exists(exe));
            }
            Install();
            Assert.IsTrue(PcSetupService.Complete(root));
            Assert.AreEqual(0, dir.GetDirectories("*.stage-*").Length);
        }
        finally { dir.Delete(true); }
    }

    [TestMethod]
    public void InvalidStagePreservesExisting()
    {
        var dir = Directory.CreateTempSubdirectory();
        try
        {
            var root = dir.CreateSubdirectory("old");
            string saved = Path.Combine(root.FullName, "saved");
            File.WriteAllText(saved, "original");
            Assert.ThrowsException<InvalidDataException>(() =>
                PcSetupService.ReplaceDirectory(dir.CreateSubdirectory("new").FullName, root.FullName));
            Assert.AreEqual("original", File.ReadAllText(saved));
        }
        finally { dir.Delete(true); }
    }

    private sealed class ResponseHandler(byte[] data) : System.Net.Http.HttpMessageHandler
    {
        protected override Task<System.Net.Http.HttpResponseMessage> SendAsync(System.Net.Http.HttpRequestMessage request, CancellationToken token) =>
            Task.FromResult(new System.Net.Http.HttpResponseMessage { Content = new System.Net.Http.ByteArrayContent(data) });
    }

    private sealed class Callback(Action<string> callback) : IProgress<string>
    {
        public void Report(string value) => callback(value);
    }

    [TestMethod]
    public async Task DownloadCancellationIntegrityAndRetry()
    {
        byte[] data = new byte[250000];
        string hash = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(data));
        using var client = new System.Net.Http.HttpClient(new ResponseHandler(data));
        using var cancel = new CancellationTokenSource();
        var dir = Directory.CreateTempSubdirectory();
        string file = Path.Combine(dir.FullName, "package");
        Task Download(string digest, CancellationToken token) => PcSetupService.DownloadAsync(client,
            "https://example.invalid/package", "Fixture", digest, file,
            new Callback(s => { if (s.Contains('%')) cancel.Cancel(); }), token);
        try
        {
            try { await Download(hash, cancel.Token); Assert.Fail("Expected cancellation"); }
            catch (OperationCanceledException) { }
            Assert.IsTrue(new FileInfo(file).Length is > 0 and < 250000);
            await Assert.ThrowsExceptionAsync<InvalidDataException>(() => Download(new string('a', 64), default));
            await Download(hash, default);
            CollectionAssert.AreEqual(data, File.ReadAllBytes(file));
        }
        finally { dir.Delete(true); }
    }

    [TestMethod]
    public void RestartUsesBootIdentityAcrossProcesses()
    {
        Assert.IsTrue(PcSetupService.RestartPending("53|100", "53", 600, 650));
        Assert.IsFalse(PcSetupService.RestartPending("53|100", "54", 50, 650));
        Assert.IsTrue(PcSetupService.RestartPending("unknown|100", "unknown", 600, 650));
        Assert.IsFalse(PcSetupService.RestartPending("unknown|100", "unknown", 50, 650));
    }

    [TestMethod]
    public void NormalInspectionNeverClaimsOperational()
    {
        var items = new PcSetupService().Inspect();
        Assert.AreEqual(2, items.Count(i => !i.Optional));
        Assert.IsFalse(items.Any(i => i.State == ComponentState.Operational));
        foreach (var i in items) Console.WriteLine($"{i.Name} {i.Status} {i.Detail}");
    }
}
