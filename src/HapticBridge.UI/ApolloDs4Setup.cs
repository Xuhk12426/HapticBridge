using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using HapticBridge.Integrations.Apollo;
using HapticBridge.Setup.Backups;

namespace HapticBridge.UI;

internal static class ApolloDs4Setup
{
    internal const string Command = "--configure-installed-apollo-ds4";
    internal const string RestartCommand = "--configure-and-restart-installed-apollo";

    private static string StandardConfig => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Apollo", "config", "sunshine.conf");

    internal static void Configure(ApolloHostStatus host, bool restart)
    {
        string path = host.ConfigurationPath ?? throw new IOException("Apollo’s configuration file was not found.");
        if (!restart && UsesDs4(path))
            return;

        bool canElevate = string.Equals(path, StandardConfig, StringComparison.OrdinalIgnoreCase) &&
            host.TrustedInstalledExecutable is not null;
        if (restart)
        {
            if (!canElevate) throw new IOException("Restart this Apollo host from its own controls, then reopen HapticBridge.");
            RunElevated(RestartCommand);
        }
        else
        {
            try { Save(path); }
            catch (UnauthorizedAccessException) when (canElevate)
            {
                RunElevated(Command);
            }
        }

        if (!UsesDs4(path))
            throw new IOException("Apollo’s DualShock 4 setting could not be verified.");
    }

    private static void RunElevated(string argument)
    {
        using var helper = Process.Start(new ProcessStartInfo(Environment.ProcessPath!, argument)
        {
            UseShellExecute = true,
            Verb = "runas",
            WorkingDirectory = Environment.SystemDirectory
        }) ?? throw new IOException("Windows did not start the Apollo configuration helper.");
        if (!helper.WaitForExit(45000))
            throw new IOException("Windows is still applying Apollo setup. Wait a moment before retrying.");
        if (helper.ExitCode == 2)
            throw new IOException("Apollo’s setting was saved, but Windows did not complete the restart. Try setup again.");
        if (helper.ExitCode != 0)
            throw new IOException("Could not save Apollo’s controller setting. Check its configuration file permissions.");
    }

    internal static int RunHelper(bool restart)
    {
        try
        {
            string path = StandardConfig;
            if (!Path.IsPathFullyQualified(path)) return 1;
            for (string? entry = path; entry is not null; entry = Path.GetDirectoryName(entry))
            {
                if (entry == path && !File.Exists(path)) continue; // Save uses CreateNew for this case.
                if ((File.GetAttributes(entry) & FileAttributes.ReparsePoint) != 0) return 1;
            }
            Save(path);
        }
        catch (Exception exception) when (exception is IOException or UnauthorizedAccessException or Win32Exception)
        {
            return 1;
        }
        if (!restart) return 0;

        try
        {
            string powerShell = Path.Combine(Environment.SystemDirectory, "WindowsPowerShell", "v1.0");
            var info = new ProcessStartInfo(Path.Combine(powerShell, "powershell.exe"))
            {
                UseShellExecute = false,
                CreateNoWindow = true,
                WorkingDirectory = Environment.SystemDirectory
            };
            info.Environment["PSModulePath"] = Path.Combine(powerShell, "Modules");
            foreach (string argument in new[] { "-NoProfile", "-NonInteractive", "-Command",
                "Restart-Service -Name ApolloService -ErrorAction Stop" })
                info.ArgumentList.Add(argument);
            using var process = Process.Start(info);
            return process is not null && process.WaitForExit(30000) && process.ExitCode == 0 ? 0 : 2;
        }
        catch (Win32Exception) { return 2; }
    }

    private static bool UsesDs4(string path) =>
        string.Equals(ApolloIntegration.ReadHostConfiguration(path).Gamepad, "ds4", StringComparison.OrdinalIgnoreCase);

    private static void Save(string path)
    {
        if (!File.Exists(path))
        {
            using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None);
            using var writer = new StreamWriter(file);
            writer.WriteLine("gamepad = ds4");
            return;
        }
        ApolloIntegration.SaveDs4(path, source => new ConfigurationBackupService().CreateBackup("Apollo", source));
    }
}
