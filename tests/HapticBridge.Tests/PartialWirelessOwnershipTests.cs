using System.Diagnostics;
using System.IO;
using System.Net;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Spatial;
using Microsoft.VisualStudio.TestTools.UnitTesting;

namespace HapticBridge.Tests;

/// <summary>
/// Controlled managed producer, real TLS, Java receiver and digital provider
/// reports. The source fixture and physical USB writer are not an actual game
/// runtime or hardware qualification.
/// </summary>
[TestClass]
public sealed class PartialWirelessOwnershipTests
{
    [TestMethod]
    [DataRow("E")]
    [DataRow("F-PRO")]
    [DataRow("G-PRO")]
    public async Task PartialIsolatedOwnershipTraversesTlsAndClearsWithoutStereo(string route)
    {
        string? java=Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes=Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        string? dotnet=Environment.GetEnvironmentVariable("HB_PARTIAL_DOTNET");
        string? producer=Environment.GetEnvironmentVariable("HB_PARTIAL_PRODUCER_DLL");
        if(java==null||classes==null||dotnet==null||producer==null)
        {
            Assert.Inconclusive("Requires compiled Java host plus C# 7.3 LegacyEffects runtime-interop producer (HB_PARTIAL_DOTNET and HB_PARTIAL_PRODUCER_DLL).");
            return;
        }
        Assert.IsTrue(File.Exists(producer),"Producer fixture not built.");
        string nonce=Guid.NewGuid().ToString("N");
        var temp=Directory.CreateTempSubdirectory("hb-partial-wireless-");
        string path=System.IO.Path.Combine(temp.FullName,"runtime.jsonl");
        using var deadline=new CancellationTokenSource(TimeSpan.FromSeconds(20));
        var feed=new AuthorizedEventFeed(EventAdapter.Generic,EngineFeedPolicy.PartialIsolated,nonce);
        var follow=feed.FollowNew(path,deadline.Token);
        var defaults=SpatialProfile.Universal.WithAuthorizedEventDefaults();
        var profile=defaults with {
            GameId="fixture-game",Build="fixture-build",Route=ProfileRoute.Engine,
            Graph=defaults.Graph! with {PreferAuthorizedEffects=true},
            Classifications=[new("runtime.physical",AuthorizedEventFeed.Provenance(EventAdapter.Generic),
                Sound.Impact,true,new string('A',64),"Independent measured sample")]
        };
        profile.Validate();
        int leases=0,releases=0,nativeCapture=0;
        await using var server=new WirelessHapticServer(IPAddress.Loopback,0,(_,stop)=>{
            Interlocked.Increment(ref nativeCapture);
            return Task.Delay(Timeout.Infinite,stop);
        })
        {
            SpatialSettings=profile,Integrated=feed,
            AcquireControllerSession=_=>{
                Interlocked.Increment(ref leases);
                return Task.FromResult(new WirelessHapticServer.ControllerSession(()=>{
                    Interlocked.Increment(ref releases);return Task.CompletedTask;
                }));
            }
        };
        Process? client=null,source=null;
        try
        {
            Assert.IsTrue(server.PrimaryEffectsCanOwn);
            Assert.IsTrue(server.PrimaryEffectsPartial);
            Assert.IsFalse(server.PrimaryEffectsLive);
            Assert.IsFalse(server.StereoCaptureAvailable);
            _=server.StartPrimaryAsync(_=>{},()=>true);
            var launchJava=new ProcessStartInfo(java){RedirectStandardOutput=true,RedirectStandardError=true,UseShellExecute=false};
            foreach(string arg in new[]{"-cp",classes,"dev.hapticbridge.mobile.WirelessInterop","spatial-live",
                server.BoundPort.ToString(),server.Fingerprint,server.PairingToken,route,"partial"})launchJava.ArgumentList.Add(arg);
            client=Process.Start(launchJava)!;
            var output=client.StandardOutput.ReadToEndAsync(deadline.Token);
            var errors=client.StandardError.ReadToEndAsync(deadline.Token);
            await Until(()=>server.IsPaired,"TLS companion paired");
            await Task.Delay(250,deadline.Token);
            var launchProducer=new ProcessStartInfo(dotnet){RedirectStandardOutput=true,RedirectStandardError=true,UseShellExecute=false};
            foreach(string arg in new[]{producer,"runtime-interop",path,nonce})launchProducer.ArgumentList.Add(arg);
            source=Process.Start(launchProducer)!;
            var producerOut=source.StandardOutput.ReadToEndAsync(deadline.Token);
            var producerErr=source.StandardError.ReadToEndAsync(deadline.Token);

            await Until(()=>server.PrimaryEffectsLive&&
                server.PlaybackTelemetry.RecentPath(Environment.TickCount64)==SpatialPlaybackTelemetry.Path.Engine,
                "fresh positive spectrum and health establish rendered engine ownership");
            await source.WaitForExitAsync(deadline.Token);
            Assert.AreEqual(0,source.ExitCode,await producerOut+await producerErr);
            Assert.IsTrue(feed.Counts.Received>10,"Both managed fixture sources must reach the consumer.");
            Assert.AreEqual(0L,feed.Counts.Rejected,"Actual fixture schema rejected.");
            // Independently check that both competing sources were genuinely
            // published with overlapping frequency support, opposite pans
            // and unequal levels; a vacuous silent/unclassified fixture
            // must not be accepted as proof of route isolation.
            var measured=new List<Emitter>();
            foreach(var line in File.ReadLines(path))
                if(AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.Generic,0,out var e,out _)&&
                    (e.Phase is Phase.Start or Phase.Update)&&e.Spectrum is {Length:14})
                    measured.Add(e);
            Assert.IsTrue(measured.Count(e=>e.Id=="runtime.physical"&&e.Pan==1&&
                e.Category==Sound.Unknown&&e.Level>0&&e.Level<.3&&e.Spectrum![5]==1)>10,
                "The fixture must supply positive right-side classified-in-profile source measurements.");
            Assert.IsTrue(measured.Count(e=>e.Id=="runtime.unwanted"&&e.Pan==-1&&
                e.Category==Sound.Unknown&&e.Level>.6&&e.Spectrum![5]==1)>10,
                "The louder left-side unclassified competing source must actually be present.");
            // The producer explicitly stops both sources, renews during a
            // successful idle scan, then exits. No stereo capture is available.
            // Wait for lease expiry while the authenticated Java session lives.
            await Until(()=>!server.PrimaryEffectsLive&&
                server.PlaybackTelemetry.RecentPath(Environment.TickCount64)==SpatialPlaybackTelemetry.Path.None,
                "expired lease releases ownership, no stereo capture remains");
            Assert.IsTrue(server.IsPaired,"A disconnect cannot substitute for lease expiry.");
            await client.WaitForExitAsync(deadline.Token);
            Assert.AreEqual(0,client.ExitCode,$"{route}: {await errors} Server: {server.Error}");
            var receipt=await output;
            StringAssert.Contains(receipt,"SPATIAL_LIVE_OK");
            StringAssert.Contains(receipt,"side=partial");
            StringAssert.Contains(receipt,"leftPeak=0");
            Console.WriteLine(receipt);
            Assert.AreEqual(0,nativeCapture,"Primary route must not invoke native DualSense capture.");
            Assert.AreEqual(1,leases);
            Assert.IsTrue(SpinWait.SpinUntil(()=>Volatile.Read(ref releases)==1,TimeSpan.FromSeconds(3)),
                "Controller lease not released after companion exits.");
        }
        finally
        {
            foreach(var process in new[]{client,source})
            {
                if(process==null)continue;
                try{if(!process.HasExited){process.Kill(true);await process.WaitForExitAsync();}}
                finally{process.Dispose();}
            }
            deadline.Cancel();
            try{await follow;}catch(OperationCanceledException){}
            temp.Delete(true);
        }
        async Task Until(Func<bool> condition,string evidence)
        {
            long until=Environment.TickCount64+5000;
            while(!condition()&&Environment.TickCount64<until)await Task.Delay(10,deadline.Token);
            Assert.IsTrue(condition(),evidence);
        }
    }
}
