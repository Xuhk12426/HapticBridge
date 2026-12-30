using HapticBridge.Core.Spatial;
using System.Security.Cryptography;
using System.Text.Json;

namespace HapticBridge.Neural;

/// <summary>Trusted local install only. A checksum detects damage, not publisher identity.</summary>
public sealed class ModelStore(string directory, bool allowResearchRuntime = false)
{
    private const int Limit = 16 * 1024 * 1024;
    public static ModelStore Local { get; } = new(Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "Neural"));
    private string Active => Path.Combine(directory, "active.hbn");
    private string Previous => Path.Combine(directory, "previous.hbn");
    private WeakReference<OnnxMask>? current;
    private volatile bool invalid;

    public string Status
    {
        get
        {
            if (!allowResearchRuntime) return "Real-time neural haptics paused · using standard V2";
            if (invalid) return "Real-time neural haptics unavailable · using standard V2";
            if (current?.TryGetTarget(out var m) == true && !m.Closed)
            {
                if (m.Failed) return "Real-time neural haptics unavailable · using standard V2";
                return m.Misses > 0 ? "Real-time neural haptics · some blocks use standard V2" :
                    "Real-time neural haptics active · V2";
            }
            return File.Exists(Active) ? "Real-time neural haptics installed · checked at V2 startup" :
                "Real-time neural haptics off · no model installed";
        }
    }

    private static byte[] Read(string path, int limit)
    {
        using var f = File.OpenRead(path);
        if (f.Length < 1 || f.Length > limit) throw new InvalidDataException("Unexpected model size");
        var bytes = new byte[(int)f.Length];
        f.ReadExactly(bytes);
        return bytes;
    }

    public static byte[] Verify(string path, string? approvedDigest = null)
    {
        using var doc = JsonDocument.Parse(Read(path + ".json", 65536));
        var info = doc.RootElement;
        var bytes = Read(path, Limit);
        string digest = Convert.ToHexStringLower(SHA256.HashData(bytes));
        if (info.GetProperty("abi").GetInt32() != 1 ||
            info.GetProperty("sha256").GetString() != digest ||
            (approvedDigest != null && (approvedDigest != digest || !info.GetProperty("qualified").GetBoolean())))
            throw new InvalidDataException("Model qualification, ABI or digest mismatch");
        return bytes;
    }

    private static byte[] Unpack(byte[] package)
    {
        if (package.Length <= 36 || !package.AsSpan(0,4).SequenceEqual("HBN1"u8) ||
            !SHA256.HashData(package.AsSpan(36)).AsSpan().SequenceEqual(package.AsSpan(4,32)))
            throw new InvalidDataException("Invalid HBN1 package");
        return package[36..];
    }

    public OnnxMask? Open(SpatialProfile? profile)
    {
        // The production singleton cannot activate research checkpoints, even
        // if a locally installed package exists. Research tests may explicitly
        // construct an isolated store; no shipping user setting enables it.
        if (!allowResearchRuntime || profile?.Graph is not { FineSteering:true, StereoFallback:true } || !File.Exists(Active)) return null;
        try
        {
            var mask = new OnnxMask(Unpack(Read(Active, Limit+36)), live:true);
            current = new(mask);
            invalid = false;
            return mask;
        }
        catch (Exception)
        {
            invalid = true;
            return null;
        }
    }

    public void Install(string path, string approvedDigest)
    {
        ArgumentException.ThrowIfNullOrEmpty(approvedDigest);
        var bytes = Verify(path, approvedDigest);
        Publish([.. "HBN1"u8, .. SHA256.HashData(bytes), .. bytes]);
    }

    public void Rollback() => Publish(Read(Previous, Limit+36));

    public void Remove()
    {
        if (File.Exists(Active)) File.Move(Active, Previous, overwrite:true);
        invalid = false;
    }

    private void Publish(byte[] package)
    {
        using var probe = new OnnxMask(Unpack(package), live:false);
        Directory.CreateDirectory(directory);
        var temporary = Path.Combine(directory, Guid.NewGuid().ToString("N") + ".pending");
        try
        {
            using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write))
            {
                file.Write(package);
                file.Flush(true);
            }
            Unpack(Read(temporary, Limit+36));
            if (File.Exists(Active)) File.Replace(temporary, Active, Previous);
            else File.Move(temporary, Active);
            invalid = false;
        }
        finally { File.Delete(temporary); }
    }
}
