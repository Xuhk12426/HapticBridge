using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using HapticBridge.Integrations.VIIPER;

namespace HapticBridge.Setup.PcSetup;

public sealed partial class PcSetupService
{
    public async Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default, bool repair = false)
    {
        if (!await Gate.WaitAsync(0, token).ConfigureAwait(false))
            throw new InvalidOperationException("Another setup operation is running.");
        try
        {
            foreach (string id in ids.Distinct())
            {
                var package = Packages.Single(p => p.Id == id);
                bool Allowed() => repair ? CanRepairPackage(package) : Inspect(package).CanInstall;
                if (!Allowed()) continue;
                if (System.Runtime.InteropServices.RuntimeInformation.OSArchitecture != System.Runtime.InteropServices.Architecture.X64)
                    throw new NotSupportedException("Automatic setup requires x64 Windows.");
                string temp = Directory.CreateTempSubdirectory("HapticBridge-PCSetup-").FullName;
                try
                {
                    string file = Path.Combine(temp, package.Archive ? "package.zip" : Path.GetFileName(new Uri(package.Url).AbsolutePath));
                    progress.Report($"Downloading {package.Name}…");
                    using var response = await Http.GetAsync(package.Url, HttpCompletionOption.ResponseHeadersRead, token).ConfigureAwait(false);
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
                                    progress.Report($"Downloading {package.Name} · {percent}%");
                                }
                            }
                        }
                    }
                    await using (var input = File.OpenRead(file))
                    {
                        string hash = Convert.ToHexString(await SHA256.HashDataAsync(input, token).ConfigureAwait(false));
                        if (!HashMatches(hash, package.Hash))
                            throw new InvalidDataException("Package integrity check failed. Nothing was opened.");
                    }
                    token.ThrowIfCancellationRequested();
                    if (!Allowed()) continue;
                    if (package.Archive)
                    {
                        progress.Report("Installing VIIPER for this Windows account…");
                        InstallViiper(file, package.Version);
                    }
                    else
                    {
                        await VerifySignatureAsync(file, package.Signer, token).ConfigureAwait(false);
                        File.WriteAllText(file + ":Zone.Identifier", "[ZoneTransfer]\r\nZoneId=3\r\n");
                        progress.Report($"Finish the {package.Name} installer in its window.");
                        using var process = Process.Start(new ProcessStartInfo(file)
                        { UseShellExecute = true, Verb = "runas", WorkingDirectory = temp })
                            ?? throw new IOException("Windows could not start the installer.");
                        await process.WaitForExitAsync().ConfigureAwait(false);
                        if (process.ExitCode is 3010 or 1641) restart.Add(id);
                        else if (process.ExitCode != 0) throw new InvalidOperationException($"{package.Name} installer exited with code {process.ExitCode}.");
                    }
                    var result = Inspect(package);
                    if (result.State != ComponentState.Compatible && result.State != ComponentState.RestartRequired)
                        throw new InvalidOperationException($"{package.Name} could not be verified. {result.Detail} Restart if requested, then refresh.");
                    progress.Report($"{package.Name}: {result.Status}");
                }
                finally
                {
                    try { Directory.Delete(temp, true); }
                    catch (IOException) { } catch (UnauthorizedAccessException) { }
                }
            }
        }
        finally { Gate.Release(); }
    }

    internal static bool HashMatches(string actual, string expected) =>
        expected.Length == 64 && actual.Equals(expected, StringComparison.OrdinalIgnoreCase);

    internal static void InstallViiper(string archive, string version)
    {
        string root = ViiperInstallation.ManagedDirectory;
        Directory.CreateDirectory(Path.GetDirectoryName(root)!);
        string staging = root + "." + Guid.NewGuid().ToString("N");
        Directory.CreateDirectory(staging);
        try
        {
            using var zip = ZipFile.OpenRead(archive);
            foreach (string name in new[] { "viiper.exe", "licenses.txt", "LICENSE.txt", "VIIPER-SYSTRAY-NOTICE.md", "VIIPER-SYSTRAY-LICENSE.txt", "VIIPER-WDL-NOTICE.txt", "BUILD-INFO.json" })
            {
                var entry = zip.GetEntry(name) ?? throw new InvalidDataException("VIIPER archive is incomplete.");
                if (entry.Length > 128 * 1024 * 1024) throw new InvalidDataException("Archive entry is too large.");
                entry.ExtractToFile(Path.Combine(staging, name));
            }
            if (FileVersionInfo.GetVersionInfo(Path.Combine(staging, "viiper.exe")).ProductVersion?.TrimStart('v') != version)
                throw new InvalidDataException("VIIPER executable version does not match.");
            File.WriteAllText(Path.Combine(staging, "viiper.exe") + ":Zone.Identifier", "[ZoneTransfer]\r\nZoneId=3\r\n");
            Directory.Move(staging, root);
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
