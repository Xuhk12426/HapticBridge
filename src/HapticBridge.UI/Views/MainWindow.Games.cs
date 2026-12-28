using System.Diagnostics;
using System.IO;
using Avalonia.Platform.Storage;
using HapticBridge.Core.Spatial;

namespace HapticBridge.UI.Views;

public partial class MainWindow
{
    private readonly List<Game> manualGames = [];
    private Game selectedGame = Game.Desktop;

    private async void OpenGames(object? sender, RoutedEventArgs args)
    {
        var store = new ProfileStore(Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "HapticBridge", "SpatialPrototype"));
        var list = new ListBox { MinHeight = 130 };
        var search = new TextBox { PlaceholderText = "Search Steam and local games" };
        var details = new TextBlock { TextWrapping = TextWrapping.Wrap };
        var status = new TextBlock { TextWrapping = TextWrapping.Wrap };
        var strength = new Slider { Minimum = 0, Maximum = 100, Value = 35 };
        var level = new TextBlock();
        void UpdateLevel() => level.Text = $"Universal Spatial strength  ·  {strength.Value:F0}%";
        strength.ValueChanged += (_, _) => UpdateLevel();
        UpdateLevel();
        var dialog = new Window
        {
            Title = "Game library", Width = 580, Height = 670, MinHeight = 500, MinWidth = 410,
            WindowStartupLocation = WindowStartupLocation.CenterOwner
        };
        var games = new List<Game> { Game.Desktop };
        games.AddRange(manualGames);
        SpatialProfile current = SpatialProfile.Default;
        void Refresh(Game? select = null)
        {
            list.ItemsSource = games.Where(g => g.Title.Contains(search.Text ?? "", StringComparison.OrdinalIgnoreCase)).ToList();
            list.SelectedItem = select ?? games.FirstOrDefault(g => g.Title.Contains(search.Text ?? "", StringComparison.OrdinalIgnoreCase));
        }
        search.TextChanged += (_, _) => Refresh();
        list.SelectionChanged += (_, _) =>
        {
            if (list.SelectedItem is not Game game) return;
            selectedGame = game;
            details.Text = $"{game.Id}   {game.Build}   {game.Launch}";
            current = SpatialProfile.Default;
            try
            {
                var saved = store.Load(game.Id);
                current = saved ?? current;
                status.Text = saved is null ? "Default profile" : "Saved profile loaded";
            }
            catch (Exception e) { status.Text = e.Message; }
            strength.Value = current.Strength * 100;
        };
        Button ActionButton(string label, Action<Game> action)
        {
            var button = new Button { Content = label, Margin = new Thickness(0, 0, 8, 6) };
            button.Click += (_, _) =>
            {
                if (list.SelectedItem is not Game game) return;
                try { action(game); }
                catch (Exception e) { status.Text = e.Message; }
            };
            return button;
        }
        var add = new Button { Content = "Add EXE for this session" };
        add.Click += async (_, _) =>
        {
            try
            {
                var files = await dialog.StorageProvider.OpenFilePickerAsync(new() { Title = "Choose trusted game executable" });
                if (files.FirstOrDefault()?.TryGetLocalPath() is not string path) return;
                var game = Game.Manual(path);
                if (!games.Contains(game)) { manualGames.Add(game); games.Add(game); }
                search.Text = "";
                Refresh(game);
            }
            catch (Exception e) { status.Text = e.Message; }
        };
        var observe = new CheckBox { Content = "Keep aggregate bass counts in memory for tuning" };
        var actions = new WrapPanel();
        actions.Children.Add(ActionButton("Save & arm", game =>
        {
            var profile = current with { Strength = strength.Value / 100 };
            store.Save(game.Id, profile);
            WirelessPanel.ObserveGame = observe.IsChecked == true ? game.Id : null;
            WirelessPanel.NextSpatial = current = profile;
            status.Text = $"{game.Title} armed. Apply settings in Wireless (standalone) before playing.";
        }));
        actions.Children.Add(ActionButton("Native only", _ =>
        {
            WirelessPanel.ObserveGame = null;
            WirelessPanel.NextSpatial = null;
            status.Text = "Spatial disabled for the next session. Apply settings in Wireless.";
        }));
        actions.Children.Add(ActionButton("Restore previous", game =>
        {
            var previous = store.Load(game.Id, true) ?? throw new InvalidDataException("No previous profile.");
            store.Save(game.Id, previous);
            current = previous;
            strength.Value = previous.Strength * 100;
            status.Text = "Restored. Save & arm to use it.";
        }));
        actions.Children.Add(ActionButton("Tune bass", game =>
        {
            if (WirelessPanel.LastSession is not { } evidence || evidence.GameId != game.Id)
                throw new InvalidOperationException("Stop an observed wireless session for this game first.");
            var baseline = store.Load(game.Id) ?? throw new InvalidDataException("Missing profile");
            var candidate = ProfileLab.Tune(baseline, evidence);
            store.Save(game.Id, candidate);
            WirelessPanel.LastSession = null;
            current = candidate;
            strength.Value = candidate.Strength * 100;
            status.Text = $"Tuned from {evidence.Blocks} blocks. Save & arm to use it.";
        }));
        actions.Children.Add(ActionButton("Clear counts", _ =>
        {
            WirelessPanel.LastSession = null;
            status.Text = "Previous counts cleared. Stop any running session to finish collection.";
        }));
        actions.Children.Add(ActionButton("Launch", game =>
        {
            if (game.Launch is null) { status.Text = "Desktop requires no launch."; return; }
            bool steam = game.Id.StartsWith("steam-");
            using var process = Process.Start(new ProcessStartInfo(game.Launch)
            {
                UseShellExecute = steam, WorkingDirectory = steam ? "" : Path.GetDirectoryName(game.Launch)!
            });
            status.Text = "Launch requested. Wireless settings remain unchanged.";
        }));
        var footer = new StackPanel { Spacing = 10, Children =
        {
            details, level, strength,
            new TextBlock { TextWrapping = TextWrapping.Wrap, Text =
                "Experimental · Standalone wireless uses all audio on the default 48 kHz stereo output. The armed profile stays active across games until you change it and restart the listener." },
            observe, actions, status
        }};
        var header = new StackPanel { Spacing = 10, Children = { search, add } };
        DockPanel.SetDock(header, Dock.Top);
        DockPanel.SetDock(footer, Dock.Bottom);
        dialog.Content = new DockPanel { Margin = new Thickness(22), Children = { header, footer, list } };
        Refresh(Game.Desktop);
        dialog.Opened += async (_, _) =>
        {
            try
            {
                var discovered = await Task.Run(() => GameLibrary.Steam(
                    Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Valve\Steam", "SteamPath", "") as string ?? "")
                    .OrderBy(g => g.Title).ToList());
                games.AddRange(discovered);
                Refresh(selectedGame);
            }
            catch (Exception e) { status.Text = e.Message; }
        };
        await dialog.ShowDialog(this);
    }
}
