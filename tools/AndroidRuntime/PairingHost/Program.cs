using System.Net;
using HapticBridge.Audio.Wasapi;

// Run the normal listener in its haptic cue mode. The driver supplies the PIN read
// from Mobile and separately confirms on Mobile. Neither side emits the PIN or token.
if (args.Length is < 1 or > 2 || !IPAddress.TryParse(args[0], out var ip) ||
    !WirelessHapticServer.IsLocalAddress(ip))
    return 2;
bool preview = args.Length == 2 && args[1] == "controller-preview";
if (args.Length == 2 && !preview) return 2;

await using var server = preview
    ? new WirelessHapticServer(ip, 37843, (_, stop) => Task.Delay(Timeout.Infinite, stop))
    {
        AcquireControllerSession = _ => Task.FromResult(new WirelessHapticServer.ControllerSession(() => Task.CompletedTask))
    }
    : new WirelessHapticServer(ip);
var alreadyPaired = server.PairedDevices.Select(phone => phone.Id).ToHashSet();
WirelessPinPairing? pending = null;
int authentications = 0;
int touch = 0, twoContacts = 0, clicks = 0;
bool controllerReady = true;
server.PairingRequested += attempt => Interlocked.Exchange(ref pending, attempt);
server.Authenticated += () => Interlocked.Increment(ref authentications);
var listener = preview ? server.StartAsync(
    () => throw new InvalidOperationException("The preview has no audio hardware."),
    input =>
    {
        if (input.Touch1.Active || input.Touch2.Active) Interlocked.Increment(ref touch);
        if (input.Touch1.Active && input.Touch2.Active) Interlocked.Increment(ref twoContacts);
        if ((input.SpecialButtons & 2) != 0) Interlocked.Increment(ref clicks);
        if (input.Timing is { } timing)
        {
            timing.Queued = timing.Dequeued = WirelessLatency.Now;
            long submitted = WirelessLatency.Now;
            timing.Complete(submitted, WirelessLatency.Now);
        }
    }, () => Volatile.Read(ref controllerReady)) : server.StartCueTestAsync(new WirelessHapticCueSource());
Console.WriteLine("ready");
try
{
    while (await Console.In.ReadLineAsync() is { } command)
    {
        if (command == "stop") break;
        if (command == "count")
        {
            Console.WriteLine(Volatile.Read(ref authentications));
            continue;
        }
        if (command == "status")
        {
            using var process = System.Diagnostics.Process.GetCurrentProcess();
            Console.WriteLine($"{Volatile.Read(ref authentications)} {(server.IsPaired ? 1 : 0)} {process.HandleCount}");
            continue;
        }
        if (command == "diagnostics")
        {
            Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(server.SessionDiagnostics()));
            continue;
        }
        if (command == "controller-metadata")
        {
            Console.WriteLine(System.Text.Json.JsonSerializer.Serialize(server.ControllerMetadata));
            continue;
        }
        if (preview && (command is "controller-unready" or "controller-ready"))
        {
            Volatile.Write(ref controllerReady, command == "controller-ready");
            Console.WriteLine("ok");
            continue;
        }
        if (command == "input")
        {
            Console.WriteLine($"{Volatile.Read(ref touch)} {Volatile.Read(ref twoContacts)} {Volatile.Read(ref clicks)}");
            continue;
        }
        var attempt = Volatile.Read(ref pending);
        Console.WriteLine(command.Length == 6 && command.All(char.IsAsciiDigit) &&
                          attempt?.Confirm(command) == true ? "matched" : "rejected");
    }
}
finally
{
    foreach (var phone in server.PairedDevices)
    {
        if (!alreadyPaired.Contains(phone.Id) && phone.Name == pending?.PhoneName) server.Revoke(phone.Id);
    }
    await server.DisposeAsync();
    await listener;
}
return 0;
