using System.Text.RegularExpressions;
using System.Buffers.Binary;
using System.Text;

namespace HapticBridge.Audio.Wasapi;

/// <summary>
/// In-process boundary for a command carried by an already authenticated companion session.
/// This class opens no listener and does not trust identifiers supplied by a peer until its caller
/// has checked the active paired device and opted-in game library entry.
/// </summary>
public static class CompanionGameControl
{
    public enum PlaybackMode : byte { Off, WirelessSpatial, LocalSpatial, LegacyV1 }
    public sealed record Entry(string Id, string Title, string Status, bool LaunchEnabled,
        int? CurrentStrength=null, PlaybackMode? CurrentMode=null);
    public sealed record Update(string DeviceId, string GameId, double Strength, bool UniversalSpatial, long Revision, bool Launch = false, CancellationToken SessionLifetime = default)
    {
        // The transport supplies this internal token, never the remote peer.
        // Deferred consumers must check it again before committing an action.
        public bool IsAuthorized => !SessionLifetime.IsCancellationRequested && IsEnabledForDevice?.Invoke(DeviceId) == true;
    }

    /// <summary>Raised on the caller's thread after validation. Handlers should marshal to their UI thread.</summary>
    public static event Action<Update>? Changed;

    /// <summary>Validated command delegate for the authenticated transport. The caller must pass the
    /// device identity established by the TLS pairing handshake and enforce the per-device opt-in.</summary>
    public static Func<Update, bool>? Apply { get; set; }

    /// <summary>Desktop-owned opt-in. An authenticated peer remains denied while this delegate is unset or returns false.</summary>
    public static Func<string, bool>? IsEnabledForDevice { get; set; }

    /// <summary>Desktop-owned allow-listed library snapshot for this paired device.</summary>
    public static Func<string, IReadOnlyList<Entry>>? GetCatalogForDevice { get; set; }

    internal static byte[] CatalogFrame(string deviceId,bool includeSettings=false)
    {
        IReadOnlyList<Entry> source = IsEnabledForDevice?.Invoke(deviceId) == true
            ? GetCatalogForDevice?.Invoke(deviceId) ?? [] : [];
        var bounded = source.Take(48).Where(entry =>
            entry is not null && Regex.IsMatch(entry.Id ?? "", @"\A[a-zA-Z0-9_-]{1,80}\z"))
            .Select(entry => entry with {Title=SafeText(entry.Title,96),Status=SafeText(entry.Status,96)})
            .GroupBy(entry => entry.Id, StringComparer.Ordinal).Select(group => group.First()).ToArray();
        using var content = new MemoryStream();
        content.WriteByte(0);
        byte count = 0;
        foreach (Entry entry in bounded)
        {
            byte[] id = Encoding.UTF8.GetBytes(entry.Id), title = Encoding.UTF8.GetBytes(entry.Title), status = Encoding.UTF8.GetBytes(entry.Status);
            int size = (includeSettings?6:4) + id.Length + title.Length + status.Length;
            if (content.Length + size > 958 || count == 48) break;
            content.WriteByte(checked((byte)id.Length)); content.WriteByte(checked((byte)title.Length));
            content.WriteByte(checked((byte)status.Length)); content.WriteByte(entry.LaunchEnabled ? (byte)1 : (byte)0);
            if(includeSettings)
            {
                bool known=entry.CurrentStrength is >=0 and <=100 && entry.CurrentMode is { } mode && Enum.IsDefined(mode);
                content.WriteByte(known?(byte)entry.CurrentStrength!.Value:(byte)255);
                content.WriteByte(known?(byte)entry.CurrentMode!.Value:(byte)255);
            }
            content.Write(id); content.Write(title); content.Write(status); count++;
        }
        bool truncated=source.Count>48 || bounded.Length>count;
        byte[] encoded = content.ToArray(); encoded[0] = count;
        byte[] frame = new byte[977];
        BinaryPrimitives.WriteInt64BigEndian(frame, -9);
        // Special catalog records previously used a zero timestamp. Old
        // protocol-8 clients ignore this field; newer clients expose truncation.
        BinaryPrimitives.WriteInt64BigEndian(frame.AsSpan(8),truncated?1:0);
        BinaryPrimitives.WriteUInt16BigEndian(frame.AsSpan(16), checked((ushort)encoded.Length));
        encoded.CopyTo(frame, 18);
        return frame;
    }

    private static string SafeText(string value, int limit)
    {
        var text = new StringBuilder();
        foreach (var rune in (value ?? "").EnumerateRunes())
        {
            if (Rune.IsControl(rune)) continue;
            if (rune.Utf8SequenceLength > limit) break;
            text.Append(rune);
            limit -= rune.Utf8SequenceLength;
        }
        return text.ToString();
    }

    /// <summary>Call from a transport only after its own authentication and opt-in checks.</summary>
    public static bool TryApplyAuthenticated(string deviceId, string gameId, double strength,
        bool universalSpatial, long revision, bool launch = false, CancellationToken sessionLifetime = default)
    {
        if (string.IsNullOrWhiteSpace(deviceId) || deviceId.Length > 128 || gameId is null ||
            !Regex.IsMatch(gameId, @"\A[a-z0-9A-F-]{1,80}\z") ||
            !double.IsFinite(strength) || strength is < 0 or > 1 || revision < 0)
            return false;
        var update = new Update(deviceId, gameId, strength, universalSpatial, revision, launch, sessionLifetime);
        if (!update.IsAuthorized) return false;
        var apply = Apply;
        if (apply is null || !apply(update)) return false;
        Changed?.Invoke(update);
        return true;
    }
}
