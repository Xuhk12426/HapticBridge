using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using Microsoft.Win32;
using HapticBridge.Integrations.VIIPER;
using HapticBridge.Integrations.Apollo;

namespace HapticBridge.Setup.PcSetup;

public enum ComponentState { Checking, Operational, Unsupported, Unverified, Compatible, Missing, Incompatible, RepairRequired, RestartRequired }
public sealed record SetupComponent(string Id, string Name, string Version, bool Optional,
    ComponentState State, string Detail)
{
    public string Source => Id switch
    {
        "viiper" => "https://github.com/hbashton/VIIPER/releases/tag/v0.1.9-rc4.6.6",
        "usbip" => "https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.7.7",
        "apollo" => "https://github.com/ClassicOldSong/Apollo/releases",
        _ => "https://github.com/nefarius/HidHide/releases"
    };
    public bool CanInstall => State == ComponentState.Missing;
    public bool CanRepair { get; init; }
    public string StatusSymbol => State switch
    {
        ComponentState.Operational => "✓",
        ComponentState.Compatible or ComponentState.Unverified => "?",
        ComponentState.Missing => Optional ? "–" : "!",
        ComponentState.Checking => "○",
        _ => "!"
    };
    public string Status => State switch
    {
        ComponentState.Compatible => "Installed - operation unverified",
        ComponentState.Operational => "Operational at last test",
        ComponentState.Unsupported => "Unsupported configuration",
        ComponentState.Unverified => "Version unverified",
        ComponentState.Missing => "Not installed",
        ComponentState.Incompatible => "Incompatible version",
        ComponentState.RepairRequired => "Repair required",
        ComponentState.RestartRequired => "Restart required",
        _ => "Checking"
    };
}

public interface IPcSetupService
{
    IReadOnlyList<SetupComponent> Inspect();
    Task InstallAsync(IEnumerable<string> ids, IProgress<string> progress, CancellationToken token = default, bool repair = false);
}

public sealed partial class PcSetupService : IPcSetupService
{
    private sealed record Package(string Id, string Name, string Version, bool Optional, string Url,
        string Hash, bool Archive = false, string? Signer = null);
    private static readonly Package[] Packages =
    [
        new("viiper", "VIIPER", "0.1.9-rc4.6.6", false,
            "https://github.com/hbashton/VIIPER/releases/download/v0.1.9-rc4.6.6/viiper-windows-amd64.zip",
            "c68d89319a12d4adc408ee8c779917b943c2ae2fac247f9933330e25b04c5842", true),
        new("usbip", "USB/IP driver", "0.9.7.7", false,
            "https://github.com/vadimgrn/usbip-win2/releases/download/v.0.9.7.7/USBip-0.9.7.7-x64.exe",
            "51620fa5f9f8be5932bc9d786deee557ce06d5407a99cab490dcfac71f185fea", Signer: "Cloudyne Systems"),
        new("apollo", "Apollo", "0.4.6", true,
            "https://github.com/ClassicOldSong/Apollo/releases/download/v0.4.6/Apollo-0.4.6.exe",
            "42b2aefaacb3474511517a56b96ee9f0517f30ac38b5dd2fda9fd5b478f5021a"),
        new("hidhide", "HidHide", "1.5.230.0", true,
            "https://github.com/nefarius/HidHide/releases/download/v1.5.230.0/HidHide_1.5.230_x64.exe",
            "f4bbbcb82e6258641b887c74bc81c4c5f66e4aa811808dfc304347687b7605f6",
            Signer: "Nefarius Software Solutions")
    ];
    private static readonly SemaphoreSlim Gate = new(1, 1);
    private static readonly System.Net.Http.HttpClient Http = new() { Timeout = TimeSpan.FromMinutes(20) };
    public IReadOnlyList<SetupComponent> Inspect() => Packages.Select(Inspect).ToArray();

    internal static bool SupportsAutomaticSetup(bool windows, System.Runtime.InteropServices.Architecture architecture) =>
        windows && architecture == System.Runtime.InteropServices.Architecture.X64;
    private static bool SupportsAutomaticSetup() => SupportsAutomaticSetup(OperatingSystem.IsWindows(),
        System.Runtime.InteropServices.RuntimeInformation.OSArchitecture);

