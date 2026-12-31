using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.Setup.PcSetup;

public sealed partial class PcSetupService
{
    public async Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default, bool repair = false)
    {
        // Do not probe Windows-only registrations, acquire a setup lock, or
        // download packages on an unsupported host.
        if (!SupportsAutomaticSetup())
            throw new NotSupportedException("Automatic setup requires x64 Windows.");
        if (!await Gate.WaitAsync(0, token).ConfigureAwait(false))
            throw new InvalidOperationException("Another setup operation is running.");
        try
        {
            using var ownership = AcquireSetupLock();
            foreach (string id in ids.Distinct())
            {
                token.ThrowIfCancellationRequested();
                var package = Packages.Single(p => p.Id == id);
                bool Allowed() => repair ? CanRepairPackage(package) : Inspect(package).CanInstall;
                if (!Allowed()) continue;
                string temp = Directory.CreateTempSubdirectory("HapticBridge-PCSetup-").FullName;
                try
                {
                    string file = Path.Combine(temp, package.Archive ? "package.zip" : Path.GetFileName(new Uri(package.Url).AbsolutePath));
                    await DownloadAsync(Http, package.Url, package.Name, package.Hash, file, progress, token).ConfigureAwait(false);
                    token.ThrowIfCancellationRequested();
                    if (!Allowed()) continue;
                    if (package.Archive)
                    {
                        progress.Report("Installing VIIPER for this Windows account…");
                        token.ThrowIfCancellationRequested();
                        InstallViiper(file, package.Version);
                    }
                    else
                    {
                        await VerifySignatureAsync(file, package.Signer, token).ConfigureAwait(false);
                        File.WriteAllText(file + ":Zone.Identifier", "[ZoneTransfer]\r\nZoneId=3\r\n");
                        token.ThrowIfCancellationRequested();
                        progress.Report($"Finish or cancel {package.Name} in its own window. Setup waits for it to close.");
                        token.ThrowIfCancellationRequested();
                        using var process = Process.Start(new ProcessStartInfo(file)
                        {
                            UseShellExecute = true, Verb = "runas", WorkingDirectory = temp,
                            // USB/IP uses Inno Setup, which otherwise returns zero for deferred restarts.
                            Arguments = package.Id == "usbip" ? "/NORESTART /RESTARTEXITCODE=3010" : ""
                        })
                            ?? throw new IOException("Windows could not start the installer.");
                        await process.WaitForExitAsync().ConfigureAwait(false);
                        if (process.ExitCode is 3010 or 1641) MarkRestart(id);
                        else if (process.ExitCode is 1602 or 1223) throw new OperationCanceledException();
                        else if (process.ExitCode != 0) throw new InvalidOperationException($"{package.Name} installer exited with code {process.ExitCode}.");
                    }
                    var result = Inspect(package);
                    if (result.State != ComponentState.Compatible && result.State != ComponentState.RestartRequired)
                        throw new InvalidOperationException($"{package.Name} could not be verified. {result.Detail} Restart if requested, then refresh.");
                    progress.Report($"{package.Name}: {result.Status}");
                }
                catch (IOException ex) when ((ex.HResult & 0xffff) is 39 or 112)
                { throw new IOException("Not enough disk space. Free space and retry.", ex); }
                catch (IOException ex) when ((ex.HResult & 0xffff) is 32 or 33)
                { throw new IOException("Files are in use. Close the affected application and retry.", ex); }
                finally
                {
                    try { Directory.Delete(temp, true); }
                    catch (IOException) { } catch (UnauthorizedAccessException) { }
                }
            }
        }
        finally { Gate.Release(); }
    }

    internal static async Task DownloadAsync(System.Net.Http.HttpClient client, string url, string name,
        string expectedHash, string file, IProgress<string> progress, CancellationToken cancellation)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellation);
        timeout.CancelAfter(TimeSpan.FromMinutes(20));
        var token = timeout.Token;
        progress.Report($"Downloading {name}…");
        using var response = await client.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
        response.EnsureSuccessStatusCode();
        const long limit = 320L * 1024 * 1024;
        if (response.Content.Headers.ContentLength > limit) throw new InvalidDataException("Package is too large.");
        await using (var input = await response.Content.ReadAsStreamAsync(token).ConfigureAwait(false))
        await using (var output = File.Create(file))
        {
            byte[] buffer = new byte[81920];
            int count, lastPercent = -1;
            while ((count = await input.ReadAsync(buffer, token).ConfigureAwait(false)) != 0)
            {
                if (output.Length + count > limit) throw new InvalidDataException("Package is too large.");
                await output.WriteAsync(buffer.AsMemory(0, count), token).ConfigureAwait(false);
                if (response.Content.Headers.ContentLength is long length && length > 0)
                {
                    int percent = (int)(output.Length * 100 / length);
                    if (percent / 10 != lastPercent)
                    {
                        lastPercent = percent / 10;
                        progress.Report($"Downloading {name} · {percent}%");
                    }
                }
            }
        }
        await using (var input = File.OpenRead(file))
        {
            string hash = Convert.ToHexString(await SHA256.HashDataAsync(input, token).ConfigureAwait(false));
            if (!HashMatches(hash, expectedHash))
                throw new InvalidDataException("Package integrity check failed. Nothing was opened.");
        }
    }

    internal static bool HashMatches(string actual, string expected) =>
        expected.Length == 64 && actual.Equals(expected, StringComparison.OrdinalIgnoreCase);

    internal static void InstallViiper(string archive, string version)
    {
        InstallViiperAt(archive, version, ViiperInstallation.ManagedDirectory);
    }

    internal static void InstallViiperAt(string archive, string version, string root)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(root)!);
        string staging = root + ".stage-" + Guid.NewGuid().ToString("N");
        Directory.CreateDirectory(staging);
        try
        {
            using var zip = ZipFile.OpenRead(archive);
            foreach (string name in ManagedFiles)
            {
                var entry = zip.GetEntry(name) ?? throw new InvalidDataException("VIIPER archive is incomplete.");
                if (entry.Length > 128 * 1024 * 1024) throw new InvalidDataException("Archive entry is too large.");
                entry.ExtractToFile(Path.Combine(staging, name));
            }
            if (FileVersionInfo.GetVersionInfo(Path.Combine(staging, "viiper.exe")).ProductVersion?.TrimStart('v') != version)
                throw new InvalidDataException("VIIPER executable version does not match.");
            File.WriteAllText(Path.Combine(staging, "viiper.exe") + ":Zone.Identifier", "[ZoneTransfer]\r\nZoneId=3\r\n");
            File.WriteAllLines(Path.Combine(staging, "contents.sha256"), Digests(staging));
            ReplaceDirectory(staging, root);
        }
        finally { if (Directory.Exists(staging)) Directory.Delete(staging, true); }
    }

    private static async Task VerifySignatureAsync(string file, string? signer, CancellationToken token)
    {
        var start = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"))
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        start.ArgumentList.Add("-NoProfile");
        start.ArgumentList.Add("-NonInteractive");
        start.ArgumentList.Add("-Command");
        start.ArgumentList.Add("$s=Get-AuthenticodeSignature -LiteralPath $env:HB_SETUP_FILE; if ($s.Status -eq 'Valid') { [Console]::Write($s.SignerCertificate.Subject) } elseif ($s.Status -eq 'NotSigned') { [Console]::Write('NotSigned') }");
        start.Environment["HB_SETUP_FILE"] = file;
        using var process = Process.Start(start) ?? throw new IOException("Signature verification could not start.");
        string subject = await process.StandardOutput.ReadToEndAsync(token).ConfigureAwait(false);
        await process.WaitForExitAsync(token).ConfigureAwait(false);
        // Apollo's pinned release is unsigned. Any present signature must validate.
        bool accepted = signer is null ? subject.Length > 0 : subject.Contains(signer, StringComparison.OrdinalIgnoreCase);
        if (process.ExitCode != 0 || !accepted)
            throw new InvalidDataException("Windows could not verify the expected publisher signature.");
    }
}
