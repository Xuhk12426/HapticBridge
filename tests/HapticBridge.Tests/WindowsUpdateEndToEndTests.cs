using System.Diagnostics;
using System.IO;
using System.Text;
using HapticBridge.Setup.Updates;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

/// <summary>
/// End-to-end updater tests: real Authenticode-signed binaries staged in isolated temp
/// installations, installed in place, then committed or rolled back. Never touches the
/// user's real installation; only processes owned by the temp install directory are stopped.
/// </summary>
[TestClass]
public class WindowsUpdateEndToEndTests
{
    private const string TrustedThumbprint = "CED531310B694CF7EA64FDFBEC8A562B2F010C92";

    private static readonly string[] RequiredBinaries = UpdateSignature.RequiredBinaries;

    private static string FindUiBin()
    {
        DirectoryInfo? dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            string candidate = Path.Combine(dir.FullName, "src", "HapticBridge.UI", "bin", "Release", "net10.0-windows");
            if (File.Exists(Path.Combine(candidate, "HapticBridge.exe"))) return candidate;
            dir = dir.Parent;
        }
        Assert.Inconclusive("UI release binaries are not built; run dotnet build first.");
        return string.Empty;
    }

    private static void SignWithTrustedCertificate(string thumbprint, string staging, string manifestTool, params string[] files)
    {
        StringBuilder script = new StringBuilder();
        script.AppendLine("$ErrorActionPreference = 'Stop';");
        script.AppendLine("$cert = Get-Item Cert:\\CurrentUser\\My\\" + thumbprint + ";");
        script.AppendLine("foreach ($f in @(" + string.Join(",", files.Select(f => "'" + f.Replace("'", "''") + "'")) + ")) {");
        script.AppendLine("    $s = Set-AuthenticodeSignature -FilePath $f -Certificate $cert -HashAlgorithm SHA256;");
        script.AppendLine("    if ($s.Status -notin @('Valid','UnknownError')) { throw 'Fixture signing failed' };");
        script.AppendLine("}");
        script.AppendLine("& '" + manifestTool.Replace("'", "''") + "' -PackageDirectory '" + staging.Replace("'", "''") + "';");
        string encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(script.ToString()));
        using Process pwsh = Process.Start(new ProcessStartInfo("pwsh", "-NoProfile -NonInteractive -EncodedCommand " + encoded)
        {
            RedirectStandardError = true,
            UseShellExecute = false,
        })!;
        string stderr = pwsh.StandardError.ReadToEnd();
        pwsh.WaitForExit(180000);
        Assert.AreEqual(0, pwsh.ExitCode, "signing failed: " + stderr);
    }

    private static string ShaOf(string path) =>
        Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(path)));

    internal static (string root, string install, string updateRoot, string uiBin) Prepare()
    {
        // These legacy release-fixture tests invoke the maintainer's trusted
        // Authenticode certificate, even from other test classes. Merely
        // building Release or running the ordinary test suite must not use it.
        if (!OperatingSystem.IsWindows() ||
            Environment.GetEnvironmentVariable("HB_ALLOW_TRUSTED_RELEASE_SIGNING_TEST") != "1")
            Assert.Inconclusive("Trusted signing tests require native Windows and explicit maintainer opt-in; unsigned qualification must not sign.");
        string uiBin = FindUiBin();
        foreach (string name in RequiredBinaries)
            Assert.IsTrue(File.Exists(Path.Combine(uiBin, name)), name + " is missing from the UI build output");

        string root = Path.Combine(Path.GetTempPath(), "hb-e2e-" + Guid.NewGuid().ToString("N"));
        string install = Path.Combine(root, "install");
        string updateRoot = Path.Combine(root, "updates");
        Directory.CreateDirectory(Path.Combine(updateRoot, "staging"));
        Directory.CreateDirectory(install);

        // "Previous version" installation: placeholder binaries plus user data outside the updater's control.
        File.WriteAllText(Path.Combine(install, "HapticBridge.exe"), "previous exe");
        File.WriteAllText(Path.Combine(install, "HapticBridge.dll"), "previous dll");
        File.WriteAllText(Path.Combine(install, "user-settings.json"), "{\"keep\":\"me\"}");

        // "New version" staging: real binaries copied from the build output.
        foreach (string name in RequiredBinaries)
            File.Copy(Path.Combine(uiBin, name), Path.Combine(updateRoot, "staging", name));
        File.Copy(Path.Combine(uiBin, "HapticBridge.runtimeconfig.json"),
            Path.Combine(updateRoot, "staging", "HapticBridge.runtimeconfig.json"));
        DirectoryInfo? repo = new DirectoryInfo(uiBin);
        while (repo != null && !File.Exists(Path.Combine(repo.FullName, "tools", "New-UpdatePackageManifest.ps1")))
            repo = repo.Parent;
        if (repo == null) throw new InvalidOperationException("Manifest signing tool not found.");
        SignWithTrustedCertificate(TrustedThumbprint, Path.Combine(updateRoot, "staging"),
            Path.Combine(repo.FullName, "tools", "New-UpdatePackageManifest.ps1"),
            RequiredBinaries.Select(name => Path.Combine(updateRoot, "staging", name)).ToArray());
        return (root, install, updateRoot, uiBin);
    }

    [TestMethod]
    public async Task CorruptedOrUntrustedPackagesNeverReachInstallation()
    {
        (string root, string install, string updateRoot, _) = Prepare();
        try
        {
            string staging = Path.Combine(updateRoot, "staging");
            string exe = Path.Combine(staging, "HapticBridge.exe");
            byte[] original = File.ReadAllBytes(exe);
            Assert.IsTrue(UpdateSignature.IsTrusted(exe));
            byte[] damaged = (byte[])original.Clone();
            damaged[1024] ^= 1;
            File.WriteAllBytes(exe, damaged);
            Assert.IsFalse(UpdateSignature.IsTrusted(exe), "A changed signed image must fail Authenticode verification.");
            Assert.IsFalse(UpdateSignature.VerifyPackage(staging).Ok);
            File.WriteAllBytes(exe, original);
            Assert.IsFalse(UpdateSignature.IsTrusted(Path.Combine(Environment.SystemDirectory, "notepad.exe")),
                "A different publisher must be rejected.");

            string config = Path.Combine(staging, "HapticBridge.runtimeconfig.json");
            byte[] saved = File.ReadAllBytes(config);
            File.AppendAllText(config, " ");
            Assert.IsFalse(UpdateSignature.VerifyPackage(staging).Ok, "Unsigned configuration is covered by the signed manifest.");
            int launches = 0;
            UpdateInstaller installer = new(install, updateRoot, launcher: (_, _) => ++launches,
                healthProbe: _ => Task.FromResult(true));
            Assert.IsFalse(await installer.ApplyAsync("2.6.0-alpha.8"), "Apply must revalidate the staged package.");
            Assert.AreEqual(0, launches);
            Assert.AreEqual("previous exe", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")));
            Assert.IsFalse(Directory.Exists(installer.BackupDir));
            File.WriteAllBytes(config, saved);

            string manifest = Path.Combine(staging, UpdatePackageManifest.ManifestName);
            byte[] manifestBytes = File.ReadAllBytes(manifest);
            File.AppendAllText(manifest, " ");
            Assert.IsFalse(UpdateSignature.VerifyPackage(staging).Ok, "Modified manifest must fail signature verification.");
            File.WriteAllBytes(manifest, manifestBytes);
            string extra = Path.Combine(staging, "unexpected.dll");
            File.WriteAllText(extra, "extra");
            Assert.IsFalse(UpdateSignature.VerifyPackage(staging).Ok, "Unexpected files must be rejected.");
            File.Delete(extra);
            File.Delete(config);
            Assert.IsFalse(UpdateSignature.VerifyPackage(staging).Ok, "Missing files must be rejected.");
        }
        finally { if (Directory.Exists(root)) Directory.Delete(root, true); }
    }

    [TestMethod]
    public async Task SignedPackageInstallsInPlaceAndCommits()
    {
        (string root, string install, string updateRoot, _) = Prepare();
        try
        {
            UpdateInstaller installer = new UpdateInstaller(install, updateRoot,
                launcher: (_, __) => -1,
                healthProbe: _ => Task.FromResult(true));
            Assert.IsTrue(installer.TryAcquireLock(), "update lock acquired");

            (bool verified, string reason) = UpdateSignature.VerifyPackage(Path.Combine(updateRoot, "staging"));
            Assert.IsTrue(verified, reason);

            installer.WriteState(UpdateInstaller.PhaseStaged, "2.6.0-alpha.3");
            bool ok = await installer.ApplyAsync("2.6.0-alpha.3");
            installer.ReleaseLock();
            Assert.IsTrue(ok, "the staged transaction should apply");

            foreach (string name in RequiredBinaries)
                Assert.AreEqual(ShaOf(Path.Combine(updateRoot, "staging", name)), ShaOf(Path.Combine(install, name)),
                    name + " was not replaced with the verified package");
            Assert.AreEqual("{\"keep\":\"me\"}", File.ReadAllText(Path.Combine(install, "user-settings.json")),
                "user settings survive the update");
            Assert.IsFalse(File.Exists(installer.StatePath), "the transaction commits and clears its state");
            Assert.IsFalse(Directory.Exists(installer.BackupDir), "the backup is removed after commit");
            Assert.IsFalse(File.Exists(installer.LockPath), "the update lock is released");
        }
        finally { if (Directory.Exists(root)) Directory.Delete(root, true); }
    }

    [TestMethod]
    public async Task LockedFileInducesFailureAndRollsBack()
    {
        (string root, string install, string updateRoot, _) = Prepare();
        try
        {
            UpdateInstaller installer = new UpdateInstaller(install, updateRoot,
                launcher: (_, __) => -1,
                healthProbe: _ => Task.FromResult(true));
            Assert.IsTrue(installer.TryAcquireLock());
            installer.WriteState(UpdateInstaller.PhaseStaged, "2.6.0-alpha.3");

            using FileStream locked = new FileStream(Path.Combine(install, "HapticBridge.dll"),
                FileMode.Open, FileAccess.ReadWrite, FileShare.None);
            bool ok = await installer.ApplyAsync("2.6.0-alpha.3");
            installer.ReleaseLock();
            Assert.IsFalse(ok, "a locked file must fail the transaction");
            locked.Dispose();

            Assert.AreEqual("previous exe", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")),
                "the previous version is restored from backup");
            Assert.AreEqual("previous dll", File.ReadAllText(Path.Combine(install, "HapticBridge.dll")),
                "the locked file keeps its previous content");
            Assert.AreEqual("{\"keep\":\"me\"}", File.ReadAllText(Path.Combine(install, "user-settings.json")),
                "user settings survive the failed update");
            Assert.IsFalse(File.Exists(installer.StatePath), "the failed transaction leaves no state");
        }
        finally { if (Directory.Exists(root)) Directory.Delete(root, true); }
    }
}
