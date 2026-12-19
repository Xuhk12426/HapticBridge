using System.Security.Cryptography;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Integrations.Apollo;

namespace HapticBridge.UI;

internal static class ApolloAssociationResponder
{
    internal static async Task<WirelessAssociationResponse> RespondAsync(WirelessHapticServer server,
        Func<CancellationToken, Task<ApolloHostIdentity?>> readLocalIdentity, string requestedUuid,
        string requestedPin, CancellationToken cancellationToken)
    {
        ApolloHostIdentity? local = await readLocalIdentity(cancellationToken).ConfigureAwait(false);
        if (local is null) return new(WirelessAssociationStatus.HostUnavailable);

        bool uuidMatches = string.Equals(local.Uuid, requestedUuid, StringComparison.OrdinalIgnoreCase);
        bool pinMatches;
        try
        {
            pinMatches = CryptographicOperations.FixedTimeEquals(
                Convert.FromHexString(local.CertificatePin), Convert.FromHexString(requestedPin));
        }
        catch (FormatException) { pinMatches = false; }

        if (!uuidMatches || !pinMatches) return new(WirelessAssociationStatus.IdentityMismatch);
        return new(WirelessAssociationStatus.Success, server.CreateAssociationProof(requestedUuid, requestedPin));
    }
}
