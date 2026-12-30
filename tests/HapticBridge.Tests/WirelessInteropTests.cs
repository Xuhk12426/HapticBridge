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
    public async Task ObservationOnlyFeedDoesNotAdvertiseAWorkingHapticSource()
    {
        var profile=HapticBridge.Core.Spatial.SpatialProfile.Universal.WithAuthorizedEventDefaults();
        profile=profile with {Graph=profile.Graph! with {PreferAuthorizedEffects=true}};
        var feed=new HapticBridge.Core.Spatial.AuthorizedEventFeed(HapticBridge.Core.Spatial.EventAdapter.Generic,
            HapticBridge.Core.Spatial.EngineFeedPolicy.ObserveOnly);
        await using var server=new WirelessHapticServer(IPAddress.Loopback,0,(_,stop)=>Task.Delay(Timeout.Infinite,stop))
        {SpatialSettings=profile,Integrated=feed};
        Assert.IsTrue(server.PrimaryEffectsConfigured,"Observation pathway remains configured.");
        Assert.IsTrue(server.PrimaryEffectsObservationOnly);
        Assert.IsFalse(server.PrimaryEffectsCanOwn);
        Assert.IsFalse(server.PrimaryEffectsLive);
        Assert.IsFalse(server.SpatialCaptureAvailable,"Without stereo, observation-only is not an output source.");
    }

    [TestMethod]
    [DataRow("E")]
    [DataRow("G-PRO")]
    public async Task PrimaryActualGameTraversesTlsProviderWithoutDualSense(string route)
    {
        var java=Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        var classes=Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        var launch=Environment.GetEnvironmentVariable("HB_ACTUAL_GAME_SCRIPT");
        if(java==null||classes==null||launch==null){Assert.Inconclusive("Requires independently authorized actual game runner and Java host.");return;}
        var temp=Directory.CreateTempSubdirectory("hb-primary-game-");
        var path=Path.Combine(temp.FullName,"events.jsonl");
        using var deadline=new CancellationTokenSource(TimeSpan.FromSeconds(45));
        var feed=new HapticBridge.Core.Spatial.AuthorizedEventFeed(HapticBridge.Core.Spatial.EventAdapter.OpenAL);
        var follow=feed.Follow(path,deadline.Token);
        var profile=HapticBridge.Core.Spatial.SpatialProfile.Universal.WithAuthorizedEventDefaults();
        profile=profile with {Graph=profile.Graph! with {PreferAuthorizedEffects=true}};
        int leases=0,releases=0,nativeCapture=0;
        await using var server=new WirelessHapticServer(IPAddress.Loopback,0,(_,stop)=>{
            Interlocked.Increment(ref nativeCapture);return Task.Delay(Timeout.Infinite,stop);})
        {
            SpatialSettings=profile,Integrated=feed,
            AcquireControllerSession=_=>{Interlocked.Increment(ref leases);return Task.FromResult(new WirelessHapticServer.ControllerSession(()=>{
                Interlocked.Increment(ref releases);return Task.CompletedTask;}));}
        };
        Assert.IsTrue(server.PrimaryEffectsConfigured);
        Assert.IsTrue(server.SpatialCaptureAvailable);
        Assert.IsFalse(server.StereoCaptureAvailable);
        _=server.StartPrimaryAsync(_=>{},()=>true);
        var start=new ProcessStartInfo(java){RedirectStandardOutput=true,RedirectStandardError=true,UseShellExecute=false};
        foreach(string arg in new[]{"-cp",classes,"dev.hapticbridge.mobile.WirelessInterop","spatial-live",server.BoundPort.ToString(),server.Fingerprint,server.PairingToken,route,"game"})start.ArgumentList.Add(arg);
        using var client=Process.Start(start)!;
        Process? game=null;
        try{
            var stdout=client.StandardOutput.ReadToEndAsync(deadline.Token);var stderr=client.StandardError.ReadToEndAsync(deadline.Token);
            while(!server.IsPaired)await Task.Delay(20,deadline.Token);
            await Task.Delay(500,deadline.Token);
            var gameStart=new ProcessStartInfo(launch){UseShellExecute=false,RedirectStandardError=true,RedirectStandardOutput=true};
            gameStart.ArgumentList.Add(path);game=Process.Start(gameStart)!;
            var gout=game.StandardOutput.ReadToEndAsync(deadline.Token);var gerr=game.StandardError.ReadToEndAsync(deadline.Token);
            await game.WaitForExitAsync(deadline.Token);
            Assert.AreEqual(0,game.ExitCode,await gout+await gerr);
            await client.WaitForExitAsync(deadline.Token);
            Assert.AreEqual(0,client.ExitCode,await stderr+" Server: "+server.Error);
            var output=await stdout;StringAssert.Contains(output,"SPATIAL_LIVE_OK");Console.WriteLine(output);
            Assert.AreEqual(0,nativeCapture,"Primary route called native DualSense capture.");
            Assert.IsTrue(feed.Counts.Received>10,"No live game event feed.");
            Assert.AreEqual(0L,feed.Counts.Rejected);Assert.AreEqual(0L,feed.Counts.Dropped);
            Assert.AreEqual(1,leases);
            Assert.IsTrue(SpinWait.SpinUntil(()=>Volatile.Read(ref releases)==1,TimeSpan.FromSeconds(5)));
        }finally{
            if(!client.HasExited)client.Kill();if(game!=null&&!game.HasExited)game.Kill(true);game?.Dispose();
            deadline.Cancel();try{await follow;}catch(OperationCanceledException){};temp.Delete(true);
        }
    }

    [TestMethod]
    public async Task PrimaryLocalFallbackDoesNotTerminateAuthorizedClock()
    {
        using var stop=new CancellationTokenSource();
        var unavailable=WasapiTestSignal.RunSpatialFallback(null,true,stop.Token);
        var fault=WasapiTestSignal.RunSpatialFallback(_=>Task.FromException(new IOException("capture disconnected")),true,stop.Token);
        var ended=WasapiTestSignal.RunSpatialFallback(_=>Task.CompletedTask,true,stop.Token);
        await Task.Delay(25);
        Assert.IsFalse(unavailable.IsCompleted);Assert.IsFalse(fault.IsCompleted);Assert.IsFalse(ended.IsCompleted);
        await Assert.ThrowsExceptionAsync<InvalidOperationException>(()=>WasapiTestSignal.RunSpatialFallback(null,false,stop.Token));
        await Assert.ThrowsExceptionAsync<IOException>(()=>WasapiTestSignal.RunSpatialFallback(_=>Task.FromException(new IOException()),false,stop.Token));
        await WasapiTestSignal.RunSpatialFallback(_=>Task.CompletedTask,false,stop.Token);
        stop.Cancel();
        foreach(var task in new[]{unavailable,fault,ended})
            try{await task;Assert.Fail("Capture wait ignored cancellation.");}catch(OperationCanceledException){}
    }

    [TestMethod]
    public void CaptureRouteSelectionDoesNotRequirePhysicalEndpointForAnotherProcess()
    {
        int pid=Environment.ProcessId==4242?4243:4242;
        var virtualEndpoint=new HapticBridge.Core.Models.AudioEndpointModel{
            Id="controller",IsActive=true,EndpointType=HapticBridge.Core.Models.AudioEndpointType.VirtualDualSense};
        var physical=new HapticBridge.Core.Models.AudioEndpointModel{
            Id="speakers",IsActive=true,EndpointType=HapticBridge.Core.Models.AudioEndpointType.PhysicalPlayback};
        WasapiTestSignal.ValidateSpatialCaptureSource(null,"controller",pid);
        WasapiTestSignal.ValidateSpatialCaptureSource(virtualEndpoint,"controller",pid);
        WasapiTestSignal.ValidateSpatialCaptureSource(physical,"controller",null);
        Assert.ThrowsException<InvalidOperationException>(()=>WasapiTestSignal.ValidateSpatialCaptureSource(virtualEndpoint,"controller",null));
        Assert.ThrowsException<InvalidOperationException>(()=>WasapiTestSignal.ValidateSpatialCaptureSource(null,"controller",null));
        Assert.ThrowsException<InvalidOperationException>(()=>WasapiTestSignal.ValidateSpatialCaptureSource(null,"controller",Environment.ProcessId));
    }

    [TestMethod]
    [DataRow("E")]
    [DataRow("E-process")]
    [DataRow("priority")]
    [DataRow("F-PRO")]
    [DataRow("F-ULTRA")]
    [DataRow("F-XL_HID")]
    [DataRow("F-XL_ANDROID")]
    [DataRow("G-PRO")]
    [DataRow("G-ULTRA")]
    [DataRow("G-XL_HID")]
    [DataRow("G-XL_ANDROID")]
    [DataRow("PCM-V2")]
    [DataRow("PCM-PRO")]
    [DataRow("PCM-ULTRA")]
    [DataRow("PCM-XL_HID")]
    [DataRow("PCM-XL_ANDROID")]
    [DataRow("E:left:113")]
    [DataRow("E:left:113:full-width")]
    [DataRow("F-XL_ANDROID:left:237")]
    [DataRow("G-XL_ANDROID:left:587")]
    [DataRow("PCM-XL_ANDROID:left:937")]
    [DataRow("E:silent:0")]
    [DataRow("G-XL_ANDROID:silent:0")]
    public async Task V2SpatialTraversesProductionLiveWirelessAndProvider(string route)
    {
        string? java=Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes=Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if(java is null||classes is null){Assert.Inconclusive("Run Test-WirelessInterop.ps1.");return;}
        string[] parts=route.Split(':');
        string provider=parts[0],side=parts.Length>1?parts[1]:"right";
        double frequency=parts.Length>2?double.Parse(parts[2],System.Globalization.CultureInfo.InvariantCulture):14200;
        bool priority=provider=="priority",processCapture=provider=="E-process";
        var spatial=HapticBridge.Core.Spatial.SpatialProfile.Universal;
        bool fullWidth=parts.Length>3&&parts[3]=="full-width";
        if(fullWidth)spatial=spatial with { Voices=spatial.Voices.Select(v=>v with {Width=1}).ToArray() };
        // Default sustained voice has intentional Width=.85. Compare that
        // accurate, bounded spread against a full-width control, rather than
        // erroneously requiring zero opposite-grip output from every profile.
        string expectedSide=provider=="E"&&side=="left"&&!fullWidth?"left-spread":side;
        // The synthetic producer replaces only WASAPI. Every packet after
        // capture uses the actual renderer, TLS, Java receiver and playback.
        int leases=0,releases=0;
        var evidence=new HapticBridge.Core.Spatial.SessionEvidence("desktop");
        await using var server=new WirelessHapticServer(IPAddress.Loopback,0,
            priority ? Native : (_,stop)=>Task.Delay(Timeout.Infinite,stop))
        {
            SpatialSettings=spatial,SpatialEndpoint=processCapture?null:new(),GamePid=processCapture?12345:null,
            TestListeningCapture=Acoustic,Observations=evidence,
            AcquireControllerSession=_=>{
                Interlocked.Increment(ref leases);
                return Task.FromResult(new WirelessHapticServer.ControllerSession(()=>{
                    Interlocked.Increment(ref releases);return Task.CompletedTask;
                }));
            }
        };
        Assert.IsTrue(server.SpatialCaptureAvailable,"Game/process route must not depend on default playback endpoint.");
        _=server.StartAsync(()=>new(),_=>{},()=>true);
        var start=new ProcessStartInfo(java){RedirectStandardOutput=true,RedirectStandardError=true,UseShellExecute=false};
        foreach(string arg in new[]{"-cp",classes,"dev.hapticbridge.mobile.WirelessInterop","spatial-live",
            server.BoundPort.ToString(),server.Fingerprint,server.PairingToken,processCapture?"E":provider,expectedSide})start.ArgumentList.Add(arg);
        using var client=Process.Start(start)!;
        using var deadline=new CancellationTokenSource(TimeSpan.FromSeconds(18));
        try
        {
            var output=client.StandardOutput.ReadToEndAsync(deadline.Token);
            var errors=client.StandardError.ReadToEndAsync(deadline.Token);
            await client.WaitForExitAsync(deadline.Token);
            Assert.AreEqual(0,client.ExitCode,$"{route}: {await errors} Server: {server.Error}");
            StringAssert.Contains(await output,"SPATIAL_LIVE_OK");
            Console.WriteLine(await output);
            Assert.IsTrue(evidence.Blocks>0,"No production spatial render blocks.");
            Assert.AreEqual(1,Volatile.Read(ref leases));
            Assert.IsTrue(SpinWait.SpinUntil(()=>Volatile.Read(ref releases)==1,TimeSpan.FromSeconds(5)),"Controller lease not released.");
        }
        finally{if(!client.HasExited)client.Kill();}

        async Task Acoustic(HapticPcmHandler submit,CancellationToken stop)
        {
            byte[] bytes=new byte[960];ulong position=0;var timeline=Stopwatch.StartNew();
            while(!stop.IsCancellationRequested)
            {
                for(int i=0;i<240;i++)
                {
                    long n=(long)position+i,p=n%4800;
                    double env=p>=1920?0:Math.Min(1,Math.Min(p/120d,(1920-p)/240d));
                    BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i*4+(side=="left"?0:2)),(short)(.38*32767*env*Math.Sin(Math.Tau*frequency*n/48000)));
                }
                submit(new(48000,WasapiSampleEncoding.Pcm,16),new(240,position,1+position*10000000/48000,WasapiCaptureFlags.None),bytes);
                position+=240;
                // Match the 48 kHz device sample clock rather than accumulating
                // Task.Delay(5) scheduler drift on every synthetic block.
                await Task.Delay(TimeSpan.FromMilliseconds(Math.Max(1,position/48d-timeline.Elapsed.TotalMilliseconds)),stop);
            }
        }
        static async Task Native(HapticPcmHandler submit,CancellationToken stop)
        {
            byte[] bytes=new byte[960];ulong position=0;var clock=Stopwatch.StartNew();
            while(!stop.IsCancellationRequested)
            {
                short marker=clock.ElapsedMilliseconds is >=700 and <1200?(short)1234:(short)0;
                for(int i=0;i<240;i++)BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i*4),marker);
                submit(new(48000,WasapiSampleEncoding.Pcm,16),new(240,position,1+position*10000000/48000,WasapiCaptureFlags.None),bytes);
                position+=240;
                await Task.Delay(TimeSpan.FromMilliseconds(Math.Max(1,position/48d-clock.Elapsed.TotalMilliseconds)),stop);
            }
        }
    }

    [TestMethod]
    public async Task CueRequestedAtConnectionStartIsNotDiscarded()
    {
        var source = new WirelessHapticCueSource();
        source.Play(DualSenseGrip.Left);
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        var first = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        Task run = source.RunAsync((_, _, _) => first.TrySetResult(), stop.Token);
        await first.Task.WaitAsync(stop.Token);
        stop.Cancel();
        try { await run; } catch (OperationCanceledException) { }
    }

    [TestMethod]
    public void WirelessInputDrivesLocalHapticTestsWithoutAnApolloController()
    {
        var state = new WirelessControllerState(true, 0x8120, 8, 128, 128, 128, 128, 0, 128);
        var input = HapticBridge.UI.ViewModels.ControllerSessionViewModel.Map(state);
        Assert.IsNotNull(input);
        Assert.IsTrue(input.Value.Buttons.HasFlag(HapticBridge.Integrations.VIIPER.DualSenseTestButtons.Cross));
        Assert.IsTrue(input.Value.Buttons.HasFlag(HapticBridge.Integrations.VIIPER.DualSenseTestButtons.R3));
        Assert.IsTrue(input.Value.Buttons.HasFlag(HapticBridge.Integrations.VIIPER.DualSenseTestButtons.R2));
        Assert.AreEqual((byte)128, input.Value.RightTrigger);
        Assert.IsNull(HapticBridge.UI.ViewModels.ControllerSessionViewModel.Map(WirelessControllerState.Unavailable));
    }

    [TestMethod]
    public async Task CandidateRouteAuthenticatesWithoutAcquiringOrReplacingTheLiveController()
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null) { Assert.Inconclusive("Run Test-WirelessInterop.ps1."); return; }
        int acquisitions = 0, releases = 0;
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0,
            (_, stop) => Task.Delay(Timeout.Infinite, stop))
        {
            AcquireControllerSession = _ =>
            {
                Interlocked.Increment(ref acquisitions);
                return Task.FromResult(new WirelessHapticServer.ControllerSession(() =>
                {
                    Interlocked.Increment(ref releases);
                    return Task.CompletedTask;
                }));
            }
        };
        _ = server.StartAsync(() => new(), _ => { }, () => true);
        var start = new ProcessStartInfo(java)
        {
            RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false
        };
        foreach (string arg in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                     "route-probe", server.BoundPort.ToString(), server.Fingerprint, server.PairingToken })
            start.ArgumentList.Add(arg);
        using var process = Process.Start(start)!;
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        var output = process.StandardOutput.ReadToEndAsync(timeout.Token);
        var errors = process.StandardError.ReadToEndAsync(timeout.Token);
        await process.WaitForExitAsync(timeout.Token);
        Assert.AreEqual(0, process.ExitCode, await errors);
        StringAssert.Contains(await output, "ROUTE_PROBE_OK");
        Assert.AreEqual(1, Volatile.Read(ref acquisitions), "A probe must never acquire a controller.");
        Assert.IsTrue(SpinWait.SpinUntil(() => Volatile.Read(ref releases) == 1, TimeSpan.FromSeconds(5)));
    }

    [TestMethod]
    public Task VersionThreeAssociationRunsOverThePinnedPairedControllerStream() => VerifyAssociation(false);

    [TestMethod]
    [DataRow(true)]
    [DataRow(false)]
    public async Task CompanionCatalogAndControlCoexistWithPinnedAssociation(bool settings)
    {
        var enabled=CompanionGameControl.IsEnabledForDevice;
        var catalog=CompanionGameControl.GetCatalogForDevice;
        var apply=CompanionGameControl.Apply;
        var accepted=new TaskCompletionSource<CompanionGameControl.Update>(TaskCreationOptions.RunContinuationsAsynchronously);
        try
        {
            int grant=1,commands=0,strength=73,mode=2;
            CompanionGameControl.IsEnabledForDevice=_=>Volatile.Read(ref grant)==1;
            CompanionGameControl.GetCatalogForDevice=_=>[new("steam-42","Fixture","Ready",true,
                Volatile.Read(ref strength),(CompanionGameControl.PlaybackMode)Volatile.Read(ref mode))];
            CompanionGameControl.Apply=command=>
            {
                int n=Interlocked.Increment(ref commands);
                accepted.TrySetResult(command);
                if(settings&&n==1){Volatile.Write(ref strength,45);Volatile.Write(ref mode,1);}
                else Volatile.Write(ref grant,0);
                return true;
            };
            await VerifyAssociation(true,settings);
            Assert.AreEqual(settings?2:1,Volatile.Read(ref commands));
            var update=await accepted.Task.WaitAsync(TimeSpan.FromSeconds(3));
            Assert.AreEqual("steam-42",update.GameId);
            Assert.AreEqual(.45,update.Strength,.00001);
            Assert.IsTrue(update.UniversalSpatial);
            // The Java peer has disconnected and VerifyAssociation disposed
            // the actual pinned TLS server. Restore only the device grant:
            // a new authorization must not revive an already queued command
            // from the terminated transport session.
            Volatile.Write(ref grant,1);
            Assert.IsTrue(CompanionGameControl.IsEnabledForDevice(update.DeviceId));
            Assert.IsTrue(update.SessionLifetime.IsCancellationRequested);
            int delayedSideEffects=0;
            Action dispatchQueued=()=>{if(update.IsAuthorized)Interlocked.Increment(ref delayedSideEffects);};
            dispatchQueued();
            Assert.IsFalse(update.IsAuthorized);
            Assert.AreEqual(0,Volatile.Read(ref delayedSideEffects),"Disconnected TLS session cannot commit queued action after re-grant.");
        }
        finally
        {
            CompanionGameControl.IsEnabledForDevice=enabled;
            CompanionGameControl.GetCatalogForDevice=catalog;
            CompanionGameControl.Apply=apply;
        }
    }

    private static async Task VerifyAssociation(bool gameControl,bool settings=true)
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null) { Assert.Inconclusive("Run Test-WirelessInterop.ps1."); return; }

        const string uuid = "e44d8eab-3192-47d4-bfca-68c150f4f457";
        const string apolloPin = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0,
            (_, stop) => Task.Delay(Timeout.Infinite, stop))
        {
            AcquireControllerSession = _ => Task.FromResult(new WirelessHapticServer.ControllerSession(() => Task.CompletedTask))
        };
        string expected = server.CreateAssociationProof(uuid, apolloPin);
        server.AssociationProvider = (requestedUuid, requestedPin, _) => Task.FromResult(
            string.Equals(requestedUuid, uuid, StringComparison.Ordinal) &&
            string.Equals(requestedPin, apolloPin, StringComparison.Ordinal)
                ? new WirelessAssociationResponse(WirelessAssociationStatus.Success,
                    server.CreateAssociationProof(requestedUuid, requestedPin))
                : new WirelessAssociationResponse(WirelessAssociationStatus.IdentityMismatch));
        _ = server.StartAsync(() => new(), _ => { }, () => true);

        var start = new ProcessStartInfo(java)
        {
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false
        };
        foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                     "association", server.BoundPort.ToString(), server.Fingerprint, server.PairingToken, uuid, apolloPin })
            start.ArgumentList.Add(argument);
        if(gameControl)start.ArgumentList.Add(settings?"catalog":"catalog-v8");
        using var process = Process.Start(start)!;
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        Task<string> outputTask = process.StandardOutput.ReadToEndAsync(timeout.Token);
        Task<string> errorTask = process.StandardError.ReadToEndAsync(timeout.Token);
        await process.WaitForExitAsync(timeout.Token);
        string output = await outputTask;
        string errors = await errorTask;
        Assert.AreEqual(0, process.ExitCode, errors + Environment.NewLine + string.Join(Environment.NewLine, server.SessionDiagnostics()));
        string resultLine = output.Split('\n').FirstOrDefault(line =>
            line.StartsWith("ASSOCIATION ", StringComparison.Ordinal)) ??
            throw new AssertFailedException("Mobile did not report the association proof.");
        string encoded = resultLine.Substring("ASSOCIATION ".Length).Trim();
        Assert.AreEqual(expected, System.Text.Encoding.ASCII.GetString(Convert.FromBase64String(encoded)));
        StringAssert.Contains(string.Join(Environment.NewLine, server.SessionDiagnostics()), "Phone authorized");
        Assert.AreEqual(1, server.SessionDiagnostics().Count(line => line.Contains("Live renderer ready")));
    }

    [TestMethod]
    public async Task VersionTwoCompanionRejectsAutomaticAssociationWithoutBreakingConnection()
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null) { Assert.Inconclusive("Run Test-WirelessInterop.ps1."); return; }

        const string uuid = "e44d8eab-3192-47d4-bfca-68c150f4f457";
        const string apolloPin = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
        int providerCalls = 0;
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0,
            (_, stop) => Task.Delay(Timeout.Infinite, stop))
        {
            AcquireControllerSession = _ => Task.FromResult(new WirelessHapticServer.ControllerSession(() => Task.CompletedTask)),
            AssociationProvider = (_, _, _) =>
            {
                Interlocked.Increment(ref providerCalls);
                return Task.FromResult(new WirelessAssociationResponse(WirelessAssociationStatus.Unsupported));
            }
        };
        _ = server.StartAsync(() => new(), _ => { }, () => true);

        var start = new ProcessStartInfo(java)
        {
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false
        };
        foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                     "legacy-association", server.BoundPort.ToString(), server.Fingerprint,
                     server.PairingToken, uuid, apolloPin })
            start.ArgumentList.Add(argument);
        using var process = Process.Start(start)!;
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
        Task<string> outputTask = process.StandardOutput.ReadToEndAsync(timeout.Token);
        Task<string> errorTask = process.StandardError.ReadToEndAsync(timeout.Token);
        await process.WaitForExitAsync(timeout.Token);
        string output = await outputTask;
        string errors = await errorTask;
        Assert.AreEqual(0, process.ExitCode, errors + Environment.NewLine + string.Join(Environment.NewLine, server.SessionDiagnostics()));
        StringAssert.Contains(output, "LEGACY_ASSOCIATION_UNSUPPORTED");
        Assert.AreEqual(0, Volatile.Read(ref providerCalls), "The v2 client must not send an association request.");
        StringAssert.Contains(string.Join(Environment.NewLine, server.SessionDiagnostics()), "Phone authorized");
    }

    [TestMethod]
    public void ControllerMetadataValidationAndOwnershipTransitions()
    {
        var metadata = WirelessControllerMetadata.Parse([1, 1, 1, 0, 2, 1, 70, 3, 1, 0, 99, 2, 42, 24]);
        Assert.IsFalse(metadata.Attached);
        Assert.IsNull(metadata.Model);
        Assert.AreEqual(70, metadata.Strength);
        Assert.ThrowsExactly<IOException>(() => WirelessControllerMetadata.Parse([1, 1, 1, 2, 2, 1, 70, 3, 1, 0]));
        Assert.ThrowsExactly<IOException>(() => WirelessControllerMetadata.Parse([1, 1, 1, 0, 2, 1, 101, 3, 1, 0]));
        Assert.ThrowsExactly<IOException>(() => WirelessControllerMetadata.Parse([1, 1, 1, 0, 2, 1, 70, 3, 1, 0, 2, 1, 70]));
        var owner = new HapticBridge.UI.ControllerModeOwnership();
        var legacy = owner.TryAcquire(HapticBridge.UI.ControllerMode.NativeDualSense);
        Assert.IsNotNull(legacy);
        Assert.IsNull(owner.TryAcquire(HapticBridge.UI.ControllerMode.NativeDualSense));
        legacy.Dispose();
        using var native = owner.TryAcquire(HapticBridge.UI.ControllerMode.NativeDualSense);
        Assert.IsNotNull(native);
        legacy.Dispose();
        Assert.AreEqual(HapticBridge.UI.ControllerMode.NativeDualSense, owner.Mode);
        Assert.IsNull(owner.TryAcquire(HapticBridge.UI.ControllerMode.NativeDualSense));
    }

    [TestMethod]
    public void SensaReadinessUsesAnIndependentOptionalField()
    {
        var sensa = WirelessControllerMetadata.Parse([1, 1, 1, 3, 2, 1, 100, 3, 1, 0, 15, 1, 3]);
        Assert.IsTrue(sensa.SensaHdSupported);
        Assert.IsTrue(sensa.SensaHdInitialized);
        Assert.IsFalse(sensa.HyperSenseSupported);
        Assert.IsFalse(sensa.HapticsInitialized);
        var hyperSense = WirelessControllerMetadata.Parse([1, 1, 1, 15, 2, 1, 100, 3, 1, 0]);
        Assert.IsTrue(hyperSense.HyperSenseSupported);
        Assert.IsTrue(hyperSense.HapticsInitialized);
        Assert.IsFalse(hyperSense.SensaHdSupported);
        Assert.ThrowsExactly<IOException>(() => WirelessControllerMetadata.Parse(
            [1, 1, 1, 3, 2, 1, 100, 3, 1, 0, 15, 1, 2]));
        Assert.ThrowsExactly<IOException>(() => WirelessControllerMetadata.Parse(
            [1, 1, 1, 0, 2, 1, 100, 3, 1, 0, 15, 1, 1]));
    }

    [TestMethod]
    [DataRow(false)]
    [DataRow(true)]
    public async Task IntegratedControllerFailureIsSentOnlyAfterAuthentication(bool profiling)
    {
        const string reason = "VIIPER backend unavailable (simulated)";
        using var gate = new HapticBridge.Core.Spatial.PlayGate();
        gate.Observe(false);
        Task job = profiling ? gate.Profile(token => Task.Delay(Timeout.Infinite, token)) : Task.CompletedTask;
        int acquisitions = 0;
        int captures = 0;
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, (_, _) =>
        {
            Interlocked.Increment(ref captures);
            return Task.CompletedTask;
        })
        {
            BeforeStreaming = gate.RequireLaunchReady,
            AcquireControllerSession = _ =>
            {
                Interlocked.Increment(ref acquisitions);
                throw new InvalidOperationException(reason);
            }
        };
        _ = server.StartAsync(() => new(), _ => Assert.Fail("Controller input without a lease"), () => true);
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        try
        {
            await CheckAsync(new byte[32], "HBNO");
            Assert.AreEqual(0, Volatile.Read(ref acquisitions));
            if (profiling)
            {
                await CheckAsync(Convert.FromHexString(server.PairingToken), "HBCE",
                    HapticBridge.Core.Spatial.ProfilingInProgressException.WaitMessage);
                Assert.AreEqual(0, Volatile.Read(ref acquisitions));
                Assert.IsFalse(job.IsCompleted, "Phone connection must not cancel adaptive setup.");
                gate.Cancel();
                try { await job; } catch (OperationCanceledException) { }
            }
            await CheckAsync(Convert.FromHexString(server.PairingToken), "HBCE", reason);
            Assert.AreEqual(1, Volatile.Read(ref acquisitions));
            Assert.AreEqual(0, Volatile.Read(ref captures));
        }
        finally
        {
            gate.Cancel();
            try { await job; } catch (OperationCanceledException) { }
        }

        async Task CheckAsync(byte[] token, string expected, string? expectedReason = null)
        {
            using var client = new System.Net.Sockets.TcpClient();
            await client.ConnectAsync(IPAddress.Loopback, server.BoundPort, timeout.Token);
            using var tls = new System.Net.Security.SslStream(client.GetStream(), false, (_, cert, _, _) =>
                cert is not null && Convert.ToHexString(cert.GetCertHash(System.Security.Cryptography.HashAlgorithmName.SHA256))
                    == server.Fingerprint);
            await tls.AuthenticateAsClientAsync(new System.Net.Security.SslClientAuthenticationOptions
            {
                TargetHost = "HapticBridge",
                ApplicationProtocols = [WirelessHapticServer.ControllerProtocol]
            }, timeout.Token);
            await tls.WriteAsync(token, timeout.Token);
            byte[] header = new byte[4];
            await tls.ReadExactlyAsync(header, timeout.Token);
            Assert.AreEqual(expected, System.Text.Encoding.ASCII.GetString(header));
            if (expected != "HBCE") return;
            byte[] length = new byte[2];
            await tls.ReadExactlyAsync(length, timeout.Token);
            byte[] message = new byte[BinaryPrimitives.ReadUInt16BigEndian(length)];
            await tls.ReadExactlyAsync(message, timeout.Token);
            Assert.AreEqual(expectedReason, System.Text.Encoding.UTF8.GetString(message));
        }
    }

    [TestMethod]
    public void OverviewKeepsEndpointPercentilesSeparate()
    {
        var trace = new WirelessLatency();
        trace.Begin(1, true, true);
        for (int i = 1; i <= 130; i++)
            trace.Add(1, "Android event to VIIPER completion", i, i * 1_000_000L);
        trace.Add(1, "Haptic sample to USB completion", 1, 5);
        Assert.AreEqual("Stopped", trace.Overview(false).Value);
        trace.Selected = 3;
        Assert.AreEqual("Insufficient samples", trace.Overview(true).Value);
        var reading = trace.Overview(false);
        Assert.AreEqual(66.0, reading.MedianMs);
        Assert.AreEqual(124.0, reading.P95Ms);
        trace.Reset();
        Assert.AreEqual("Waiting for samples", trace.Overview(false).Value);
    }

    [TestMethod]
    public void RetentionProtectsHapticRowsAndResetRejectsOldOrigins()
    {
        var recorder = new WirelessLatency();
        recorder.Begin(11, true, true);
        recorder.Add(11, "Haptic USB transfer", 1, 100);
        for (int id = 1; id <= 1500; id++)
            recorder.Add(11, "Android input queue", id, id <= 1372 ? 20_000_000 : 100);
        string export = recorder.Summary(true);
        StringAssert.Contains(export, "Haptic USB transfer,1,100,");
        StringAssert.Contains(export, "retained 129");
        StringAssert.Contains(export, "n=1500");
        StringAssert.Contains(export, "max 0.00/20.00");
        Assert.IsFalse(export.Contains("Android input queue,1372,"));
        var before = WirelessLatency.Now;
        recorder.Reset();
        recorder.Add(11, "Android input queue", 1501, 100, origin: before - 1);
        string afterReset = recorder.Summary(true);
        Assert.IsFalse(afterReset.Contains("Android input queue,1501,", StringComparison.Ordinal));
        StringAssert.Contains(afterReset, "Stage rows collected 0 · retained 0");
    }

    [TestMethod]
    public void WindowsResetRequiresCausalPeerBarrierAndKeepsFirstCutoff()
    {
        var recorder = new WirelessLatency();
        recorder.Begin(11, true, true);
        recorder.Reset();
        long reset = recorder.ResetAt;
        recorder.LatestSync = new(reset - 1, 10, 10, reset + 1, default);
        recorder.Add(11, "Input queue", 1, 100, androidOrigin: 999);
        recorder.LatestSync = new(reset + 1, 20, 20, reset + 10, default);
        recorder.Add(11, "Input queue", 2, 100, androidOrigin: 19);
        recorder.Add(11, "Input queue", 3, 100, androidOrigin: 20);
        recorder.LatestSync = new(reset + 50, 70, 70, reset + 100, default);
        recorder.Add(11, "Input queue", 4, 100, androidOrigin: 25);
        string export = recorder.Summary(true);
        Assert.IsFalse(export.Contains("Input queue,1,"));
        Assert.IsFalse(export.Contains("Input queue,2,"));
        StringAssert.Contains(export, "Input queue,3,");
        StringAssert.Contains(export, "Input queue,4,");
    }

    [TestMethod]
    public void LatencyClockBoundsCoverAsymmetryAndExpireWithDrift()
    {
        const long offset = 30_000_000;
        var bounds = default(WirelessClock).Choose(1, 100_000_000, 101_000_000 + offset,
            104_000_000 + offset, 109_000_000);
        Assert.AreEqual((1_000_000L, 1_000_000L), WirelessLatency.NonnegativeEstimate(-1_000_000, 3_000_000));
        Assert.AreEqual((2_000_000L, 2_000_000L), WirelessLatency.NonnegativeEstimate(1_000_000, 3_000_000));
        Assert.AreEqual(1L, bounds.Session);
        Assert.AreEqual(28_000_000L, bounds.Midpoint);
        Assert.AreEqual(3_000_000L, bounds.HalfWidth);
        Assert.IsTrue(Math.Abs(bounds.Midpoint - offset) < bounds.At(109_000_000)!.Value.Error);
        Assert.AreEqual(3_500_100L, bounds.At(1_109_000_000)!.Value.Error);
        Assert.IsNull(bounds.At(61_109_000_000));
    }

    [TestMethod]
    [DataRow(false)]
    [DataRow(true)]
    public async Task ProductionLatencyTrailersCorrelateJavaUsbReceiptsAndControllerReports(bool input)
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null) { Assert.Inconclusive("Run Test-WirelessInterop.ps1."); return; }
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, async (submit, stop) =>
        {
            byte[] pcm = new byte[960];
            for (int i = 0; i < 240; i++)
                BinaryPrimitives.WriteInt16LittleEndian(pcm.AsSpan(i * 4), (short)(4000 * Math.Sin(i * Math.PI / 30)));
            for (ulong index = 0; !stop.IsCancellationRequested; index += 240)
            {
                ulong source = (ulong)(WirelessLatency.Now / 100 - 50000);
                submit(new(48000, WasapiSampleEncoding.Pcm, 16), new(240, index, source, WasapiCaptureFlags.None), pcm);
                await Task.Delay(5, stop);
            }
        });
        server.Latency.Selected = input ? 3 : 2;
        _ = server.StartAsync(() => new(), input ? state =>
        {
            if (state.Timing is not { } sample) return;
            sample.Queued = sample.Dequeued = WirelessLatency.Now;
            long begin = WirelessLatency.Now;
            sample.Complete(begin, begin + 1_000_000);
        } : null, input ? () => true : null);
        var info = new ProcessStartInfo(java) { RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                    input ? "latency-input" : "latency", server.BoundPort.ToString(), server.Fingerprint, server.PairingToken })
            info.ArgumentList.Add(argument);
        using var process = Process.Start(info)!;
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        try
        {
            Task<string> errors = process.StandardError.ReadToEndAsync(timeout.Token);
            if (input)
            {
                string? marker = await process.StandardOutput.ReadLineAsync(timeout.Token);
                Assert.AreEqual("MOBILE RESET", marker);
                // Reset both live endpoints. Windows sends a fresh challenge and Android
                // must accept current haptics again within the same connection.
                server.Latency.Reset();
            }
            Task<string> output = process.StandardOutput.ReadToEndAsync(timeout.Token);
            await process.WaitForExitAsync(timeout.Token);
            Assert.AreEqual(0, process.ExitCode, (await errors) + string.Join(Environment.NewLine, server.SessionDiagnostics()));
            StringAssert.Contains(await output, "LATENCY OK");
            string export = server.Latency.Summary(true);
            StringAssert.Contains(export, "USB transfer,");
            StringAssert.Contains(export, "TCP/TLS delivery,");
            if (input)
            {
                StringAssert.Contains(export, "Android event to callback,");
                StringAssert.Contains(export, "Android event to VIIPER completion,");
                StringAssert.Contains(export, "VIIPER stream submission");
                Assert.IsTrue(export.Split('\n').Any(line => line.StartsWith("VIIPER stream submission,") && line.Contains(",1000000,0,")));
            }
        }
        finally { if (!process.HasExited) process.Kill(); }
    }

    [TestMethod]
    public async Task HundredAuthenticatedSessionsRecoverFromFailedControllerStartupAndReleaseBeforeReuse()
    {
        string? java = Environment.GetEnvironmentVariable("HB_INTEROP_JAVA");
        string? classes = Environment.GetEnvironmentVariable("HB_INTEROP_CLASSES");
        if (java is null || classes is null)
        {
            Assert.Inconclusive("Set the Java fixture paths and run with local loopback access.");
            return;
        }
        const int cycles = 100;
        int reservations = 0, captures = 0, released = 0, acquired = 0, reports = 0, port = 0;
        using var windows = Process.GetCurrentProcess();
        var samples = new List<string> { "phase,handles,threads,leases,captures,established" };
        var failed = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
        await using var server = new WirelessHapticServer(IPAddress.Loopback, 0, async (_, stop) =>
        {
            Interlocked.Increment(ref captures);
            try { await Task.Delay(Timeout.Infinite, stop); }
            finally { Interlocked.Decrement(ref captures); }
        })
        {
            AcquireControllerSession = _ =>
            {
                Assert.AreEqual(1, Interlocked.Increment(ref reservations));
                int session = Interlocked.Increment(ref acquired);
                Volatile.Write(ref reports, 0);
                return Task.FromResult(new WirelessHapticServer.ControllerSession(async () =>
                {
                    Assert.AreEqual(0, Volatile.Read(ref captures));
                    await Task.Yield();
                    Assert.AreEqual(0, Interlocked.Decrement(ref reservations));
                    if (session is 2 or 21 or cycles + 1) Sample($"release-{session - 1}");
                    Interlocked.Increment(ref released);
                }, session == 1 ? failed.Task : null));
            }
        };
        _ = server.StartAsync(() => new(), _ =>
        {
            if (Interlocked.Increment(ref reports) == 1 && (Volatile.Read(ref acquired) is 2 or 21 or cycles + 1))
                Sample($"input-{Volatile.Read(ref acquired) - 1}");
        }, () => Volatile.Read(ref reports) != 0);
        port = server.BoundPort;
        Sample("listener");
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(75));
        using (var client = new System.Net.Sockets.TcpClient())
        {
            await client.ConnectAsync(IPAddress.Loopback, server.BoundPort, stop.Token);
            using var tls = new System.Net.Security.SslStream(client.GetStream(), false, (_, cert, _, _) =>
                cert is not null && Convert.ToHexString(cert.GetCertHash(System.Security.Cryptography.HashAlgorithmName.SHA256))
                    == server.Fingerprint);
            await tls.AuthenticateAsClientAsync("HapticBridge").WaitAsync(stop.Token);
            await tls.WriteAsync(Convert.FromHexString(server.PairingToken), stop.Token);
            byte[] marker = new byte[4];
            await tls.ReadExactlyAsync(marker, stop.Token);
            Assert.IsTrue(marker.AsSpan().SequenceEqual("HB05"u8));
            failed.SetResult("Simulated virtual DualSense initialization failure");
            while (Volatile.Read(ref released) == 0 ||
                   !server.SessionDiagnostics().Any(line => line.Contains("Simulated virtual DualSense initialization failure")))
                await Task.Delay(5, stop.Token);
            Assert.AreEqual(0, Volatile.Read(ref reservations));
        }

        var info = new ProcessStartInfo(java) { RedirectStandardOutput = true, UseShellExecute = false };
        foreach (string argument in new[] { "-cp", classes, "dev.hapticbridge.mobile.WirelessInterop",
                     "cycles", server.BoundPort.ToString(), server.Fingerprint, server.PairingToken, cycles.ToString() })
            info.ArgumentList.Add(argument);
        using var process = Process.Start(info)!;
        try
        {
            Assert.AreEqual($"CYCLES {cycles}", await process.StandardOutput.ReadLineAsync(stop.Token));
            await process.WaitForExitAsync(stop.Token);
            Assert.AreEqual(0, process.ExitCode);
            while (Volatile.Read(ref released) < cycles + 1) await Task.Delay(5, stop.Token);
            Assert.AreEqual(cycles + 1, Volatile.Read(ref acquired));
            Assert.AreEqual(0, Volatile.Read(ref reservations));
            Assert.AreEqual(0, Volatile.Read(ref captures));
            Assert.IsFalse(server.IsPaired);
            Assert.IsTrue(server.SessionDiagnostics().Length <= 128);
            var settle = Stopwatch.StartNew();
            while (Established() != 0) await Task.Delay(10, stop.Token);
            await Task.Delay(TimeSpan.FromSeconds(1), stop.Token);
            Sample("settled");
            Console.WriteLine($"Socket cleanup observed after {settle.ElapsedMilliseconds} ms including settle window.");
            if (Environment.GetEnvironmentVariable("HB_INTEROP_RESOURCE_CSV") is { } output)
                File.WriteAllLines(output, samples);
        }
        finally { if (!process.HasExited) process.Kill(); }

        int Established() => System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties()
            .GetActiveTcpConnections().Count(row => row.LocalEndPoint.Port == port &&
                row.State == System.Net.NetworkInformation.TcpState.Established);

        void Sample(string phase)
        {
            windows.Refresh();
            samples.Add($"{phase},{windows.HandleCount},{windows.Threads.Count},{reservations},{captures},{Established()}");
        }
    }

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
                return Task.FromResult(new WirelessHapticServer.ControllerSession(() =>
                {
                    Interlocked.Decrement(ref reserved);
                    released.TrySetResult();
                    return Task.CompletedTask;
                }));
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
        var fourthCapture = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var server = new WirelessHapticServer(IPAddress.Loopback, 0, async (send, stop) =>
        {
            int capture = Interlocked.Increment(ref captures);
            if (capture == 2) return;
            if (capture == 4) fourthCapture.TrySetResult();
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
            await fourthCapture.Task.WaitAsync(timeout.Token);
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

            int lease = 0;
            int released = 0;
            server = new WirelessHapticServer(IPAddress.Loopback, 0, (send, stop) => Tone(send, stop, false))
            {
                TestListeningCapture = (send, stop) => Tone(send, stop, true),
                AcquireControllerSession = _ =>
                {
                    Assert.AreEqual(1, Interlocked.Increment(ref lease));
                    return Task.FromResult(new WirelessHapticServer.ControllerSession(() =>
                    {
                        Assert.AreEqual(0, Interlocked.Decrement(ref lease));
                        Interlocked.Increment(ref released);
                        return Task.CompletedTask;
                    }));
                }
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
            using (var settle = new CancellationTokenSource(TimeSpan.FromSeconds(2)))
                while (Volatile.Read(ref released) != 1) await Task.Delay(5, settle.Token);
            states.Clear();
            Task exclusive = Run("exclusive", server.Fingerprint, server.PairingToken, "DUPLEX PCM");
            using (var observe = new CancellationTokenSource(TimeSpan.FromSeconds(5)))
            {
                while (server.ControllerMetadata is not { Model: "Pad" } && !exclusive.IsCompleted)
                    await Task.Delay(2, observe.Token);
                Assert.IsTrue(server.ControllerMetadata is
                {
                    Manufacturer: "Test", Model: "Pad", VendorId: 0x1532, ProductId: 0x0717, Connection: "USB",
                    InputReady: true, HyperSenseSupported: true, HapticsInitialized: true, Strength: 75,
                    Artemis: ArtemisSessionStage.Streaming
                });
                while (server.ControllerMetadata is not { Attached: false, Strength: 75 } && !exclusive.IsCompleted)
                    await Task.Delay(2, observe.Token);
                Assert.IsTrue(server.ControllerMetadata is { Attached: false, InputReady: false, Model: null });
            }
            await exclusive;
            using (var settle = new CancellationTokenSource(TimeSpan.FromSeconds(2)))
                while (Volatile.Read(ref released) != 2) await Task.Delay(5, settle.Token);
            Assert.AreEqual(0, Volatile.Read(ref lease));
            Assert.IsNull(server.ControllerMetadata);
            Assert.AreEqual(1, states.Count(state => state.Buttons == 0x8120),
                "A Kishi press must reach one controller sink exactly once.");
            Assert.AreEqual(WirelessControllerState.Unavailable, states.Last());

            await server.DisposeAsync();
            var evidence = new HapticBridge.Core.Spatial.SessionEvidence("desktop");
            server = new WirelessHapticServer(IPAddress.Loopback, 0, (_, stop) => Task.Delay(-1, stop))
            {
                SpatialEndpoint = new(),
                SpatialSettings = new(1, .35, [
                    new(HapticBridge.Core.Spatial.Texture.Impact, 1, 1, 125),
                    new(HapticBridge.Core.Spatial.Texture.Sustained, .35, 1, 68)]),
                Observations = evidence,
                TestListeningCapture = (send, stop) => Tone(send, stop, false, 120),
                AcquireControllerSession = _ => Task.FromResult(
                    new WirelessHapticServer.ControllerSession(() => Task.CompletedTask))
            };
            _ = server.StartAsync(() => new(), states.Enqueue, () => true);
            port = server.BoundPort;
            await Run("duplex", server.Fingerprint, server.PairingToken, "DUPLEX PCM");
            await server.DisposeAsync();
            Assert.IsTrue(evidence.Blocks > 0, "Expected synthesized left-only wireless frames.");

            static async Task Tone(HapticPcmHandler send, CancellationToken stop, bool audio, int halfPeriod = 30)
            {
                byte[] bytes = new byte[960];
                for (int i = 0; i < 240; i++)
                {
                    BinaryPrimitives.WriteInt16LittleEndian(bytes.AsSpan(i * 4), audio ? (short)1111 :
                        (short)(14000 * Math.Sin(i * Math.PI / halfPeriod)));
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
                var authenticated = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
                void OnAuthenticated() => authenticated.TrySetResult();
                server.Authenticated += OnAuthenticated;
                using var process = Start(mode, pin, secret);
                using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(12));
                try
                {
                    var result = process.StandardOutput.ReadToEndAsync(deadline.Token);
                    var errors = process.StandardError.ReadToEndAsync(deadline.Token);
                    if (sendCue is not null)
                    {
                        await Task.WhenAny(authenticated.Task, process.WaitForExitAsync(deadline.Token)).WaitAsync(deadline.Token);
                        if (process.HasExited) Assert.Fail(await errors);
                        await authenticated.Task.WaitAsync(deadline.Token);
                        Assert.IsTrue(server.IsPaired);
                        sendCue();
                    }
                    await process.WaitForExitAsync(deadline.Token);
                    Assert.AreEqual(0, process.ExitCode, $"{mode}: {await errors}\nServer: {server.Error}");
                    StringAssert.Contains(await result, expected);
                }
                finally
                {
                    server.Authenticated -= OnAuthenticated;
                    if (!process.HasExited) process.Kill();
                }
            }
        }
        finally
        {
            if (server.Status != "Stopped") await server.DisposeAsync();
        }
    }
}
