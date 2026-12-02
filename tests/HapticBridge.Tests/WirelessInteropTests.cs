using System.Buffers.Binary;
using System.Diagnostics;
using System.IO;
using System.Net;
using HapticBridge.Audio.Wasapi;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

[TestClass]
public sealed class WirelessInteropTests
{
    [TestMethod]
    public async Task PinRequestsAppearAutomaticallyAndOnlyApprovedPhonesCanConnect()
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null)
        {
            Assert.Inconclusive("Set the Java fixture paths and run with local loopback access.");
            return;
        }
        int captures = 0;
        int reserved = 0;
        var released = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, (_, stop) =>
        {
            Interlocked.Increment(ref captures);
            return Task.Delay(Timeout.Infinite, stop);
        })
        {
            AcquireControllerSession = _ =>
            {
                Interlocked.Increment(ref reserved);
                return Task.FromResult<Func<Task>>(() =>
                {
                    Interlocked.Decrement(ref reserved);
                    released.TrySetResult();
                    return Task.CompletedTask;
                });
            }
        };
        var requests = System.Threading.Channels.Channel.CreateUnbounded<WirelessPinPairing>();
        server.PairingRequested += request => requests.Writer.TryWrite(request);
        int authentications = 0;
        WirelessHapticServer.PhoneConnection? connectedPhone = null;
        server.Authenticated += () =>
        {
            connectedPhone = server.ConnectedPhone;
            Interlocked.Increment(ref authentications);
        };
        _ = server.StartAsync(() => new());
        await RunAsync(false);
        await RunAsync(false, abandon: true);
        await RejectTamperedCommitmentAsync();
        Assert.AreEqual(0, Volatile.Read(ref captures));
        Assert.AreEqual(0, Volatile.Read(ref authentications));
        Assert.AreEqual(0, Volatile.Read(ref reserved));
        Assert.AreEqual(0, server.PairedDevices.Count);
        await RunAsync(true);
        await released.Task.WaitAsync(TimeSpan.FromSeconds(5));
        Assert.AreEqual(0, Volatile.Read(ref reserved));
        Assert.AreEqual(1, Volatile.Read(ref captures));
        Assert.AreEqual(1, Volatile.Read(ref authentications));
        Assert.AreEqual(new WirelessHapticServer.PhoneConnection("Test phone", "127.0.0.1"), connectedPhone);
        Assert.AreEqual("Test phone", server.PairedDevices.Single().Name);
        server.Revoke(server.PairedDevices.Single().Id);
        Assert.AreEqual(0, server.PairedDevices.Count);

        async Task RejectTamperedCommitmentAsync()
        {
            using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            using var socket = new System.Net.Sockets.TcpClient();
            await socket.ConnectAsync(IPAddress.Loopback, server.BoundPort, deadline.Token);
            using var tls = new System.Net.Security.SslStream(socket.GetStream(), false, (_, cert, _, _) =>
                cert is not null && Convert.ToHexString(cert.GetCertHash(System.Security.Cryptography.HashAlgorithmName.SHA256))
                    == server.Fingerprint);
            await tls.AuthenticateAsClientAsync("HapticBridge").WaitAsync(deadline.Token);
            await tls.WriteAsync(WirelessPinPairing.RequestMarker, deadline.Token);
            await tls.WriteAsync(new byte[32], deadline.Token);
            byte[] challenge = new byte[36];
            await tls.ReadExactlyAsync(challenge, deadline.Token);
            Assert.IsTrue(challenge.AsSpan(0, 4).SequenceEqual("HBPN"u8));
            await tls.WriteAsync(new byte[32], deadline.Token);
            Assert.AreEqual(0, await tls.ReadAsync(new byte[1], deadline.Token));
            Assert.IsFalse(requests.Reader.TryRead(out _), "A tampered transcript must never open the approval dialog.");
        }

        async Task RunAsync(bool correct, bool abandon = false)
        {
            using var wait = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            var info = new ProcessStartInfo(java) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
            foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                         abandon ? "pin-abandon" : "pin", server.BoundPort.ToString() })
                info.ArgumentList.Add(argument);
            using var process = Process.Start(info)!;
            try
            {
                string? line = await process.StandardOutput.ReadLineAsync(wait.Token);
                var pairing = await requests.Reader.ReadAsync(wait.Token);
                Assert.AreEqual("Test phone", pairing.PhoneName);
                StringAssert.StartsWith(line, "PIN ");
                Assert.IsNotNull(line);
                if (!abandon)
                {
                    string number = line[4..];
                    Assert.AreEqual(correct, pairing.Confirm(correct ? number : number == "000000" ? "000001" : "000000"));
                    Assert.IsFalse(pairing.Confirm(number), "An attempt cannot be approved twice.");
                }
                line = await process.StandardOutput.ReadLineAsync(wait.Token);
                Assert.AreEqual(correct ? "CONNECTED" : "REJECTED", line);
                await process.WaitForExitAsync(wait.Token);
                Assert.AreEqual(0, process.ExitCode);
            }
            finally { if (!process.HasExited) process.Kill(); }
        }
    }

    [TestMethod]
    public async Task RevokingLegacyPairingDisconnectsItAndRejectsThePreviouslyValidToken()
    {
        using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0,
            (_, stop) => Task.Delay(Timeout.Infinite, stop));
        var authenticated = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        server.Authenticated += () => authenticated.TrySetResult();
        _ = server.StartAsync(() => new());
        byte[] marker = new byte[4];

        using (var client = new System.Net.Sockets.TcpClient())
        using (var tls = await ConnectAsync(client))
        {
            await tls.ReadExactlyAsync(marker, deadline.Token);
            Assert.IsTrue(marker.AsSpan().SequenceEqual("HB03"u8));
            await authenticated.Task.WaitAsync(deadline.Token);
            server.Revoke("legacy");
            while (server.IsPaired) await Task.Delay(5, deadline.Token);
        }
        using (var client = new System.Net.Sockets.TcpClient())
        using (var tls = await ConnectAsync(client))
        {
            await tls.ReadExactlyAsync(marker, deadline.Token);
            Assert.IsTrue(marker.AsSpan().SequenceEqual("HBNO"u8));
        }

        async Task<System.Net.Security.SslStream> ConnectAsync(System.Net.Sockets.TcpClient client)
        {
            await client.ConnectAsync(IPAddress.Loopback, server.BoundPort, deadline.Token);
            var tls = new System.Net.Security.SslStream(client.GetStream(), false, (_, cert, _, _) =>
                cert is not null && Convert.ToHexString(cert.GetCertHash(System.Security.Cryptography.HashAlgorithmName.SHA256))
                    == server.Fingerprint);
            try
            {
                await tls.AuthenticateAsClientAsync("HapticBridge").WaitAsync(deadline.Token);
                await tls.WriteAsync(Convert.FromHexString(server.PairingToken), deadline.Token);
                return tls;
            }
            catch { await tls.DisposeAsync(); throw; }
        }
    }

    [TestMethod]
    public async Task ExpiredPairingCannotRestartItsExchange()
    {
        var time = new PairingClock();
        var pairing = new WirelessPinPairing(time);
        time.Now = time.TimestampFrequency * 120;
        Assert.IsTrue(pairing.Expired);
        Assert.IsFalse(pairing.Confirm("000000"));
        await Assert.ThrowsExactlyAsync<System.Security.Authentication.AuthenticationException>(() =>
            pairing.ExchangeAsync(Stream.Null, new byte[32], true, _ => Assert.Fail(),
                (_, _) => throw new InvalidOperationException(), CancellationToken.None));
    }

    private sealed class PairingClock : TimeProvider
    {
        internal long Now;
        public override long GetTimestamp() => Now;
    }

    [TestMethod]
    public void PairedPhonesPersistIndependentlyAndRevocationSurvivesReopening()
    {
        string folder = Path.Combine(Path.GetTempPath(), "hapticbridge-phones-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        string path = Path.Combine(folder, "phones.json");
        try
        {
            var store = new WirelessPairedDevices(path);
            byte[] first = System.Security.Cryptography.RandomNumberGenerator.GetBytes(32);
            byte[] second = System.Security.Cryptography.RandomNumberGenerator.GetBytes(32);
            var phone = store.Add("Phone A", first);
            var other = store.Add("Phone B", second);
            Assert.IsFalse(File.ReadAllText(path).Contains(Convert.ToHexString(first), StringComparison.Ordinal));
            store = new WirelessPairedDevices(path);
            Assert.AreEqual(phone.Id, store.Match(first));
            Assert.AreEqual(other.Id, store.Match(second));
            store.Revoke(phone.Id);
            store.Revoke("legacy");
            store = new WirelessPairedDevices(path);
            Assert.IsNull(store.Match(first));
            Assert.AreEqual(other.Id, store.Match(second));
            Assert.IsFalse(store.LegacyEnabled);
        }
        finally { File.Delete(path); Directory.Delete(folder); }
    }

    [TestMethod]
    public async Task DiagnosticCueTemporarilyOwnsTheExistingHapticStream()
    {
        if (Environment.GetEnvironmentVariable("HB_INTEROP_JAVA") is null)
        {
            Assert.Inconclusive("Run the wireless interoperability suite with local loopback enabled.");
            return;
        }
        var cues = new WirelessHapticCueSource();
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, async (send, stop) =>
        {
            byte[] game = new byte[960];
            for (int i = 2; i < game.Length; i += 4)
                BinaryPrimitives.WriteInt16LittleEndian(game.AsSpan(i), 2500);
            while (!stop.IsCancellationRequested)
            {
                send(new(48000, WasapiSampleEncoding.Pcm, 16), new(240, 0, 0, 0), game);
                await Task.Delay(5, stop);
            }
        }) { DiagnosticCues = cues };
        _ = server.StartAsync(() => new());
        using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(6));
        using var tcp = new System.Net.Sockets.TcpClient();
        await tcp.ConnectAsync(IPAddress.Loopback, server.BoundPort, deadline.Token);
        using var tls = new System.Net.Security.SslStream(tcp.GetStream(), false, (_, cert, _, _) =>
            cert is not null && Convert.ToHexString(cert.GetCertHash(System.Security.Cryptography.HashAlgorithmName.SHA256))
                == server.Fingerprint);
        await tls.AuthenticateAsClientAsync(new System.Net.Security.SslClientAuthenticationOptions
        {
            TargetHost = "HapticBridge",
            EnabledSslProtocols = System.Security.Authentication.SslProtocols.Tls12
        }, deadline.Token);
        await tls.WriteAsync(Convert.FromHexString(server.PairingToken), deadline.Token);
        byte[] marker = new byte[4];
        await tls.ReadExactlyAsync(marker, deadline.Token);
        Assert.IsTrue(marker.AsSpan().SequenceEqual("HB03"u8));
        var live = await WaitForWaveAsync(left: false);
        Assert.AreEqual(2500, live.Right);
        cues.Play(WirelessDiagnosticCue.Left);
        var test = await WaitForWaveAsync(left: true);
        Assert.AreEqual(0, test.Right);
        cues.Stop();
        live = await WaitForWaveAsync(left: false);
        Assert.AreEqual(2500, live.Right);
        Assert.IsTrue(server.IsPaired);

        async Task<(int Left, int Right)> WaitForWaveAsync(bool left)
        {
            byte[] frame = new byte[976];
            while (true)
            {
                await tls.ReadExactlyAsync(frame, deadline.Token);
                int a = 0, b = 0;
                for (int i = 16; i < frame.Length; i += 4)
                {
                    a = Math.Max(a, Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(frame.AsSpan(i))));
                    b = Math.Max(b, Math.Abs((int)BinaryPrimitives.ReadInt16LittleEndian(frame.AsSpan(i + 2))));
                }
                Assert.IsFalse(a > 0 && b > 0, "Live and diagnostic PCM mixed in one frame.");
                if (left ? a > 0 : b > 0) return (a, b);
            }
        }
    }

    [TestMethod]
    public async Task AndroidReceiverAuthenticatesStreamsReconnectsAndStops()
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null)
        {
            Assert.Inconclusive("Set HB_INTEROP_JAVA and HB_INTEROP_CLASSES to run the cross-language test.");
            return;
        }

        int captures = 0;
        var server = new WirelessHapticServer(IPAddress.Loopback, 0, async (send, stop) =>
        {
            if (Interlocked.Increment(ref captures) == 2) return;
            var bytes = new byte[960];
            for (int i = 0; i < 240; i++)
                BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 4), (short)(14000 * Math.Sin(i * Math.PI / 30)));
            for (ulong position = 0; !stop.IsCancellationRequested; position += 240)
            {
                send(new(48000, WasapiSampleEncoding.Pcm, 16), new(240, position, 0, WasapiCaptureFlags.None), bytes);
                await Task.Delay(5, stop);
            }
        });
        try
        {
            _ = server.StartAsync(() => new());
            int port = server.BoundPort;
            string fingerprint = server.Fingerprint;
            string token = server.PairingToken;
            await Run("reject", new string('0', 64), token, "REJECTED");
            await Run("reject", fingerprint, new string('0', 64), "REJECTED");
            Assert.AreEqual(0, Volatile.Read(ref captures));
            await Run("pcm", fingerprint, token, "PCM");
            await Run("retry", fingerprint, token, "PCM");
            Assert.AreEqual(3, Volatile.Read(ref captures));

            using var connected = Start("shutdown", fingerprint, token);
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(12));
            Assert.AreEqual("READY", await connected.StandardOutput.ReadLineAsync(timeout.Token));
            Assert.AreEqual(4, Volatile.Read(ref captures));
            await server.DisposeAsync();
            Assert.AreEqual("CLOSED", await connected.StandardOutput.ReadLineAsync(timeout.Token));
            await connected.WaitForExitAsync(timeout.Token);
            Assert.AreEqual(0, connected.ExitCode);

            server = new WirelessHapticServer(IPAddress.Loopback, 0, (_, _) => Task.CompletedTask);
            var cues = new WirelessHapticCueSource();
            _ = server.StartCueTestAsync(cues);
            port = server.BoundPort;
            await Run("pcm", server.Fingerprint, server.PairingToken, "PCM", () => cues.Play(DualSenseGrip.Left));
            await Run("right", server.Fingerprint, server.PairingToken, "PCM", () => cues.Play(DualSenseGrip.Right));
            await server.DisposeAsync();

            var states = new System.Collections.Concurrent.ConcurrentQueue<WirelessControllerState>();
            server = new WirelessHapticServer(IPAddress.Loopback, 0, async (send, stop) =>
            {
                byte[] bytes = new byte[960];
                for (int i = 0; i < 240; i++)
                    BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 4), (short)(14000 * Math.Sin(i * Math.PI / 30)));
                while (true)
                {
                    send(new(48000, WasapiSampleEncoding.Pcm, 16), new(240, 0, 0, WasapiCaptureFlags.None), bytes);
                    await Task.Delay(5, stop);
                }
            });
            _ = server.StartAsync(() => new(), states.Enqueue);
            port = server.BoundPort;
            await Run("reject", server.Fingerprint, new string('0', 64), "REJECTED");
            Assert.IsTrue(states.IsEmpty);
            for (int attempt = 0; attempt < 2; attempt++)
            {
                await Run("duplex", server.Fingerprint, server.PairingToken, "DUPLEX PCM");
                using var settle = new CancellationTokenSource(TimeSpan.FromSeconds(2));
                while (!states.Any(s => s.Attached) || states.Last().Attached) await Task.Delay(10, settle.Token);
                var reports = states.ToArray();
                var pressed = new WirelessControllerState(true, 0x8120, 1, 0, 255, 128, 255, 0, 255);
                int index = Array.IndexOf(reports, pressed);
                Assert.IsTrue(index >= 0, "The short simultaneous button press was lost.");
                Assert.AreEqual(new WirelessControllerState(true, 0, 8, 128, 128, 128, 128, 0, 0), reports[index + 1]);
                Assert.AreEqual(WirelessControllerState.Unavailable, reports[^1]);
                states.Clear();
            }
            await server.DisposeAsync();

            server = new WirelessHapticServer(IPAddress.Loopback, 0, (send, stop) => Tone(send, stop, false))
            {
                TestListeningCapture = (send, stop) => Tone(send, stop, true)
            };
            _ = server.StartAsync(() => new(), states.Enqueue, () => true);
            port = server.BoundPort;
            await Run("companion", server.Fingerprint, server.PairingToken, "DUPLEX PCM");
            using (var settle = new CancellationTokenSource(TimeSpan.FromSeconds(2)))
                while (!states.Any(s => s.Attached) || states.Last().Attached) await Task.Delay(10, settle.Token);
            Assert.IsTrue(states.Any(state => state.Touch1 == new WirelessTouch(1919, 1079, 7, true) &&
                state.Touch2 == new WirelessTouch(2, 5, 12, true) && state.SpecialButtons == 1 &&
                state.Gyroscope == new WirelessMotion(-100, 200, -300) &&
                state.Accelerometer == new WirelessMotion(400, -500, 8192) && state.PhysicalAttached));
            Assert.AreEqual(WirelessControllerState.Unavailable, states.Last());

            static async Task Tone(HapticPcmHandler send, CancellationToken stop, bool audio)
            {
                byte[] bytes = new byte[960];
                for (int i = 0; i < 240; i++)
                {
                    BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 4), audio ? (short)1111 :
                        (short)(14000 * Math.Sin(i * Math.PI / 30)));
                    if (audio) BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 4 + 2), -2222);
                }
                while (true)
                {
                    send(new(48000, WasapiSampleEncoding.Pcm, 16), new(240, 0, 0, WasapiCaptureFlags.None), bytes);
                    await Task.Delay(5, stop);
                }
            }

            Process Start(string mode, string pin, string secret)
            {
                var info = new ProcessStartInfo(java) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
                foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop", mode, port.ToString(), pin, secret })
                    info.ArgumentList.Add(argument);
                return Process.Start(info) ?? throw new InvalidOperationException("Could not launch the Java receiver.");
            }

            async Task Run(string mode, string pin, string secret, string expected, Action? sendCue = null)
            {
                using var process = Start(mode, pin, secret);
                using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(12));
                try
                {
                    var result = process.StandardOutput.ReadToEndAsync(deadline.Token);
                    var errors = process.StandardError.ReadToEndAsync(deadline.Token);
                    if (sendCue is not null)
                    {
                        while (!server.Status.StartsWith("Connected to ", StringComparison.Ordinal))
                        {
                            if (process.HasExited) Assert.Fail(await errors);
                            await Task.Delay(25, deadline.Token);
                        }
                        sendCue();
                    }
                    await process.WaitForExitAsync(deadline.Token);
                    Assert.AreEqual(0, process.ExitCode, $"{await errors}\nServer: {server.Error}");
                    StringAssert.Contains(await result, expected);
                }
                finally { if (!process.HasExited) process.Kill(); }
            }
        }
        finally
        {
            if (server.Status != "Stopped") await server.DisposeAsync();
        }
    }
}
