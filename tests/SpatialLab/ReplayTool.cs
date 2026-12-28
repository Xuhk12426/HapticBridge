using System.Text.Json;
using HapticBridge.Core.Spatial;

internal static class ReplayTool
{
    public static void Run(string action)
    {
        var buffer = new char[8193];
        int size = Console.In.ReadBlock(buffer, 0, buffer.Length);
        var profile = size == 0 ? SpatialProfile.Default : SpatialProfile.Parse(new string(buffer, 0, size));
        double factor = action switch
        {
            "baseline" => 1, "gentle" => .9, "moderate" => .75, "strong" => .6,
            _ => throw new InvalidDataException("Unsupported action")
        };
        var candidate = profile with
        {
            Voices = profile.Voices.Select(v => v.Match == Texture.Sustained ?
                v with { Gain = v.Gain * factor } : v).ToArray()
        };
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            Profile = candidate, Score = ProfileLab.Replay(candidate)
        }, SpatialProfile.Options));
    }
}
