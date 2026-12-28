using System.Text.Json;
using System.Security.Cryptography;

namespace HapticBridge.Core.Spatial;

public sealed record Capabilities(bool GameLoopback, bool DigLog, string Output, bool HardwareConnected, EventAdapter? DeveloperFeed = null);
public sealed record Asset(string Format, long Bytes, string PrefixHash, Feature[]? Spectrum);
public sealed record Measurements(double LeftRms, double RightRms, int Peak, int Limited, double MicrosecondsPerBlock);

public static class ProfilingSdk
{
    public static Asset[] Assets(Game game, CancellationToken stop)
    {
        if (game.Folder == null) return [];
        string dir = Files.PlainDirectory(game.Folder);
        var options = new EnumerationOptions
        {
            RecurseSubdirectories = true,
            MaxRecursionDepth = 3,
            AttributesToSkip = FileAttributes.ReparsePoint,
            IgnoreInaccessible = true
        };
        var assets = new List<Asset>();
        foreach (string path in Directory.EnumerateFiles(dir, "*", options).Take(3000))
        {
            stop.ThrowIfCancellationRequested();
            var ext = Path.GetExtension(path).ToLowerInvariant();
            if (ext is not (".wav" or ".bank" or ".bnk" or ".ogg" or ".wem")) continue;
            try
            {
                Files.PlainDirectory(Path.GetDirectoryName(path)!);
                if (new FileInfo(path).LinkTarget != null) continue;
                using var stream = File.OpenRead(path);
                byte[] header = new byte[(int)Math.Min(4096, stream.Length)];
                stream.ReadExactly(header);
                Feature[]? spectrum = null;
                if (ext == ".wav")
                {
                    try
                    {
                        var samples = DiagnosticLab.Wave(path,maxSeconds:1);
                        var engine = new SpatialEngine(SpatialProfile.Universal);
                        var output = new short[480];
                        double peak = 0;
                        for (int i = 0; i < Math.Min(80, samples.Length / 480); i++)
                        {
                            var ev = engine.Render(samples.AsSpan(i * 480, 480), output);
                            if (ev.Bass > peak) { peak = ev.Bass; spectrum = engine.Features.ToArray(); }
                        }
                    }
                    catch (InvalidDataException) { }
                }
                assets.Add(new(ext, stream.Length, Convert.ToHexString(SHA256.HashData(header))[..16], spectrum));
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            if (assets.Count == 12) break;
        }
        return assets.ToArray();
    }

    public static Measurements Replay(SpatialProfile profile, IEnumerable<Sample> samples)
    {
        var watch = System.Diagnostics.Stopwatch.StartNew();
        double l = 0, r = 0;
        int peak = 0, limited = 0, blocks = 0;
        short[] output = new short[480];
        foreach (var sample in samples.Take(32))
        {
            // Isolate independent attacks instead of joining unrelated pieces into a waveform.
            new SpatialEngine(profile).Render(sample.Pcm, output, sample.Event is { } e ? [e] : [], 0);
            blocks++;
            for (int i = 0; i < 480; i += 2)
            {
                int a = output[i], b = output[i + 1];
                l += a * a; r += b * b;
                int max = Math.Max(Math.Abs(a), Math.Abs(b));
                peak = Math.Max(peak, max);
                if (max > 0 && max >= (int)(16000 * profile.Strength)) limited++;
            }
        }
        int count = Math.Max(1, blocks * 240);
        return new(Math.Sqrt(l / count), Math.Sqrt(r / count), peak, limited, watch.Elapsed.TotalMicroseconds / Math.Max(1, blocks));
    }

    // Explicit event labels/pans carry author-declared evidence. They are not a
    // held-out acoustic recognition corpus; do not force output for unknown audio.
    public static void ValidateObservedEvents(SpatialProfile candidate, SpatialProfile baseline, IEnumerable<Sample> samples)
    {
        foreach (var sample in samples.Take(8))
        {
            if (sample.Event is not { } ev) continue;
            var a = Replay(candidate with { Strength = .35 }, [sample]);
            var b = Replay(baseline with { Strength = .35 }, [sample]);
            if (b.Peak > 100 && a.Peak < b.Peak * .45)
                throw new InvalidDataException("Lost an established observed event: " + ev.Id);
            if (ev.Pan is > .7 && b.RightRms > 2 * b.LeftRms && b.Peak > 100 &&
                a.LeftRms > .8 * a.RightRms)
                throw new InvalidDataException("Lost rightward event direction: " + ev.Id);
            if (ev.Pan is < -.7 && b.LeftRms > 2 * b.RightRms && b.Peak > 100 &&
                a.RightRms > .8 * a.LeftRms)
                throw new InvalidDataException("Lost leftward event direction: " + ev.Id);
        }
    }

    public static bool ValidKnowledge(KnowledgeCue[]? cues) => cues==null ||
        cues.Length<=32 && cues.All(c=>c!=null && c.Key is {Length:>0 and <=48} &&
            System.Text.RegularExpressions.Regex.IsMatch(c.Key,@"\A[0-9A-F-]+\z") &&
            Enum.IsDefined(c.Band) && Enum.IsDefined(c.Category) &&
            c.Energy is >=0 and <=1 && c.Pan is >=-1 and <=1 && c.Confidence is >=0 and <=1 &&
            c.Peak is >=0 and <=16000 && c.LeftRms is >=0 and <=16000 && c.RightRms is >=0 and <=16000 &&
            (c.EventId==null && c.Provenance==null && c.Level==null ||
                c.EventId!=null && ProgramGraph.ValidId(c.EventId) && c.Level is >0 and <=1 &&
                c.Provenance is "HB_DIG_V1" or "Minetest.devtest.cue-v2" or "AuthorizedFeed.Generic" or
                    "AuthorizedFeed.FmodStudio" or "AuthorizedFeed.Wwise" or "AuthorizedFeed.OpenAL"));

    public static KnowledgeCue[] Knowledge(SpatialProfile profile,IEnumerable<Sample> samples,KnowledgeCue[]? previous)
    {
        var fresh=new List<KnowledgeCue>();
        foreach(var sample in samples.Take(8))
        {
            int band=Signature.Strongest(sample.Bands);var f=sample.Bands[band];
            var e=sample.Event;var metrics=Replay(profile with {Strength=.35},[sample]);
            fresh.Add(new(sample.Key,e!=null?SourceBand.Event:(SourceBand)band,e?.Category??f.Class,
                Math.Round(f.Energy,4),Math.Round(e?.Pan??f.Pan,3),Math.Round(e?.Confidence??f.Direct,3),
                metrics.Peak,Math.Round(metrics.LeftRms,2),Math.Round(metrics.RightRms,2),
                e?.Id,e?.Provenance,e?.Level));
        }
        return fresh.Concat(ValidKnowledge(previous)?previous??[]:[]).DistinctBy(x=>x.Key).Take(32).ToArray();
    }

    public static void ValidateLearnedEvents(SpatialProfile candidate,SpatialProfile baseline,KnowledgeCue[]? cues)
    {
        if(!ValidKnowledge(cues))throw new InvalidDataException("Invalid prior knowledge");
        // Rebuild only explicitly authored normalized events, not arbitrary
        // acoustic PCM from a feature signature. Prior acoustic summaries
        // guide investigation but cannot establish real source identity.
        foreach(var cue in cues??[])
        {
            if(cue.EventId==null)continue;
            var ev=new Emitter(cue.EventId,1,Phase.Start,0,cue.Category,cue.Pan,cue.Confidence,cue.Level!.Value,cue.Provenance!);
            ValidateObservedEvents(candidate,baseline,[new Sample(cue.Key,new Feature[4],new short[480],ev)]);
        }
    }

    // Validate the same small JSON-schema subset supplied to constrained decoding, even for alternate workers.
    public static bool Accepts(JsonElement spec, JsonElement value)
    {
        if (spec.TryGetProperty("anyOf", out var alternatives))
            return alternatives.EnumerateArray().Any(option => Accepts(option, value));
        if (spec.TryGetProperty("enum", out var choices))
            return value.ValueKind == JsonValueKind.String && choices.EnumerateArray().Any(option => option.GetString() == value.GetString());
        return spec.GetProperty("type").GetString() switch
        {
            "object" => value.ValueKind == JsonValueKind.Object &&
                spec.GetProperty("required").EnumerateArray().All(key => value.TryGetProperty(key.GetString()!, out _)) &&
                value.EnumerateObject().All(field => spec.GetProperty("properties").TryGetProperty(field.Name, out var definition) && Accepts(definition, field.Value)),
            "integer" => value.ValueKind == JsonValueKind.Number && value.TryGetInt32(out _),
            "number" => value.ValueKind == JsonValueKind.Number && value.TryGetDouble(out double result) && double.IsFinite(result),
            _ => false
        };
    }
}
