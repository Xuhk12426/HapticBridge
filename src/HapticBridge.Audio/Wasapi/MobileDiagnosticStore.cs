using System.Buffers.Binary;
using System.Text.Json;

namespace HapticBridge.Audio.Wasapi;

// One paired device, at most two sessions and 128 events per session.
internal sealed class MobileDiagnosticStore
{
    internal sealed record Entry(long Sequence, long Time, byte Kind);
    internal sealed record Session(long Id, List<Entry> Entries);
    internal sealed record Snapshot(string Device, List<Session> Sessions);
    private readonly string? _path;
    private Snapshot? _snapshot;

    internal MobileDiagnosticStore(string? path)
    {
        _path = path;
        try
        {
            if (path is not null && File.Exists(path) && new FileInfo(path).Length <= 65536)
            {
                var candidate = JsonSerializer.Deserialize<Snapshot>(File.ReadAllText(path));
                if (candidate?.Device is { Length: > 0 and <= 128 } && candidate.Sessions is { Count: <= 2 } &&
                    candidate.Sessions.All(s => s?.Entries is { Count: <= 128 } &&
                        s.Entries.All(e => e.Sequence > 0 && e.Kind < WirelessHapticServer.MobileEvents.Length && e.Kind is not (30 or 31) &&
                            (e.Kind >= 23 || e.Time is >= 0 and <= 253402300799999))))
                    _snapshot = candidate;
            }
        }
        catch (Exception error) when (error is IOException or JsonException or UnauthorizedAccessException) { }
    }

    internal bool Accept(string device, byte[] bytes)
    {
        if (bytes.Length != 25 || bytes[24] >= WirelessHapticServer.MobileEvents.Length) return false;
        long id = BinaryPrimitives.ReadInt64BigEndian(bytes);
        long sequence = BinaryPrimitives.ReadInt64BigEndian(bytes.AsSpan(8));
        long time = BinaryPrimitives.ReadInt64BigEndian(bytes.AsSpan(16));
        if (sequence <= 0 || ((bytes[24] < 23 || bytes[24] is 30 or 31) && time is < 0 or > 253402300799999)) return false;
        if (bytes[24] == 30) { Remove(device, id); return true; }
        if (bytes[24] == 31) return true;
        var old = _snapshot?.Device == device ? _snapshot.Sessions : [];
        var sessions = old.Select(s => new Session(s.Id, new List<Entry>(s.Entries))).ToList();
        var session = sessions.Find(s => s.Id == id);
        if (session is null)
        {
            session = new Session(id, []);
            sessions.Add(session);
            if (sessions.Count > 2) sessions.RemoveAt(0);
        }
        if (session.Entries.Any(e => e.Sequence == sequence)) return true;
        session.Entries.Add(new Entry(sequence, time, bytes[24]));
        session.Entries.Sort((a, b) => a.Sequence.CompareTo(b.Sequence));
        if (session.Entries.Count > 128) session.Entries.RemoveAt(0);
        Save(new Snapshot(device, sessions));
        return true;
    }

    internal void Remove(string device, long id)
    {
        if (_snapshot?.Device != device || !_snapshot.Sessions.Any(s => s.Id == id)) return;
        Save(new Snapshot(device, _snapshot.Sessions.Where(s => s.Id != id).ToList()));
    }

    private void Save(Snapshot next)
    {
        if (_path is null) { _snapshot = next; return; }
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        string temporary = _path + ".tmp";
        try
        {
            File.WriteAllText(temporary, JsonSerializer.Serialize(next));
            File.Move(temporary, _path, true);
        }
        finally { File.Delete(temporary); }
        _snapshot = next;
    }

    internal string[] Report(string device) => _snapshot?.Device == device
        ? _snapshot.Sessions.SelectMany(s => s.Entries.Select(e =>
            Format(s.Id, e))).ToArray()
        : [];

    internal string[] ReportLatest() => _snapshot is { } snapshot ? Report(snapshot.Device) : [];

    private static string Format(long id, Entry entry)
    {
        bool metric = entry.Kind >= 23;
        long time = metric ? (long)((ulong)entry.Time >> 32) * 1000 : entry.Time;
        uint value = (uint)entry.Time;
        string? description = entry.Kind switch
        {
            35 => value switch { 1 => "E", 2 => "F", 3 => "G", _ => null },
            36 => value switch { 1 => "configuration", 2 => "transfer", 3 => "playback", _ => null },
            37 => value switch { 1 => "TCP", 2 => "TLS", 3 => "authorization", 4 => "streaming", _ => null },
            42 => value switch { 1 => "starting", 2 => "streaming", _ => null },
            44 => $"{value >> 24}.{(value >> 16) & 255}.{(value >> 8) & 255}.{value & 255} (reported)",
            _ => null
        };
        string count = metric ? $" = {description ?? value.ToString()}" : "";
        return $"Android {id:x} #{entry.Sequence} {DateTimeOffset.FromUnixTimeMilliseconds(time):O} {WirelessHapticServer.MobileEvents[entry.Kind]}{count}";
    }
}
