using System.IO;
using System.IO.Compression;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using HapticBridge.Setup.Updates;
using HapticBridge.UI.ViewModels;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public class WindowsUpdateTests
{
    [TestMethod]
    public async Task RapidRestartAcceptsOnlyFreshHeartbeatFromLaunchedProcess()
    {
        var temp = Directory.CreateTempSubdirectory();
        try
        {
            var installer = new UpdateInstaller(temp.FullName, temp.FullName);
            var start = DateTime.UnixEpoch.AddSeconds(123456789).AddMilliseconds(300);
            File.WriteAllText(installer.HeartbeatPath, JsonSerializer.Serialize(new {
                pid = 42, utc = 123456789, utcTicks = start.AddMilliseconds(20).Ticks
            }));
            Assert.IsTrue(await installer.ReadHeartbeat(start, 42));
            Assert.IsFalse(await installer.ReadHeartbeat(start, 43));
            Assert.IsFalse(await installer.ReadHeartbeat(start.AddMilliseconds(21), 42));
            SelfUpdateService.WriteHeartbeat(temp.FullName);
            Assert.IsTrue(await installer.ReadHeartbeat(start, Environment.ProcessId));
        }
        finally { temp.Delete(true); }
    }

    private sealed class FakeHandler : HttpMessageHandler
    {
        private readonly Func<HttpRequestMessage, HttpResponseMessage> _respond;
        public List<HttpRequestMessage> Requests { get; } = new();
        public FakeHandler(Func<HttpRequestMessage, HttpResponseMessage> respond) => _respond = respond;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            Requests.Add(request);
            return Task.FromResult(_respond(request));
        }
    }

    private static HttpResponseMessage Json(string body) =>
        new HttpResponseMessage(HttpStatusCode.OK)
        {
            Content = new StringContent(body, Encoding.UTF8, "application/json"),
        };

    private static UpdateRelease Release(string tag, bool prerelease, params UpdateRelease.Asset[] assets) =>
        new UpdateRelease(tag, tag, "https://github.com/x/y/releases/" + tag, "2026-12-01T00:00:00Z", "notes", prerelease,
            UpdateVersion.Parse(tag)!, assets);

    // ---------- semver ordering ----------

    [TestMethod]
    public void VersionOrdersMatchAndroidSemantics()
    {
        UpdateVersion v = UpdateVersion.Parse("v2.6.0-alpha.2")!;
        Assert.AreEqual("2.6.0", v.CoreString());
        Assert.IsTrue(v.CompareTo(UpdateVersion.Parse("2.6.0-alpha.1")!) > 0);
        Assert.IsTrue(UpdateVersion.Parse("2.6.0")!.CompareTo(v) > 0, "release beats prerelease");
        Assert.IsTrue(UpdateVersion.Parse("2.6.0-alpha.10")!.CompareTo(UpdateVersion.Parse("2.6.0-alpha.2")!) > 0, "numeric identifiers");
        Assert.IsTrue(UpdateVersion.Parse("2.5.3")!.CompareTo(UpdateVersion.Parse("2.6.0-alpha.1")!) < 0);
        Assert.AreEqual(0, UpdateVersion.Parse("2.6.0")!.CompareTo(UpdateVersion.Parse("v2.6.0")!));
    }

    [TestMethod]
    public void VersionRejectsMalformedInput()
    {
        Assert.IsNull(UpdateVersion.Parse(null));
        Assert.IsNull(UpdateVersion.Parse("2.6"));
        Assert.IsNull(UpdateVersion.Parse("2.6.0.4"));
        Assert.IsNull(UpdateVersion.Parse("2.6.0-"));
        Assert.IsNull(UpdateVersion.Parse("2.6.0-alpha..1"));
        Assert.IsNull(UpdateVersion.Parse("abc"));
    }

    [TestMethod]
    public void WithoutPrereleaseStripsTailForStableOrdering()
    {
        UpdateVersion alpha = UpdateVersion.Parse("2.6.0-alpha.2")!;
        Assert.IsTrue(alpha.WithoutPrerelease().CompareTo(UpdateVersion.Parse("2.6.0")!) == 0);
        Assert.IsTrue(UpdateVersion.Parse("2.5.3-rc3")!.WithoutPrerelease().CompareTo(UpdateVersion.Parse("2.5.3")!) == 0);
    }

    // ---------- channel filtering ----------

    [TestMethod]
    public void StableChannelIgnoresPrereleasesAndOrdersByCoreVersion()
    {
        List<UpdateRelease> feed = new List<UpdateRelease>
        {
            Release("v2.6.0-alpha.2", true),
            Release("v2.5.3-rc3", false),
            Release("v2.5.2", false),
        };
        UpdateVersion installed = UpdateVersion.Parse("2.5.2")!;
        UpdateRelease? stable = UpdatePolicy.Pick(feed, installed, prereleaseChannel: false);
        Assert.IsNotNull(stable);
        Assert.AreEqual("v2.5.3-rc3", stable.Tag, "rc tags compare as their release version on stable");
        UpdateVersion newer = UpdateVersion.Parse("2.5.3")!;
        Assert.IsNull(UpdatePolicy.Pick(feed, newer, prereleaseChannel: false), "rc3 is not newer than itself");
        UpdateRelease? pre = UpdatePolicy.Pick(feed, installed, prereleaseChannel: true);
        Assert.IsNotNull(pre);
        Assert.AreEqual("v2.6.0-alpha.2", pre.Tag, "prerelease channel orders by full semver");
    }

    [TestMethod]
    public void PolicyReturnsNullWhenNothingNewer()
    {
        List<UpdateRelease> feed = new List<UpdateRelease> { Release("v2.5.3", false) };
        Assert.IsNull(UpdatePolicy.Pick(feed, UpdateVersion.Parse("2.5.3")!, false));
        Assert.IsNull(UpdatePolicy.Pick(Array.Empty<UpdateRelease>(), UpdateVersion.Parse("2.5.3")!, true));
    }

    [TestMethod]
    public void Stable265UpgradeWinsForStableAndAlpha5BothChannels()
    {
        var stable = Release("v2.6.5", false, new UpdateRelease.Asset("HapticBridge-2.6.5-Windows-x64.zip", "u", "", 2));
        var alpha = Release("v2.6.5-alpha.5", true, new UpdateRelease.Asset("HapticBridge-2.6.5-alpha.5-Windows-x64.zip", "u", "", 2));
        var feed = new[] { alpha, stable };
        foreach (var channel in new[] { false, true })
        {
            foreach (var installed in new[] { "2.6.4", "2.6.5-alpha.5" })
                Assert.AreEqual("HapticBridge-2.6.5-Windows-x64.zip", UpdatePolicy.Pick(feed, UpdateVersion.Parse(installed)!, channel)!.PickWindowsAsset()!.Name);
            Assert.IsNull(UpdatePolicy.Pick(feed, UpdateVersion.Parse("2.6.5")!, channel));
        }
    }

    // ---------- asset selection ----------

    [TestMethod]
    public void WindowsAssetSelectionPrefersExactVersionThenCoreThenName()
    {
        UpdateRelease release = Release("v2.6.0-alpha.3", true,
            new UpdateRelease.Asset("HapticBridge-Mobile-2.6.0-alpha.3-arm64-v8a.apk", "u", "", 1),
            new UpdateRelease.Asset("HapticBridge-2.6.0-alpha.3-Windows-x64.zip", "u", "", 2));
        Assert.AreEqual("HapticBridge-2.6.0-alpha.3-Windows-x64.zip", release.PickWindowsAsset()!.Name);

        UpdateRelease coreNamed = Release("v2.6.0-alpha.3", true,
            new UpdateRelease.Asset("HapticBridge-2.6.0-Windows-x64.zip", "u", "", 2));
        Assert.AreEqual("HapticBridge-2.6.0-Windows-x64.zip", coreNamed.PickWindowsAsset()!.Name);

        UpdateRelease noWindows = Release("v2.6.0-alpha.3", true,
            new UpdateRelease.Asset("HapticBridge-Mobile-2.6.0-alpha.3-x86_64.apk", "u", "", 1));
        Assert.IsNull(noWindows.PickWindowsAsset());
    }

    // ---------- settings persistence ----------

    [TestMethod]
    public void SettingsPersistChannelCheckAndDismissal()
    {
        string path = Path.Combine(Path.GetTempPath(), "hb-update-" + Guid.NewGuid().ToString("N") + ".json");
        try
        {
            UpdateSettings settings = new UpdateSettings(new UpdateSettings.FileStore(path));
            Assert.AreEqual(UpdateSettings.ChannelStable, settings.Channel(UpdateVersion.Parse("2.5.3")!));
            Assert.AreEqual(UpdateSettings.ChannelPrerelease, settings.Channel(UpdateVersion.Parse("2.6.0-alpha.2")!));
            settings.SetChannel(UpdateSettings.ChannelStable);
            Assert.AreEqual(UpdateSettings.ChannelStable, settings.Channel(UpdateVersion.Parse("2.6.0-alpha.2")!));
            Assert.IsTrue(settings.CheckDue(DateTime.UtcNow), "never checked is due");
            settings.SetLastCheck(DateTime.UtcNow);
            Assert.IsFalse(settings.CheckDue(DateTime.UtcNow));
            settings.SetLastResult("boom");
            Assert.AreEqual("boom", settings.LastResult());
            settings.Dismiss("v2.6.0-alpha.3");
            Assert.AreEqual("v2.6.0-alpha.3", settings.Dismissed());
            UpdateSettings reopened = new UpdateSettings(new UpdateSettings.FileStore(path));
            Assert.AreEqual(UpdateSettings.ChannelStable, reopened.Channel(UpdateVersion.Parse("2.5.3")!));
            Assert.AreEqual("v2.6.0-alpha.3", reopened.Dismissed());
        }
        finally { File.Delete(path); }
    }

    [TestMethod]
    public void CheckDueUsesSixHourInterval()
    {
        string path = Path.Combine(Path.GetTempPath(), "hb-update-" + Guid.NewGuid().ToString("N") + ".json");
        try
        {
            UpdateSettings settings = new UpdateSettings(new UpdateSettings.FileStore(path));
            settings.SetLastCheck(DateTime.UtcNow.AddHours(-5));
            Assert.IsFalse(settings.CheckDue(DateTime.UtcNow));
            settings.SetLastCheck(DateTime.UtcNow.AddHours(-7));
            Assert.IsTrue(settings.CheckDue(DateTime.UtcNow));
        }
        finally { File.Delete(path); }
    }

    // ---------- GitHub API parsing and errors ----------

    [TestMethod]
    public void FeedParsingReadsReleasesAndAssets()
    {
        string body = """
        [{"tag_name":"v2.6.0-alpha.3","name":"HapticBridge 2.6.0 Alpha 3","html_url":"u","published_at":"p","body":"n",
          "prerelease":true,
          "assets":[{"name":"HapticBridge-2.6.0-alpha.3-Windows-x64.zip","browser_download_url":"d","digest":"sha256:AB","size":10}]}]
        """;
        List<UpdateRelease> releases = UpdateJson.Releases(body);
        Assert.AreEqual(1, releases.Count);
        Assert.AreEqual("v2.6.0-alpha.3", releases[0].Tag);
        Assert.IsTrue(releases[0].Prerelease);
        Assert.AreEqual("ab", releases[0].Assets[0].Sha256());
    }

    [TestMethod]
    public void FeedParsingRejectsMalformedFeeds()
    {
        Assert.ThrowsExactly<UpdateCheckException>(() => UpdateJson.Releases("not json"));
        Assert.ThrowsExactly<UpdateCheckException>(() => UpdateJson.Releases("{\"tag_name\":\"v1.0.0\"}"));
        Assert.AreEqual(0, UpdateJson.Releases("[]").Count);
    }

    [TestMethod]
    public async Task CheckerMapsHttpErrorsToSafeMessages()
    {
        UpdateChecker checker = new UpdateChecker(new FakeHandler(_ => new HttpResponseMessage((HttpStatusCode)403)));
        UpdateCheckException rate = await Assert.ThrowsExactlyAsync<UpdateCheckException>(() => checker.CheckAsync("ua"));
        StringAssert.Contains(rate.Message, "rate-limiting");
        UpdateChecker notFound = new UpdateChecker(new FakeHandler(_ => new HttpResponseMessage(HttpStatusCode.NotFound)));
        UpdateCheckException missing = await Assert.ThrowsExactlyAsync<UpdateCheckException>(() => notFound.CheckAsync("ua"));
        StringAssert.Contains(missing.Message, "not found");
        UpdateChecker server = new UpdateChecker(new FakeHandler(_ => new HttpResponseMessage((HttpStatusCode)500)));
        UpdateCheckException failed = await Assert.ThrowsExactlyAsync<UpdateCheckException>(() => server.CheckAsync("ua"));
        StringAssert.Contains(failed.Message, "HTTP 500");
    }

    [TestMethod]
    public async Task FailedCheckNeverYieldsAnOffer()
    {
        string path = Path.Combine(Path.GetTempPath(), "hb-update-" + Guid.NewGuid().ToString("N") + ".json");
        try
        {
            UpdateSettings settings = new UpdateSettings(new UpdateSettings.FileStore(path));
            SelfUpdateService service = new SelfUpdateService("2.6.0-alpha.2", settings,
                checker: new UpdateChecker(new FakeHandler(_ => new HttpResponseMessage((HttpStatusCode)500))));
            await Assert.ThrowsExactlyAsync<UpdateCheckException>(() => service.CheckAsync());
            UpdatesViewModel viewModel = new UpdatesViewModel(service, UpdateVersion.Parse("2.6.0-alpha.2")!);
            await viewModel.CheckNowAsync();
            Assert.IsFalse(viewModel.HasUpdate, "a failed check never produces an offer");
            Assert.IsTrue(settings.LastCheck() > 0, "the attempt is still recorded");
        }
        finally { if (File.Exists(path)) File.Delete(path); }
    }

    // ---------- download retry, cancel, resume, digest ----------

    private static UpdateRelease.Asset AssetWith(string digest, long size, string url = "https://example/pkg.zip") =>
        new UpdateRelease.Asset("HapticBridge-2.6.0-alpha.3-Windows-x64.zip", url, digest, size);

    [TestMethod]
    public async Task DownloadRejectsMissingDigestBeforeFetching()
    {
        int calls = 0;
        UpdateDownloader downloader = new UpdateDownloader(new FakeHandler(_ => { calls++; return Json("[]"); }));
        string dir = Path.Combine(Path.GetTempPath(), "hb-dl-" + Guid.NewGuid().ToString("N"));
        try
        {
            await Assert.ThrowsExactlyAsync<UpdateCheckException>(() =>
                downloader.DownloadAsync(AssetWith("", 10), Path.Combine(dir, "pkg.zip")));
            Assert.AreEqual(0, calls);
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task DownloadRetriesTransientFailuresAndVerifiesDigest()
    {
        byte[] payload = Encoding.UTF8.GetBytes("hapticbridge-payload");
        string digest = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(payload)).ToLowerInvariant();
        int attempts = 0;
        UpdateDownloader downloader = new UpdateDownloader(new FakeHandler(_ =>
        {
            attempts++;
            if (attempts == 1) throw new HttpRequestException("transient");
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(payload) };
        }));
        string dir = Path.Combine(Path.GetTempPath(), "hb-dl-" + Guid.NewGuid().ToString("N"));
        try
        {
            await downloader.DownloadAsync(AssetWith("sha256:" + digest, payload.Length), Path.Combine(dir, "pkg.zip"));
            Assert.AreEqual(2, attempts);
            Assert.AreEqual(payload.Length, new FileInfo(Path.Combine(dir, "pkg.zip")).Length);
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task DownloadResumesFromPartialFile()
    {
        byte[] payload = Encoding.UTF8.GetBytes("0123456789");
        string digest = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(payload)).ToLowerInvariant();
        string dir = Path.Combine(Path.GetTempPath(), "hb-dl-" + Guid.NewGuid().ToString("N"));
        string target = Path.Combine(dir, "pkg.zip");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(target + ".part", payload[..4]);
        System.Net.Http.Headers.RangeHeaderValue? sentRange = null;
        UpdateDownloader downloader = new UpdateDownloader(new FakeHandler(request =>
        {
            sentRange = request.Headers.Range;
            byte[] tail = payload[4..];
            return new HttpResponseMessage(HttpStatusCode.PartialContent) { Content = new ByteArrayContent(tail) };
        }));
        try
        {
            await downloader.DownloadAsync(AssetWith("sha256:" + digest, payload.Length), target);
            Assert.IsNotNull(sentRange);
            Assert.AreEqual(4, sentRange.Ranges.First().From);
            Assert.AreEqual(payload.Length, new FileInfo(target).Length);
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    private sealed class BlockingHandler : HttpMessageHandler
    {
        public int Attempts;
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            Attempts++;
            await Task.Delay(Timeout.InfiniteTimeSpan, cancellationToken);
            return new HttpResponseMessage(HttpStatusCode.OK);
        }
    }

    [TestMethod]
    public async Task DownloadCancelsWithoutRetry()
    {
        BlockingHandler blocker = new BlockingHandler();
        UpdateDownloader downloader = new UpdateDownloader(blocker);
        string dir = Path.Combine(Path.GetTempPath(), "hb-dl-" + Guid.NewGuid().ToString("N"));
        using CancellationTokenSource cancel = new CancellationTokenSource();
        try
        {
            Task task = downloader.DownloadAsync(AssetWith("sha256:" + new string('a', 64), 1), Path.Combine(dir, "pkg.zip"), cancellationToken: cancel.Token);
            cancel.Cancel();
            await Assert.ThrowsExactlyAsync<TaskCanceledException>(() => task);
            Assert.IsTrue(blocker.Attempts <= 1, "cancellation is not retried");
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task DownloadRejectsCorruptedArchive()
    {
        byte[] wrong = Encoding.UTF8.GetBytes("wrong-bytes");
        string digest = Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(Encoding.UTF8.GetBytes("expected"))).ToLowerInvariant();
        UpdateDownloader downloader = new UpdateDownloader(new FakeHandler(_ =>
            new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(wrong) }));
        string dir = Path.Combine(Path.GetTempPath(), "hb-dl-" + Guid.NewGuid().ToString("N"));
        try
        {
            UpdateCheckException failure = await Assert.ThrowsExactlyAsync<UpdateCheckException>(() =>
                downloader.DownloadAsync(AssetWith("sha256:" + digest, wrong.Length), Path.Combine(dir, "pkg.zip")));
            StringAssert.Contains(failure.Message, "checksum");
            Assert.IsFalse(File.Exists(Path.Combine(dir, "pkg.zip")));
            Assert.IsFalse(File.Exists(Path.Combine(dir, "pkg.zip.part")));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    // ---------- signature verification ----------

    [TestMethod]
    public void UnsignedOrUnknownBinariesAreNeverTrusted()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-sign-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try
        {
            string unsigned = Path.Combine(dir, "HapticBridge.exe");
            File.WriteAllText(unsigned, "not a pe file");
            Assert.IsFalse(UpdateSignature.IsTrusted(unsigned));
            Assert.IsFalse(UpdateSignature.IsTrusted(Path.Combine(dir, "missing.exe")));
            (bool ok, string reason) = UpdateSignature.VerifyPackage(dir);
            Assert.IsFalse(ok);
            StringAssert.Contains(reason, "missing");
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    // ---------- malicious zip rejection ----------

    [TestMethod]
    public void SafeExtractRejectsTraversalAndAbsolutePaths()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-zip-" + Guid.NewGuid().ToString("N"));
        string staging = Path.Combine(dir, "staging");
        Directory.CreateDirectory(dir);
        try
        {
            string zip = Path.Combine(dir, "evil.zip");
            using (ZipArchive archive = new ZipArchive(new FileStream(zip, FileMode.Create), ZipArchiveMode.Create))
            {
                foreach (string name in new[] { "..\\evil.txt", "/abs.txt", "C:\\windows\\evil.txt" })
                {
                    ZipArchiveEntry entry = archive.CreateEntry(name);
                    using StreamWriter writer = new StreamWriter(entry.Open());
                    writer.Write("x");
                }
            }
            Assert.ThrowsExactly<InvalidDataException>(() => UpdateInstaller.SafeExtract(zip, staging));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public void SafeExtractKeepsEntriesInsideStaging()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-zip-" + Guid.NewGuid().ToString("N"));
        string staging = Path.Combine(dir, "staging");
        Directory.CreateDirectory(dir);
        try
        {
            string zip = Path.Combine(dir, "good.zip");
            using (ZipArchive archive = new ZipArchive(new FileStream(zip, FileMode.Create), ZipArchiveMode.Create))
            {
                ZipArchiveEntry entry = archive.CreateEntry("sub/file.txt");
                using StreamWriter writer = new StreamWriter(entry.Open());
                writer.Write("ok");
            }
            IReadOnlyList<string> files = UpdateInstaller.SafeExtract(zip, staging);
            Assert.AreEqual(1, files.Count);
            Assert.IsTrue(File.Exists(Path.Combine(staging, "sub", "file.txt")));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    // ---------- transactional install, rollback, recovery ----------

    private static string MakeInstall(string dir, string version)
    {
        Directory.CreateDirectory(dir);
        File.WriteAllText(Path.Combine(dir, "HapticBridge.exe"), version);
        File.WriteAllText(Path.Combine(dir, "HapticBridge.dll"), version);
        File.WriteAllText(Path.Combine(dir, "user-settings.json"), "keep me");
        return dir;
    }

    private static string MakeStaging(string root, string version)
    {
        string staging = Path.Combine(root, "staging");
        Directory.CreateDirectory(staging);
        File.WriteAllText(Path.Combine(staging, "HapticBridge.exe"), version);
        File.WriteAllText(Path.Combine(staging, "HapticBridge.dll"), version);
        return staging;
    }

    [TestMethod]
    public async Task InPlaceInstallReplacesFilesAndCommits()
    {
        (string dir, string install, string root, _) = WindowsUpdateEndToEndTests.Prepare();
        try
        {
            int launched = 0;
            UpdateInstaller installer = new UpdateInstaller(install, root,
                launcher: (_, _) => { launched++; return 4242; },
                healthProbe: _ => Task.FromResult(true));
            bool ok = await installer.ApplyAsync("2.6.0-alpha.3");
            Assert.IsTrue(ok);
            Assert.AreEqual(1, launched);
            CollectionAssert.AreEqual(File.ReadAllBytes(Path.Combine(root, "staging", "HapticBridge.exe")),
                File.ReadAllBytes(Path.Combine(install, "HapticBridge.exe")));
            Assert.AreEqual("{\"keep\":\"me\"}", File.ReadAllText(Path.Combine(install, "user-settings.json")), "user files preserved");
            Assert.IsFalse(File.Exists(installer.StatePath));
            Assert.IsFalse(Directory.Exists(installer.BackupDir), "backup removed after commit");
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task FailedStartupRollsBackToPreviousVersion()
    {
        (string dir, string install, string root, _) = WindowsUpdateEndToEndTests.Prepare();
        try
        {
            UpdateInstaller installer = new UpdateInstaller(install, root,
                launcher: (_, _) => 4242,
                healthProbe: _ => Task.FromResult(false));
            bool ok = await installer.ApplyAsync("2.6.0-alpha.3");
            Assert.IsFalse(ok);
            Assert.AreEqual("previous exe", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")));
            Assert.IsFalse(File.Exists(installer.StatePath));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task RecoveryCommitsHealthyAppliedTransactionAndRollsBackUnhealthy()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-recover-" + Guid.NewGuid().ToString("N"));
        try
        {
            string install = Path.Combine(dir, "install");
            string root = Path.Combine(dir, "root");
            MakeInstall(install, "new");
            Directory.CreateDirectory(Path.Combine(root, "backup"));
            File.WriteAllText(Path.Combine(root, "backup", "HapticBridge.exe"), "old");
            File.WriteAllText(Path.Combine(root, UpdateInstaller.StateName),
                JsonSerializer.Serialize(new { phase = "applied", version = "2.6.0-alpha.3", installDir = install, backupDir = Path.Combine(root, "backup") }));
            await UpdateInstaller.RecoverAsync(install, root, healthProbe: _ => Task.FromResult(true));
            Assert.IsFalse(File.Exists(Path.Combine(root, UpdateInstaller.StateName)));
            Assert.IsFalse(Directory.Exists(Path.Combine(root, "backup")));

            MakeInstall(install, "new");
            Directory.CreateDirectory(Path.Combine(root, "backup"));
            File.WriteAllText(Path.Combine(root, "backup", "HapticBridge.exe"), "old");
            File.WriteAllText(Path.Combine(root, UpdateInstaller.StateName),
                JsonSerializer.Serialize(new { phase = "applied", version = "2.6.0-alpha.3", installDir = install, backupDir = Path.Combine(root, "backup") }));
            await UpdateInstaller.RecoverAsync(install, root, healthProbe: _ => Task.FromResult(false));
            Assert.AreEqual("old", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")), "unhealthy recovery restores backup");
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task RecoveryClearsStagedOnlyTransaction()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-recover-" + Guid.NewGuid().ToString("N"));
        try
        {
            string install = MakeInstall(Path.Combine(dir, "install"), "old");
            string root = Path.Combine(dir, "root");
            MakeStaging(root, "new");
            File.WriteAllText(Path.Combine(root, UpdateInstaller.StateName),
                JsonSerializer.Serialize(new { phase = "staged", version = "2.6.0-alpha.3", installDir = install, backupDir = Path.Combine(root, "backup") }));
            await UpdateInstaller.RecoverAsync(install, root);
            Assert.IsFalse(Directory.Exists(Path.Combine(root, "staging")));
            Assert.IsFalse(File.Exists(Path.Combine(root, UpdateInstaller.StateName)));
            Assert.AreEqual("old", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public void SimultaneousUpdateIsPreventedByLiveLock()
    {
        string dir = Path.Combine(Path.GetTempPath(), "hb-lock-" + Guid.NewGuid().ToString("N"));
        try
        {
            UpdateInstaller installer = new UpdateInstaller(Path.Combine(dir, "install"), Path.Combine(dir, "root"), selfProcessId: Environment.ProcessId);
            Assert.IsTrue(installer.TryAcquireLock());
            UpdateInstaller other = new UpdateInstaller(Path.Combine(dir, "install"), Path.Combine(dir, "root"),
                selfProcessId: Environment.ProcessId + 1);
            Assert.IsFalse(other.TryAcquireLock(), "live updater holds the lock");
            // A lock left by a dead process is stale and reclaimable.
            System.Diagnostics.Process dead = System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "cmd.exe"), "/c exit"))!;
            int deadPid = dead.Id;
            dead.WaitForExit();
            File.WriteAllText(installer.LockPath, JsonSerializer.Serialize(new { pid = deadPid, startedUtc = 0L }));
            UpdateInstaller reclaim = new UpdateInstaller(Path.Combine(dir, "install"), Path.Combine(dir, "root"), selfProcessId: Environment.ProcessId);
            Assert.IsTrue(reclaim.TryAcquireLock());
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [TestMethod]
    public async Task LockedFileFailureRestoresBackup()
    {
        (string dir, string install, string root, _) = WindowsUpdateEndToEndTests.Prepare();
        try
        {
            UpdateInstaller installer = new UpdateInstaller(install, root,
                launcher: (_, _) => 4242, healthProbe: _ => Task.FromResult(true));
            using FileStream held = new FileStream(Path.Combine(install, "HapticBridge.dll"), FileMode.Open, FileAccess.ReadWrite, FileShare.None);
            bool ok = await installer.ApplyAsync("2.6.0-alpha.3");
            Assert.IsFalse(ok);
            Assert.AreEqual("previous exe", File.ReadAllText(Path.Combine(install, "HapticBridge.exe")));
            held.Close();
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    // ---------- session deferral ----------

    [TestMethod]
    public async Task StartupCheckDefersWhileSessionRunsAndSkipsWhenNotDue()
    {
        string path = Path.Combine(Path.GetTempPath(), "hb-update-" + Guid.NewGuid().ToString("N"));
        try
        {
            UpdateSettings settings = new UpdateSettings(new UpdateSettings.FileStore(path));
            SelfUpdateService service = new SelfUpdateService("2.6.0-alpha.2", settings,
                checker: new UpdateChecker(new FakeHandler(_ => Json("[]"))));
            UpdatesViewModel viewModel = new UpdatesViewModel(service, UpdateVersion.Parse("2.6.0-alpha.2")!);
            await viewModel.RunStartupCheckAsync(() => true, TimeSpan.FromMilliseconds(5));
            Assert.IsTrue(service.Settings.LastCheck() > 0, "deferred startup check eventually ran");

            path = Path.Combine(Path.GetTempPath(), "hb-update-" + Guid.NewGuid().ToString("N"));
            UpdateSettings fresh = new UpdateSettings(new UpdateSettings.FileStore(path));
            fresh.SetLastCheck(DateTime.UtcNow);
            int calls = 0;
            SelfUpdateService second = new SelfUpdateService("2.6.0-alpha.2", fresh,
                checker: new UpdateChecker(new FakeHandler(_ => { calls++; return Json("[]"); })));
            UpdatesViewModel secondVm = new UpdatesViewModel(second, UpdateVersion.Parse("2.6.0-alpha.2")!);
            await secondVm.RunStartupCheckAsync(() => false, TimeSpan.FromMilliseconds(5));
            Assert.AreEqual(0, calls, "not-due startup check is skipped");
        }
        finally { File.Delete(path); }
    }
}
