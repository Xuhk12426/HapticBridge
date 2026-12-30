using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Spatial;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private sealed record Grant(string Device, Game Game, CompanionGameControl.Entry Entry);
    private volatile Grant[] grants = [];
    private long nextLaunch;
    private CompanionGameControl.Entry WithSettings(CompanionGameControl.Entry entry,Game game,string? status=null)
    {
        try
        {
            var pref=Pref(game);
            double strength=pref.Strength??Pref(Game.Desktop).Strength??.35;
            if(!double.IsFinite(strength)||strength is <0 or >1)throw new InvalidDataException("Invalid haptic strength");
            var mode=!pref.Enabled?CompanionGameControl.PlaybackMode.Off:
                pref.LegacySpatial?CompanionGameControl.PlaybackMode.LegacyV1:
                pref.Local?CompanionGameControl.PlaybackMode.LocalSpatial:CompanionGameControl.PlaybackMode.WirelessSpatial;
            return entry with {Status=status??entry.Status,CurrentStrength=(int)Math.Round(strength*100),CurrentMode=mode};
        }
        catch(Exception error) when(error is IOException or UnauthorizedAccessException or System.Text.Json.JsonException or InvalidDataException)
        {return entry with {Status="PC settings unavailable",CurrentStrength=null,CurrentMode=null};}
    }
    private void RefreshCompanionSettings(Game game,string? status=null)
    {
        // Desktop changes can affect inherited strength for every game.
        grants=[..grants.Select(g=>game==Game.Desktop||g.Game.Id==game.Id
            ? g with {Entry=WithSettings(g.Entry,g.Game,game==Game.Desktop?null:status)}:g)];
        refreshGameCompatibility?.Invoke(game);
    }
    private void ConnectCatalog()
    {
        CompanionGameControl.IsEnabledForDevice = device => device != "legacy" && grants.Any(g => g.Device == device);
        CompanionGameControl.GetCatalogForDevice = device =>
        {
            string? wait=playGate.Profiling?ProfilingInProgressException.WaitMessage:
                playGate.Maintenance?MaintenanceInProgressException.WaitMessage:null;
            return grants.Where(g => g.Device == device).Select(g => wait!=null
                ? g.Entry with { LaunchEnabled = false, Status = wait }
                : g.Entry).ToArray();
        };
        CompanionGameControl.Apply = command =>
        {
            var grant = grants.FirstOrDefault(g => g.Device == command.DeviceId && g.Game.Id == command.GameId);
            if (!command.IsAuthorized || grant == null || playGate.Profiling || playGate.Maintenance || command.Launch && !grant.Entry.LaunchEnabled) return false;
            Dispatcher.UIThread.Post(async () =>
            {
                try
                {
                    // Re-check the current authorization at actual dispatch;
                    // a status refresh must not invalidate unrelated queued updates.
                    var current=grants.FirstOrDefault(g=>g.Device==command.DeviceId && g.Game.Id==command.GameId &&
                        g.Game.Build==grant.Game.Build && (!command.Launch || g.Entry.LaunchEnabled));
                    if (!command.IsAuthorized || current==null || playGate.Profiling || playGate.Maintenance || !library.Contains(current.Game) || gamesStop.IsCancellationRequested) return;
                    var game = current.Game;
                    if (command.Launch)
                    {
                        if (playGate.Profiling || playGate.Maintenance || Environment.TickCount64 < nextLaunch) return;
                        nextLaunch = Environment.TickCount64 + 30000;
                        await Launch(game, () => command.IsAuthorized && grants.Any(g => g.Device==command.DeviceId &&
                            g.Game.Id==game.Id && g.Game.Build==game.Build && g.Entry.LaunchEnabled));
                    }
                    else
                    {
                        if (!command.IsAuthorized) return;
                        Files.Save(PrefPath(game), Pref(game) with { Strength = command.Strength, Enabled = command.UniversalSpatial, Local = false, LegacySpatial = false });
                        RefreshCompanionSettings(game,"Settings saved on PC");
                        if (activeId == game.Id) await Activate(game);
                    }
                    // Status is a host observation, not a per-command acknowledgement.
                    RefreshCompanionSettings(game,command.Launch?"Launch requested on PC":"Settings saved on PC");
                    libraryStatus = "Companion request applied · " + game.Title;
                }
                catch (Exception error) { libraryStatus = error.Message; }
            });
            return true;
        };
    }
}
