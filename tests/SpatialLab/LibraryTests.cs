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

            // Stale Steam library entries must not shadow a real moved install;
            // two existing candidates are explicitly unresolved.
            string other=Path.Combine(root,"other-library");
            Directory.CreateDirectory(Path.Combine(other,"steamapps","common","actual"));
            File.WriteAllText(Path.Combine(apps,"libraryfolders.vdf"),$"\"path\" \"{other.Replace("\\","\\\\")}\"");
            string duplicate=Path.Combine(other,"steamapps","appmanifest_42.acf");
            File.WriteAllText(duplicate,"\"appid\" \"42\" \"name\" \"Example Game\" \"buildid\" \"124\" \"installdir\" \"actual\"");
            var moved=GameLibrary.Steam(steam).Single();
            Assert(moved.Folder==Path.Combine(other,"steamapps","common","actual"),"valid moved Steam install wins over stale record");
            moved.RequireCurrentBuild();
            Directory.CreateDirectory(Path.Combine(apps,"common","old"));
            File.WriteAllText(Path.Combine(apps,"appmanifest_42.acf"),"\"appid\" \"42\" \"name\" \"Example Game\" \"buildid\" \"123\" \"installdir\" \"old\"");
            var unresolved=GameLibrary.Steam(steam).Single();
            Assert(unresolved.Folder==null && unresolved.Build=="","ambiguous installation must not select arbitrary folder");
            try {unresolved.RequireCurrentBuild();throw new InvalidOperationException("ambiguous build accepted");}catch(IOException){}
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
            var manual=new Catalog(Path.Combine(root,"manual-library"));
            string oldPath=Path.Combine(root,"oldgame","game.exe"),newPath=Path.Combine(root,"newgame","game.exe");
            Directory.CreateDirectory(Path.GetDirectoryName(oldPath)!);Directory.CreateDirectory(Path.GetDirectoryName(newPath)!);
            File.WriteAllText(oldPath,"fixture executable");
            var original=Game.Manual(oldPath);
            manual.Change(original,false);
            store.Save(original.Id,SpatialProfile.Universal with {GameId=original.Id,Build=original.Build});
            File.Move(oldPath,newPath);
            var unavailable=manual.Manual().Single();
            Assert(unavailable.Id==original.Id&&unavailable.Build=="","missing manual entry remains discoverable but invalid");
            try {unavailable.RequireCurrentBuild();throw new InvalidOperationException("unavailable game activated");}catch(InvalidDataException){}
            var replacement=Game.Manual(newPath);
            manual.Relocate(unavailable,replacement);
            Assert(manual.Manual().Single()==replacement&&store.Load(original.Id)!=null&&store.Load(replacement.Id)==null,
                "explicit relocation keeps old profile without silently activating it under new identity");
            Console.WriteLine("PASS library tests: Steam discovery, explicit manual relocation, profile save/load/backup, invalid ids");
        }
        finally { if (Directory.Exists(root)) Directory.Delete(root, recursive: true); }
    }

    private static void Assert(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException("Library test failed: " + message);
    }
}
