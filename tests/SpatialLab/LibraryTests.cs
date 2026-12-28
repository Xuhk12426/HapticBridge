using HapticBridge.Core.Spatial;

public static class LibraryTests
{
    public static void Run()
    {
        var root = Path.Combine(Path.GetTempPath(), "hb-library-tests-" + Guid.NewGuid().ToString("N"));
        var steam = Path.Combine(root, "steam");
        try
        {
            var apps = Path.Combine(steam, "steamapps");
            Directory.CreateDirectory(apps);
            File.WriteAllText(Path.Combine(apps, "appmanifest_42.acf"), "\"AppState\" { \"appid\" \"42\" \"name\" \"Example Game\" \"buildid\" \"123\" }");
            var games = GameLibrary.Steam(steam).ToArray();
            Assert(games.Length == 1 && games[0].Id == "steam-42" && games[0].Title == "Example Game", "Steam discovery");

            var store = new ProfileStore(Path.Combine(root, "profiles"));
            var initial = SpatialProfile.Default;
            store.Save("steam-42", initial);
            Assert(store.Load("steam-42") is not null, "profile load after save");
            var updated = initial with { Strength = .5 };
            store.Save("steam-42", updated);
            Assert(store.Load("steam-42")?.Strength == updated.Strength, "profile update");
            Assert(store.Load("steam-42", previous: true)?.Strength == initial.Strength, "profile rollback backup");
            Assert(store.Load("missing") is null, "missing profile");
            foreach (var id in new[] { "../escape", "UPPER", "", "bad/name" })
            {
                var rejected = false;
                try { store.Load(id); } catch (InvalidDataException) { rejected = true; }
                Assert(rejected, $"reject invalid profile id '{id}'");
            }
            Console.WriteLine("PASS library tests: Steam discovery, profile save/load/backup, invalid ids");
        }
        finally { if (Directory.Exists(root)) Directory.Delete(root, recursive: true); }
    }

    private static void Assert(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException("Library test failed: " + message);
    }
}
