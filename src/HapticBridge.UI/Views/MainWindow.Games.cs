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
    private Game selectedGame = Game.Desktop;
    private string? activeId;
    private CancellationTokenSource? spatialStop;
    private ControllerModeOwnership.Lease? localOwner;
    private int? detectedPid;
    private int activeGameCount;
    private Game? detectedGame;
    private Task? localOutput, followLog;
    private string libraryStatus = "Library not scanned";
    private readonly HashSet<(string Id,string Build)> invalidatedBuilds = [];
    private long nextBuildCheck;
    private bool libraryReady, libraryRefreshing;
    private Action? refreshGames;
    private sealed record Preference(bool Enabled, bool Local, bool Collect, string? Log, double? Strength, bool LegacySpatial = false, EventAdapter? Adapter = null);
    private static string PrefPath(Game g) => Path.Combine(SpatialRoot, g.Id + ".settings");
    private static Preference Pref(Game g) => Files.Load<Preference>(PrefPath(g)) ?? new(false, false, false, null, null);
    private SpatialProfile Compatible(Game g)
    {
        var p = profiles.Load(g.Id);
        if (p == null) return SpatialProfile.Universal;
        if ((p.GameId != null && p.GameId != g.Id) || (p.Build != null && p.Build != g.Build))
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
                    try { await Profiler.RecoverPending(SpatialRoot, game); }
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
        while (!gamesStop.IsCancellationRequested)
        {
            try
            {
                var copy = library.ToArray();
                var running = await Task.Run(() => watch.Scan(copy));
                if(gamesStop.IsCancellationRequested) return;
                bool remote = WirelessPanel.RemoteActive;
                activeGameCount = watch.ActiveGameCount;
                playGate.Observe(!libraryReady || libraryRefreshing || activeGameCount != 0 || remote);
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
                if (last != running || detectedPid != watch.SelectedPid)
                {
                    detectedPid = watch.SelectedPid; detectedGame = last = running;
                    if (running != null && Pref(running).Enabled && !invalidatedBuilds.Contains((running.Id,running.Build)))
                    { await Activate(running); nextBuildCheck=Environment.TickCount64+30000; }
                    else if (activeId != null && activeId != "desktop") await Activate(Game.Desktop);
                }
            }
            catch (Exception e) { playGate.Observe(true); libraryStatus = e.Message; }
            await Task.Delay(400);
        }
    }
    private async Task EndSpatial()
    {
        spatialStop?.Cancel();
        foreach (var task in new[] { localOutput, followLog })
        {
            if (task == null) continue;
            try { await task; } catch (OperationCanceledException) { } catch (Exception e) { libraryStatus = e.Message; }
        }
        localOutput = followLog = null;
        localOwner?.Dispose(); localOwner = null; WirelessPanel.GamePid = null;
        spatialStop?.Dispose(); spatialStop = null;
        if (WirelessPanel.Samples != null) await WirelessPanel.Samples.DisposeAsync();
        WirelessPanel.Samples = null;
        WirelessPanel.DigFeed = null;
        WirelessPanel.NextSpatial = null;
        WirelessPanel.ObserveGame = null;
        activeId = null;
    }
    private async Task Activate(Game g)
    {
        await switchLock.WaitAsync();
        bool resumeListener=false, changing=false;
        try
        {
            if (gamesStop.IsCancellationRequested) return;
            var pref = Pref(g);
            if(invalidatedBuilds.Contains((g.Id,g.Build)))throw new InvalidDataException("Game build no longer compatible. Refresh the library.");
            // Never collect an idle desktop mix on behalf of a game that is not running.
            if (g != Game.Desktop && detectedGame != g) return;
            if (pref.Enabled && pref.Local && WirelessPanel.RemoteActive)
                throw new InvalidOperationException("End wireless play before local output.");
            bool restart = WirelessPanel.NextSpatial != null || pref.Enabled && !pref.Local;
            changing=true;
            if(restart) resumeListener=await WirelessPanel.PauseSpatialListener();
            await EndSpatial();
            if (pref.Enabled)
            {
                await Task.Run(g.RequireCurrentBuild);
                if(gamesStop.IsCancellationRequested) return;
                if (detectedGame == g && OperatingSystem.IsWindowsVersionAtLeast(10, 0, 20348))
                    WirelessPanel.GamePid = detectedPid;
                var p = pref.LegacySpatial ? SpatialProfile.Default : Compatible(g);
                if (pref.Adapter != null && pref.Log != null) p = p.WithAuthorizedEventDefaults();
                p = p with { Strength = pref.Strength ?? Pref(Game.Desktop).Strength ?? p.Strength };
                p.Validate();
                spatialStop = CancellationTokenSource.CreateLinkedTokenSource(gamesStop.Token);
                if (pref.Log != null)
                {
                    LiveEventFeed feed = pref.Adapter is { } adapter ? new AuthorizedEventFeed(adapter) : new LiveDig();
                    WirelessPanel.DigFeed = feed;
                    followLog = feed.Follow(pref.Log, spatialStop.Token);
                }
                if (pref.Collect && !pref.LegacySpatial)
                {
                    WirelessPanel.Samples = new Observations(Path.Combine(SpatialRoot, "cache"), g);
                    WirelessPanel.ObserveGame = g.Id;
                }
                if (pref.Local)
                {
                    if (WirelessPanel.RemoteActive) throw new InvalidOperationException("End wireless play before local output.");
                    var audio = new WindowsAudioEndpointService();
                    var endpoint = audio.GetAllRenderEndpoints().Single(x => x.IsActive && x.EndpointType == AudioEndpointType.VirtualDualSense);
                    var source = audio.GetDefaultPlaybackEndpoint() ?? throw new IOException("No default playback");
                    localOwner = WirelessPanel.Ownership?.TryAcquire(ControllerMode.NativeDualSense) ?? throw new InvalidOperationException("Controller busy");
                    localOutput = WasapiTestSignal.LocalSpatialAsync(source, endpoint.Id, p, WirelessPanel.DigFeed, WirelessPanel.Samples, spatialStop.Token, WirelessPanel.GamePid);
                    if (localOutput.IsFaulted) await localOutput;
                }
                else WirelessPanel.NextSpatial = p;
                activeId = g.Id;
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
    private async Task Launch(Game game)
    {
        if (game.Launch == null) throw new InvalidOperationException("Desktop needs no launch");
        if (libraryRefreshing || !libraryReady) throw new InvalidOperationException("Refresh the game library first.");
        await playGate.Barrier();
        bool manual = game.Id.StartsWith("local-");
        await Task.Run(game.RequireCurrentBuild);
        if (Pref(game).Enabled && detectedGame == game) await Activate(game);
        using var process = Process.Start(new ProcessStartInfo(game.Launch)
        {
            UseShellExecute = !manual,
            WorkingDirectory = manual ? game.Folder! : ""
        });
    }

    private async void OpenGames(object? sender, RoutedEventArgs args) =>
        await CreateGameLibraryDialog().ShowDialog(this);

    internal Window CreateGameLibraryDialog()
    {
        var dialog = new Window
        {
            Title = "Game library",
            Width = 680,
            Height = 760,
            MinHeight = 420,
            MinWidth = 380,
            WindowStartupLocation = WindowStartupLocation.CenterOwner
        };
        var search = new TextBox { PlaceholderText = "Find a Steam, Epic or local game" };
        var list = new ListBox { Height = 165 };
        TextBlock Label(string text = "") => new() { Text = text, TextWrapping = TextWrapping.Wrap };
        var title = Label(); title.FontSize = 21;
        var searchStatus = Label();
        var status = Label(); var runtime = Label(); var capabilityLabel=Label();
        CancellationTokenSource? inspectSelection=null;
        var inventoryCache=new Dictionary<(string Id,string Build),Profiler.Inventory>();
        var mode = new ComboBox
        {
            ItemsSource = new[]{"Native / conventional","Automatic · wireless","Universal stereo · wireless",
            "Spatial · local four-channel endpoint", "Legacy stereo spatial (V1) · wireless"},
            SelectedIndex = 0,
            HorizontalAlignment = HorizontalAlignment.Stretch
        };
        var level = Label();
        var strength = new Slider { Minimum = 0, Maximum = 100, Value = 35 };
        Avalonia.Automation.AutomationProperties.SetName(strength,"Haptic strength percentage");
        var inherit = new CheckBox { Content = "Use Desktop strength" };
        var collect = new CheckBox { Content = "Keep short stereo attack samples locally (may include speech)" };
        var phones = WirelessPanel.Phones.ToArray();
        var picker = new ComboBox { ItemsSource = phones.Select(p => p.Name).ToList(), PlaceholderText = "Paired phone" };
        var log = Label();
        var logFormat = new ComboBox
        {
            ItemsSource = new[] { "Luanti private development log", "Authorized JSONL · generic", "Authorized JSONL · FMOD Studio exporter", "Authorized JSONL · Wwise exporter", "Authorized JSONL · OpenAL exporter" },
            SelectedIndex = 0, HorizontalAlignment = HorizontalAlignment.Stretch
        };
        string? logPath = null;
        var main = new WrapPanel(); var advanced = new WrapPanel();
        var selectionActions = new List<Button>();
        Button? cancelJob = null;
        var executing = new HashSet<Button>();
        void SyncSelection()
        {
            if(cancelJob!=null)cancelJob.IsEnabled=playGate.Profiling&&!executing.Contains(cancelJob);
            foreach(var button in selectionActions)
                button.IsEnabled=!executing.Contains(button) && list.SelectedItem is Game game &&
                    (button.Content as string switch
                    {
                        "Set Up / Optimize Haptics" => game!=Game.Desktop && game.Build!="" && libraryReady && !libraryRefreshing && !playGate.Busy && !playGate.Profiling && !WirelessPanel.RemoteActive,
                        "Play" or "Allow phone launch and control" => game!=Game.Desktop && game.Build!="",
                        "Relocate unavailable entry" => game.Id.StartsWith("local-",StringComparison.Ordinal)&&game.Build=="",
                        "Restore factory profile" => game==Game.Desktop||game.Build!="",
                        "Forget manual entry" => game.Id.StartsWith("local-",StringComparison.Ordinal),
                        _ => true
                    });
        }
        void Refresh()
        {
            var filtered = library.Where(g => g.Title.Contains(search.Text ?? "", StringComparison.OrdinalIgnoreCase)).ToList();
            list.ItemsSource = filtered;
            list.Height=Math.Clamp(filtered.Count*39,42,165);
            searchStatus.Text = filtered.Count == 0 ? "No matching games. Clear search or add a local game." :
                $"{filtered.Count} of {library.Count} entries";
            if (filtered.Count == 0) { title.Text = "Select a game"; status.Text = ""; capabilityLabel.Text=""; inspectSelection?.Cancel(); }
            list.SelectedItem = filtered.FirstOrDefault(g => g.Id == selectedGame.Id) ?? filtered.FirstOrDefault();
            SyncSelection();
        }
        refreshGames = Refresh;
        search.TextChanged += (_, _) => Refresh();
        var remove = new CheckBox { Content = "Allow deleting selected profile, settings and rollback" };
        async void UpdateCapability(Game game)
        {
            inspectSelection?.Cancel();inspectSelection?.Dispose();inspectSelection=null;
            if(game==Game.Desktop){capabilityLabel.Text="Default playback · no game integration or local AI needed.";return;}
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
                if(token.IsCancellationRequested||selectedGame.Id!=game.Id||selectedGame.Build!=game.Build)return;
                string hints=inventory.assets.Count==0?"No recognized audio-file hints":string.Join(", ",inventory.assets.Take(6).Select(x=>$"{x.Key} ({x.Value})"));
                var pref=Pref(game);
                capabilityLabel.Text=hints+". File hints do not establish runtime support. "+
                    (pref.Log==null?"Stereo fallback available when enabled.":$"Explicit {(pref.Adapter?.ToString()??"Luanti")} feed configured; runtime not yet confirmed.");
            }
            catch(OperationCanceledException){}
            catch(Exception error){if(!token.IsCancellationRequested)capabilityLabel.Text="Audio information unavailable: "+error.Message;}
        }
        void Select(Game game)
        {
            remove.IsChecked = false;
            selectedGame = game;
            title.Text = game.Title;
            UpdateCapability(game);
            try
            {
                var pref = Pref(game);
                mode.SelectedIndex = !pref.Enabled ? 0 : pref.LegacySpatial ? 4 : pref.Local ? 3 : pref.Log != null ? 1 : 2;
                inherit.IsEnabled = game != Game.Desktop;
                inherit.IsChecked = game != Game.Desktop && pref.Strength == null;
                strength.Value = 100 * (pref.Strength ?? Pref(Game.Desktop).Strength ?? .35);
                collect.IsChecked = pref.Collect;
                logPath = pref.Log; log.Text = logPath ?? "No game event log attached";
                logFormat.SelectedIndex = pref.Adapter is { } adapter ? (int)adapter + 1 : 0;
                var profile = pref.LegacySpatial ? SpatialProfile.Default : Compatible(game);
                string build = game.Build.Split('+')[0];
                string install = game == Game.Desktop ? "Default controller preferences" :
                    game.Build=="" ? "Installation unavailable" :
                    game.Id.StartsWith("local-",StringComparison.Ordinal) ? "Local installation" : $"Build {build}";
                ToolTip.SetTip(status,game==Game.Desktop||game.Build==""?null:$"Verified build identity: {build}");
                status.Text = install + " · " +
                    (pref.LegacySpatial ? "Original V1 renderer" : profiles.Load(game.Id) == null ? "Factory settings" : $"Saved v{profile.Version} profile");
            }
            catch (Exception e) { status.Text = e.Message; }
        }
        list.SelectionChanged += (_, _) => { if (list.SelectedItem is Game g) Select(g); SyncSelection(); };
        strength.ValueChanged += (_, _) => level.Text = $"Strength  ·  {strength.Value:F0}%";
        level.Text = "Strength  ·  35%";
        inherit.IsCheckedChanged += (_, _) => strength.IsEnabled = inherit.IsChecked != true;
        Button ButtonFor(WrapPanel row, string label, Func<Game, Task> action, bool global = false)
        {
            var button = new Button { Content = label, Margin = new Thickness(0, 0, 8, 6) };
            button.Click += async (_, _) =>
            {
                var game = list.SelectedItem as Game;
                if (game == null && !global) return;
                game ??= Game.Desktop;
                executing.Add(button); button.IsEnabled = false;
                try { await action(game); }
                catch (OperationCanceledException) { status.Text = "Stopped. Previous profile retained."; }
                catch (Exception e) { status.Text = e.Message; }
                finally { executing.Remove(button); if(global)button.IsEnabled=true; SyncSelection(); }
            };
            if(!global)selectionActions.Add(button);
            row.Children.Add(button);
            return button;
        }
        async Task<string?> Pick(string prompt) => (await dialog.StorageProvider.OpenFilePickerAsync(new() { Title = prompt })).FirstOrDefault()?.TryGetLocalPath();
        void SavePrefs(Game g)
        {
            if (logFormat.SelectedIndex > 0 && (mode.SelectedIndex is 1 or 3) && logPath != null &&
                !string.Equals(Path.GetExtension(logPath), ".jsonl", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Select an authorized JSONL developer feed.");
            Files.Save(PrefPath(g), new Preference(mode.SelectedIndex != 0, mode.SelectedIndex == 3, collect.IsChecked == true,
                mode.SelectedIndex is 1 or 3 ? logPath : null, inherit.IsChecked == true ? null : strength.Value / 100, mode.SelectedIndex == 4,
                logFormat.SelectedIndex > 0 && (mode.SelectedIndex is 1 or 3) && logPath != null ? (EventAdapter)(logFormat.SelectedIndex - 1) : null));
            RefreshCompanionSettings(g,"Settings saved on PC");
        }
        ButtonFor(main, "Play", async g => { await Launch(g); status.Text = "Launch requested"; });
        ButtonFor(main, "Apply", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            SavePrefs(g);
            await Activate(g); status.Text = g == Game.Desktop || g == detectedGame ? "Preferences applied" : "Saved. Applies when the game starts.";
        });
        var profilerVariant = new ComboBox { ItemsSource = new[] {"CPU runtime","Vulkan runtime (experimental)"}, SelectedIndex=0 };
        var packageStatus = Label();
        void RefreshPackage() => packageStatus.Text = File.Exists(Path.Combine(SpatialRoot,"profiler",LocalWorker.Model)) &&
            File.Exists(Path.Combine(SpatialRoot,"profiler","llama-server.exe"))
            ? "Optional local profiler files are present. Integrity is checked before each setup."
            : "Optional profiler not installed. Normal play and saved profiles do not need it.";
        RefreshPackage();
        var packageActions = new WrapPanel();
        async Task Package(bool removePackage)
        {
            if (playGate.Busy || playGate.Profiling || WirelessPanel.RemoteActive || activeGameCount!=0)
                throw new InvalidOperationException("Close games and finish other jobs first.");
            if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("Optional profiler installation requires Windows.");
            string script=Path.Combine(AppContext.BaseDirectory,"Tools","Install-SpatialProfiler.ps1");
            if(!File.Exists(script))throw new IOException("Optional setup script missing from this build.");
            bool vulkan=profilerVariant.SelectedIndex==1;
            // Only the bundled, pinned installer may run. No elevated shell,
            // arbitrary model-provided command or execution-policy bypass.
            await playGate.Profile(async token=>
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
            status.Text=removePackage?"Optional profiler removed; saved profiles retained.":"Optional profiler installed. No model was started.";
        }
        ButtonFor(packageActions,"Install / repair profiler",_=>Package(false),global:true);
        var allowRemovePackage = new CheckBox {Content="Allow removing optional runtime and model weights"};
        ButtonFor(packageActions,"Remove profiler",_=>allowRemovePackage.IsChecked==true?Package(true):
            throw new InvalidOperationException("Enable optional package removal first."),global:true);
        ButtonFor(main, "Set Up / Optimize Haptics", async g =>
        {
            if (g == Game.Desktop) throw new InvalidOperationException("Select a game first.");
            if (!libraryReady || libraryRefreshing || WirelessPanel.RemoteActive || playGate.Busy || playGate.Profiling)
                throw new InvalidOperationException("Finish gameplay, streaming and other jobs first.");
            await Task.Run(g.RequireCurrentBuild);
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
            var pref = Pref(g);
            bool hasLog = pref.Log is string path && File.Exists(path);
            var capability = new Capabilities(OperatingSystem.IsWindowsVersionAtLeast(10, 0, 20348),
                hasLog && pref.Adapter == null, pref.Local ? "Local rear lanes" : "Mobile PCM",
                WirelessPanel.TestStatus().Physical, hasLog ? pref.Adapter : null);
            await playGate.Profile(async stop =>
            {
                var job = new Profiler(SpatialRoot, g, Path.Combine(SpatialRoot, "profiler"),
                    text => Dispatcher.UIThread.Post(() => status.Text = text), capabilities: capability);
                await job.Run(stop);
            });
            if (!Pref(g).Enabled || Pref(g).LegacySpatial) Files.Save(PrefPath(g), Pref(g) with { Enabled = true, LegacySpatial = false });
            RefreshCompanionSettings(g,"Validated profile saved");
            Select(g); status.Text = "Validated and saved. Ready to play.";
        });
        cancelJob = ButtonFor(main, "Cancel job", g => { playGate.Cancel(); return Task.CompletedTask; }, global: true);
        ButtonFor(main, "Add EXE", async _ =>
        {
            if (libraryRefreshing) throw new InvalidOperationException("Wait for the library refresh.");
            if (await Pick("Add a trusted local game executable") is not string path) return;
            if (libraryRefreshing) throw new InvalidOperationException("Wait for the library refresh.");
            var game = await Task.Run(() => Game.Manual(path)); catalog.Change(game, false);
            library.RemoveAll(x => x.Id == game.Id || (game.ExecutablePath != null &&
                string.Equals(x.ExecutablePath, game.ExecutablePath, StringComparison.OrdinalIgnoreCase))); library.Add(game); selectedGame = game; search.Text = ""; Refresh();
        }, global: true);
        ButtonFor(main, "Refresh library", async _ =>
        {
            if (playGate.Profiling || activeGameCount != 0 || WirelessPanel.RemoteActive)
                throw new InvalidOperationException("Close games and finish profiling first.");
            await RefreshLibrary();
            status.Text = libraryStatus;
        }, global: true);
        ButtonFor(advanced,"Relocate unavailable entry",async g=>
        {
            if(playGate.Profiling||activeGameCount!=0||WirelessPanel.RemoteActive)throw new InvalidOperationException("Finish gameplay and other jobs first.");
            var path=await Pick("Choose the moved local game executable");
            if(path==null)return;
            var replacement=await Task.Run(()=>Game.Manual(path));
            var old=Pref(g);
            // Preserve user strength/preferences conservatively. No stale
            // profile, feed, collection or remote authorization is migrated.
            if(!File.Exists(PrefPath(replacement)))Files.Save(PrefPath(replacement),old with {Enabled=false,Collect=false,Log=null,Adapter=null});
            catalog.Relocate(g,replacement);
            grants=[..grants.Where(x=>x.Game.Id!=g.Id)];
            library.Remove(g);library.RemoveAll(x=>x.Id==replacement.Id);library.Add(replacement);
            selectedGame=replacement;search.Text="";Refresh();
            status.Text="Location updated. Set up again for this build; old profile data was not deleted.";
        });
        ButtonFor(advanced, "Restore factory profile", async g =>
        {
            if(playGate.Profiling)throw new InvalidOperationException("Finish or cancel profiling first.");
            var factory=SpatialProfile.Universal with {GameId=g.Id,Build=g.Build};
            profiles.Save(g.Id,factory);
            RefreshCompanionSettings(g,"Factory profile restored");
            Select(g);if(activeId==g.Id)await Activate(g);
            status.Text="Factory profile restored. Previous profile available under Restore previous.";
        });
        ButtonFor(advanced, "Forget manual entry", g =>
        {
            catalog.Change(g, true); grants = grants.Where(x => x.Game.Id != g.Id).ToArray(); library.Remove(g); Refresh(); return Task.CompletedTask;
        });
        ButtonFor(advanced, "Restore previous", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            var old = profiles.Load(g.Id, true) ?? throw new IOException("No backup");
            if (old.Build != null && old.Build != g.Build) throw new InvalidDataException("Backup is for another build");
            profiles.Save(g.Id, old); RefreshCompanionSettings(g,"Previous profile restored"); Select(g); if (activeId == g.Id) await Activate(g);
            status.Text = "Previous profile restored. Incompatible learned knowledge/checkpoints will not be reused.";
        });
        ButtonFor(advanced, "Clear observations", async g =>
        {
            await switchLock.WaitAsync();
            try
            {
                if (playGate.Profiling || activeId == g.Id) throw new IOException("Finish profiling, disable collection and stop output first.");
                await Task.Run(async ()=>
                {
                    await using var cache = new Observations(Path.Combine(SpatialRoot, "cache"), g);
                    cache.Clear();
                });
                status.Text = "Build observations deleted. Future collection remains controlled by your opt-in setting.";
            }
            finally { switchLock.Release(); }
        });
        ButtonFor(advanced, "Storage usage", async _ =>
        {
            var usage = await Task.Run(() => Observations.Usage(Path.Combine(SpatialRoot, "cache")));
            status.Text = $"{usage.Count} snapshots · {usage.Bytes:N0} / 250,000,000 bytes shared across all games.";
        });
        ButtonFor(advanced, "Clear all snapshots", async _ =>
        {
            await switchLock.WaitAsync();
            try
            {
                if (playGate.Profiling || activeId != null) throw new InvalidOperationException("Finish profiling and disable spatial output first.");
                var usage = await Task.Run(() => Observations.Usage(Path.Combine(SpatialRoot, "cache"), true));
                status.Text = $"Deleted {usage.Count} snapshots. Profiles retained; future collection remains opt-in.";
            }
            finally { switchLock.Release(); }
        });
        ButtonFor(advanced, "Delete profile", g =>
        {
            if (remove.IsChecked != true || playGate.Profiling || activeId == g.Id)
                throw new InvalidOperationException("Stop this profile, finish profiling and enable profile deletion first.");
            profiles.Forget(g.Id); grants=[..grants.Where(x=>x.Game.Id!=g.Id)]; remove.IsChecked = false; Select(g);
            return Task.CompletedTask;
        });
        ButtonFor(advanced, "Attach event log", async _ =>
        {
            if (await Pick("Choose an explicitly authorized private server or developer-exported JSONL log") is not string file) return;
            if (logFormat.SelectedIndex > 0 && !string.Equals(Path.GetExtension(file), ".jsonl", StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("Authorized event exporters must write a .jsonl file.");
            log.Text = logPath = file; mode.SelectedIndex = 1;
        });
        ButtonFor(advanced, "Detach log", _ => { logPath = null; log.Text = "No log attached"; return Task.CompletedTask; });
        ButtonFor(advanced, "Allow phone launch and control", g =>
        {
            if (picker.SelectedIndex < 0 || g == Game.Desktop) throw new InvalidOperationException("Select a paired phone and game.");
            string device = phones[picker.SelectedIndex].Id;
            var entry = new CompanionGameControl.Entry(g.Id, g.Title, profiles.Load(g.Id) == null ? "Factory" : $"v{Compatible(g).Version} ready", true);
            grants = [.. grants.Where(x => x.Device != device || x.Game.Id != g.Id), new Grant(device, g, WithSettings(entry,g))];
            status.Text = "Allowed until app exit. Reconnect the paired phone.";
            return Task.CompletedTask;
        });
        ButtonFor(advanced, "Revoke all phones", _ => { grants = []; status.Text = "Access revoked."; return Task.CompletedTask; });
        foreach (string op in new[] { "install", "verify", "recover", "remove" })
            ButtonFor(advanced, op + " devtest mod", async _ =>
            {
                if (playGate.Busy || playGate.Profiling) throw new InvalidOperationException("Close games and finish profiling first.");
                var world = (await dialog.StorageProvider.OpenFolderPickerAsync(new() { Title = "Authorize " + op + " in private devtest world" })).FirstOrDefault()?.TryGetLocalPath();
                if (world != null) status.Text = await Task.Run(() => DigAdapter.Manage(world, op));
            });
        ButtonFor(advanced, "Import profile", async g =>
        {
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            if (await Pick("Import compatible JSON") is not string path) return;
            if (playGate.Profiling) throw new InvalidOperationException("Finish or cancel profiling first.");
            var p = SpatialProfile.Parse(System.Text.Encoding.UTF8.GetString(await Task.Run(()=>Files.ReadBounded(path,8192))));
            if (p.GameId != g.Id || p.Build != g.Build) throw new InvalidDataException("Wrong game or build.");
            await Task.Run(g.RequireCurrentBuild);
            status.Text = Validation.Check(p, p.Version == 1 ? SpatialProfile.Default : SpatialProfile.Universal);
            profiles.Save(g.Id, p);
            RefreshCompanionSettings(g,"Compatible profile imported");
            Select(g);
            if (activeId == g.Id) await Activate(g);
            if (p.Graph?.Routes.Any(r => r.EventProvenance != null) == true)
                status.Text += " · Event-specific routes require their matching authorized log; stereo fallback remains available.";
        });
        ButtonFor(advanced, "Export profile", async g =>
        {
            var file = await dialog.StorageProvider.SaveFilePickerAsync(new() { SuggestedFileName = g.Id + ".json" });
            if (file?.TryGetLocalPath() is string path)
            {
                var saved=profiles.Load(g.Id);
                var exported=saved!=null?saved with {GameId=g.Id,Build=saved.Build??g.Build}:SpatialProfile.Universal with {GameId=g.Id,Build=g.Build};
                await File.WriteAllTextAsync(path,JsonSerializer.Serialize(exported,SpatialProfile.Options));
            }
        });
        ButtonFor(advanced, "Spatial lab", g => ShowLab(dialog, Compatible(g)));
        var controls = new StackPanel
        {
            Spacing = 8,
            Children ={Label("Select a game to customize its haptics. Desktop/controller-only works without setup."),
            search,searchStatus,list,title,status,capabilityLabel,main,
            Label("Playback mode"),mode,level,strength,inherit,
            Label("Apply saves your settings. Switching modes restarts wireless. Local spatial output is for non-native games only."),
            new Expander{Header="Optional local AI setup",HorizontalAlignment=HorizontalAlignment.Stretch,
                Content=new StackPanel{Spacing=6,Children={packageStatus,Label("Installation can download approximately 2.7 GB of model weights and requires 10 GiB free. GPU performance is not yet qualified."),profilerVariant,packageActions,allowRemovePackage}}},
            runtime,
            new Expander{Header="Advanced · integration, privacy and diagnostics",HorizontalAlignment=HorizontalAlignment.Stretch,
                Content=new StackPanel{Spacing=8,Children={Label("Detected games use process audio on Windows build 20348+. Desktop and earlier systems use the full physical mix."),collect,picker,Label("Optional developer event feed. The game must explicitly export events; middleware detection alone does not provide access."),logFormat,log,remove,Label("Only modify compatible offline private worlds. Avoid protected competitive multiplayer. No anti-cheat or ban-risk guarantees."),advanced}}}}
        };
        dialog.Content = new ScrollViewer { Content = controls, Padding = new Thickness(20) };
        var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(500) };
        string TransportStatus() => WirelessPanel.DigFeed is LiveEventFeed feed
            ? $" · Feed: {feed.Counts.Received} received, {feed.Counts.Rejected} rejected, {feed.Counts.Dropped} dropped, {feed.Coalesced} coalesced, {feed.SequenceGaps} sequence gaps, {feed.StaleEvents} stale, {feed.Reconnects} reconnects · Audio: {feed.AudioDeferred} deferred, {feed.AudioDropped} dropped"
            : "";
        void RefreshRuntime()
        {
            SyncSelection();
            runtime.Text = localOutput?.Exception?.GetBaseException().Message ?? followLog?.Exception?.GetBaseException().Message ??
            $"{libraryStatus} · {(playGate.Profiling ? "Profiling in progress" : playGate.Busy ? "Profiling paused" : "Offline profiling available")} · {WirelessPanel.Samples?.Dropped ?? 0} observations dropped" + TransportStatus();
        }
        timer.Tick += (_, _) => RefreshRuntime();
        Refresh(); RefreshRuntime(); timer.Start();
        dialog.Closed += (_,_)=>{timer.Stop();refreshGames=null;inspectSelection?.Cancel();inspectSelection?.Dispose();};
        return dialog;
    }
}
