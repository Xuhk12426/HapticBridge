using System.Buffers.Binary;
using System.Globalization;
using System.Security.Authentication;
using System.Security.Cryptography;

namespace HapticBridge.Audio.Wasapi;

/// <summary>One locally armed, single-attempt verification of a first-use TLS connection.</summary>
public sealed class WirelessPinPairing
{
    internal static readonly byte[] RequestMarker = SHA256.HashData("HapticBridge PIN pairing v1"u8);
    internal static readonly byte[] NamedRequestMarker = SHA256.HashData("HapticBridge PIN pairing v2"u8);
    private readonly TaskCompletionSource<bool> _confirmed = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private readonly TimeProvider _clock;
    private readonly long _started;
    private static readonly TimeSpan Lifetime = TimeSpan.FromMinutes(2);

    internal WirelessPinPairing(TimeProvider? clock = null)
    {
        _clock = clock ?? TimeProvider.System;
        _started = _clock.GetTimestamp();
    }
    private volatile string? _expected;
    private int _claimed;
    public string PhoneName { get; private set; } = "Mobile phone";
    public bool Expired => _clock.GetElapsedTime(_started) >= Lifetime;
    public bool Finished => _confirmed.Task.IsCompleted;
    public bool Ready => _expected is not null && !Expired && !Finished;

    public bool Confirm(string code)
    {
        if (!Ready) return false;
        bool matches = CryptographicOperations.FixedTimeEquals(System.Text.Encoding.ASCII.GetBytes(code),
            System.Text.Encoding.ASCII.GetBytes(_expected!));
        return _confirmed.TrySetResult(matches) && matches;
    }

    public void Cancel() => _confirmed.TrySetResult(false);

    internal async Task ExchangeAsync(Stream stream, byte[] fingerprint, bool named,
        Action<WirelessPinPairing>? notify, Func<string, byte[], Action> issue, CancellationToken stop)
    {
        if (Expired || Finished || Interlocked.Exchange(ref _claimed, 1) != 0)
            throw new AuthenticationException("The pairing request has already been used.");
        try
        {
            using var exchange = CancellationTokenSource.CreateLinkedTokenSource(stop);
            exchange.CancelAfter(TimeSpan.FromSeconds(10));
            byte[] label = named ? new byte[33] : [];
            if (named)
            {
                await stream.ReadExactlyAsync(label, exchange.Token).ConfigureAwait(false);
                int length = label[0];
                if (length is < 1 or > 32 ||
                    label.AsSpan(1, length).ContainsAnyExceptInRange((byte)32, (byte)126))
                    throw new AuthenticationException("Invalid phone name.");
                PhoneName = System.Text.Encoding.ASCII.GetString(label, 1, length);
            }
            byte[] commitment = new byte[32];
            await stream.ReadExactlyAsync(commitment, exchange.Token).ConfigureAwait(false);
            byte[] hostNonce = RandomNumberGenerator.GetBytes(32);
            await stream.WriteAsync("HBPN"u8.ToArray(), exchange.Token).ConfigureAwait(false);
            await stream.WriteAsync(hostNonce, exchange.Token).ConfigureAwait(false);
            byte[] phoneNonce = new byte[32];
            await stream.ReadExactlyAsync(phoneNonce, exchange.Token).ConfigureAwait(false);
            if (!CryptographicOperations.FixedTimeEquals(commitment, SHA256.HashData(phoneNonce)))
                throw new AuthenticationException("The phone did not verify its pairing challenge.");

            _expected = Code(phoneNonce, hostNonce, fingerprint, label);
            notify?.Invoke(this);
            var remaining = Lifetime - _clock.GetElapsedTime(_started);
            if (remaining <= TimeSpan.Zero) throw new AuthenticationException("The PIN attempt expired.");
            using var peerStop = CancellationTokenSource.CreateLinkedTokenSource(stop);
            var peer = stream.ReadAsync(new byte[1], peerStop.Token).AsTask();
            byte[] response = new byte[36];
            try
            {
                Task<bool> approval = _confirmed.Task.WaitAsync(remaining, stop);
                if (await Task.WhenAny(approval, peer).ConfigureAwait(false) != approval ||
                    !await approval.ConfigureAwait(false))
                    throw new AuthenticationException("Pairing was cancelled or the code did not match.");
                // A second, pinned connection must still authenticate before streaming.
                "HBOK"u8.CopyTo(response);
                RandomNumberGenerator.Fill(response.AsSpan(4));
                var rollback = IssueCredential();
                Action IssueCredential()
                {
                    byte[] token = response[4..];
                    try { return issue(PhoneName, token); }
                    finally { CryptographicOperations.ZeroMemory(token); }
                }
                using var send = CancellationTokenSource.CreateLinkedTokenSource(stop);
                send.CancelAfter(TimeSpan.FromSeconds(5));
                try { await stream.WriteAsync(response, send.Token).ConfigureAwait(false); }
                catch { rollback(); throw; }
            }
            finally
            {
                CryptographicOperations.ZeroMemory(response);
                Cancel();
                peerStop.Cancel();
                try { await peer.ConfigureAwait(false); }
                catch (Exception error) when (error is IOException or OperationCanceledException) { }
            }
        }
        finally { Cancel(); }
    }

    internal static string Code(ReadOnlySpan<byte> phone, ReadOnlySpan<byte> host, ReadOnlySpan<byte> fingerprint,
        ReadOnlySpan<byte> label = default)
    {
        Span<byte> input = stackalloc byte[96 + label.Length];
        phone.CopyTo(input);
        host.CopyTo(input[32..]);
        fingerprint.CopyTo(input[64..]);
        label.CopyTo(input[96..]);
        return (BinaryPrimitives.ReadUInt32BigEndian(SHA256.HashData(input)) % 1_000_000)
            .ToString("D6", CultureInfo.InvariantCulture);
    }
}
