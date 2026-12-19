using System.Security.Cryptography;
using System.Text.Json;

namespace HapticBridge.Audio.Wasapi;

/// <summary>Per-phone bearer credentials. Only their SHA-256 hashes are persisted.</summary>
internal sealed class WirelessPairedDevices(string? path)
{
    internal sealed record Device(string Id, string Name, string Hash);
    private readonly object _gate = new();
    private Device[] _devices = path is not null && File.Exists(path)
        ? JsonSerializer.Deserialize<Device[]>(File.ReadAllText(path)) ?? throw new IOException("Invalid paired device list.")
        : [];

    internal Device[] List() { lock (_gate) return [.. _devices]; }
    internal string? NameFor(string id)
    {
        lock (_gate) return _devices.FirstOrDefault(device => device.Id == id)?.Name;
    }

    internal bool LegacyEnabled { get { lock (_gate) return !_devices.Any(d => d.Id == "legacy"); } }

    internal Device Add(string name, byte[] token)
    {
        lock (_gate)
        {
            if (_devices.Length >= 64) throw new InvalidOperationException("Remove an old paired phone before pairing another.");
            var device = new Device(Guid.NewGuid().ToString("N"), name, Convert.ToHexString(SHA256.HashData(token)));
            Save([.. _devices, device]);
            return device;
        }
    }

    internal string? Match(byte[] token)
    {
        byte[] hash = SHA256.HashData(token);
        lock (_gate)
            foreach (var device in _devices)
                if (device.Id != "legacy" && CryptographicOperations.FixedTimeEquals(hash, Convert.FromHexString(device.Hash)))
                    return device.Id;
        return null;
    }

    internal bool Contains(string id) => id == "legacy" ? LegacyEnabled : List().Any(d => d.Id == id);

    internal void Revoke(string id)
    {
        lock (_gate)
        {
            if (id == "legacy")
            {
                if (LegacyEnabled) Save([.. _devices, new Device("legacy", "", "")]);
            }
            else Save(_devices.Where(d => d.Id != id).ToArray());
        }
    }

    private void Save(Device[] devices)
    {
        if (path is not null)
        {
            string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                File.WriteAllText(temporary, JsonSerializer.Serialize(devices));
                File.Move(temporary, path, overwrite: true);
            }
            finally { if (File.Exists(temporary)) File.Delete(temporary); }
        }
        _devices = devices;
    }
}
