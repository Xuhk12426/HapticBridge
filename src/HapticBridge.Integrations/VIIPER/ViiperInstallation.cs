namespace HapticBridge.Integrations.VIIPER;

/// <summary>Find the installed VIIPER executable, including existing bundled installations.</summary>
internal static class ViiperInstallation
{
    internal static string? FindExecutable()
    {
        string programFiles = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string[] candidates =
        [
            Path.Combine(programFiles, "VIIPER", "viiper.exe"),
            Path.Combine(local, "Programs", "VIIPER", "viiper.exe"),
            Path.Combine(local, "VIIPER", "viiper.exe"),
            Path.Combine(programFiles, "DS4Windows", "VIIPER", "viiper.exe"),
            Path.Combine(local, "DS4Windows", "VIIPER", "viiper.exe")
        ];
        return candidates.FirstOrDefault(path => Path.IsPathFullyQualified(path) && File.Exists(path));
    }
}
