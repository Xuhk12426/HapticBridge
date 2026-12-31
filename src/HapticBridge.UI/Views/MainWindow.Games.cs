using HapticBridge.UI.Themes;
using Avalonia.Platform.Storage;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using HapticBridge.Core.Spatial;
using HapticBridge.Audio.Services;
using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Models;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private static readonly string SpatialRoot = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "HapticBridge", "SpatialPrototype");
    private readonly ProfileStore profiles = new(SpatialRoot);
    private readonly Catalog catalog = new(SpatialRoot);
    private readonly PlayGate playGate = new();
    private readonly CancellationTokenSource gamesStop = new();
    private readonly SemaphoreSlim switchLock = new(1);
    private readonly List<Game> library = [Game.Desktop];

    private string? activeId,activeBuild;
    private int? activePid;
    private CancellationTokenSource? spatialStop;
    private ControllerModeOwnership.Lease? localOwner;
    private int? detectedPid;
    private int activeGameCount;
    private Game? detectedGame;
    private Task? localOutput, followLog;
    private readonly SpatialPlaybackTelemetry localTelemetry=new();
    private string CurrentProcessingStatus()
    {
        if(localOutput is not {IsCompleted:false})return WirelessPanel.CurrentProcessingStatus();
        long now=Environment.TickCount64;
        var feed=WirelessPanel.DigFeed as AuthorizedEventFeed;
        return PlaybackPathPresentation.Describe(true,localTelemetry.NativeOwned,false,localTelemetry.RecentPath(now),
            feed!=null,feed?.EffectsAlive(now)==true,localTelemetry.StereoRecent(now),true,false,feed?.Policy==EngineFeedPolicy.PartialIsolated,feed?.Policy==EngineFeedPolicy.ObserveOnly);
    }
    // Bind launch authorization to the actual directly launched process and
    // the exact selected adapter/profile scope. A renderer restart is not a
    // new game session and cannot manufacture or widen that authorization.
    internal sealed record FreshFeedBinding(string GameId,string Build,string Path,EventAdapter Adapter,
        string? RuntimeFingerprint,int? Pid,EngineFeedPolicy Policy)
    {
        internal bool Matches(FreshFeedBinding requested,bool followerAlive)
            => followerAlive && Pid is >0 && this==requested;
    }
    private sealed record PreparedExporter(FreshFeedBinding Binding,
        AuthorizedEventFeed Feed,CancellationTokenSource Stop,Task Follow);
    private PreparedExporter? preparedExporter,activeFreshExporter;
    internal static string? AutomaticLogForSave(string? formLog,bool automatic,bool previousAutomatic,
        EventAdapter? selectedAdapter,EventAdapter? previousAdapter,string? persistedLog)
        => automatic?(previousAutomatic&&selectedAdapter==previousAdapter?persistedLog:null):formLog;

    private EngineFeedPolicy RequestedFeedPolicy(Game game,Preference pref,(bool Reusable,RuntimeSourceIdentity? Identity) runtime)
        => !runtime.Reusable?EngineFeedPolicy.CompleteExporter:
            pref.UsePartialEngineOnly&&runtime.Identity!=null&&UnityObserverPackageCatalog.ApprovedInstalled(game)&&runtime.Identity.HasPlayableProfile(game,SelectedProfile(game))?
            EngineFeedPolicy.PartialIsolated:EngineFeedPolicy.ObserveOnly;
    private string libraryStatus = "Library not scanned";
    private readonly HashSet<(string Id,string Build)> invalidatedBuilds = [];
    private long nextBuildCheck;
    private bool libraryReady, libraryRefreshing;
    private Action? refreshGames;
    private Action<Game>? refreshGameCompatibility;
    private sealed record Preference(bool Enabled, bool Local, bool Collect, string? Log, double? Strength, bool LegacySpatial = false, EventAdapter? Adapter = null, bool PreferEffects = false, bool AutoExporter = false, bool UsePcInput = false,int HistoryRetention=64,bool CollectFallbackDiagnostics=false,bool UsePartialEngineOnly=false);
    private static string PrefPath(Game g) => Path.Combine(SpatialRoot, g.Id + ".settings");
    private static Preference Pref(Game g) => Files.Load<Preference>(PrefPath(g)) ?? new(false, false, false, null, null);
    // An unchecked authorized-feed preference chooses universal stereo,
    // not a second concurrent engine+mixed-audio renderer. The historical
    // DigLog route is retained as an explicit legacy integration.
    private static bool UsesEngineRoute(Preference? p)=>p!=null&&RouteProfiles.Select(p.LegacySpatial,p.Log!=null,p.AutoExporter,p.Adapter,p.PreferEffects)==ProfileRoute.Engine;
    private static ProfileRoute SelectedRoute(Game g)=>UsesEngineRoute(Pref(g))?ProfileRoute.Engine:ProfileRoute.MixedStereo;
    private static ProfileStore SelectedStore(Game g)=>RouteProfiles.Store(SpatialRoot,SelectedRoute(g));
    private static RuntimeSourceIdentity? DeclaredUnityForHost(Game g,AuthorizedGameDescriptor? descriptor)
    {
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        return RuntimeSourceIdentity.TryDeclaredUnity(g,descriptor,allowNextLaunchCandidate:true);
#else
        return RuntimeSourceIdentity.TryDeclaredUnity(g,descriptor);
#endif
    }
    private static UnityObserverPackagePin? CandidatePackageForHost(RuntimeDiscovery runtime)
    {
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        return UnityObserverPackageCatalog.FindNextLaunchCandidate(runtime)??UnityObserverPackageCatalog.Find(runtime);
#else
        return UnityObserverPackageCatalog.Find(runtime);
#endif
    }
    private static (bool Reusable,RuntimeSourceIdentity? Identity) SelectedRuntime(Game g,Preference? preference=null)
    {
        var pref=preference??Pref(g);
        if(!pref.AutoExporter||!UsesEngineRoute(pref))return(false,null);
        var descriptor=AuthorizedGameDescriptor.Read(g);
        // Never reopen a stale automatic log as a complete developer feed if
        // its installed descriptor disappeared or no longer matches selection.
        if(descriptor==null||descriptor.Adapter!=pref.Adapter)return(true,null);
        return descriptor.IntegrationKind=="ReusableRuntime"?(true,DeclaredUnityForHost(g,descriptor)):(false,null);
    }
    // Setup and eligibility are conventional checks. This method does not
    // require a model, instantiate a worker, install anything, or classify
    // effects. Call before offering the optional profiling package as well
    // as before the explicitly requested model job.
    internal static Capabilities CheckOptionalProfilingTarget(Game game,ProfileRoute route,
        bool automatic,EventAdapter? adapter,string? log,bool gameLoopback,string output,bool hardwareConnected)
    {
        if(game==Game.Desktop)throw new InvalidOperationException("Select a game first.");
        if(route!=ProfileRoute.Engine)
            throw new InvalidOperationException("AI adaptive profiling requires authorized engine integration. Stereo fallback works without setup.");
        game.RequireCurrentBuild();
        bool hasLog=log!=null&&File.Exists(log);
        var declared=automatic?AuthorizedGameDescriptor.Read(game):null;
        if(automatic&&(declared==null||declared.Adapter!=adapter))
            throw new InvalidDataException("Installed runtime adapter is incompatible. Recheck the exact package before profiling.");
        RuntimeSourceIdentity? runtime=null;
        if(declared is {IntegrationKind:"ReusableRuntime"})
        {
            runtime=DeclaredUnityForHost(game,declared);
            if(runtime==null)throw new InvalidDataException("Installed runtime adapter is incompatible. Recheck the exact package before profiling.");
        }
        var result=new Capabilities(gameLoopback,hasLog&&adapter==null,output,hardwareConnected,
            runtime==null&&(hasLog||declared!=null)?adapter:null,runtime==null?declared:null,runtime);
        if(result.EngineFeed==null&&!result.DigLog)
            throw new InvalidOperationException("AI adaptive profiling requires authorized engine integration. Stereo fallback works without setup.");
        return result;
    }
    private static void SaveSelectedProfile(Game g,SpatialProfile p)
    {
        ProfileRoute route=SelectedRoute(g);
        if(route!=ProfileRoute.Engine)throw new InvalidOperationException("Stereo fallback is universal; no game-specific profile is required.");
        if(p.Route is {} actual&&actual!=route)throw new InvalidDataException("Profile belongs to another acquisition route.");
        var runtime=SelectedRuntime(g);
        if(runtime.Reusable&&runtime.Identity==null||p.RuntimeAdapterFingerprint!=runtime.Identity?.AdapterFingerprint)
            throw new InvalidDataException("Profile belongs to a different runtime adapter or the installed package is incompatible.");
        SelectedStore(g).Save(g.Id,p with {Route=route});
    }
    private static SpatialProfile? SelectedProfile(Game g,bool previous=false)
    {
        if(SelectedRoute(g)!=ProfileRoute.Engine)return null;
        var runtime=SelectedRuntime(g);
        return runtime.Reusable&&runtime.Identity==null?null:RouteProfiles.Load(SpatialRoot,g,ProfileRoute.Engine,previous,runtime.Identity?.AdapterFingerprint);
    }
    private SpatialProfile Compatible(Game g,ProfileRoute? route=null)
    {
        var selected=route??SelectedRoute(g);
        if(selected==ProfileRoute.MixedStereo)return SpatialProfile.Universal;
        var runtime=SelectedRuntime(g);
        if(runtime.Reusable&&runtime.Identity==null)return SpatialProfile.Universal;
        var p=RouteProfiles.Load(SpatialRoot,g,selected,runtimeFingerprint:runtime.Identity?.AdapterFingerprint);
        if(p==null)return SpatialProfile.Universal;
        if((p.GameId!=null&&p.GameId!=g.Id)||(p.Build!=null&&p.Build!=g.Build))
            throw new InvalidDataException("Game build changed. Set up again or restore a compatible profile.");
        return p;
    }
    private async Task RefreshLibrary()
    {
        if (libraryRefreshing) return;
        libraryRefreshing = true;
        libraryStatus = "Scanning…";
        try
        {
            var games = await Task.Run(() => Catalog.Deduplicate(catalog.Manual().Concat(GameLibrary.Steam(
                Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", "") as string ?? ""))
                .Concat(Catalog.Epic(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                    "Epic", "EpicGamesLauncher", "Data", "Manifests")))).OrderBy(g => g.Title).ToList());
            // Complete interrupted metadata commits without starting the model.
            string[] recoveryWarnings = await Task.Run(async () =>
            {
                var warnings = new List<string>();
                foreach (var game in games)
                    try {
                        await Profiler.RecoverPending(SpatialRoot, game);
                        var runtime=SelectedRuntime(game);
                        if(!runtime.Reusable||runtime.Identity!=null)await Profiler.RecoverPending(RouteProfiles.Root(SpatialRoot,ProfileRoute.Engine),game,Path.Combine(SpatialRoot,"cache"),runtime.Identity);
                    }
                    catch (Exception e) when (e is IOException or JsonException or InvalidDataException or UnauthorizedAccessException)
                    { warnings.Add(game.Title); }
                return warnings.ToArray();
            });
            if (gamesStop.IsCancellationRequested) return;
            library.Clear(); library.Add(Game.Desktop);
            foreach (var g in games)
                if (!library.Any(x => x.Id == g.Id || x.Launch != null && x.Launch == g.Launch)) library.Add(g);
            // A new install identity requires explicit authorization again.
            grants = [.. grants.Where(x => library.Any(g => g == x.Game))];
            RefreshCompanionSettings(Game.Desktop);
            invalidatedBuilds.RemoveWhere(key=>!library.Any(g=>g.Id==key.Id && g.Build==key.Build));
            libraryReady = true;
            libraryStatus = recoveryWarnings.Length == 0 ? "Ready" :
                $"Ready · {recoveryWarnings.Length} game profile recovery issue(s) need attention.";
            refreshGames?.Invoke();
        }
        catch (Exception e) { libraryReady = false; libraryStatus = e.Message; }
        finally { libraryRefreshing = false; }
    }

    private async void StartLibrary()
    {
        ConnectCatalog();
        var watch = new ProcessWatch();
        await RefreshLibrary();
        Game? last = null;
        bool initialScan=true;
        while (!gamesStop.IsCancellationRequested)
        {
            try
            {
                var copy = library.ToArray();
                var running = await Task.Run(() => watch.Scan(copy));
                if(gamesStop.IsCancellationRequested) return;
                bool remote = WirelessPanel.RemoteActive;
                activeGameCount = watch.ActiveGameCount;
                if(activeGameCount!=0||remote)
                    await playGate.ObserveAndQuiesce();
                else playGate.Observe(!libraryReady||libraryRefreshing);
                if(gamesStop.IsCancellationRequested)return;
                if (watch.ActiveGameCount > 1) libraryStatus = "Multiple registered games active; using Desktop preferences.";
                else if(watch.AmbiguousSession) libraryStatus="Ambiguous game process trees; using Desktop preferences. Close other instances or register the intended executable.";
                else if (libraryStatus.StartsWith("Multiple registered games", StringComparison.Ordinal)||
                    libraryStatus.StartsWith("Ambiguous game process trees",StringComparison.Ordinal)) libraryStatus = "Ready";
                if (running!=null && activeId==running.Id && Environment.TickCount64>=nextBuildCheck &&
                    !invalidatedBuilds.Contains((running.Id,running.Build)))
                {
                    nextBuildCheck=Environment.TickCount64+30000;
                    try {await Task.Run(running.RequireCurrentBuild);}
                    catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or JsonException)
                    {
                        invalidatedBuilds.Add((running.Id,running.Build));
                        grants=[..grants.Where(x=>x.Game.Id!=running.Id)];
                        await Activate(Game.Desktop);
                        libraryStatus="Game installation changed. Previous profile disabled; close the game, refresh and validate again.";
                    }
                }
                if(localOutput is {IsCompleted:true} && !gamesStop.IsCancellationRequested)
                {
                    await switchLock.WaitAsync();
                    try
                    {
                        if(localOutput is {IsCompleted:true} stopped)
                        {
                            string cause=stopped.Exception?.GetBaseException().Message ?? "Local audio output ended unexpectedly.";
                            await EndSpatial();
                            libraryStatus="Local spatial playback stopped: "+cause;
                        }
                    }
                    finally{switchLock.Release();}
                }
                bool handoffChanged=false;
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
                handoffChanged=await ReconcileRuntimeHandoff(new(running,watch.SelectedPid,watch.ActiveGameCount,watch.AmbiguousSession));
#endif
                if (initialScan || last != running || detectedPid != watch.SelectedPid || handoffChanged)
                {
                    initialScan=false;
                    bool pidChanged=detectedPid!=watch.SelectedPid;
                    detectedPid = watch.SelectedPid; detectedGame = last = running;
                    if (running != null && Pref(running).Enabled && !invalidatedBuilds.Contains((running.Id,running.Build)))
                    {
                        if(activeId!=running.Id||pidChanged||handoffChanged)await Activate(running);
                        nextBuildCheck=Environment.TickCount64+30000;
                    }
                    else if (activeId != "desktop" && (activeId != null || Pref(Game.Desktop).Enabled)) await Activate(Game.Desktop);
                }
            }
            catch (Exception e) { playGate.Observe(true); libraryStatus = e.Message; }
            await Task.Delay(400);
        }
    }
    private async Task EndSpatial(bool keepFreshFeed=false,bool keepHandoff=false)
    {
        spatialStop?.Cancel();
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        bool followsHandoff=nextLaunchSession!=null&&ReferenceEquals(nextLaunchSession.Follow,followLog);
        if(!keepHandoff&&followsHandoff)await CancelRuntimeHandoff();
#endif
        // The ordinary attached reader is scoped to the output. A prearmed
        // fresh reader separately belongs to the launch that authorized it.
        var fresh=activeFreshExporter;
        if(!keepFreshFeed&&fresh!=null)
        {
            activeFreshExporter=null;
            fresh.Stop.Cancel();
        }
        Task? endingFollower=fresh==null?followLog:keepFreshFeed?null:fresh.Follow;
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        if(followsHandoff&&keepHandoff)endingFollower=null;
#endif
        foreach (var task in new[] { localOutput, endingFollower })
        {
            if (task == null) continue;
            try { await task; } catch (OperationCanceledException) { } catch (Exception e) { libraryStatus = e.Message; }
        }
        if(!keepFreshFeed)fresh?.Stop.Dispose();
        localOutput = followLog = null;
        localTelemetry.Reset();
        localOwner?.Dispose(); localOwner = null; WirelessPanel.GamePid = null;
        spatialStop?.Dispose(); spatialStop = null;
        if (WirelessPanel.Samples != null) await WirelessPanel.Samples.DisposeAsync();
        WirelessPanel.Samples = null;
        WirelessPanel.DigFeed = null;
        WirelessPanel.NextSpatial = null;
        WirelessPanel.NextPcInput = false;
        WirelessPanel.ObserveGame = null;
        activeId = activeBuild = null;activePid=null;
    }
    private async Task Activate(Game g,bool skipIfActive=false)
    {
        await switchLock.WaitAsync();
        bool resumeListener=false, changing=false;
        try
        {
            if (gamesStop.IsCancellationRequested||skipIfActive&&activeId==g.Id) return;
            var pref = Pref(g);
            if(invalidatedBuilds.Contains((g.Id,g.Build)))throw new InvalidDataException("Game build no longer compatible. Refresh the library.");
            // Never collect an idle desktop mix on behalf of a game that is not running.
            if (g != Game.Desktop && detectedGame != g) return;
            if (pref.Enabled && pref.Local && WirelessPanel.RemoteActive)
                throw new InvalidOperationException("End wireless play before local output.");
            bool restart = WirelessPanel.NextSpatial != null || pref.Enabled && !pref.Local;
            changing=true;
            if(restart) resumeListener=await WirelessPanel.PauseSpatialListener();
            if(pref.Enabled)await Task.Run(g.RequireCurrentBuild);
            var runtime=SelectedRuntime(g,pref);
            // A stale/unknown adapter must not activate a profile or enable
            // a feed. Continue universal stereo instead.
            bool engineRoute=UsesEngineRoute(pref)&&(!runtime.Reusable||runtime.Identity!=null);
            FreshFeedBinding? requested=pref.Enabled&&engineRoute&&pref.Log!=null&&pref.Adapter is {} adapter&&detectedPid is >0
                &&(g==Game.Desktop||detectedGame==g)
                ?new(g.Id,g.Build,pref.Log,adapter,runtime.Identity?.AdapterFingerprint,detectedPid,RequestedFeedPolicy(g,pref,runtime)):null;
            bool keepFresh=requested!=null&&activeFreshExporter is {} active&&active.Binding.Matches(requested,!active.Follow.IsCompleted&&!active.Stop.IsCancellationRequested);
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
            var handoff=MatchedRuntimeHandoff(g);
            bool experimentalInstalled=runtime.Identity!=null&&UnityObserverPackageCatalog.ApprovedNextLaunchInstalled(g);
            if(experimentalInstalled){requested=null;keepFresh=false;}
            await EndSpatial(keepFresh,handoff!=null);
#else
            await EndSpatial(keepFresh);
#endif
            if (pref.Enabled)
            {
                if(gamesStop.IsCancellationRequested||g!=Game.Desktop&&detectedGame!=g)
                {if(keepFresh)await EndSpatial();return;}
                // Process monitoring can update the selected PID during
                // asynchronous output disposal; never retain an old lease.
                if(requested!=null&&requested.Pid!=detectedPid)
                {
                    if(keepFresh){await EndSpatial();keepFresh=false;}
                    requested=null;
                }
                int? activatingPid=g==Game.Desktop?null:detectedPid;
                if (detectedGame == g && OperatingSystem.IsWindowsVersionAtLeast(10, 0, 20348))
                    WirelessPanel.GamePid = activatingPid;
                var p = pref.LegacySpatial ? SpatialProfile.Default : Compatible(g,engineRoute?ProfileRoute.Engine:ProfileRoute.MixedStereo);
                if (engineRoute&&pref.Adapter != null && (pref.Log != null
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
                    ||handoff!=null
#endif
                    ))
                {
                    p = p.WithAuthorizedEventDefaults();
                    if(p.Graph is { } graph)p=p with {Graph=graph with {PreferAuthorizedEffects=true,StereoFallback=true}};
                }
                p = p with { Strength = pref.Strength ?? Pref(Game.Desktop).Strength ?? p.Strength };
                p.Validate();
                spatialStop = CancellationTokenSource.CreateLinkedTokenSource(gamesStop.Token);
                if(!keepFresh&&requested!=null&&preparedExporter is {} ready&&ready.Binding.Matches(requested,!ready.Follow.IsCompleted&&!ready.Stop.IsCancellationRequested))
                {
                    // Transfer the prearmed reader, not its independent launch
                    // cancellation lifetime, to the active session.
                    preparedExporter=null;activeFreshExporter=ready;
                }
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
                if(handoff!=null&&MatchedRuntimeHandoff(g)==handoff)
                {WirelessPanel.DigFeed=handoff.Feed;followLog=handoff.Follow;}
                else
#endif
                if(activeFreshExporter is {} session)
                {
                    WirelessPanel.DigFeed=session.Feed;followLog=session.Follow;
                }
                else if(engineRoute&&pref.Log!=null
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
                    &&!experimentalInstalled
#endif
                    )
                {
                    LiveEventFeed feed = pref.Adapter is { } logAdapter ?
                        new AuthorizedEventFeed(logAdapter,runtime.Reusable||AuthorizedGameDescriptor.Read(g) is {IntegrationKind:"ReusableRuntime"}?
                            EngineFeedPolicy.ObserveOnly:EngineFeedPolicy.CompleteExporter) : new LiveDig();
                    WirelessPanel.DigFeed = feed;
                    followLog = feed.Follow(pref.Log, spatialStop.Token);
                }
                if(requested?.Policy==EngineFeedPolicy.PartialIsolated&&activeFreshExporter==null)
                    libraryStatus="Partial game effects require a fresh authorized launch; stereo V2 remains active.";
                if (!pref.LegacySpatial && ObservationConsent.Select(engineRoute,pref.Collect,pref.CollectFallbackDiagnostics) is { } observationRoute)
                {
                    WirelessPanel.Samples = new Observations(Path.Combine(SpatialRoot, "cache"), g,effectHistoryRetention:pref.HistoryRetention,captureRoute:observationRoute,runtime:engineRoute?runtime.Identity:null);
                    WirelessPanel.ObserveGame = g.Id;
                }
                if (pref.Local)
                {
                    if (WirelessPanel.RemoteActive) throw new InvalidOperationException("End wireless play before local output.");
                    var audio = new WindowsAudioEndpointService();
                    var endpoint = audio.GetAllRenderEndpoints().Single(x => x.IsActive && x.EndpointType == AudioEndpointType.VirtualDualSense);
                    var source = WirelessPanel.GamePid is int ? null : audio.GetDefaultPlaybackEndpoint();
                    localOwner = WirelessPanel.Ownership?.TryAcquire(p.Graph?.PreferAuthorizedEffects==true&&WirelessPanel.DigFeed is AuthorizedEventFeed?
                        ControllerMode.PrimaryGameEffects:ControllerMode.NativeDualSense) ?? throw new InvalidOperationException("Controller busy");
                    localOutput = WasapiTestSignal.LocalSpatialAsync(source, endpoint.Id, p, WirelessPanel.DigFeed, WirelessPanel.Samples, spatialStop.Token, WirelessPanel.GamePid,localTelemetry);
                    if (localOutput.IsFaulted) await localOutput;
                }
                else { WirelessPanel.NextSpatial = p; WirelessPanel.NextPcInput = engineRoute&&pref.Adapter!=null&&pref.UsePcInput; }
                activeId = g.Id;activeBuild=g.Build;activePid=activatingPid;
            }
        }
        catch
        {
            // A partial activation must never leave a disposed observation
            // store or stale renderer attached to a running listener.
            if(changing)
            {
                if(WirelessPanel.NextSpatial != null && !resumeListener)
                    resumeListener=await WirelessPanel.PauseSpatialListener();
                await EndSpatial();
            }
            throw;
        }
        finally
        {
            if(!gamesStop.IsCancellationRequested) WirelessPanel.ResumeSpatialListener(resumeListener);
            switchLock.Release();
        }
    }
    private async Task Launch(Game game, Func<bool>? authorization=null)
    {
        void RequireAuthorization()
        {
            if(authorization?.Invoke()==false)throw new OperationCanceledException("Companion game access ended.");
        }
        RequireAuthorization();
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        await CancelRuntimeHandoff();
#endif
        if (game.Launch == null) throw new InvalidOperationException("Desktop needs no launch");
        if (libraryRefreshing || !libraryReady) throw new InvalidOperationException("Refresh the game library first.");
        await playGate.RequireLaunchReady();
        bool manual = game.Id.StartsWith("local-");
        await Task.Run(game.RequireCurrentBuild);
        RequireAuthorization();
        var pref=Pref(game);
        if(detectedGame==game)
        {
            if(pref.Enabled&&activeId!=game.Id)await Activate(game);
            throw new InvalidOperationException("This game is already running. Close it before launching another instance.");
        }
        var start=new ProcessStartInfo(game.Launch){UseShellExecute=!manual,WorkingDirectory=manual?game.Folder!:""};
        PreparedExporter? prepared=null;
        var runtime=SelectedRuntime(game,pref);
        if(manual)foreach(string field in new[]{"HB_EVENT_FEED","HB_FMODEX_EVENT_FEED","HB_OPENAL_EVENT_FEED","HB_WWISE_EVENT_FEED","HB_GENERIC_EVENT_FEED","HB_OPENAL_RUNTIME_FEED","HB_FMODEX_RUNTIME_FEED","HB_RUNTIME_FEED_SESSION"})
            start.Environment.Remove(field);
        if(manual && (!runtime.Reusable||runtime.Identity!=null) && pref.Enabled && pref.AutoExporter && UsesEngineRoute(pref)&& AuthorizedGameDescriptor.Read(game) is { } exporter && exporter.Adapter==pref.Adapter && exporter.LogEnvironment is { } variable)
        {
            // New exclusive writer path only in HapticBridge's own workspace.
            // No DLL loading, injection, game patching or arbitrary environment
            // strings from the developer manifest. User enables this exporter.
            string directory=Files.EnsureDirectory(Path.Combine(SpatialRoot,"live-feeds",game.Id));
            string log=Path.Combine(directory,Guid.NewGuid().ToString("N")+".jsonl");
            // Only remove previously selected generated logs for this exact
            // game, when the play gate has confirmed the previous game ended.
            if(activeGameCount==0&&detectedGame==null&&pref.Log is { } previous && Path.GetDirectoryName(previous)==directory &&
                Guid.TryParseExact(Path.GetFileNameWithoutExtension(previous),"N",out _) && Path.GetExtension(previous)==".jsonl")
            {
                try {var f=new FileInfo(previous);if(f.Exists&&f.LinkTarget==null&&!f.Attributes.HasFlag(FileAttributes.ReparsePoint))File.Delete(previous);}
                catch(IOException){}catch(UnauthorizedAccessException){}
            }
            start.Environment[variable]=log;
            Files.Save(PrefPath(game),pref with {Log=log});
            if(activeGameCount==0&&preparedExporter==null)
            {
                // This UUID path did not exist when prepared. Arm the reader
                // before Process.Start so even very early physical effects are
                // observed, unlike attaching after the 400ms process scan.
                var lifetime=CancellationTokenSource.CreateLinkedTokenSource(gamesStop.Token);
                try
                {
                    // A reusable adapter reports partial coverage, never legacy complete ownership.
                    // Only an explicit user opt-in and this exact newly launched session can own output.
                    // While there is no validated physical source mapping, observe with V2
                    // rather than taking ownership of the output with unknown/silent sources.
                    var policy=RequestedFeedPolicy(game,pref,runtime);
                    string? sessionNonce=policy==EngineFeedPolicy.PartialIsolated?Guid.NewGuid().ToString("N"):null;
                    if(sessionNonce!=null)start.Environment["HB_RUNTIME_FEED_SESSION"]=sessionNonce;
                    var feed=runtime.Identity is {} identity?
                        AuthorizedEventFeed.ForRuntime(game,identity,Guid.ParseExact(Path.GetFileNameWithoutExtension(log),"N"),policy,sessionNonce,
                            policy==EngineFeedPolicy.PartialIsolated?SelectedProfile(game):null):
                        new AuthorizedEventFeed(exporter.Adapter,policy,sessionNonce);
                    prepared=new(new(game.Id,game.Build,log,exporter.Adapter,runtime.Identity?.AdapterFingerprint,null,policy),
                        feed,lifetime,feed.FollowNew(log,lifetime.Token));
                    preparedExporter=prepared;
                }
                catch{lifetime.Dispose();throw;}
            }
        }
        try
        {
            // Re-check immediately before a synchronous launcher starts;
            // an old reservation cannot bypass a newly started maintenance.
            await playGate.RequireLaunchReady();
            RequireAuthorization();
            using var process=Process.Start(start);
            if(prepared!=null&&process is {HasExited:false}&&activeGameCount==0)
            {
                // A manual non-shell launch gives the exact PID. The ordinary
                // process watcher independently revalidates and corrects any
                // subsequent child/launcher transition or ambiguous session.
                prepared=prepared with {Binding=prepared.Binding with {Pid=process.Id}};
                preparedExporter=prepared;
                detectedGame=game;detectedPid=process.Id;
                await Activate(game,skipIfActive:true);
            }
        }
        finally
        {
            if(prepared!=null&&ReferenceEquals(preparedExporter,prepared))
            {
                preparedExporter=null;prepared.Stop.Cancel();
                try{await prepared.Follow;}catch(OperationCanceledException){}
                finally{prepared.Stop.Dispose();}
            }
        }
    }

    private static Border Card(params Control[] items)
    {
        var stack = new StackPanel { Spacing = 10 };
        foreach (var item in items) stack.Children.Add(item);
        return new Border { Classes = { "gameCard" }, Child = stack, VerticalAlignment = VerticalAlignment.Top };
    }

    private static TextBlock Heading(string title) => new() { Text = title, Classes = { "section" } };
    private static TextBlock Copy(string text) => new() { Text = text, Classes = { "copy" } };

    private Button GameTile(Game game, string source)
    {
        // Neutral geometric covers are generated locally. Never open game files as UI assets.
        string[] colors = { "#215A69", "#514680", "#924B46", "#245C52", "#3C527E" };
        int index = game.Title.Aggregate(0, (n, c) => (n * 31 + c) % colors.Length);
        var cover = new Grid { Height = 100, ClipToBounds = true };
        var rings = new Canvas { Width = 150, Height = 100, HorizontalAlignment = HorizontalAlignment.Right };
        for (int i = 0; i < 5; i++)
        {
            var ring = new Avalonia.Controls.Shapes.Ellipse { Width = 78 + i * 28, Height = 78 + i * 28,
                Stroke = Brushes.White, StrokeThickness = 2, Opacity = .24 };
            Canvas.SetLeft(ring, 70 - i * 14);
            Canvas.SetTop(ring, 14 - i * 14);
            rings.Children.Add(ring);
        }
        cover.Children.Add(rings);
        cover.Children.Add(new TextBlock { Text = System.Globalization.StringInfo.GetNextTextElement(game.Title).ToUpperInvariant(),
            FontWeight = FontWeight.Bold, FontSize = 42, Foreground = Brushes.White, Margin = new Thickness(18,0),
            VerticalAlignment = VerticalAlignment.Center });
        string availability = game.Build == "" ? "Unavailable" : "Installed";
        string profile;
        try { profile = SelectedProfile(game) == null ? "Default" : UiLocale.Format("Profile v{0}",Compatible(game).Version); }
        catch (Exception) { profile = "Check profile"; }
        var tile = new Button { Margin = new Thickness(0,0,12,14), Padding = new Thickness(0),
            CornerRadius = new CornerRadius(14), HorizontalContentAlignment = HorizontalAlignment.Stretch,
            Content = new StackPanel { Children = {
                new Border { Background = Avalonia.Media.Brush.Parse(colors[index]), CornerRadius = new CornerRadius(13,13,0,0),
                    ClipToBounds = true, Child = cover },
                new StackPanel { Margin = new Thickness(14,12), Spacing = 6, Children = {
                    new TextBlock { Text = game.Title, FontSize = 16, FontWeight = FontWeight.SemiBold,
                        TextWrapping = TextWrapping.Wrap, MaxLines = 2, MinHeight = 40, TextTrimming = TextTrimming.CharacterEllipsis },
                    Copy($"{UiLocale.Text(source)} · {UiLocale.Text(availability)} · {UiLocale.Text(profile)}") } } } } };
        ToolTip.SetTip(tile, game.Title);
        Avalonia.Automation.AutomationProperties.SetName(tile, $"{game.Title}, {source}, {availability}, {profile}");
        return tile;
    }

    private Control CreateGameLibrary()
    {
        var search = new TextBox { Classes = { "gameSearch" }, PlaceholderText = UiLocale.Text("Find a Steam, Epic or local game") };
        Game? selectedGame = null;
        var workspace = new Grid();
        bool split = false;
        var gallery = new StackPanel { Spacing = 14 };
        var tiles = new WrapPanel();
        var filterKeys = new[] { "All games", "Installed", "Unavailable", "Steam", "Epic", "Local" };
        var filter = new ComboBox { ItemsSource = filterKeys.Select(UiLocale.Text).ToArray(), SelectedIndex = 0 };
        Avalonia.Automation.AutomationProperties.SetName(search, "Search game library");
        Avalonia.Automation.AutomationProperties.SetName(filter, "Filter games");
        var next = new Button { Content = UiLocale.Text("Next") };
        var previous = new Button { Content = UiLocale.Text("Previous") };
        // Outside DashboardScroll: return to the gallery even when advanced
        // settings are expanded and the scroll position is far down the detail.
        var back = LibraryBackButton;
        back.Content = UiLocale.Text("‹  All games");
        var desktop = new Button { Content = UiLocale.Text("Desktop settings") };
        var desktopLab = new Button { Content = UiLocale.Text("Spatial Lab") };
        var wireless = new Button { Content = UiLocale.Text("Pair & manage") };
        var toggle = new Button { Classes = { "primary" } };
        var readiness = Copy("");
        var runtimeSummary=Copy("");
        var selectedOutput=Copy("");
        wireless.Click += (_, _) => ((ViewModels.DashboardViewModel)DataContext!).ShowWirelessCommand.Execute(null);
        int page = 0;
        Vector galleryOffset = default;
        const int pageSize = 12;
        TextBlock Label(string text = "") => new() { Text = text, TextWrapping = TextWrapping.Wrap };
        var title = Heading(""); title.FontSize = 22;
        var profileInfo = Copy("");
        var detail = new StackPanel { Spacing = 12 };
        var tools = new WrapPanel();
        var packageStatus = Label();
        var packageActions = new WrapPanel();
        var removal = new WrapPanel();
        var jobs = new WrapPanel();
        var apply = new WrapPanel();
        var privacy = new WrapPanel();
        var access = new WrapPanel();
        var feeds = new WrapPanel();
        var backups = new WrapPanel();
        var management = new WrapPanel();
        var progress = new ProgressBar { Height = 5, IsVisible = false };
        var scan = Copy("");
        var loading = new ProgressBar { Height = 4, IsVisible = false };
        var setup = new Expander { Header = UiLocale.Text("Optional AI profiling"), HorizontalAlignment = HorizontalAlignment.Stretch };
        Expander? profilesSection=null,phoneSection=null;
        Button? configureExporter=null,installRuntime=null,removeRuntime=null;
        UnityObserverPackagePin? selectedRuntimePin=null;
        UnityObserverInstallState selectedRuntimeState=UnityObserverInstallState.Absent;
        AuthorizedGameDescriptor? selectedExporter=null;
        var searchStatus = Label();
        var status = Label(); var runtime = Label(); var capabilityLabel=Label();
        var featureRows = new StackPanel { Spacing = 2 };
        var featureSummary = Copy("");
        var neuralStatus = Copy(UiLocale.Text("AI audio separation · Deferred (unavailable); standard V2 fallback"));
        var featureLabels = new List<(TextBlock Symbol, TextBlock Label, TextBlock Value, Grid Row)>();
        foreach (var row in GameFeatureCompatibility.Describe(new(false,false,false,false,false,false,false,false,
                     false,false,false,0,false)))
        {
            var symbol=new TextBlock { Text=row.Symbol, FontSize=16, FontWeight=FontWeight.SemiBold,
                VerticalAlignment=VerticalAlignment.Center };
            var label=Label(UiLocale.Text(row.Feature)); label.FontWeight=FontWeight.Medium; label.VerticalAlignment=VerticalAlignment.Center;
            var value=new TextBlock { Text=UiLocale.Text(row.Status), FontSize=13, TextWrapping=TextWrapping.Wrap, VerticalAlignment=VerticalAlignment.Center, TextAlignment=TextAlignment.Right };
            var line=new Grid { ColumnDefinitions=new ColumnDefinitions("22,*,Auto"), ColumnSpacing=8,
                MinHeight=32 };
            Grid.SetColumn(label,1); Grid.SetColumn(value,2);
            line.Children.Add(symbol); line.Children.Add(label); line.Children.Add(value);
            featureLabels.Add((symbol,label,value,line));
            featureRows.Children.Add(line);
        }
        Preference? compatibilityPref=null;
        bool compatibleProfile=false, savedProfile=false, profilerPresent=false;
        string? compatibilityGameId=null,compatibilityBuild=null;
        RuntimeDiscovery? compatibilityRuntime=null;
        void UpdateCompatibilitySnapshot(Game game)
        {
            compatibilityGameId=game.Id;compatibilityBuild=game.Build;
            compatibilityRuntime=game==Game.Desktop?null:RuntimeAdapterDiscovery.Inspect(game);
            selectedExporter=game!=Game.Desktop&&game.Id.StartsWith("local-",StringComparison.Ordinal)?AuthorizedGameDescriptor.Read(game):null;
            selectedRuntimePin=game!=Game.Desktop&&game.Id.StartsWith("local-",StringComparison.Ordinal)?
                CandidatePackageForHost(compatibilityRuntime!):null;
            selectedRuntimeState=selectedRuntimePin!=null?UnityObserverPackage.InspectState(game):UnityObserverInstallState.Absent;
            compatibleProfile=false; savedProfile=false; compatibilityPref=null;
            try { compatibilityPref=Pref(game); }
            catch(Exception error) when(error is IOException or InvalidDataException or UnauthorizedAccessException or JsonException) { }
            try
            {
                savedProfile=SelectedProfile(game)!=null;
                _=Compatible(game);
                compatibleProfile=true;
            }
            catch(Exception error) when(error is IOException or InvalidDataException or UnauthorizedAccessException or JsonException)
            { savedProfile=true; }
            profilerPresent=File.Exists(Path.Combine(SpatialRoot,"profiler",LocalWorker.Model)) &&
                File.Exists(Path.Combine(SpatialRoot,"profiler","llama-server.exe"));
        }
        refreshGameCompatibility=game =>
        {
            if(selectedGame is { } selected && (game==Game.Desktop || game.Id==selected.Id))
            {
                UpdateCompatibilitySnapshot(selected);
                RefreshCompatibility();
            }
        };
        void RefreshCompatibility()
        {
            var game=selectedGame;
            if(game==null || compatibilityGameId!=game.Id || compatibilityBuild!=game.Build)return;
            bool current=game==Game.Desktop?detectedGame==null:GameFeatureCompatibility.SameDetectedGame(game,detectedGame,detectedPid);
            bool native=current && (WirelessPanel.NativeHapticsObserved||localTelemetry.NativeOwned);
            bool exactSession=GameFeatureCompatibility.MatchesCurrentSession(game,detectedGame,detectedPid,activeId,activeBuild,activePid);
            var live=exactSession?WirelessPanel.DigFeed as LiveEventFeed:null;
            bool feed=live?.HasReceivedInGeneration==true;
            selectedOutput.Text=UiLocale.Format("Current output: {0}",UiLocale.Text(current?CurrentProcessingStatus():"Not running"));
            var input=new GameFeatureCompatibility.Inputs(game==Game.Desktop,game.Build!=""&&game.Folder!=null,
                invalidatedBuilds.Contains((game.Id,game.Build)),native,OperatingSystem.IsWindowsVersionAtLeast(10,0,20348),
                compatibilityPref?.Enabled==true,UsesEngineRoute(compatibilityPref),feed,savedProfile,compatibleProfile,
                profilerPresent,grants.Count(g=>g.Game==game),
                (DataContext as ViewModels.DashboardViewModel)?.ApolloSettings?.ReadyHost!=null,
                compatibilityRuntime,live?.Evidence);
            var rows=GameFeatureCompatibility.Describe(input);
            var summary=UiLocale.Display(GameFeatureCompatibility.Summary(input));
            neuralStatus.Text = UiLocale.Text("AI audio separation deferred (unavailable) · V2 remains available");
            if(featureSummary.Text!=summary)featureSummary.Text=summary;
            for(int i=0;i<featureLabels.Count;i++)
            {
                var widgets=featureLabels[i]; var row=rows[i];
                var statusText=UiLocale.Display(row.Status);
                var detailText=UiLocale.Display(row.Detail)+(row.ReportedCount is {} count?" · "+UiLocale.Format("Reported records: {0}",count):"");
                var accessible=UiLocale.Text(row.Feature)+", "+statusText+", "+detailText;
                if(widgets.Value.Text==statusText && widgets.Symbol.Text==row.Symbol &&
                    Avalonia.Automation.AutomationProperties.GetName(widgets.Row)==accessible) continue;
                widgets.Symbol.Text=row.Symbol;
                widgets.Value.Text=statusText;
                ToolTip.SetTip(widgets.Row,detailText);
                Avalonia.Automation.AutomationProperties.SetName(widgets.Row,accessible);
            }
        }
        CancellationTokenSource? inspectSelection=null;
        var inventoryCache=new Dictionary<(string Id,string Build),Profiler.Inventory>();
        var mode = new ComboBox
        {
            ItemsSource = new[]{"Native / standard","Spatial · wireless (event feed)","Spatial · wireless (stereo audio)",
            "Spatial · local audio endpoint", "Spatial · wireless (legacy V1)"}.Select(UiLocale.Text).ToArray(),
            SelectedIndex = 0,
            HorizontalAlignment = HorizontalAlignment.Stretch
        };
        Avalonia.Automation.AutomationProperties.SetName(mode, "Playback mode");
        var level = Label();
        var strength = new Slider { Minimum = 0, Maximum = 100, Value = 35 };
        Avalonia.Automation.AutomationProperties.SetName(strength,"Haptic strength percentage");
        var inherit = new CheckBox { Content = UiLocale.Text("Use default spatial strength") };
        var collect = new CheckBox { Content = UiLocale.Text("Collect engine effects for adaptive profiling") };
        ToolTip.SetTip(collect,UiLocale.Text("Only isolated engine event metadata, not mixed listening audio."));
        var collectInfo=Copy(UiLocale.Text("Optional: collect a short gameplay session, close the game, then Optimize haptics. No mixed listening audio is recorded by engine collection."));
        var collectDiagnostics = new CheckBox { Content = UiLocale.Text("Collect stereo fallback diagnostics") };
        ToolTip.SetTip(collectDiagnostics,UiLocale.Text("Diagnostics may include brief mixed audio containing speech; never continuous recording. Not used for AI profiling."));
        var allowClearAll=new CheckBox {Content=UiLocale.Text("Allow clearing observations for all games"),HorizontalAlignment=HorizontalAlignment.Left};
        ToolTip.SetTip(allowClearAll,UiLocale.Text("Finish profiling and disable spatial output first."));
        var retention = new ComboBox{ItemsSource=new[]{16,32,64,128},SelectedIndex=2,MinWidth=100};
        ToolTip.SetTip(retention,UiLocale.Text("Maximum retained source effect histories for this game/build."));
        var phones = WirelessPanel.Phones.ToArray();
        var picker = new ComboBox { ItemsSource = phones.Select(p => p.Name).ToList(), PlaceholderText = UiLocale.Text("Paired phone") };
        var pairHint=Copy(UiLocale.Text("Pair a phone in Wireless first, then select it here."));
        picker.DropDownOpened += (_, _) =>
        {
            var current = WirelessPanel.Phones.ToArray();
            if (phones.SequenceEqual(current)) return;
            picker.SelectedIndex = -1;
            phones = current;
            picker.ItemsSource = phones.Select(p => p.Name).ToList();
        };
        var log = Label();
        var logFormat = new ComboBox
        {
            ItemsSource = new[] { "Luanti private development log", "Authorized JSONL · generic", "Authorized JSONL · FMOD Studio exporter", "Authorized JSONL · Wwise exporter", "Authorized JSONL · OpenAL exporter", "Authorized JSONL · FMOD Ex exporter" }.Select(UiLocale.Text).ToArray(),
            SelectedIndex = 0, HorizontalAlignment = HorizontalAlignment.Stretch
        };
        var preferEffects = new CheckBox { Content = UiLocale.Text("Use game effects only while the authorized feed is active") };
        var partialEffects = new CheckBox { Content = UiLocale.Text("Use observed engine effects only (some effects may be missing)"), IsVisible=false };
        ToolTip.SetTip(partialEffects,UiLocale.Text("Opt in to partial coverage after profiling. Unobserved effects may be missing; stereo V2 resumes when the runtime feed stops."));
        var pcInput = new CheckBox { Content = UiLocale.Text("Use PC-connected controller (phone plays haptics only)") };
        ToolTip.SetTip(pcInput,UiLocale.Text("Leave unchecked to forward Android controls as standard XInput. Motion and touchpad require Native DualSense mode. PC controller rumble outside this app is not globally suppressed."));
        ToolTip.SetTip(preferEffects,UiLocale.Text("Enabled: use the isolated engine feed. Disabled: use universal stereo. If the feed stops, stereo resumes automatically."));
        string? logPath = null;
        bool autoExporter=false;
        var main = new WrapPanel(); var advanced = new WrapPanel();
        var selectionActions = new List<Button>();
        Button? cancelJob = null;
        var executing = new HashSet<Button>();
        desktopLab.Click += async (_, _) =>
        {
            if (!desktopLab.IsEnabled) return;
            desktopLab.IsEnabled = false;
            try { await ShowLab(this, Compatible(Game.Desktop)); }
            catch (Exception e) { status.Text = e.Message; }
            finally { desktopLab.IsEnabled = true; SyncSelection(); }
        };
        void SyncSelection()
        {
            bool wide = selectedGame != null && workspace.Bounds.Width >= 840;
            if (wide != split)
            {
                split = wide;
                workspace.ColumnDefinitions = new ColumnDefinitions(split ? "*,420" : "*");
                Grid.SetColumn(detail, split ? 1 : 0);
                gallery.Margin = split ? new Thickness(0,0,14,0) : default;
            }
            desktop.IsEnabled = selectedGame != Game.Desktop;
            gallery.IsVisible = selectedGame == null || split;
            jobs.IsVisible = playGate.Profiling;
            back.IsVisible = selectedGame != null;
            desktopLab.IsVisible = selectedGame == null;
            status.IsVisible = !string.IsNullOrEmpty(status.Text);
            if (!progress.IsVisible && playGate.Profiling)
                Dispatcher.UIThread.Post(() => progress.BringIntoView(), DispatcherPriority.Loaded);
            if(cancelJob != null) cancelJob.IsVisible = playGate.Profiling;
            detail.IsVisible = selectedGame is Game;
            bool engineSetupAvailable=selectedGame != null && selectedGame != Game.Desktop && UsesEngineRoute(compatibilityPref);
            setup.IsVisible = engineSetupAvailable;
            collect.IsVisible=collectInfo.IsVisible=engineSetupAvailable;
            if(profilesSection!=null)profilesSection.IsVisible=engineSetupAvailable;
            if(phoneSection!=null)phoneSection.IsVisible=selectedGame!=null&&selectedGame!=Game.Desktop;
            pairHint.IsVisible=phones.Length==0;
            if(configureExporter!=null)configureExporter.IsVisible=selectedGame!=null&&selectedExporter!=null&&!engineSetupAvailable;
            if(installRuntime!=null)installRuntime.IsVisible=selectedGame!=null&&selectedRuntimePin!=null&&selectedRuntimeState==UnityObserverInstallState.Absent;
            if(removeRuntime!=null)removeRuntime.IsVisible=selectedGame!=null&&selectedRuntimeState is UnityObserverInstallState.InstalledCandidate or UnityObserverInstallState.Interrupted;
            progress.IsVisible = progress.IsIndeterminate = playGate.Profiling;
            scan.Text = libraryRefreshing ? UiLocale.Text("Scanning Steam, Epic and local games…") :
                !libraryReady ? UiLocale.Display(libraryStatus + " · Refresh to retry.") :
                library.Count == 1 ? UiLocale.Text("No games found. Add a local executable to start.") : libraryStatus;
            scan.IsVisible = scan.Text != "Ready";
            loading.IsVisible = loading.IsIndeterminate = libraryRefreshing;
            if(cancelJob!=null)cancelJob.IsEnabled=playGate.Profiling&&!executing.Contains(cancelJob);
            foreach (var button in selectionActions)
            {
                if (button.Tag is "Play")button.IsVisible=selectedGame!=Game.Desktop;
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
                if(button.Tag is "Experimental: arm next launch")
                    button.IsVisible=nextLaunch.Status!=RuntimeNextLaunchStatus.Idle||selectedGame is {} candidate&&candidate!=Game.Desktop&&
                        UnityObserverPackageCatalog.ApprovedNextLaunchInstalled(candidate);
#endif
                if(button.Tag is "AI profiling options" or "Optimize haptics" or "Restore default profile" or "Restore previous" or "Import profile" or "Export profile")
                    button.IsVisible=selectedGame is {} currentGame&&currentGame!=Game.Desktop&&
                        (UsesEngineRoute(compatibilityPref));
                button.IsEnabled=!executing.Contains(button) && selectedGame is Game game &&
                    ((button.Tag as string) switch
                    {
                        "Install game effects adapter" => selectedRuntimePin!=null&&selectedRuntimeState==UnityObserverInstallState.Absent&&activeGameCount==0&&!playGate.Busy&&!playGate.Profiling&&!WirelessPanel.RemoteActive&&!libraryRefreshing,
                        "Remove game effects adapter" => (selectedRuntimeState is UnityObserverInstallState.InstalledCandidate or UnityObserverInstallState.Interrupted)&&activeGameCount==0&&!playGate.Busy&&!playGate.Profiling&&!WirelessPanel.RemoteActive&&!libraryRefreshing,
                        "Configure game effects" => selectedExporter!=null&&!playGate.Profiling&&game.Build!=""&&!invalidatedBuilds.Contains((game.Id,game.Build)),
                        "AI profiling options" => !playGate.Profiling && game != Game.Desktop && game.Build != "" && !invalidatedBuilds.Contains((game.Id,game.Build)),
                        "Optimize haptics" => game!=Game.Desktop && game.Build!="" && !invalidatedBuilds.Contains((game.Id,game.Build)) && libraryReady && !libraryRefreshing && !playGate.Busy && !playGate.Profiling && !WirelessPanel.RemoteActive,
                        "Play" => !playGate.Maintenance&&!playGate.Profiling && game!=Game.Desktop && game.Build!="" && !invalidatedBuilds.Contains((game.Id,game.Build)),
                        "Allow phone launch and control" => game!=Game.Desktop && game.Build!="" && !invalidatedBuilds.Contains((game.Id,game.Build))&&picker.SelectedIndex>=0&&picker.SelectedIndex<phones.Length,
                        "Revoke this game's phone access" => grants.Any(x=>x.Game.Id==game.Id),
                        "Revoke phone access for all games" => grants.Length>0,
                        "Relocate unavailable entry" => game.Id.StartsWith("local-",StringComparison.Ordinal)&&game.Build=="",
                        "Restore default profile" => game==Game.Desktop||game.Build!="",
                        "Forget manual entry" => game.Id.StartsWith("local-",StringComparison.Ordinal),
                        "Clear all observation records" => allowClearAll.IsChecked==true&&!playGate.Profiling&&activeId==null,
                        _ => true
                    });
            }
        }
        static string Source(Game game) => game.Id.StartsWith("steam-", StringComparison.Ordinal) ? "Steam" :
            game.Id.StartsWith("epic-", StringComparison.Ordinal) ? "Epic" : "Local";
        void SizeCards()
        {
            var width = tiles.Bounds.Width;
            int columns = Math.Max(1, (int)(width / (split ? 210 : 230)));
            foreach (var tile in tiles.Children) tile.Width = Math.Max(1, Math.Floor(width / columns) - 12);
        }
        tiles.SizeChanged += (_, e) => { if (e.WidthChanged) SizeCards(); };
        CancellationTokenSource? detailTransition = null;
        Closed += (_, _) => { detailTransition?.Cancel(); detailTransition?.Dispose(); };
        void StopDetailTransition()
        {
            detailTransition?.Cancel();
            detailTransition?.Dispose();
            detailTransition = null;
        }
        void Open(Game game)
        {
            StopDetailTransition();
            if (selectedGame == null) galleryOffset = DashboardScroll.Offset;
            Select(game);
            SyncSelection();
            DashboardScroll.Offset = default;
            back.Focus();
            Refresh();
            if (AllowEntranceAnimation())
            {
                detailTransition = new CancellationTokenSource();
                _ = AnimateEntrance(detail, detailTransition.Token);
            }
        }
        void Refresh()
        {
            if (selectedGame != null && !library.Contains(selectedGame)) selectedGame = null;
            string query = search.Text?.Trim() ?? "";
            var filtered = library.Where(g => g != Game.Desktop && g.Title.Contains(query, StringComparison.OrdinalIgnoreCase) &&
                (filter.SelectedIndex switch {
                    1 => g.Build != "", 2 => g.Build == "", >= 3 => filter.SelectedIndex < filterKeys.Length && Source(g) == filterKeys[filter.SelectedIndex], _ => true
                })).ToList();
            page = Math.Min(page, Math.Max(0, (filtered.Count - 1) / pageSize));
            next.IsVisible = previous.IsVisible = filtered.Count > pageSize;
            next.IsEnabled = (page + 1) * pageSize < filtered.Count;
            previous.IsEnabled = page > 0;
            searchStatus.Text = filtered.Count == 0 ? library.Count == 1 ? UiLocale.Text("Your games") :
                UiLocale.Text("No matches. Clear your search or change the filter.") :
                filtered.Count > pageSize ? UiLocale.Format("{0}–{1} of {2} games",page*pageSize+1,Math.Min((page+1)*pageSize,filtered.Count),filtered.Count) :
                filtered.Count == 1 ? UiLocale.Text("1 game") : UiLocale.Format("{0} games",filtered.Count);
            tiles.Children.Clear();
            foreach (var game in filtered.Skip(page * pageSize).Take(pageSize))
            {
                var tile = GameTile(game, Source(game));
                if (selectedGame == game) tile.Classes.Add("chosen");
                tile.Click += (_, _) => Open(game);
                tiles.Children.Add(tile);
            }
            SizeCards();
            SyncSelection();
        }
        var remove = new CheckBox { Content = UiLocale.Text("Allow deleting selected profile, settings and rollback") };
        refreshGames = Refresh;
        search.TextChanged += (_, _) => { page = 0; Refresh(); };
        filter.SelectionChanged += (_, _) => { page = 0; Refresh(); };
        previous.Click += (_, _) => { page--; Refresh(); tiles.BringIntoView(); };
        next.Click += (_, _) => { page++; Refresh(); tiles.BringIntoView(); };
        desktop.Click += (_, _) => Open(Game.Desktop);
        back.Click += (_, _) =>
        {
            StopDetailTransition();
            inspectSelection?.Cancel();
            allowClearAll.IsChecked=false;
            selectedGame = null;
            if (!playGate.Profiling) status.Text = "";
            Refresh();
            Dispatcher.UIThread.Post(() => { search.Focus(); DashboardScroll.Offset = galleryOffset; }, DispatcherPriority.Loaded);
        };
        async void UpdateCapability(Game game)
        {
            inspectSelection?.Cancel();inspectSelection?.Dispose();inspectSelection=null;
            if(game==Game.Desktop){capabilityLabel.Text="Default playback. No game integration or AI profiling needed.";return;}
            if(game.Folder==null){capabilityLabel.Text="Installation unavailable or ambiguous. Resolve its location first.";return;}
            var tokenSource=inspectSelection=new CancellationTokenSource();var token=tokenSource.Token;
            capabilityLabel.Text="Checking available audio information…";
            try
            {
                var key=(game.Id,game.Build);
                if(!inventoryCache.TryGetValue(key,out var inventory))
                {
                    inventory=await Task.Run(()=>Profiler.Inspect(game,token),token);
                    token.ThrowIfCancellationRequested();
                    if(inventoryCache.Count>=32)inventoryCache.Clear();
                    inventoryCache[key]=inventory;
                }
                if(token.IsCancellationRequested||selectedGame?.Id!=game.Id||selectedGame.Build!=game.Build)return;
                if(compatibilityGameId==game.Id&&compatibilityBuild==game.Build)
                {compatibilityRuntime=inventory.RuntimeDependencies;RefreshCompatibility();}
                string hints=inventory.assets.Count==0?UiLocale.Text("No recognized audio-file hints"):string.Join(", ",inventory.assets.Take(6).Select(x=>$"{x.Key} ({x.Value})"));
                if(inventory.VersionHints is {Length:>0} versions) hints+=". "+UiLocale.Text("Version hints")+": "+string.Join(", ",versions.Take(5).Select(v=>$"{v.Component} {v.Version}"));
                else if(inventory.DeclaredExporter==null) hints+=". "+UiLocale.Text("Engine and middleware versions unknown");
                if(inventory.RuntimeDependencies is {Dependencies.Length:>0} runtime)
                {
                    hints+=". "+UiLocale.Text("Declared binary dependencies")+": "+runtime.Architecture+" · "+string.Join(", ",runtime.Dependencies.Select(d=>d.Middleware+" ("+d.Library+")").Take(4));
                }
                if(inventory.RuntimeDependencies?.UnityLayout is {} unity)
                {
                    hints+=". "+UiLocale.Text("Unity runtime layout")+": "+unity.Version+" · "+unity.Backend+" · "+UiLocale.Text(unity.CandidateVersion?"Candidate version; activation unverified":"No qualified adapter for this version");
                    if(unity is {CandidateVersion:true,LoaderFilesPresent:true})
                    {
                        // Config is mutable and not part of the inventory cache.
                        var lifetime=await Task.Run(()=>BepInExManagerLifetime.Inspect(game),token);
                        if(token.IsCancellationRequested||selectedGame?.Id!=game.Id||selectedGame.Build!=game.Build)return;
                        hints+=". "+UiLocale.Text(lifetime switch
                        {
                            BepInExManagerLifetimeSetting.Enabled=>"BepInEx manager lifetime option enabled; activation still unverified",
                            BepInExManagerLifetimeSetting.Disabled or BepInExManagerLifetimeSetting.DefaultDisabled=>
                                "BepInEx manager lifetime option disabled. If the observer stops on startup, see BepInEx troubleshooting before changing global mod settings",
                            _=>"BepInEx manager lifetime option unavailable for inspection"
                        });
                    }
                }
                var pref=Pref(game);
                capabilityLabel.Text=hints+". "+UiLocale.Text("File hints do not establish runtime support.")+" "+
                    (inventory.DeclaredExporter is { } author ? $"{(author.IntegrationKind=="ReusableRuntime"?"Reusable runtime adapter declared (partial; activation unverified)":"Developer exporter declared")}: {author.EngineVersion} / {author.MiddlewareVersion}. {(author.CompleteEffects ? "Full coverage declared" : "Partial effect coverage declared")}; runtime unconfirmed." :
                     pref.Log==null?UiLocale.Text("Stereo fallback available when enabled."):$"Explicit {(pref.Adapter?.ToString()??"Luanti")} feed configured; runtime not yet confirmed.");
            }
            catch(OperationCanceledException){}
            catch(Exception error){if(!token.IsCancellationRequested)capabilityLabel.Text="Audio information unavailable: "+error.Message;}
        }
        void Select(Game game)
        {
            remove.IsChecked = false; allowClearAll.IsChecked=false;
            selectedGame = game;
            title.Text = game.Title;
            if (!playGate.Profiling) status.Text = "";
            setup.IsExpanded = false;
            UpdateCapability(game);
            UpdateCompatibilitySnapshot(game);
            RefreshCompatibility();
            try
            {
                var pref = Pref(game);
                mode.SelectedIndex = !pref.Enabled ? 0 : pref.LegacySpatial ? 4 : pref.Local ? 3 : UsesEngineRoute(pref) ? 1 : 2;
                inherit.IsEnabled = game != Game.Desktop;
                inherit.IsChecked = game != Game.Desktop && pref.Strength == null;
                strength.Value = 100 * (pref.Strength ?? Pref(Game.Desktop).Strength ?? .35);
                UpdateStrengthControls();
                collect.IsChecked = pref.Collect;
                collectDiagnostics.IsChecked = pref.CollectFallbackDiagnostics;
                retention.SelectedItem=pref.HistoryRetention is 16 or 32 or 64 or 128?pref.HistoryRetention:64;
                logPath = pref.Log; log.Text = logPath ?? "No game event log attached";
                logFormat.SelectedIndex = pref.Adapter is { } adapter ? (int)adapter + 1 : 0;
                preferEffects.IsChecked=pref.PreferEffects; pcInput.IsChecked=pref.UsePcInput; UpdateStrengthControls();
                autoExporter=pref.AutoExporter;partialEffects.IsChecked=pref.UsePartialEngineOnly;UpdateStrengthControls();if(autoExporter)log.Text=UiLocale.Text("Authorized exporter · automatic log on launch");
                var profile = pref.LegacySpatial ? SpatialProfile.Default : Compatible(game);
                string build = game.Build.Split('+')[0];
                string install = game == Game.Desktop ? "Default controller preferences" :
                    game.Build=="" ? "Installation unavailable" :
                    game.Id.StartsWith("local-",StringComparison.Ordinal) ? "Local installation" : UiLocale.Format("Build {0}",build);
                ToolTip.SetTip(profileInfo,game==Game.Desktop||game.Build==""?null:$"Verified build identity: {build}");
                profileInfo.Text = UiLocale.Display(install) + " · " +
                    (pref.LegacySpatial ? UiLocale.Text("Original V1 renderer") : SelectedProfile(game) == null ? UiLocale.Text("Default settings") : UiLocale.Format("Saved v{0} profile",profile.Version));
            }
            catch (Exception e) { profileInfo.Text = e.Message; }
        }
        strength.ValueChanged += (_, _) => level.Text = $"{UiLocale.Text("Spatial strength")}  ·  {strength.Value:F0}%";
        level.Text = UiLocale.Text("Spatial strength")+"  ·  35%";
        void UpdateStrengthControls()
        {
            inherit.IsEnabled = selectedGame != null && selectedGame != Game.Desktop && mode.SelectedIndex > 0;
            strength.IsEnabled = mode.SelectedIndex > 0 && inherit.IsChecked != true;
            pcInput.IsEnabled = mode.SelectedIndex == 1 && preferEffects.IsChecked == true;
            partialEffects.IsVisible = selectedGame!=null&&autoExporter&&selectedRuntimeState==UnityObserverInstallState.InstalledCandidate&&
                AuthorizedGameDescriptor.Read(selectedGame) is {IntegrationKind:"ReusableRuntime"};
            partialEffects.IsEnabled = partialEffects.IsVisible&&mode.SelectedIndex is 1 or 3&&preferEffects.IsChecked==true;
        }
        inherit.IsCheckedChanged += (_, _) => UpdateStrengthControls();
        mode.SelectionChanged += (_, _) => UpdateStrengthControls();
        preferEffects.IsCheckedChanged += (_, _) => UpdateStrengthControls();
        Button ButtonFor(WrapPanel row, string label, Func<Game, Task> action, bool global = false)
        {
            var button = new Button { Content = UiLocale.Text(label), Tag = label, Margin = new Thickness(0, 0, 8, 6) };
            button.Click += async (_, _) =>
            {
                var game = selectedGame;
                if (game == null && !global) return;
                game ??= Game.Desktop;
                executing.Add(button); button.IsEnabled = false;
                try
                {
                    if (row == packageActions || row == removal) status.Text = UiLocale.Text("Preparing adaptive profiling…");
                    await action(game);
                }
                catch (OperationCanceledException) { status.Text = UiLocale.Text("Stopped. Previous profile retained."); }
                catch (Exception e) { status.Text = e.Message; }
                finally
                {
                    if (row == packageActions || row == removal) RefreshPackage();
                    executing.Remove(button);
                    if (global) button.IsEnabled = true;
                    SyncSelection();
                    if (status.IsVisible && LibraryPage.IsVisible)
                        Dispatcher.UIThread.Post(() => status.BringIntoView(), DispatcherPriority.Loaded);
                }
            };
            if(!global)selectionActions.Add(button);
            row.Children.Add(button);
            return button;
        }
        async Task<string?> Pick(string prompt) => (await StorageProvider.OpenFilePickerAsync(new() { Title = prompt })).FirstOrDefault()?.TryGetLocalPath();
        void SavePrefs(Game g)
        {
            bool automatic=autoExporter && mode.SelectedIndex is 1 or 3;
            if(mode.SelectedIndex==1&&logPath==null&&!automatic)
                throw new InvalidDataException(UiLocale.Text("Link an authorized game effect feed or choose stereo fallback."));
            if(automatic && (!g.Id.StartsWith("local-",StringComparison.Ordinal)||AuthorizedGameDescriptor.Read(g) is not { } declared||logFormat.SelectedIndex!=(int)declared.Adapter+1||declared.IntegrationKind=="ReusableRuntime"&&DeclaredUnityForHost(g,declared)==null))
                throw new InvalidDataException("The selected authorized exporter is unavailable for this game build.");
            if (logFormat.SelectedIndex > 0 && (mode.SelectedIndex is 1 or 3) && logPath != null &&
                !string.Equals(Path.GetExtension(logPath), ".jsonl", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Select an authorized JSONL developer feed.");
            // Play updates the persisted launch log, but the details form
            // may still hold the previous log/null. An output-only Apply
            // must use the current automatic launch log, not stale form state.
            var prior=Pref(g);
            EventAdapter? selectedAdapter=logFormat.SelectedIndex>0?(EventAdapter)(logFormat.SelectedIndex-1):null;
            string? effectiveLog=AutomaticLogForSave(logPath,automatic,prior.AutoExporter,selectedAdapter,prior.Adapter,prior.Log);
            if(automatic)logPath=effectiveLog;
            Files.Save(PrefPath(g), new Preference(mode.SelectedIndex != 0, mode.SelectedIndex == 3, collect.IsChecked == true,
                mode.SelectedIndex is 1 or 3 ? effectiveLog : null, inherit.IsChecked == true ? null : strength.Value / 100, mode.SelectedIndex == 4,
                logFormat.SelectedIndex > 0 && (mode.SelectedIndex is 1 or 3) && (logPath != null || automatic) ? (EventAdapter)(logFormat.SelectedIndex - 1) : null,
                preferEffects.IsChecked == true && logFormat.SelectedIndex > 0 && (logPath != null || automatic) && mode.SelectedIndex is 1 or 3,automatic,pcInput.IsChecked==true && mode.SelectedIndex==1 && preferEffects.IsChecked==true,retention.SelectedItem is int retain?retain:64,collectDiagnostics.IsChecked==true,automatic&&partialEffects.IsEnabled&&partialEffects.IsChecked==true));
            RefreshCompanionSettings(g,"Settings saved on PC");
        }
        ButtonFor(main, "Play", async g => { await Launch(g); status.Text = UiLocale.Text("Launch requested"); }).Classes.Add("primary");
        async Task<Game> RefreshChangedRuntimeGame(Game previous)
        {
            var next=await Task.Run(()=>Game.Manual(previous.ExecutablePath??throw new InvalidDataException("Game executable is missing.")));
            if(next.Id!=previous.Id)throw new InvalidDataException("Game identity changed. Refresh the library.");
            catalog.Change(next,false);
            grants=[..grants.Where(x=>x.Game.Id!=previous.Id)];
            library.RemoveAll(x=>x.Id==previous.Id);library.Add(next);
            UpdateCompatibilitySnapshot(next);Refresh();Open(next);
            return next;
        }
        void RequireAdapterIdle(Game game)
        {
            if(!libraryReady||libraryRefreshing||activeGameCount!=0||playGate.Busy||playGate.Profiling||WirelessPanel.RemoteActive)
                throw new InvalidOperationException(UiLocale.Text("Close games and finish profiling before changing an adapter."));
            if(game==Game.Desktop||!game.Id.StartsWith("local-",StringComparison.Ordinal))
                throw new InvalidOperationException("Select a directly registered local game.");
        }
        bool RegisteredGameRunning()
        {
            var watch=new ProcessWatch();
            watch.Scan(library.ToArray());
            return watch.ActiveGameCount>0||watch.AmbiguousSession;
        }
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
        ButtonFor(management,"Experimental: arm next launch",async g=>{await ToggleRuntimeHandoff(g);status.Text=libraryStatus;});
#endif
        installRuntime=ButtonFor(main,"Install game effects adapter",async g=>
        {
            RequireAdapterIdle(g);
            var pin=CandidatePackageForHost(RuntimeAdapterDiscovery.Inspect(g))??
                throw new InvalidDataException(UiLocale.Text("No matching prebuilt adapter for this runtime."));
            if(!await NoticeWindow.Confirm(this,UiLocale.Text("Install game effects adapter"),
                UiLocale.Text("Only install in an offline game where modifications are permitted. Existing authorized BepInEx is required. The adapter observes some sources, not guaranteed full coverage. No game files are replaced."),
                UiLocale.Text("Install")))return;
            string? archive=pin.StagedPath(Path.Combine(AppContext.BaseDirectory,"RuntimeAdapters"));
            archive??=await Pick(UiLocale.Text("Choose the matching HapticBridge prebuilt adapter ZIP"));
            if(archive==null)return;
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
            await CancelRuntimeHandoff();
#endif
            RequireAdapterIdle(g);
            using var maintenance=playGate.BeginMaintenance();
            status.Text=UiLocale.Text("Installing game effects adapter…");SyncSelection();
            if(await Task.Run(RegisteredGameRunning))
                throw new InvalidOperationException(UiLocale.Text("Close games and finish profiling before changing an adapter."));
            await Task.Run(()=>UnityObserverPackage.Install(g,archive,pin.ArchiveSha256));
            var next=await RefreshChangedRuntimeGame(g);
            var pref=Pref(next);
            Files.Save(PrefPath(next),pref with {Enabled=true,LegacySpatial=false,AutoExporter=true,Adapter=EventAdapter.Generic,
                PreferEffects=true,Log=null,Collect=false,UsePartialEngineOnly=false});
            Select(next);Refresh();
            status.Text=UiLocale.Text("Adapter installed as a candidate. No AI is required for setup. Engine observations and AI profiling are optional.");
        });
        removeRuntime=ButtonFor(management,"Remove game effects adapter",async g=>
        {
            RequireAdapterIdle(g);
            if(!await NoticeWindow.Confirm(this,UiLocale.Text("Remove game effects adapter"),
                UiLocale.Text("Remove only the files installed by HapticBridge. Saved profiles and observations are retained; stereo fallback remains available."),
                UiLocale.Text("Remove")))return;
#if HB_EXPERIMENTAL_NEXT_LAUNCH_HOST
            await CancelRuntimeHandoff();
#endif
            RequireAdapterIdle(g);
            using var maintenance=playGate.BeginMaintenance();
            status.Text=UiLocale.Text("Removing game effects adapter…");SyncSelection();
            if(await Task.Run(RegisteredGameRunning))
                throw new InvalidOperationException(UiLocale.Text("Close games and finish profiling before changing an adapter."));
            await Task.Run(()=>UnityObserverPackage.Remove(g));
            var next=await RefreshChangedRuntimeGame(g);var prior=Pref(next);
            Files.Save(PrefPath(next),prior with {AutoExporter=false,Adapter=null,PreferEffects=false,Log=null,
                Collect=false,UsePcInput=false,UsePartialEngineOnly=false});
            Select(next);Refresh();
            status.Text=UiLocale.Text("Adapter removed. Saved profiles retained; stereo V2 remains available.");
        });
        configureExporter=ButtonFor(main,"Configure game effects",g=>
        {
            if(!g.Id.StartsWith("local-",StringComparison.Ordinal)||AuthorizedGameDescriptor.Read(g) is not { } author)
                throw new InvalidOperationException("No authorized exporter descriptor for this directly launched game build.");
            if(author.IntegrationKind=="ReusableRuntime"&&DeclaredUnityForHost(g,author)==null)throw new InvalidDataException("Installed runtime adapter package or engine version is incompatible.");
            autoExporter=true;partialEffects.IsChecked=false;logPath=null;logFormat.SelectedIndex=(int)author.Adapter+1;mode.SelectedIndex=1;
            preferEffects.IsChecked=true;UpdateStrengthControls();log.Text=$"{author.MiddlewareVersion} · automatic log on launch";
            status.Text=UiLocale.Text(author.CompleteEffects?"Exporter declares full effect coverage; Apply to enable.":"Partial runtime coverage: observations only by default. Opt in to observed engine effects if you accept missing effects.");
            return Task.CompletedTask;
        });
        ButtonFor(main, "AI profiling options", async g =>
        {
            await CheckRequestedProfilingTarget(g);
            status.Text = "";
            setup.IsExpanded = true;
            Dispatcher.UIThread.Post(() => setup.BringIntoView(), DispatcherPriority.Loaded);
        });
        ButtonFor(apply, "Apply", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            SavePrefs(g);
            UpdateCompatibilitySnapshot(g);
            RefreshCompatibility();
            await Activate(g);
            var saved=Pref(g);var runtime=SelectedRuntime(g,saved);
            status.Text = g==detectedGame&&saved.Enabled&&UsesEngineRoute(saved)&&
                RequestedFeedPolicy(g,saved,runtime)==EngineFeedPolicy.PartialIsolated&&
                activeFreshExporter?.Feed.Policy!=EngineFeedPolicy.PartialIsolated
                ? UiLocale.Text("Partial game effects require a fresh authorized launch; stereo V2 remains active.")
                :g==Game.Desktop||g==detectedGame?"Preferences applied":"Saved. Applies when the game starts.";
        });
        var profilerVariant = new ComboBox { ItemsSource = new[] {"CPU runtime","Vulkan runtime (experimental)"}.Select(UiLocale.Text).ToArray(), SelectedIndex=0 };
        Avalonia.Automation.AutomationProperties.SetName(profilerVariant, "AI profiling runtime");
        Avalonia.Automation.AutomationProperties.SetName(picker, "Paired phone");
        Avalonia.Automation.AutomationProperties.SetName(logFormat, "Authorized event log format");

        void RefreshPackage()
        {
            profilerPresent=File.Exists(Path.Combine(SpatialRoot,"profiler",LocalWorker.Model)) &&
                File.Exists(Path.Combine(SpatialRoot,"profiler","llama-server.exe"));
            packageStatus.Text = UiLocale.Text(profilerPresent
                ? "AI profiling files present. Checked before use."
                : "Not installed. Gameplay and saved profiles work without AI.");
            RefreshCompatibility();
        }
        RefreshPackage();
        async Task<Capabilities> CheckRequestedProfilingTarget(Game game)
        {
            var p=Pref(game);
            bool loopback=OperatingSystem.IsWindowsVersionAtLeast(10,0,20348);
            bool physical=WirelessPanel.TestStatus().Physical;
            return await Task.Run(()=>CheckOptionalProfilingTarget(game,UsesEngineRoute(p)?ProfileRoute.Engine:ProfileRoute.MixedStereo,
                p.AutoExporter,p.Adapter,p.Log,loopback,p.Local?"Local rear lanes":"Mobile PCM",physical));
        }
        async Task Package(Game game,bool removePackage)
        {
            if (playGate.Busy || playGate.Profiling || WirelessPanel.RemoteActive || activeGameCount!=0)
                throw new InvalidOperationException("Close games and finish other jobs first.");
            if(!removePackage)await CheckRequestedProfilingTarget(game);
            if (playGate.Busy || playGate.Profiling || WirelessPanel.RemoteActive || activeGameCount!=0)
                throw new InvalidOperationException("Close games and finish other jobs first.");
            if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("Optional profiler installation requires Windows.");
            string script=Path.Combine(AppContext.BaseDirectory,"Tools","Install-SpatialProfiler.ps1");
            if(!File.Exists(script))throw new IOException("Optional setup script missing from this build.");
            bool vulkan=profilerVariant.SelectedIndex==1;
            // Only the bundled, pinned installer may run. No elevated shell,
            // arbitrary model-provided command or execution-policy bypass.
            await ShowProfilingProgress(removePackage ? "Removing AI profiling" : "Preparing AI adaptive profiling", async (token, report) =>
            {
                var start=new ProcessStartInfo(Path.Combine(Environment.SystemDirectory,"WindowsPowerShell","v1.0","powershell.exe"))
                {UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
                foreach(string arg in new[]{"-NoProfile","-NonInteractive","-File",script})start.ArgumentList.Add(arg);
                if(removePackage)start.ArgumentList.Add("-Remove");
                else if(vulkan) start.ArgumentList.Add("-Vulkan");
                using var process=Process.Start(start)??throw new IOException("Could not launch optional setup.");
                async Task ReadProgress(StreamReader reader)
                {
                    while(await reader.ReadLineAsync() is { } line)
                    {
                        var message=line.Length>500?line[..500]:line;
                        report(message);
                        Dispatcher.UIThread.Post(()=>status.Text=message);
                    }
                }
                var stdout=ReadProgress(process.StandardOutput); var stderr=ReadProgress(process.StandardError);
                try {await process.WaitForExitAsync(token);}
                catch(OperationCanceledException)
                {
                    if(!process.HasExited)process.Kill(true);
                    await process.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(15));
                    throw;
                }
                finally {await Task.WhenAll(stdout,stderr).WaitAsync(TimeSpan.FromSeconds(15));}
                if(process.ExitCode!=0)throw new IOException($"Optional profiler setup failed (exit {process.ExitCode}). Existing profiles retained. Check setup output and retry.");
            });
            RefreshPackage();
            status.Text=removePackage?"AI profiling removed. Saved profiles retained.":"AI profiling installed. No model was started.";
        }
        ButtonFor(packageActions,"Install / repair AI profiling",g=>Package(g,false),global:true);
        var allowRemovePackage = new CheckBox {Content="Allow removing the AI runtime and model"};
        ButtonFor(removal,"Remove AI profiling",g=>allowRemovePackage.IsChecked==true?Package(g,true):
            throw new InvalidOperationException("Enable optional package removal first."),global:true);
        async Task OptimizeRoute(Game g)
        {
            if (!libraryReady || libraryRefreshing || WirelessPanel.RemoteActive || playGate.Busy || playGate.Profiling)
                throw new InvalidOperationException("Finish gameplay, streaming and other jobs first.");
            // The model package is an optional semantic optimization, not a
            // remedy for missing or incompatible engine/controller setup.
            await CheckRequestedProfilingTarget(g);
            if (!File.Exists(Path.Combine(SpatialRoot, "profiler", LocalWorker.Model)) ||
                !File.Exists(Path.Combine(SpatialRoot, "profiler", "llama-server.exe")))
            {
                status.Text = "";
                setup.IsExpanded = true;
                Dispatcher.UIThread.Post(() => setup.BringIntoView(), DispatcherPriority.Loaded);
                return;
            }
            await switchLock.WaitAsync();
            try
            {
                if (activeId != null)
                {
                    bool resume=WirelessPanel.NextSpatial != null && await WirelessPanel.PauseSpatialListener();
                    try { await EndSpatial(); }
                    finally { WirelessPanel.ResumeSpatialListener(resume); }
                }
            }
            finally { switchLock.Release(); }
            // Re-check persisted authorization/build after asynchronous
            // output teardown in case the selected setup has changed.
            var capability=await CheckRequestedProfilingTarget(g);
            var route=ProfileRoute.Engine;
            var runtimeFingerprint=capability.RuntimeAdapter?.AdapterFingerprint;
            // Explicit route-specific migration: copy a matching old profile
            // only on the first authorized optimization, retain the original.
            var routeRoot=RouteProfiles.Root(SpatialRoot,route);
            var routeStore=new ProfileStore(routeRoot);
            if(routeStore.Load(g.Id)==null&&RouteProfiles.Load(SpatialRoot,g,route,runtimeFingerprint:runtimeFingerprint) is { } old&&old.Build==g.Build)
                routeStore.Save(g.Id,old with {Route=route});
            int remaining=0,uncertain=0;
            await ShowProfilingProgress("AI adaptive profiling", async (stop, report, reportMetrics) =>
            {
                var job = new Profiler(routeRoot, g, Path.Combine(SpatialRoot, "profiler"),
                    text => { report(text); Dispatcher.UIThread.Post(() => status.Text = text); }, capabilities: capability,
                    sharedObservationRoot:Path.Combine(SpatialRoot,"cache"),observationRoute:ObservationRoute.Engine,metrics:reportMetrics);
                var result=await job.Run(stop);
                remaining=job.RemainingObservedSourceIdentities;
                uncertain=result.Classifications?.Count(c=>!c.Certain)??0;
            });
            if (!Pref(g).Enabled || Pref(g).LegacySpatial) Files.Save(PrefPath(g), Pref(g) with { Enabled = true, LegacySpatial = false });
            RefreshCompanionSettings(g,remaining>0||uncertain>0?"Profile saved · more effects await review":"Validated profile saved");
            if (selectedGame == g) Select(g);
            Refresh();
            status.Text=remaining>0
                ? UiLocale.Format("{0} · Profile saved. {1} observed sources await review. You can play or optimize again.",g.Title,remaining)
                : uncertain>0
                    ? UiLocale.Format("{0} · Profile saved. {1} uncertain sources remain silent.",g.Title,uncertain)
                    : UiLocale.Format("{0} · Validated profile saved. Ready to play.",g.Title);
        }
        ButtonFor(main,"Optimize haptics",OptimizeRoute);
        cancelJob = ButtonFor(jobs, "Cancel job", g => { playGate.Cancel(); return Task.CompletedTask; }, global: true);
        ButtonFor(tools, "Add EXE", async _ =>
        {
            if (libraryRefreshing) throw new InvalidOperationException("Wait for the library refresh.");
            if (await Pick("Add a trusted local game executable") is not string path) return;
            if (libraryRefreshing) throw new InvalidOperationException("Wait for the library refresh.");
            var game = await Task.Run(() => Game.Manual(path)); catalog.Change(game, false);
            library.RemoveAll(x => x.Id == game.Id || (game.ExecutablePath != null &&
                string.Equals(x.ExecutablePath, game.ExecutablePath, StringComparison.OrdinalIgnoreCase))); library.Add(game); search.Text = ""; Refresh(); Open(game);
        }, global: true);
        ButtonFor(tools, "Refresh library", async _ =>
        {
            if (playGate.Profiling || activeGameCount != 0 || WirelessPanel.RemoteActive)
                throw new InvalidOperationException("Close games and finish profiling first.");
            await RefreshLibrary();
            status.Text = libraryStatus;
        }, global: true);
        ButtonFor(management,"Relocate unavailable entry",async g=>
        {
            if(playGate.Profiling||activeGameCount!=0||WirelessPanel.RemoteActive)throw new InvalidOperationException("Finish gameplay and other jobs first.");
            var path=await Pick("Choose the moved local game executable");
            if(path==null)return;
            var replacement=await Task.Run(()=>Game.Manual(path));
            var old=Pref(g);
            // Preserve user strength/preferences conservatively. No stale
            // profile, feed, collection or remote authorization is migrated.
            if(!File.Exists(PrefPath(replacement)))Files.Save(PrefPath(replacement),old with {Enabled=false,Collect=false,CollectFallbackDiagnostics=false,Log=null,Adapter=null,AutoExporter=false,PreferEffects=false,UsePcInput=false,UsePartialEngineOnly=false});
            catalog.Relocate(g,replacement);
            grants=[..grants.Where(x=>x.Game.Id!=g.Id)];
            library.Remove(g);library.RemoveAll(x=>x.Id==replacement.Id);library.Add(replacement);
            search.Text="";Refresh(); Open(replacement);
            status.Text="Location updated. Set up again for this build; old profile data was not deleted.";
        });
        ButtonFor(backups, "Restore default profile", async g =>
        {
            if(playGate.Profiling)throw new InvalidOperationException("Finish or cancel profiling first.");
            var factory=SpatialProfile.Universal with {GameId=g.Id,Build=g.Build,RuntimeAdapterFingerprint=SelectedRuntime(g).Identity?.AdapterFingerprint};
            SaveSelectedProfile(g,factory);
            RefreshCompanionSettings(g,"Default profile restored");
            Select(g); Refresh(); if(activeId==g.Id)await Activate(g);
            status.Text="Default profile restored. Previous profile available under Restore previous.";
        });
        ButtonFor(management, "Forget manual entry", g =>
        {
            catalog.Change(g, true); grants = grants.Where(x => x.Game.Id != g.Id).ToArray(); library.Remove(g); Refresh(); return Task.CompletedTask;
        });
        ButtonFor(backups, "Restore previous", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            var old = SelectedProfile(g,true) ?? throw new IOException("No backup");
            if (old.Build != null && old.Build != g.Build) throw new InvalidDataException("Backup is for another build");
            SaveSelectedProfile(g,old); RefreshCompanionSettings(g,"Previous profile restored"); Select(g); Refresh(); if (activeId == g.Id) await Activate(g);
            status.Text = "Previous profile restored. Incompatible learned knowledge/checkpoints will not be reused.";
        });
        ButtonFor(privacy, "Clear current-build observations", async g =>
        {
            await switchLock.WaitAsync();
            try
            {
                if (playGate.Profiling || activeId == g.Id) throw new IOException("Finish profiling, disable collection and stop output first.");
                await Task.Run(async ()=>
                {
                    await using var cache = new Observations(Path.Combine(SpatialRoot, "cache"), g,runtime:SelectedRuntime(g).Identity);
                    cache.Clear();
                });
                status.Text = "Build observations deleted. Future collection remains controlled by your opt-in setting.";
            }
            finally { switchLock.Release(); }
        });
        ButtonFor(privacy, "Storage usage", async _ =>
        {
            var usage = await Task.Run(() => Observations.Usage(Path.Combine(SpatialRoot, "cache")));
            status.Text = UiLocale.Format("{0} observation records · {1:N0} / 250,000,000 bytes shared across all games.",usage.Count,usage.Bytes);
        });
        ButtonFor(privacy, "Clear all observation records", async _ =>
        {
            if(allowClearAll.IsChecked!=true)throw new InvalidOperationException("Confirm deletion of observations for every game first.");
            await switchLock.WaitAsync();
            try
            {
                if (playGate.Profiling || activeId != null) throw new InvalidOperationException("Finish profiling and disable spatial output first.");
                var usage = await Task.Run(() => Observations.Usage(Path.Combine(SpatialRoot, "cache"), true));
                allowClearAll.IsChecked=false;
                status.Text = UiLocale.Format("Deleted {0} observation records. Profiles retained; future collection remains opt-in.",usage.Count);
            }
            finally { switchLock.Release(); }
        });
        ButtonFor(management, "Delete profile", g =>
        {
            if (remove.IsChecked != true || playGate.Profiling || activeId == g.Id)
                throw new InvalidOperationException("Stop this profile, finish profiling and enable profile deletion first.");
            profiles.Forget(g.Id); RouteProfiles.Store(SpatialRoot,ProfileRoute.Engine).Forget(g.Id); grants=[..grants.Where(x=>x.Game.Id!=g.Id)]; remove.IsChecked = false; Select(g); Refresh();
            return Task.CompletedTask;
        });
        ButtonFor(feeds, "Attach event log", async _ =>
        {
            if (await Pick("Choose an explicitly authorized private server or developer-exported JSONL log") is not string file) return;
            if (logFormat.SelectedIndex > 0 && !string.Equals(Path.GetExtension(file), ".jsonl", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Authorized event exporters must write a .jsonl file.");
            log.Text = logPath = file; mode.SelectedIndex = 1;
            autoExporter=false;partialEffects.IsChecked=false;UpdateStrengthControls();
            if(logFormat.SelectedIndex>0)preferEffects.IsChecked=true;
        });
        ButtonFor(feeds, "Detach log", _ => { autoExporter=false;partialEffects.IsChecked=false;UpdateStrengthControls();logPath = null; log.Text = "No log attached"; return Task.CompletedTask; });
        ButtonFor(access, "Allow phone launch and control", g =>
        {
            if (picker.SelectedIndex < 0 || g == Game.Desktop) throw new InvalidOperationException("Select a paired phone and game.");
            string device = phones[picker.SelectedIndex].Id;
            if (!WirelessPanel.Phones.Any(p => p.Id == device))
                throw new InvalidOperationException("This phone is no longer paired. Choose a paired phone.");
            var entry = new CompanionGameControl.Entry(g.Id, g.Title, SelectedProfile(g) == null ? "Default" : $"Saved profile v{Compatible(g).Version}", true);
            grants = [.. grants.Where(x => x.Device != device || x.Game.Id != g.Id), new Grant(device, g, WithSettings(entry,g))];
            status.Text = "Allowed until app exit. Reconnect the paired phone.";
            return Task.CompletedTask;
        });
        ButtonFor(access, "Revoke this game's phone access", g =>
        {
            grants=[..grants.Where(x=>x.Game.Id!=g.Id)];
            status.Text=UiLocale.Text("Game access revoked. Other games unchanged.");
            RefreshCompatibility();
            return Task.CompletedTask;
        });
        ButtonFor(access, "Revoke phone access for all games", _ =>
        {
            grants=[];status.Text=UiLocale.Text("All game access revoked.");
            RefreshCompatibility();
            return Task.CompletedTask;
        });
        foreach (string op in new[] { "install", "verify", "recover", "remove" })
            ButtonFor(advanced, op + " devtest mod", async _ =>
            {
                if (playGate.Busy || playGate.Profiling) throw new InvalidOperationException("Close games and finish profiling first.");
                var world = (await StorageProvider.OpenFolderPickerAsync(new() { Title = "Authorize " + op + " in private devtest world" })).FirstOrDefault()?.TryGetLocalPath();
                if (world != null) status.Text = await Task.Run(() => DigAdapter.Manage(world, op));
            });
        ButtonFor(backups, "Import profile", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            if (await Pick("Import compatible JSON") is not string path) return;
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            var p = SpatialProfile.Parse(System.Text.Encoding.UTF8.GetString(await Task.Run(()=>Files.ReadBounded(path,SpatialProfile.MaxProfileBytes))));
            if (p.GameId != g.Id || p.Build != g.Build) throw new InvalidDataException("Wrong game or build.");
            await Task.Run(g.RequireCurrentBuild);
            status.Text = Validation.Check(p, p.Version == 1 ? SpatialProfile.Default : SpatialProfile.Universal);
            SaveSelectedProfile(g,p);
            RefreshCompanionSettings(g,"Compatible profile imported");
            if (selectedGame == g) Select(g);
            Refresh();
            if (activeId == g.Id) await Activate(g);
            if (p.Graph?.Routes.Any(r => r.EventProvenance != null) == true)
                status.Text += " · Event-specific routes require their matching authorized log; stereo fallback remains available.";
        });
        ButtonFor(backups, "Export profile", async g =>
        {
            var file = await StorageProvider.SaveFilePickerAsync(new() { SuggestedFileName = g.Id + ".json" });
            if (file?.TryGetLocalPath() is string path)
            {
                var saved=SelectedProfile(g);
                var exported=saved!=null?saved with {GameId=g.Id,Build=saved.Build??g.Build,Route=SelectedRoute(g)}:SpatialProfile.Universal with {GameId=g.Id,Build=g.Build,Route=SelectedRoute(g)};
                await File.WriteAllTextAsync(path,JsonSerializer.Serialize(exported,SpatialProfile.Options));
            }
        });
        ButtonFor(main, "Spatial Lab", g => ShowLab(this, Compatible(g)));
        setup.Content = new StackPanel { Spacing = 8, Children = {
            Copy(UiLocale.Text("Game integration and controller setup use deterministic checks. Optional AI profiling classifies and refines game-specific effects. Stereo fallback and saved profiles work without AI.")),
            Copy(UiLocale.Text("For unknown effects, enable Collect engine effects in PC game haptics and Apply. Play, exit the game, then select Optimize haptics.")),
            packageStatus, Copy(UiLocale.Text("Download: about 2.7 GB · Free space: 10 GiB · GPU performance unverified.")),
            profilerVariant, packageActions } };
        var actions = new WrapPanel { Children = { toggle, wireless, desktop, desktopLab } };
        var connection = new Grid { RowDefinitions = new RowDefinitions("Auto,Auto") };
        var summaryText = new StackPanel { Children = { Heading(UiLocale.Text("Controller-only play")), readiness,runtimeSummary } };
        connection.Children.Add(summaryText);
        connection.Children.Add(actions);
        Grid.SetRow(actions, 1);
        connection.SizeChanged += (_, e) =>
        {
            if (!e.WidthChanged) return;
            bool wide = e.NewSize.Width >= 790;
            connection.ColumnDefinitions = new ColumnDefinitions(wide ? "*,Auto" : "*");
            Grid.SetColumn(actions, wide ? 1 : 0);
            Grid.SetRow(actions, wide ? 0 : 1);
            actions.Margin = wide ? new Thickness(14,0,0,0) : new Thickness(0,10,0,0);
        };
        actions.VerticalAlignment = VerticalAlignment.Center;
        var controller = Card(connection);
        var toolbar = new DockPanel();
        DockPanel.SetDock(filter, Dock.Right);
        filter.Margin = new Thickness(10,0,0,0);
        toolbar.Children.Add(filter);
        toolbar.Children.Add(search);
        gallery.Children.Add(toolbar);
        var summary = new DockPanel();
        DockPanel.SetDock(tools, Dock.Right);
        summary.Children.Add(tools);
        searchStatus.VerticalAlignment = VerticalAlignment.Center;
        searchStatus.Classes.Add("section");
        summary.Children.Add(searchStatus);
        gallery.Children.Add(summary);
        gallery.Children.Add(scan);
        gallery.Children.Add(loading);
        gallery.Children.Add(tiles);
        gallery.Children.Add(new WrapPanel { Children = { previous, next } });
        allowClearAll.IsCheckedChanged+=(_,_)=>SyncSelection();
        picker.SelectionChanged+=(_,_)=>SyncSelection();
        picker.DropDownOpened+=(_,_)=>SyncSelection();
        var advancedOptions = new Expander { Header = UiLocale.Text("Advanced settings"), HorizontalAlignment = HorizontalAlignment.Stretch,
            Content = new StackPanel { Spacing = 10, Children = {
                Heading(UiLocale.Text("Privacy and storage")), collectDiagnostics, Copy(UiLocale.Text("Diagnostics may include brief mixed audio containing speech; never continuous recording. Not used for AI profiling.")), Copy(UiLocale.Text("Retained engine effect histories")),retention,allowClearAll,privacy,
                Heading(UiLocale.Text("Developer integration")),
                Copy("Per-game audio capture is available on supported Windows builds; otherwise the desktop mix is used."),
                Copy("Use only explicitly exported game events. File detection cannot confirm middleware support."), logFormat, log, feeds, preferEffects, pcInput,
                Copy(UiLocale.Text("Game effects use standard XInput for phone input or your existing PC controller, not virtual DualSense haptics. Standard XInput rumble is discarded only on the controller owned by HapticBridge.")),
                Copy("Only modify compatible offline private worlds. Avoid protected competitive multiplayer. No anti-cheat or ban-risk guarantees."), advanced,
                Heading(UiLocale.Text("AI profiling storage")), allowRemovePackage, removal, Heading(UiLocale.Text("Diagnostics")), runtime, Heading(UiLocale.Text("Manage game")), remove, management } } };
        advancedOptions.Collapsed+=(_,_)=>allowClearAll.IsChecked=false;
        detail.Children.Add(Card(title, profileInfo, main, Heading(UiLocale.Text("Feature compatibility")), featureSummary, selectedOutput, neuralStatus));
        detail.Children.Add(Card(Heading(UiLocale.Text("PC game haptics")), mode, partialEffects, level, strength, inherit,collect,collectInfo,
            Copy(UiLocale.Text("Spatial playback is experimental. Changing mode restarts wireless. Use local spatial only for games without native haptics.")), apply));
        detail.Children.Add(new Expander { Header = UiLocale.Text("Compatibility details"), HorizontalAlignment=HorizontalAlignment.Stretch,
            Content=Card(featureRows, capabilityLabel, Copy(UiLocale.Text("✓ Confirmed · ? Unverified · – Optional / off · ! Attention\nSpatial is experimental. Hover a row for details."))) });
        detail.Children.Add(setup);
        // These routine tasks have descriptive sections rather than being
        // concealed among developer and package maintenance settings.
        Expander RoutineSection(string label, Control content)
        {
            var section = new Expander { Header = UiLocale.Text(label),
                HorizontalAlignment = HorizontalAlignment.Stretch, Content = content };
            // A short ordinary section opened near the bottom of the viewport
            // should reveal its actions instead of requiring a second search.
            // Leave the lengthy advanced section under the user's scroll control.
            section.Expanded += (_, _) => Dispatcher.UIThread.Post(() =>
            {
                if (section.IsExpanded && section.IsEffectivelyVisible) section.BringIntoView();
            }, DispatcherPriority.Loaded);
            return section;
        }
        profilesSection=RoutineSection("Profiles and rollback", Card(backups));detail.Children.Add(profilesSection);
        phoneSection=RoutineSection("Paired phone access", Card(pairHint,picker, access));detail.Children.Add(phoneSection);
        detail.Children.Add(advancedOptions);
        var jobLabel = Copy(UiLocale.Text("Background task running"));
        jobLabel.VerticalAlignment = VerticalAlignment.Center;
        jobs.Children.Add(jobLabel);
        workspace.Children.Add(gallery);
        workspace.Children.Add(detail);
        workspace.SizeChanged += (_, e) => { if (e.WidthChanged) SyncSelection(); };
        var layout = new StackPanel { Spacing = 10, Children = { controller, status, progress, jobs, workspace } };
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        string TransportStatus() => WirelessPanel.DigFeed is LiveEventFeed feed
            ? $" · Feed: {(!feed.IsConnected ? "waiting for producer" : feed.EffectsAlive(Environment.TickCount64) ? "effects feed alive" : !feed.HasReceivedInGeneration ? "waiting for events" : feed.LastReceipt >= Environment.TickCount64-1000 ? "active" : "idle; V2 fallback available")} · {feed.Counts.Received} received, {feed.Counts.Rejected} rejected, {feed.Counts.Dropped} dropped, {feed.Coalesced} coalesced, {feed.SequenceGaps} sequence gaps, {feed.StaleEvents} stale, {feed.Reconnects} reconnects · Audio: {feed.AudioDeferred} deferred, {feed.AudioDropped} dropped"
            : "";
        void RefreshRuntime()
        {
            SyncSelection();
            var session = WirelessPanel.TestStatus();
            toggle.IsEnabled = WirelessPanel.CanToggleWireless;
            toggle.Content = UiLocale.Text(session.Running ? "Pause wireless" : "Resume wireless");
            readiness.Text = UiLocale.Display(WirelessPanel.HomeStatus(session));
            runtimeSummary.Text=UiLocale.Format("Active game: {0}",detectedGame?.Title??UiLocale.Text("None"))+" · "+
                UiLocale.Text(CurrentProcessingStatus());
            RefreshCompatibility();
            runtime.Text = localOutput?.Exception?.GetBaseException().Message ?? followLog?.Exception?.GetBaseException().Message ??
            $"{libraryStatus} · {(playGate.Profiling ? "Profiling in progress" : playGate.Busy ? "Profiling unavailable while playing" : UsesEngineRoute(compatibilityPref)?"Engine profiling ready":"Engine profiling not configured")} · {WirelessPanel.Samples?.Dropped ?? 0} observations dropped" + TransportStatus();
        }
        toggle.Click += async (_, _) => { toggle.IsEnabled = false; await WirelessPanel.ToggleWirelessAsync(); RefreshRuntime(); };
        timer.Tick += (_, _) => { if (LibraryPage.IsVisible) RefreshRuntime(); };
        Refresh(); RefreshRuntime(); timer.Start();
        Closed += (_,_)=>{timer.Stop();refreshGames=null;refreshGameCompatibility=null;inspectSelection?.Cancel();inspectSelection?.Dispose();};
        return layout;
    }
}
