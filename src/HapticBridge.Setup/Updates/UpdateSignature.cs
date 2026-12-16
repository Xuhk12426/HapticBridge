using System.IO;
using System.Security.Cryptography.X509Certificates;

namespace HapticBridge.Setup.Updates;

/// <summary>Verifies Windows binaries against the established HapticBridge release-signing identity.</summary>
public static class UpdateSignature
{
    /// <summary>Thumbprint of the CN=HapticBridge release certificate used for all published Windows artifacts.</summary>
    public const string TrustedThumbprint = "CED531310B694CF7EA64FDFBEC8A562B2F010C92";

    /// <summary>Binaries that must be present and signed for a package to be installable.</summary>
    public static readonly string[] RequiredBinaries =
    {
        "HapticBridge.exe",
        "HapticBridge.dll",
        "HapticBridge.Core.dll",
        "HapticBridge.Audio.dll",
        "HapticBridge.Integrations.dll",
    };

    /// <summary>True when the file carries a signature from the pinned identity. Unsigned or unknown files return false.</summary>
    public static bool IsTrusted(string path)
    {
        try
        {
#pragma warning disable SYSLIB0057 // CreateFromSignedFile is the only API that reads a signature embedded in a file.
            using X509Certificate signed = X509Certificate.CreateFromSignedFile(path);
            using X509Certificate2 certificate = new X509Certificate2(signed);
#pragma warning restore SYSLIB0057
            return string.Equals(certificate.Thumbprint, TrustedThumbprint, StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Validates a staged package: required binaries present and all signed by the pinned identity.</summary>
    public static (bool Ok, string Reason) VerifyPackage(string stagingDir)
    {
        foreach (string name in RequiredBinaries)
        {
            string path = Path.Combine(stagingDir, name);
            if (!File.Exists(path)) return (false, "The package is missing " + name + ".");
            if (!IsTrusted(path)) return (false, name + " is not signed by the trusted HapticBridge identity.");
        }
        return (true, string.Empty);
    }
}
