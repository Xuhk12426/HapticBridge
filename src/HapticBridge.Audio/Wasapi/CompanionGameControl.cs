using System.Text.RegularExpressions;

namespace HapticBridge.Audio.Wasapi;

/// <summary>
/// In-process boundary for a future command carried by an already authenticated companion session.
/// This class opens no listener and does not trust identifiers supplied by a peer until its caller
/// has checked the active paired device and opted-in game library entry.
/// </summary>
public static class CompanionGameControl
{
    public sealed record Update(string DeviceId, string GameId, double Strength, bool UniversalSpatial, long Revision);

    /// <summary>Raised on the caller's thread after validation. Handlers should marshal to their UI thread.</summary>
    public static event Action<Update>? Changed;

    /// <summary>Validated command delegate for the authenticated transport. The caller must pass the
    /// device identity established by the TLS pairing handshake and enforce the per-device opt-in.</summary>
    public static Func<Update, bool>? Apply { get; set; }

    /// <summary>Call from a transport only after its own authentication and opt-in checks.</summary>
    public static bool TryApplyAuthenticated(string deviceId, string gameId, double strength,
        bool universalSpatial, long revision)
    {
        if (string.IsNullOrWhiteSpace(deviceId) || deviceId.Length > 128 || gameId is null ||
            !Regex.IsMatch(gameId, @"\A[a-z0-9A-F-]{1,80}\z") ||
            !double.IsFinite(strength) || strength is < 0 or > 1 || revision < 0)
            return false;
        var update = new Update(deviceId, gameId, strength, universalSpatial, revision);
        var apply = Apply;
        if (apply is null || !apply(update)) return false;
        Changed?.Invoke(update);
        return true;
    }
}
