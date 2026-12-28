using HapticBridge.Audio.Wasapi;
using HapticBridge.Core.Spatial;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private sealed record Grant(string Device, Game Game, CompanionGameControl.Entry Entry);
    private volatile Grant[] grants = [];
    private long nextLaunch;
    private void ConnectCatalog()
    {
        CompanionGameControl.IsEnabledForDevice = device => device != "legacy" && grants.Any(g => g.Device == device);
        CompanionGameControl.GetCatalogForDevice = device => grants.Where(g => g.Device == device).Select(g => g.Entry).ToArray();
        CompanionGameControl.Apply = command =>
        {
            var grant = grants.FirstOrDefault(g => g.Device == command.DeviceId && g.Game.Id == command.GameId);
            if (grant == null || command.Launch && !grant.Entry.LaunchEnabled) return false;
            Dispatcher.UIThread.Post(async () =>
            {
                try
                {
                    if (!grants.Contains(grant) || !library.Contains(grant.Game) || gamesStop.IsCancellationRequested) return;
                    var game = grant.Game;
                    if (command.Launch)
                    {
                        if (Environment.TickCount64 < nextLaunch) return;
                        nextLaunch = Environment.TickCount64 + 30000;
                        await Launch(game);
                    }
                    else
                    {
                        Files.Save(PrefPath(game), Pref(game) with { Strength = command.Strength, Enabled = command.UniversalSpatial, Local = false, LegacySpatial = false });
                        if (activeId == game.Id) await Activate(game);
                    }
                    libraryStatus = "Companion request applied · " + game.Title;
                }
                catch (Exception error) { libraryStatus = error.Message; }
            });
            return true;
        };
    }
}
