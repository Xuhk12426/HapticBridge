using System.Globalization;

namespace HapticBridge.Core.Spatial;

/// <summary>Private Minetest 5.6 devtest worlds only. The world must be offline during changes.</summary>
public static class DigAdapter
{
    // Never send absolute coordinates, names, node metadata or chat to the log.
    private const string Script = """
        local last = 0
        minetest.register_on_dignode(function(pos, node, player)
            if not player or not player:is_player() then return end
            local now = minetest.get_us_time()
            if now - last < 50000 then return end
            last = now
            local p = player:get_pos()
            local x, z = pos.x - p.x, pos.z - p.z
            local radius = math.sqrt(x*x + z*z)
            if radius < 0.01 then return end
            local yaw = player:get_look_horizontal()
            local pan = (x*math.cos(yaw) + z*math.sin(yaw)) / radius
            minetest.log("action", string.format("HB_DIG_V1 %.5f", pan))
        end)
        """;

    public static string Manage(string world, string operation)
    {
        var root = new DirectoryInfo(world);
        for (var p = root; p != null; p = p.Parent)
            if (p.Attributes.HasFlag(FileAttributes.ReparsePoint)) throw new IOException("Linked path");
        var settings = new FileInfo(Path.Combine(root.FullName, "world.mt"));
        if (!settings.Exists || settings.Length > 65536 || settings.LinkTarget != null ||
            !File.ReadLines(settings.FullName).Any(line => line.Trim() == "gameid = devtest"))
            throw new InvalidDataException("Expected a private devtest world");
        var mods = new DirectoryInfo(Path.Combine(root.FullName, "worldmods"));
        if (!mods.Exists || mods.Attributes.HasFlag(FileAttributes.ReparsePoint))
            throw new IOException("Expected existing local worldmods directory");
        var target = Path.Combine(mods.FullName, "hapticbridge");
        var stage = Path.Combine(mods.FullName, ".hb-" + Guid.NewGuid().ToString("N"));
        bool Clean(string dir)
        {
            if (File.GetAttributes(dir).HasFlag(FileAttributes.ReparsePoint)) return false;
            var entries = Directory.EnumerateFileSystemEntries(dir).Take(2).ToArray();
            return entries.Length == 1 && Path.GetFileName(entries[0]) == "init.lua" &&
                new FileInfo(entries[0]) is { LinkTarget: null, Length: < 4096 } &&
                File.ReadAllText(entries[0]) == Script;
        }
        if (operation == "install")
        {
            if (Directory.Exists(target) || File.Exists(target)) throw new IOException("Mod conflict");
            Directory.CreateDirectory(stage);
            using (var writer = new StreamWriter(File.Open(Path.Combine(stage,"init.lua"), FileMode.CreateNew)))
                writer.Write(Script);
            if (!Clean(stage)) throw new IOException("Staging verification failed");
            Directory.Move(stage, target);
            return "Installed HB_DIG_V1";
        }
        if (!Clean(target)) throw new IOException("Mod changed. Leave it intact for manual review.");
        if (operation == "verify") return "Verified HB_DIG_V1";
        if (operation != "remove") throw new ArgumentException("Unknown operation");
        Directory.Move(target, stage);
        if (!Clean(stage)) throw new IOException($"Changed during removal. Inspect {stage}");
        File.Delete(Path.Combine(stage, "init.lua"));
        Directory.Delete(stage);
        return "Removed HB_DIG_V1";
    }

    public static double Parse(string message)
    {
        const string marker = "HB_DIG_V1 ";
        if (message.StartsWith(marker, StringComparison.Ordinal) && message.Length <= 24 &&
            double.TryParse(message.AsSpan(marker.Length), NumberStyles.Float, CultureInfo.InvariantCulture, out var pan)
            && pan is >= -1 and <= 1) return pan;
        throw new InvalidDataException("Invalid dig direction");
    }
}
