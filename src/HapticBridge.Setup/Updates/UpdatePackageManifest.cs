using System.IO;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace HapticBridge.Setup.Updates;

/// <summary>Authenticates every staged file, including configuration and third-party libraries.</summary>
internal static class UpdatePackageManifest
{
    internal const string ManifestName = "HapticBridge.package.json";
    internal const string SignatureName = "HapticBridge.package.sig";

    private sealed class Manifest
    {
        [JsonPropertyName("schema")] public int Schema { get; set; }
        [JsonPropertyName("files")] public List<Entry>? Files { get; set; }
    }

    private sealed class Entry
    {
        [JsonPropertyName("path")] public string? Path { get; set; }
        [JsonPropertyName("sha256")] public string? Sha256 { get; set; }
    }

    internal static (bool Ok, string Reason) Verify(string root, X509Certificate2 publisher)
    {
        string manifestPath = Path.Combine(root, ManifestName);
        string signaturePath = Path.Combine(root, SignatureName);
        if (!File.Exists(manifestPath) || !File.Exists(signaturePath))
            return (false, "The package is missing its signed file manifest.");
        if (new System.IO.FileInfo(manifestPath).Length > 4 * 1024 * 1024
            || new System.IO.FileInfo(signaturePath).Length > 1024)
            return (false, "The package manifest is too large.");
        byte[] bytes = File.ReadAllBytes(manifestPath);
        byte[] signature = File.ReadAllBytes(signaturePath);
        using RSA? key = publisher.GetRSAPublicKey();
        if (key == null || !key.VerifyData(bytes, signature, HashAlgorithmName.SHA256, RSASignaturePadding.Pkcs1))
            return (false, "The package manifest signature is invalid.");
        Manifest? manifest = JsonSerializer.Deserialize<Manifest>(bytes);
        if (manifest?.Schema != 1 || manifest.Files == null || manifest.Files.Count == 0)
            return (false, "The package manifest is invalid.");

        Dictionary<string, string> expected = new(StringComparer.OrdinalIgnoreCase);
        foreach (Entry entry in manifest.Files)
        {
            string? name = entry.Path;
            if (string.IsNullOrEmpty(name) || name.Contains('\\') || name.Contains(':')
                || name.StartsWith('/') || name.Split('/').Any(p => p.Length == 0 || p == "." || p == ".."
                    || p.EndsWith(' ') || p.EndsWith('.'))
                || name.Equals(ManifestName, StringComparison.OrdinalIgnoreCase)
                || name.Equals(SignatureName, StringComparison.OrdinalIgnoreCase)
                || entry.Sha256?.Length != 64 || !entry.Sha256.All(Uri.IsHexDigit)
                || !expected.TryAdd(name, entry.Sha256))
                return (false, "The package manifest contains an invalid or duplicate entry.");
        }
        HashSet<string> seen = new(StringComparer.OrdinalIgnoreCase);
        foreach (string file in Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories))
        {
            if ((File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0)
                return (false, "The package contains a reparse point.");
            string relative = Path.GetRelativePath(root, file).Replace('\\', '/');
            if (relative.Equals(ManifestName, StringComparison.OrdinalIgnoreCase)
                || relative.Equals(SignatureName, StringComparison.OrdinalIgnoreCase)) continue;
            if (!seen.Add(relative) || !expected.TryGetValue(relative, out string? hash))
                return (false, "The package contains an unexpected file.");
            using FileStream stream = File.OpenRead(file);
            if (!CryptographicOperations.FixedTimeEquals(SHA256.HashData(stream), Convert.FromHexString(hash)))
                return (false, "The package file failed integrity verification: " + relative);
        }
        return seen.Count == expected.Count ? (true, string.Empty) : (false, "The package is missing a manifest file.");
    }
}