    private SetupComponent Inspect(Package p)
    {
        SetupComponent Result(ComponentState state, string detail) => new(p.Id, p.Name, p.Version, p.Optional, state, detail);
        try
        {
            if (!SupportsAutomaticSetup())
                return Result(ComponentState.Unsupported, "Requires Windows x64.");
            string marker = StatePath(p.Id + ".restart");
            string? pending = File.Exists(marker) ? File.ReadAllText(marker) : null;
            if (pending != null && RestartPending(pending, Boot, Environment.TickCount64, DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()))
                return Result(ComponentState.RestartRequired, "Restart Windows, then refresh.");
            var result = InspectInstalled(p);
            if (pending != null && result.State == ComponentState.Compatible && File.Exists(marker) && File.ReadAllText(marker) == pending)
                File.Delete(marker);
            return result;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        { return Result(ComponentState.RepairRequired, ex.Message); }
    }

    private SetupComponent InspectInstalled(Package p)
    {
        SetupComponent Result(ComponentState state, string detail) => new(p.Id, p.Name, p.Version, p.Optional, state, detail);
        try
        {
            if (p.Id == "viiper")
            {
                string? exe = ViiperInstallation.FindExecutable();
                string root = ViiperInstallation.ManagedDirectory;
                if (exe is null && Directory.Exists(root)) return Result(ComponentState.RepairRequired, "Incomplete managed VIIPER.") with { CanRepair = true };
                if (exe is null) return Result(ComponentState.Missing, "Required for virtual DualSense and PC haptic capture.");
                string? version = FileVersionInfo.GetVersionInfo(exe).ProductVersion?.TrimStart('v');
                if (Path.GetDirectoryName(exe) == root && (string.IsNullOrEmpty(version) || IsExactVersion(version, p.Version) && !Complete(root)))
                    return Result(ComponentState.RepairRequired, "Damaged managed VIIPER. Close VIIPER and repair.") with { CanRepair = true };
                return IsExactVersion(version, p.Version) ? Result(ComponentState.Compatible, $"{version} at {exe}")
                    : Result(ComponentState.Unverified, $"Found {version ?? "unknown version"} at {exe}. Review the existing installation before changing it.");
            }
            if (p.Id == "usbip")
            {
                using var services = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Services");
                using var ude = services?.OpenSubKey("usbip2_ude");
                using var filter = services?.OpenSubKey("usbip2_filter");
                if (ude is null && filter is null && FindRegistration("USBip", "USB/IP") is null) return Result(ComponentState.Missing, "Required for Windows USB/IP attachment.");
                if (ude is null || filter is null || !DriverPresent(ude) || !DriverPresent(filter))
                    return Result(ComponentState.RepairRequired, "USB/IP services are incomplete or disabled. Review the vendor installer.")
                        with { CanRepair = FindRegistration("USBip", "USB/IP") == p.Version };
                string? version = FindRegistration("USBip", "USB/IP");
                if (version is null) return Result(ComponentState.Unverified, "USB/IP services exist but their version could not be verified.");
                return version == p.Version ? Result(ComponentState.Compatible, $"USB/IP {version}")
                    : Result(ComponentState.Unverified, $"USB/IP {version} is installed. Review compatibility before changing it.");
            }
            if (p.Id == "apollo")
            {
                string dir = ApolloIntegration.LocateInstallDirectory();
                if (!string.IsNullOrEmpty(dir) && File.Exists(Path.Combine(dir, "sunshine.exe")))
                {
                    var found = FindRegistration("Apollo") ?? FileVersionInfo.GetVersionInfo(Path.Combine(dir, "sunshine.exe")).ProductVersion;
                    return Result(IsExactVersion(found, p.Version) ? ComponentState.Compatible : ComponentState.Unverified, $"Apollo {found ?? "unknown"} at {dir}. Host untested. Configuration preserved.");
                }
                if (FindRegistration("Apollo") is not null) return Result(ComponentState.RepairRequired, "Apollo is registered but its executable could not be found.");
                if (!string.IsNullOrEmpty(ApolloIntegration.LocateConfigFilePath()))
                    return Result(ComponentState.RepairRequired, "Existing Apollo configuration was found. Review it before installing Apollo.");
                return Result(ComponentState.Missing, "Optional integrated Artemis streaming host.");
            }
            using var hid = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Services\HidHide");
            if (hid is not null)
                return !DriverPresent(hid, out var driverVersion) ? Result(ComponentState.RepairRequired, "HidHide is incomplete or disabled.")
                    with { CanRepair = FindRegistration("HidHide") is string v && (v == p.Version || v + ".0" == p.Version) }
                    : (driverVersion ?? FindRegistration("HidHide")) is string hv && (hv == p.Version || hv + ".0" == p.Version)
                    ? Result(ComponentState.Compatible, $"HidHide {hv} driver present.")
                    : Result(ComponentState.Unverified, $"HidHide {driverVersion ?? FindRegistration("HidHide") ?? "unknown"}. Review vendor guidance.");
            if (FindRegistration("HidHide") is string hidVersion)
                return Result(ComponentState.RepairRequired, "HidHide is registered but its driver was not found.")
                    with { CanRepair = hidVersion == p.Version || hidVersion + ".0" == p.Version };
            return Result(ComponentState.Missing, "Optional controller visibility management.");
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Security.SecurityException)
        { return Result(ComponentState.Unverified, $"Windows could not inspect this component. {ex.Message}"); }
    }

    private static string? FindRegistration(params string[] names)
    {
        bool incomplete = false;
        foreach (var hive in new[] { Registry.LocalMachine, Registry.CurrentUser })
        foreach (string path in new[] { @"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", @"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall" })
        {
            using var root = hive.OpenSubKey(path);
            if (root is null) continue;
            foreach (string key in root.GetSubKeyNames())
            {
                try
                {
                    using var entry = root.OpenSubKey(key);
                    if (entry?.GetValue("DisplayName") is string name &&
                        names.Any(n => name.StartsWith(n, StringComparison.OrdinalIgnoreCase)))
                        return entry.GetValue("DisplayVersion") as string ?? "unknown";
                }
                catch (Exception ex) when (ex is UnauthorizedAccessException or System.Security.SecurityException)
                {
                    // A protected unrelated uninstall entry must not mask later registrations.
                    incomplete = true;
                }
            }
        }
        if (incomplete) throw new UnauthorizedAccessException("Some uninstall entries are inaccessible. Check Installed apps before proceeding.");
        return null;
    }

    private bool CanRepairPackage(Package p) => Inspect(p).CanRepair && p.Id switch
    {
        "viiper" => true,
        "usbip" => FindRegistration("USBip", "USB/IP") == p.Version,
        "hidhide" => FindRegistration("HidHide") is string version &&
            (version == p.Version || version + ".0" == p.Version),
        _ => false
    };

    internal static bool IsExactVersion(string? actual, string expected) =>
        string.Equals(actual?.TrimStart('v'), expected, StringComparison.Ordinal);
}
