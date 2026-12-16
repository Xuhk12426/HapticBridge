using System.Text.Json;

namespace HapticBridge.Setup.Updates;

/// <summary>Persisted update state behind a string store so tests need no file system.</summary>
public sealed class UpdateSettings
{
    public interface Store
    {
        string? Get(string key);
        void Put(string key, string value);
    }

    public const int ChannelStable = 0;
    public const int ChannelPrerelease = 1;
    public static readonly TimeSpan CheckInterval = TimeSpan.FromHours(6);

    private readonly Store _store;

    public UpdateSettings(Store store) => _store = store;

    /// <summary>The stored channel, or a prerelease build defaulting to prerelease and a stable build to stable.</summary>
    public int Channel(UpdateVersion? installed)
    {
        string stored = _store.Get("updateChannel") ?? string.Empty;
        if (stored == "0") return ChannelStable;
        if (stored == "1") return ChannelPrerelease;
        return installed is { Pre.Count: > 0 } ? ChannelPrerelease : ChannelStable;
    }

    public void SetChannel(int channel) => _store.Put("updateChannel", channel == ChannelPrerelease ? "1" : "0");

    public long LastCheck()
    {
        string? stored = _store.Get("updateLastCheck");
        if (stored == null) return 0;
        return long.TryParse(stored, out long value) ? value : 0;
    }

    public void SetLastCheck(DateTime utc) => _store.Put("updateLastCheck", ((DateTimeOffset)utc.ToUniversalTime()).ToUnixTimeSeconds().ToString());

    public bool CheckDue(DateTime utc)
    {
        string? stored = _store.Get("updateLastCheck");
        if (stored == null) return true;
        if (!long.TryParse(stored, out long last)) return true;
        return (utc.ToUniversalTime() - DateTimeOffset.FromUnixTimeSeconds(last).UtcDateTime).TotalSeconds >= CheckInterval.TotalSeconds;
    }

    public string? LastResult()
    {
        string? stored = _store.Get("updateLastResult");
        return string.IsNullOrEmpty(stored) ? null : stored;
    }

    public void SetLastResult(string? value) => _store.Put("updateLastResult", value ?? string.Empty);

    public string? Dismissed()
    {
        string? stored = _store.Get("updateDismissed");
        return string.IsNullOrEmpty(stored) ? null : stored;
    }

    public void Dismiss(string tag) => _store.Put("updateDismissed", tag);

    /// <summary>A JSON-file store under the per-user HapticBridge updates folder.</summary>
    public sealed class FileStore : Store
    {
        private readonly string _path;
        private readonly Dictionary<string, string> _values = new(StringComparer.Ordinal);
        private readonly object _gate = new();

        public FileStore(string path)
        {
            _path = path;
            if (File.Exists(path))
            {
                try
                {
                    Dictionary<string, string>? loaded = JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(path));
                    if (loaded != null) foreach (KeyValuePair<string, string> entry in loaded) _values[entry.Key] = entry.Value;
                }
                catch (JsonException) { _values.Clear(); }
            }
        }

        public string? Get(string key)
        {
            lock (_gate)
            {
                if (_values.TryGetValue(key, out var value)) return value;
                return null;
            }
        }

        public void Put(string key, string value)
        {
            lock (_gate)
            {
                _values[key] = value;
                Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
                File.WriteAllText(_path, JsonSerializer.Serialize(_values));
            }
        }
    }
}
