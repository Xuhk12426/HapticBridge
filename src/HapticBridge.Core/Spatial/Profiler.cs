using System.Diagnostics;
using System.Text.Json;
using System.Text;
using System.Security.Cryptography;

namespace HapticBridge.Core.Spatial;

public static class Validation
{
    public static string Check(SpatialProfile candidate, SpatialProfile baseline)
    {
        candidate.Validate();
        var neutral = candidate with { Strength = .35 };
        var before = ProfileLab.Replay(baseline with { Strength = .35 });
        var after = ProfileLab.Replay(neutral);
        if (after.Attack < Math.Max(50, before.Attack * .7)) throw new InvalidDataException("Weak attack. Preserve Low impact, lower threshold or shorten attack.");
        if (after.Leakage > .08) throw new InvalidDataException("Right leakage on hard left. Restore stereo and width.");
        if (after.Tail > Math.Max(900, before.Tail * 1.15)) throw new InvalidDataException("Excess sustained RMS. Increase engine threshold.");
        var engine = new SpatialEngine(neutral);
        short[] x = new short[480], y = new short[480];
        double l = 0, r = 0;
        for (int b = 0; b < 12; b++)
        {
            for (int i = 0; i < 240; i++) x[i * 2 + 1] = (short)(9300 * Math.Sin(Math.Tau * (b * 240 + i) * 83 / 48000));
            engine.Render(x, y);
            for (int i = 0; i < 480; i += 2) { l += Math.Abs((int)y[i]); r += Math.Abs((int)y[i + 1]); }
        }
        if (r < 10000 || l > r * .3) throw new InvalidDataException("Lost right-hand attack on held-out 83 Hz. Restore Low impact.");
        engine = new(neutral);
        Array.Clear(x);
        for (int b = 0; b < 24; b++)
        {
            for (int i = 0; i < 240; i++) x[i * 2] = x[i * 2 + 1] = (short)(8000 * Math.Sin(Math.Tau * (b * 240 + i) * 2400 / 48000));
            engine.Render(x, y);
            if (y.Any(n => Math.Abs((int)n) > 600)) throw new InvalidDataException("Bright tone false positive. Remove high band or increase threshold.");
        }
        return $"pass attack {after.Attack:F0} tail {after.Tail:F0} leakage {after.Leakage:F3}, right 83Hz and bright veto; {RegressionCorpus.Check(candidate, baseline)}";
    }
}

// Compact derived features and authored event identity only. No recorded
// audio, timestamps, listener coordinates, game text or player identifiers.
public sealed record KnowledgeCue(string Key,SourceBand Band,Sound Category,double Energy,double Pan,double Confidence,
    int Peak,double LeftRms,double RightRms,string? EventId=null,string? Provenance=null,double? Level=null,double[]? Spectrum=null,bool PanKnown=true);
// Bounded structured failure history, not an inference transcript. Evidence
// hashes bind a rejection to the exact observed data and renderer build.
public sealed record RejectedAttempt(string Candidate,string Operation,string Evidence,string Description,string Reason);
public sealed record Decision(string Build, SpatialProfile Candidate, string Feedback, int Revisions, string[]? Signatures = null,
    string? StartingProfile = null,KnowledgeCue[]? Cues=null,RejectedAttempt[]? Rejected=null,
    int? HoldoutSeed=null,bool HoldoutPassed=false);
public sealed record PendingProfileCommit(string Build, string StartingProfile, Decision Decision, Dictionary<string, string> Receipts);
public sealed class Profiler(string root, Game game, string package, Action<string> progress, Func<IProfilerWorker>? workerFactory = null, Capabilities? capabilities = null)
{
    private static string Skill(string name)
    {
        var asm = typeof(Profiler).Assembly;
        string resource = asm.GetManifestResourceNames().Single(x => x.EndsWith("." + name + ".md", StringComparison.Ordinal));
        using var reader = new StreamReader(asm.GetManifestResourceStream(resource)!);
        return reader.ReadToEnd();
    }

    public sealed record Inventory(string Id,string Build,Dictionary<string,int> assets,string access, AuthorizedGameDescriptor? DeclaredExporter=null, EngineVersionHint[]? VersionHints=null);
    public static Inventory Inspect(Game game,CancellationToken stop=default)
    {
        var assets = new Dictionary<string, int>();
        var discovered = new List<string>();
        if (game.Folder != null)
        {
            string dir = Files.PlainDirectory(game.Folder);
            var options = new EnumerationOptions
            {
                RecurseSubdirectories = true,
                MaxRecursionDepth = 3,
                AttributesToSkip = FileAttributes.ReparsePoint,
                IgnoreInaccessible = true
            };
            foreach (string f in Directory.EnumerateFiles(dir, "*", options).Take(3000))
            {
                stop.ThrowIfCancellationRequested();
                discovered.Add(f);
                string ext = Path.GetExtension(f).ToLowerInvariant();
                string name = Path.GetFileName(f).ToLowerInvariant();
                string? tag = ext switch
                {
                    ".bank" or ".bnk" or ".wav" or ".ogg" or ".wem" => ext,
                    ".dll" or ".so" when name.Contains("fmod") => "FMOD library hint",
                    ".dll" or ".so" when name.Contains("wwise") || name.Contains("aksoundengine") => "Wwise library hint",
                    ".dll" or ".so" when name.Contains("openal") => "OpenAL library hint",
                    ".dll" when name.StartsWith("xaudio2") => "XAudio2 library hint",
                    ".dll" when name == "unityplayer.dll" => "Unity library hint",
                    ".dll" or ".so" when name.Contains("steamaudio") || name.Contains("phonon") => "Steam Audio library hint",
                    _ => null
                };
                if (tag != null) assets[tag] = assets.GetValueOrDefault(tag) + 1;
            }
        }
        return new(game.Id, game.Build, assets, "Inventory hints are not runtime capabilities. Stereo fallback, private Luanti V1/V2 log, or explicitly configured authorized Generic/FmodStudio/Wwise/OpenAL JSONL developer export. Library presence is not runtime acquisition; no proprietary bank decoding. A developer descriptor is a declaration, not verified runtime coverage.",AuthorizedGameDescriptor.Read(game),EngineVersionEvidence.Inspect(game,discovered));
    }

    private static object Choice(params string[] values) => new { type = "string", @enum = values };
    private static object Schema(object properties, params string[] required) => new { type = "object", properties, required, additionalProperties = false };
    private static object Number() => new { type = "number" };
    private static object Indices(IEnumerable<int> values) => new { type = "integer", @enum = values.Distinct().ToArray() };
    private static string Compact(object? value) => JsonSerializer.Serialize(value, SpatialProfile.Options);

    // A whole JSON result, not a prefix of a 50K character document.
    // Preserve extrema and coarse evolution from the latest window; all
    // complete windows still participate in the trusted evidence digest.
    private static string TemporalEvidence(TemporalSummary[] summaries)
    {
        static double R(double x)=>Math.Round(x,3);
        static double[][] Bands(IEnumerable<TemporalBin> bins)
        {
            var frames=bins.ToArray();
            return Enumerable.Range(0,4).Select(k=>new[]{
                R(frames.Average(b=>b.Bands[k].EnergyMean)),R(frames.Max(b=>b.Bands[k].EnergyPeak)),
                R(frames.Max(b=>b.Bands[k].FluxPeak)),R(frames.Average(b=>b.Bands[k].PanMean)),
                R(frames.Average(b=>b.Bands[k].DirectMean)),R(frames.Average(b=>b.Bands[k].CorrelationMean))}).ToArray();
        }
        var latest=summaries.FirstOrDefault();
        return Compact(new {capture="opt-in derived five-second windows, 100ms buckets; latest grouped into 500ms; mixed-stereo inferred features; no speech/music labels; separation not active",
            columns=new[]{"energyMean","energyPeak","fluxPeak","panMean","directMean","correlationMean"},
            bands=new[]{"Low","Body","Presence","Air"},
            windows=summaries.Select(x=>Bands(x.Bins)),
            latest=latest?.Bins.GroupBy(b=>b.OffsetMs/500).Select(g=>new{offsetMs=g.Key*500,bands=Bands(g)}),
            fineCenters=latest?.Fine==null?null:SpatialEngine.FineFrequencies.ToArray(),
            fineColumns=new[]{"energyMean","energyPeak","fluxMean","fluxPeak"},
            fine=latest?.Fine?.Select(f=>new[]{R(f.EnergyMean),R(f.EnergyPeak),R(f.FluxMean),R(f.FluxPeak)})});
    }

    private const int RejectionLimit=16;
    private static string DigestText(string text)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
    private static bool IsDigest(string? text)=>text!=null&&System.Text.RegularExpressions.Regex.IsMatch(text,@"\A[0-9A-F]{64}\z");
    private static string BoundedText(string text,int maximum)=>new(text.Where(c=>!char.IsControl(c)).Take(maximum).ToArray());
    private static bool ValidRejections(RejectedAttempt[]? records)=>records==null||records.Length<=RejectionLimit&&
        records.All(r=>r!=null&&IsDigest(r.Candidate)&&IsDigest(r.Operation)&&IsDigest(r.Evidence)&&
            r.Description is {Length:>0 and <=600}&&r.Reason is {Length:>0 and <=256}&&
            !r.Description.Any(char.IsControl)&&!r.Reason.Any(char.IsControl));

    // Recursively canonicalize objects, preserving the execution order of
    // arrays. Reordering fields in a nested edit does not create a new attempt.
    private static string Canonical(JsonElement input)
    {
        using var buffer=new MemoryStream();
        using(var writer=new Utf8JsonWriter(buffer))
        {
            void Write(JsonElement item)
            {
                switch(item.ValueKind)
                {
                    case JsonValueKind.Object:
                        writer.WriteStartObject();
                        foreach(var field in item.EnumerateObject().OrderBy(f=>f.Name,StringComparer.Ordinal))
                        {writer.WritePropertyName(field.Name);Write(field.Value);}
                        writer.WriteEndObject();break;
                    case JsonValueKind.Array:
                        writer.WriteStartArray();foreach(var child in item.EnumerateArray())Write(child);writer.WriteEndArray();break;
                    case JsonValueKind.Number:
                        if(item.TryGetInt64(out long integer))writer.WriteNumberValue(integer);
                        else writer.WriteNumberValue(item.GetDouble());
                        break;
                    default: item.WriteTo(writer);break;
                }
            }
            Write(input);
        }
        return Encoding.UTF8.GetString(buffer.ToArray());
    }

    // A journal is written before the active profile is replaced. Interrupted
    // activation must never publish knowledge for a different active profile.
    private static bool FinishPending(Game game, ProfileStore store, Observations cache, string journal, string knowledge, string checkpoint)
    {
        PendingProfileCommit? pending;
        try
        {
            pending = Files.Load<PendingProfileCommit>(journal);
            if (pending == null) return false;
            var decision = pending.Decision;
            static bool Digest(string? value) => value != null && System.Text.RegularExpressions.Regex.IsMatch(value, @"\A[0-9A-F]{64}\z");
            if (decision?.Candidate == null || pending.Build == null || decision.Build != pending.Build ||
                decision.StartingProfile != pending.StartingProfile || !Digest(pending.StartingProfile) ||
                decision.Feedback is not {Length:<=8192} || decision.Revisions is < 0 or > 8 ||
                pending.Receipts is null || pending.Receipts.Count > 8 ||
                pending.Receipts.Any(r => r.Key.Length > 128 || !Digest(r.Value)) ||
                (decision.Signatures is { } keys && (keys.Length > 64 || keys.Any(k => k == null || k.Length > 48))) ||
                !ProfilingSdk.ValidKnowledge(decision.Cues)||!ValidRejections(decision.Rejected)||
                (decision.HoldoutSeed.HasValue!=decision.HoldoutPassed))
                throw new InvalidDataException("Malformed profile transaction");
            decision.Candidate.Validate();
        }
        catch (Exception error) when (error is JsonException or InvalidDataException or ArgumentException or OverflowException)
        {
            // Preserve the damaged transaction for manual diagnosis, but do
            // not let it silently authorize deletion or block future setup.
            string invalid = journal + ".invalid";
            Files.PlainDirectory(Path.GetDirectoryName(journal)!);
            static bool Plain(string path)
            {
                var info=new FileInfo(path);
                return info.LinkTarget==null&&(!info.Exists||(info.Attributes&FileAttributes.ReparsePoint)==0);
            }
            if (File.Exists(journal) && Plain(journal) && Plain(invalid))
                File.Move(journal, invalid, overwrite:true); // retain one bounded, newest corrupt journal
            throw new InvalidDataException("Invalid pending profile transaction. Observations and active profile retained. Retry after recovery.", error);
        }
        bool finalized=false;
        if (pending.Build == game.Build && pending.Decision.Build == game.Build &&
            pending.Decision.Candidate.GameId == game.Id && pending.Decision.Candidate.Build == game.Build)
        {
            finalized=store.WithCurrent(game.Id, ProfileStore.Fingerprint(pending.Decision.Candidate), () =>
            {
                Files.Save(knowledge, pending.Decision);
                cache.ClearProcessed(pending.Receipts);
                File.Delete(checkpoint);
            });
        }
        // If activation never happened or the profile was rolled back, keep
        // observations and checkpoint available; do not resurrect stale learning.
        File.Delete(journal);
        return finalized;
    }

    public static async Task RecoverPending(string root, Game game)
    {
        if (!System.Text.RegularExpressions.Regex.IsMatch(game.Id, @"\A[a-z0-9A-F-]{1,80}\z"))
            throw new InvalidDataException("Invalid profile identity");
        string journal = Path.Combine(root, game.Id + ".commit");
        if (!File.Exists(journal)) return;
        var store=new ProfileStore(root);
        using var lease=store.AcquireJob(game.Id);
        if(!File.Exists(journal))return;
        game.RequireCurrentBuild();
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        FinishPending(game, store, cache, journal,
            Path.Combine(root, game.Id + ".knowledge"), Path.Combine(root, game.Id + ".checkpoint"));
    }

    public async Task<SpatialProfile> Run(CancellationToken token)
    {
        using var budget = CancellationTokenSource.CreateLinkedTokenSource(token);
        var jobClock=Stopwatch.StartNew();
        budget.CancelAfter(TimeSpan.FromMinutes(20));
        var stop = budget.Token;
        var store = new ProfileStore(root);
        using var lease=store.AcquireJob(game.Id);
        game.RequireCurrentBuild();
        string file = Path.Combine(root, game.Id + ".checkpoint");
        string knowledge = Path.Combine(root, game.Id + ".knowledge");
        string journal = Path.Combine(root, game.Id + ".commit");
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        try { FinishPending(game, store, cache, journal, knowledge, file); }
        catch (InvalidDataException error) when (!File.Exists(journal))
        { progress(error.Message); }
        var original = store.Load(game.Id);
        var startingProfile = ProfileStore.Fingerprint(original);
        var active = original?.Version == 2 && original.Build == game.Build ? original : SpatialProfile.Universal with { Strength = original?.Strength ?? .35 };
        if (capabilities?.DeveloperFeed != null) active = active.WithAuthorizedEventDefaults();
        Decision? ReadOptional(string path)
        {
            try
            {
                var decision = Files.Load<Decision>(path);
                if (decision != null)
                {
                    decision.Candidate.Validate();
                    if (!ProfilingSdk.ValidKnowledge(decision.Cues) || !ValidRejections(decision.Rejected) ||
                        (decision.HoldoutPassed&&!decision.HoldoutSeed.HasValue) || decision.Feedback is not {Length:<=8192} || decision.Revisions is <0 or >8 || decision.Candidate.GameId != game.Id || decision.Candidate.Build != game.Build ||
                        (decision.Signatures is { } keys && (keys.Length > 64 ||
                            keys.Any(s => s == null || s.Length > 48 || !System.Text.RegularExpressions.Regex.IsMatch(s, @"\A[0-9A-F-]+\z"))))) return null;
                }
                return decision;
            }
            catch (Exception error) when (error is IOException or JsonException or InvalidDataException or ArgumentException or NullReferenceException)
            {
                progress("Ignoring invalid optional profile knowledge/checkpoint. Active profile retained.");
                return null;
            }
        }
        var prior = ReadOptional(knowledge);
        if (prior?.Build != game.Build || ProfileStore.Fingerprint(prior.Candidate) != startingProfile) prior = null;
        var resume = ReadOptional(file);
        if (resume?.Build != game.Build || resume.StartingProfile != startingProfile) resume = null;
        var candidate = (resume?.Candidate ?? active) with { GameId = game.Id, Build = game.Build };
        candidate.Validate();
        var samples = cache.Read(out var receipts);
        var temporal = cache.ReadTemporal();
        var histories=cache.ReadHistories();
        string evidenceDigest=DigestText(Compact(new {game.Build,
            rendererBuild=typeof(Profiler).Assembly.ManifestModule.ModuleVersionId,capabilities,priorEvidence=prior?.Cues,
            receipts=receipts.OrderBy(r=>r.Key,StringComparer.Ordinal).ToArray(),temporalEvidence=temporal,effectHistories=histories}));
        int holdoutSeed=System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(
            SHA256.HashData(Encoding.UTF8.GetBytes("HapticBridge-activation-holdout-v1|"+evidenceDigest)));
        var failures=(prior?.Rejected??[]).Concat(resume?.Rejected??[])
            .GroupBy(r=>(r.Candidate,r.Operation,r.Evidence)).Select(g=>g.Last()).TakeLast(RejectionLimit).ToList();
        progress($"Verifying shared model · {samples.Count} unresolved snapshots");
        await using var worker = workerFactory?.Invoke() ?? new LocalWorker();
        await worker.Start(package, stop);
        string system = Skill("SKILL");
        const int EditBudget = 8, InvestigationBudget = 6, StepBudget = 16, RequestBudget = 48;
        int requests = 0,edits=0,lookups=0;
        string baseState = Compact(new
        {
            workflow = prior?.Build == game.Build ? "incremental" : "initial",
            game.Id,
            game.Build,
            previous = prior?.Build == game.Build ? prior.Feedback[..Math.Min(prior.Feedback.Length, 1800)] : null,
            signatures = prior?.Build == game.Build ? prior.Signatures : null,
            priorEvidence = prior?.Cues?.Take(12),
            temporalSummaries = temporal.Length,
            engineHistories=histories.Length,
            resuming = resume?.Build == game.Build ? resume.Feedback[..Math.Min(resume.Feedback.Length, 1800)] : null,
            observations = samples.Count
        });
        var evidence = new Dictionary<string,string>(StringComparer.Ordinal);
        var priority = new[] {"effect-histories", "observed-summary", "measured-options", "tool:inventory", "tool:spectrum", "tool:capabilities", "failed-approaches", "skill:routing", "skill:integration", "skill:tools", "baseline", "validation"};
        void Keep(string key, string value)
        {
            // Keep the newest result per tool/reference, not a growing transcript.
            evidence[key] = value.Length <= 4000 ? value : value[..4000] + " [bounded]";
        }
        void KeepFailures()
        {
            string current=ProfileStore.Fingerprint(candidate);
            Keep("failed-approaches",Compact(failures.Where(r=>r.Evidence==evidenceDigest&&r.Candidate==current)
                .TakeLast(4).Select(r=>new{r.Description,r.Reason})));
        }
        KeepFailures();
        if(histories.Length>0)Keep("effect-histories",Compact(histories.GroupBy(h=>(h.Id,h.Provenance)).Take(6).Select(g=>
        {
            var picked=g.OrderByDescending(h=>h.Complete).ThenByDescending(h=>h.Points.Length).First();
            var p=picked.Points; double peak=p.Max(x=>x.Level);
            return new{id=g.Key.Id,provenance=g.Key.Provenance,instances=g.Count(),complete=picked.Complete,
                durationMs=picked.DurationMs,peak=Math.Round(peak,4),lowestPeak=Math.Round(g.Min(h=>h.Points.Max(x=>x.Level)),4),
                peakAtMs=p.First(x=>x.Level==peak).OffsetMs,panMin=p.Where(x=>x.Pan.HasValue).Select(x=>x.Pan).DefaultIfEmpty().Min(),
                panMax=p.Where(x=>x.Pan.HasValue).Select(x=>x.Pan).DefaultIfEmpty().Max(),concurrency=p.Max(x=>x.Concurrent),
                envelope=p.Where((x,i)=>i==0||i==p.Length-1||i%Math.Max(1,p.Length/7)==0).Take(10).Select(x=>new[]{x.OffsetMs,Math.Round(x.Level,4)}),
                spectrum=p.FirstOrDefault(x=>x.Level==peak&&x.Spectrum!=null)?.Spectrum?.Select(x=>Math.Round(x,3))};
        })));
        string Context(string instruction)
        {
            var parts = new List<string> { baseState };
            int total = system.Length + instruction.Length + baseState.Length;
            foreach (string key in priority.Concat(evidence.Keys.Reverse()).Distinct(StringComparer.Ordinal))
            {
                if (!evidence.TryGetValue(key, out var value)) continue;
                if (total + value.Length + key.Length + 2 > 28000) continue;
                parts.Add(key + " " + value);
                total += value.Length + key.Length + 2;
            }
            return string.Join("\n", parts);
        }
        async Task<JsonElement> Call(string instruction, object schema)
        {
            stop.ThrowIfCancellationRequested();
            var definition = JsonSerializer.SerializeToElement(schema);
            for (int retry = 0; retry < 3; retry++)
            {
                if (++requests > RequestBudget) throw new InvalidDataException("Request budget exhausted. Resume the checkpoint.");
                string state = Context(instruction);
                if (system.Length + state.Length + instruction.Length > 30000)
                    throw new InvalidDataException("Context exhausted. Resume the checkpoint.");
                string text = await worker.Ask(system, state + "\n" + instruction, schema, stop);
                try
                {
                    if (text is not { Length: >0 and <=4096 }) throw new JsonException("Tool call exceeds limit");
                    var result = JsonSerializer.Deserialize<JsonElement>(text, SpatialProfile.Options);
                    if (ProfilingSdk.Accepts(definition, result)) return result;
                    if(result.ValueKind==JsonValueKind.Object&&result.TryGetProperty("tool",out var attempted)&&attempted.ValueKind==JsonValueKind.String&&attempted.GetString() is "reference" or "inspect")
                        progress("Repeated investigation or unavailable lookup rejected by the current bounded tool schema.");
                }
                catch (JsonException) { }
                progress("Malformed tool request. Retrying within the call budget.");
                instruction += " Reply with valid schema fields only.";
            }
            throw new InvalidDataException("Tool format retry limit reached.");
        }
        string InspectTool(string tool) => tool switch
            {
                "inventory" => Compact(Inspect(game,stop)),
                "assets" => Compact(ProfilingSdk.Assets(game, stop).Take(6).Select(a => new
                {
                    a.Format,
                    a.Bytes,
                    a.PrefixHash,a.Codec,a.Channels,a.SampleRate,
                    bands = a.Spectrum?.Select(f => Math.Round(f.Energy, 3))
                })),
                "timing" => Compact(samples.Values.Take(12).Select(s => new { s.Key, delay = Interchannel.Estimate(s.Pcm) })),
                "temporal" => TemporalEvidence(temporal),
                "effect-history" => Compact(histories.Take(3).Select(h=>new {h.Id,h.Category,h.Provenance,h.EngineVersion,h.MiddlewareVersion,h.DurationMs,h.Complete,
                    points=h.Points.Where((p,i)=>i==0||i==h.Points.Length-1||i%Math.Max(1,h.Points.Length/7)==0).Take(10)
                    .Select(p=>new{p.OffsetMs,p.Level,p.Pan,p.Confidence,p.Concurrent,p.RelativePosition,p.Units})})),
                "resources" => Compact(new
                {
                    memoryBudget = GC.GetGCMemoryInfo().TotalAvailableMemoryBytes,
                    disk = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(root))!).AvailableFreeSpace,
                    routes = 16,
                    editsRemaining = Math.Max(0,EditBudget-edits),
                    lookupsRemaining = Math.Max(0,InvestigationBudget-lookups),
                    requestsRemaining = Math.Max(0,RequestBudget-requests),
                    contextCharacterLimit=30000,
                    approximateSecondsLeft=Math.Max(0,1200-(int)jobClock.Elapsed.TotalSeconds)
                }),
                "compare" => Compact(new { before = ProfilingSdk.Replay(active, samples.Values), current = ProfilingSdk.Replay(candidate, samples.Values) }),
                "spectrum" => Compact(samples.Values.Take(8).Select((s, index) => new
                {
                    index,
                    s.Key,
                    effect = s.Event is { } e ? new { e.Id, e.Category, e.Provenance, e.Pan, e.Confidence, e.Level, e.Spectrum } : null,
                    bands = s.Bands.Select(f => new[]{
                    Math.Round(f.Energy,3),Math.Round(f.Pan,2),Math.Round(f.Direct,2),Math.Round(f.Flux,3)})
                })),
                "capabilities" => Compact(capabilities) + " " + Skill("providers"),
                _ => throw new InvalidDataException("Unsupported operation")
            };
        var plan = await Call("Plan the investigation. Choose the first tool, second tool and skill. All remaining safety checks also run.",
            Schema(new { first = Choice("inventory", "spectrum", "capabilities", "assets", "timing", "temporal", "resources", "compare"), second = Choice("inventory", "spectrum", "capabilities", "assets", "timing", "temporal", "resources", "compare"), skill = Choice("routing", "acoustics", "providers") }, "first", "second", "skill"));
        string name = plan.GetProperty("skill").GetString()!;
        if (name is not ("routing" or "acoustics" or "providers")) throw new InvalidDataException("Unsupported skill");
        Keep("skill:" + name, Skill(name));
        progress("Retrieved " + name);
        foreach (string tool in new[] { plan.GetProperty("first").GetString(), plan.GetProperty("second").GetString(), "inventory", "spectrum", "capabilities" }.Distinct()!)
        {
            stop.ThrowIfCancellationRequested();
            progress("Inspect " + tool);
            Keep("tool:" + tool, InspectTool(tool));
        }
        Keep("skill:routing", Skill("routing"));
        Keep("skill:tools", Skill("tools"));
        if(capabilities?.DeveloperFeed!=null)Keep("skill:integration",Skill("integration"));
        Keep("baseline", Compact(ProfileLab.Replay(active)));
        string feedback = resume?.Build == game.Build ? resume.Feedback : "";
        var attempts = new HashSet<string>();
        var evaluated = new HashSet<string> { ProfileStore.Fingerprint(candidate) };
        var investigations = new HashSet<string>();
        bool observedOnly=capabilities?.DeclaredExporter!=null&&capabilities.DeveloperFeed!=null&&samples.Values.Any(s=>s.Event!=null);
        var observedIndices=samples.Values.Select((s,i)=>(sample:s,index:i)).Where(x=>x.sample.Event!=null).ToArray();
        if(observedOnly)
        {
            // Actual source evidence already includes these mandatory
            // inspections. Repeating a static skill is not investigation.
            foreach(var key in evidence.Keys.Where(x=>x.StartsWith("skill:")||
                x.StartsWith("tool:")&&x!="tool:compare"))investigations.Add(key);
            Keep("observed-summary",Compact(observedIndices.Take(8).Select(x=>{
                var e=x.sample.Event!.Value;
                return new {sample=x.index,id=e.Id,category=e.Category.ToString(),level=Math.Round(e.Level,5),
                    pan=e.Pan.HasValue?(double?)Math.Round(e.Pan.Value,3):null,confidence=Math.Round(e.Confidence,3),
                    strongestBand=e.Spectrum==null?-1:Array.IndexOf(e.Spectrum,e.Spectrum.Max())};
            })));
        }
        // Bounded, data-derived alternatives for recovery from a stuck model.
        // These are not automatically activated; every choice still passes the
        // independent regression corpus and the ordinary activation workflow.
        var measuredOptions = new Dictionary<string,Route>(StringComparer.Ordinal);
        void PrepareMeasuredOptions()
        {
            measuredOptions.Clear();
            if (capabilities?.DeveloperFeed is not { } adapter || candidate.Graph == null) return;
            var current = candidate;
            var graph = current.Graph!;
            if (graph.Routes.Length >= 16) return;
            foreach (var group in samples.Values.Where(s=>s.Event is {Spectrum:not null}
                && s.Event.Value.Provenance==AuthorizedEventFeed.Provenance(adapter))
                .GroupBy(s=>s.Event!.Value.Id).Take(4))
            {
                var ev=group.First().Event!.Value;
                if (graph.Routes.Any(r=>r.Source==SourceBand.Event&&r.EventId==ev.Id)) continue;
                var generic=graph.Routes.FirstOrDefault(r=>r.Source==SourceBand.Event&&r.EventId==null&&r.Match==ev.Category&&!r.Suppress);
                if(generic==null)continue;
                // Keep the existing proven voice/carrier. Probe lower detection
                // thresholds and modest changes to release only on this exact
                // measured effect, without increasing the global gain.
                foreach(var threshold in new[]{Math.Max(.001,Math.Min(generic.Threshold,group.Min(s=>s.Event!.Value.Level)*.75)),generic.Threshold}.Distinct())
                foreach(var release in new[]{generic.ReleaseMs,Math.Max(1,generic.ReleaseMs*.8)}.Distinct())
                {
                    var route=generic with {EventId=ev.Id,EventProvenance=ev.Provenance,Threshold=threshold,ReleaseMs=release};
                    if(threshold==generic.Threshold&&release==generic.ReleaseMs)continue;
                    var probe=current with {Graph=graph with {Routes=[..graph.Routes,route]}};
                    try{
                        probe.Validate();
                        ProfilingSdk.ValidateObservedEvents(probe,active,samples.Values);
                        ProfilingSdk.ValidateLifecycles(probe,active,histories);
                        ProfilingSdk.ValidateDeclaredEffects(probe,active,capabilities.DeclaredExporter);
                        ProfilingSdk.ValidateLearnedEvents(probe,active,prior?.Cues);
                        var before=ProfilingSdk.Replay(current,group);var after=ProfilingSdk.Replay(probe,group);
                        if(after.Limited>before.Limited||after.Peak<before.Peak*.95)continue;
                        measuredOptions.Add("measured-"+measuredOptions.Count,route);
                    }catch(InvalidDataException){}
                }
            }
        }
        SpatialProfile ApplyEdit(SpatialProfile current,JsonElement operation)
        {
                JsonElement Required(string key) => operation.TryGetProperty(key, out var value)
                    ? value : throw new InvalidDataException("Missing required field: " + key);
                double Read(string key)
                {
                    var value = Required(key);
                    if (value.ValueKind != JsonValueKind.Number || !value.TryGetDouble(out double number))
                        throw new InvalidDataException("Expected numeric field: " + key);
                    return number;
                }
                var graph = current.Graph!;
                var routes = graph.Routes.ToList();
                var voices = current.Voices.ToArray();
                var op = operation.TryGetProperty("tool",out var selectedOperation)?selectedOperation.GetString():"route";
                if(op=="measured-event-route")
                {
                    string id=Required("option").GetString()??"";
                    if(!measuredOptions.TryGetValue(id,out var measured)||routes.Count>=16||
                        routes.Any(r=>r.Source==SourceBand.Event&&r.EventId==measured.EventId))
                        throw new InvalidDataException("Measured option is no longer applicable.");
                    routes.Add(measured);
                    return current with {Graph=graph with {Routes=routes.ToArray()},Build=game.Build,GameId=game.Id};
                }
                int index = op is "steering" or "fine-steering" or "tonal-gate" or "high-detail" or "voice-add" or "observed-route" ? -1 : Required("index").GetInt32();
                if (op == "steering")
                {
                    graph = graph with
                    {
                        Timing = Required("timing").GetString() == "on",
                        SeparateAmbient = Required("ambient").GetString() == "separate"
                    };
                }
                else if (op == "fine-steering")
                    graph = graph with { FineSteering = Required("enabled").GetString() == "on" };
                else if (op == "tonal-gate")
                    graph = graph with { SuppressTonalMix = Required("enabled").GetString() == "on" };
                else if(op=="high-detail")
                    graph=graph with{HighDetail=Required("enabled").GetString()=="on"};
                else if (op=="voice-add")
                {
                    if(voices.Length>=8)throw new InvalidDataException("Voice limit reached.");
                    voices=[..voices,new Voice(Enum.Parse<Texture>(Required("texture").GetString()!),Read("gain"),Read("width"),Read("carrierHz"))];
                }
                else if (op == "voice-gain")
                {
                    if (index < 0 || index >= voices.Length) throw new InvalidDataException("Invalid voice index");
                    voices[index] = voices[index] with { Gain = Read("gain") };
                }
                else if (op is "event-route" or "observed-route" or "event-suppress" or "prior-event-route" or "declared-event-route")
                {
                    Emitter ev;
                    if(op=="declared-event-route")
                    {
                        int declared=Required("effect").GetInt32();
                        // Re-read on the already validated game build. The
                        // model cannot invent a provider, ID or descriptor.
                        var manifest=AuthorizedGameDescriptor.Read(game);
                        if(capabilities?.DeclaredExporter is not { } expected || manifest==null ||
                            Compact(expected)!=Compact(manifest)||capabilities.DeveloperFeed!=manifest.Adapter || declared<0||declared>=manifest.Effects.Length)
                            throw new InvalidDataException("Choose a declared effect from the explicitly enabled exporter for this game build.");
                        var effect=manifest.Effects[declared];
                        ev=new(effect.Id,1,Phase.Start,0,effect.Category,0,1,.1,AuthorizedEventFeed.Provenance(manifest.Adapter));
                    }
                    else if(op=="prior-event-route")
                    {
                        int cueIndex=Required("cue").GetInt32();
                        if(prior?.Cues is not { } cues || cueIndex<0 || cueIndex>=Math.Min(12,cues.Length) ||
                            cues[cueIndex] is not {EventId:not null,Provenance:not null,Level:not null} cue)
                            throw new InvalidDataException("Choose an actual previously validated authored cue index.");
                        ev=new(cue.EventId,1,Phase.Start,0,cue.Category,cue.PanKnown?cue.Pan:null,cue.Confidence,cue.Level.Value,cue.Provenance,Spectrum:cue.Spectrum);
                    }
                    else
                    {
                        int sampleIndex=Required("sample").GetInt32();
                        if(sampleIndex<0||sampleIndex>=samples.Count||samples.Values.ElementAt(sampleIndex).Event is not { } observed)
                            throw new InvalidDataException("Choose an actual observed event index.");
                        ev=observed;
                    }
                    bool authorized = capabilities?.DeveloperFeed is { } adapter &&
                        ev.Provenance == AuthorizedEventFeed.Provenance(adapter);
                    if (!authorized && !(capabilities?.DigLog == true && (ev.Provenance is "HB_DIG_V1" or "Minetest.devtest.cue-v2")))
                        throw new InvalidDataException("Observed event provider is not configured.");
                    if(op=="event-suppress"&&ev.Category is Sound.Impact or Sound.Engine or Sound.Bright or Sound.Dig)
                        throw new InvalidDataException("Cannot suppress a trusted observed physical effect; adjust its route instead.");
                    var route = op=="event-suppress"
                        ? new Route(SourceBand.Event,ev.Category,0,EventId:ev.Id,Suppress:true,EventProvenance:ev.Provenance)
                        : new Route(SourceBand.Event, ev.Category, Required("voice").GetInt32(), Read("minimum"),
                            Read("attackMs"), Read("releaseMs"), ev.Id, Read("threshold"), EventProvenance: ev.Provenance);
                    if(op=="observed-route"){
                        // Resolve the identity-to-index relationship here, rather
                        // than requiring a small model to coordinate two input
                        // fields. Only the observed, provider-bound identity is
                        // affected; all actual parameters remain model-chosen.
                        var matching=routes.Select((r,i)=>(r,i)).Where(x=>x.r.Source==SourceBand.Event&&x.r.EventId==ev.Id&&x.r.EventProvenance==ev.Provenance).ToArray();
                        if(matching.Length>1)throw new InvalidDataException("Ambiguous observed event routes.");
                        index=matching.Length==1?matching[0].i:routes.Count;
                    }
                    if (index < 0 || index > routes.Count || (index < routes.Count &&
                        (routes[index].Source != SourceBand.Event || routes[index].EventId != ev.Id ||
                            (routes[index].EventProvenance != null && routes[index].EventProvenance != ev.Provenance))))
                        throw new InvalidDataException("Append or replace the exact observed event route.");
                    if (index == routes.Count) routes.Add(route); else routes[index] = route;
                }
                else if (op == "learn")
                {
                    if (index < 0 || index >= Math.Min(8, samples.Count)) throw new InvalidDataException("Choose an observed spectrum index.");
                    var sample = samples.Values.ElementAt(index);
                    if (sample.Event != null) throw new InvalidDataException("Use event-route for explicit game events.");
                    int band = Signature.Strongest(sample.Bands);
                    int code = Signature.Code(band, sample.Bands[band]);
                    routes.RemoveAll(r => r.SignatureCode == code);
                    string effect = Required("effect").GetString()!;
                    routes.Add(new((SourceBand)band, Sound.Impact, effect == "sustain" ? 1 : 0, .4,
                        SignatureCode: code, Suppress: effect == "suppress"));
                }
                else if (op == "voice")
                {
                    if (index < 0 || index >= voices.Length) throw new InvalidDataException("Invalid voice index");
                    voices[index] = voices[index] with { Width = Read("width"), CarrierHz = Read("carrierHz") };
                }
                else if (op == "remove")
                {
                    if (index < 0 || index >= routes.Count || routes[index].Source == SourceBand.Event)
                        throw new InvalidDataException("Only existing acoustic routes can be removed.");
                    routes.RemoveAt(index);
                }
                else
                {
                    var source = Enum.Parse<SourceBand>(Required("source").GetString()!);
                    var match = Enum.Parse<Sound>(Required("match").GetString()!);
                    var route = new Route(source, match, Required("voice").GetInt32(), Read("minimum"), Read("attackMs"), Read("releaseMs"),
                        source == SourceBand.Event ? (match == Sound.Impact ? "cue" : "dig") : null, Read("threshold"));
                    if (index < 0 || index > routes.Count || index < routes.Count && routes[index].Source == SourceBand.Event && source != SourceBand.Event)
                        throw new InvalidDataException("Use an existing matching index or append at " + routes.Count);
                    if (source == SourceBand.Event && (match is not (Sound.Dig or Sound.Impact) || capabilities?.DigLog != true))
                        throw new InvalidDataException("Only Dig (dig) and Impact (cue) events on a configured private log are supported.");
                    if (index < routes.Count && routes[index].Source == SourceBand.Event && routes[index].EventId != route.EventId)
                        throw new InvalidDataException("Keep the existing event ID or append another route.");
                    if (index == routes.Count) routes.Add(route); else routes[index] = route;
                }
                return current with { Graph = graph with { Routes = routes.ToArray() }, Voices = voices, Build = game.Build, GameId = game.Id };
        }
        object[] editSchemas=[
                Schema(new{tool=Choice("fine-steering"),enabled=Choice("on","off")},"tool","enabled"),
                Schema(new{tool=Choice("tonal-gate"),enabled=Choice("on","off")},"tool","enabled"),
                Schema(new{tool=Choice("high-detail"),enabled=Choice("on","off")},"tool","enabled"),
                Schema(new{tool=Choice("voice-gain"),index=new{type="integer"},gain=Number()},"tool","index","gain"),
                Schema(new{tool=Choice("declared-event-route"),index=new{type="integer"},effect=new{type="integer"},voice=new{type="integer"},
                    minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},"tool","index","effect","voice","minimum","threshold","attackMs","releaseMs"),
                Schema(new{tool=Choice("event-route"),index=new{type="integer"},sample=new{type="integer"},voice=new{type="integer"},
                    minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},"tool","index","sample","voice","minimum","threshold","attackMs","releaseMs"),
                Schema(new{tool=Choice("steering"),timing=Choice("on","off"),ambient=Choice("separate","retain")},"tool","timing","ambient"),
                Schema(new{tool=Choice("learn"),index=new{type="integer"},effect=Choice("suppress","impact","sustain")},"tool","index","effect"),
                Schema(new{tool=Choice("voice"),index=new{type="integer"},width=Number(),carrierHz=Number()},"tool","index","width","carrierHz"),
                Schema(new{tool=Choice("remove"),index=new{type="integer"}},"tool","index"),
                Schema(new{index=new{type="integer"},source=Choice("Low","Body","Presence","Air","Event"),match=Choice("Impact","Engine","Any","Bright","Ambient","Dig"),
                    voice=new{type="integer"},minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},
                    "index","source","match","voice","minimum","threshold","attackMs","releaseMs"),
                Schema(new{tool=Choice("voice-add"),texture=Choice("Impact","Sustained","MidHigh"),gain=Number(),width=Number(),carrierHz=Number()},
                    "tool","texture","gain","width","carrierHz"),
                Schema(new{tool=Choice("event-suppress"),index=new{type="integer"},sample=new{type="integer"}},"tool","index","sample"),
                Schema(new{tool=Choice("prior-event-route"),index=new{type="integer"},cue=new{type="integer"},voice=new{type="integer"},
                    minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},
                    "tool","index","cue","voice","minimum","threshold","attackMs","releaseMs")
        ];
        var referenceTopics=new[]{"workflow","troubleshooting","acoustics","validation","integration","tools","providers","routing"};
        var inspectTargets=new[]{"inventory","spectrum","capabilities","assets","timing","temporal","effect-history","resources","compare"};
        for (int step = 0; step < StepBudget && edits < EditBudget; step++)
        {
            stop.ThrowIfCancellationRequested();
            progress($"Investigate / edit · {edits}/{EditBudget} edits, {lookups}/{InvestigationBudget} lookups");
            // A lookup cannot consume the job simply by reappearing in the
            // grammar. Compare becomes available again only after an edit.
            var toolSchemas=new List<object>();
            PrepareMeasuredOptions();
            if(measuredOptions.Count>0)
            {
                Keep("measured-options",Compact(measuredOptions.Select(kv=>{
                    var selected=samples.Values.Where(s=>s.Event?.Id==kv.Value.EventId);
                    var before=ProfilingSdk.Replay(candidate,selected);
                    var after=ProfilingSdk.Replay(candidate with {Graph=candidate.Graph! with {Routes=[..candidate.Graph!.Routes,kv.Value]}},selected);
                    return new{option=kv.Key,id=kv.Value.EventId,voice=kv.Value.Voice,
                        threshold=kv.Value.Threshold,releaseMs=kv.Value.ReleaseMs,
                        rmsBefore=Math.Round(Math.Sqrt(before.LeftRms*before.LeftRms+before.RightRms*before.RightRms),1),
                        rmsAfter=Math.Round(Math.Sqrt(after.LeftRms*after.LeftRms+after.RightRms*after.RightRms),1),
                        peakBefore=before.Peak,peakAfter=after.Peak,
                        lifecycle=histories.Where(h=>h.Id==kv.Value.EventId&&h.Complete&&h.DurationMs>=20).Take(2).Select(h=>{
                            var a=ProfilingSdk.ReplayLifecycle(candidate,h);
                            var b=ProfilingSdk.ReplayLifecycle(candidate with {Graph=candidate.Graph! with {Routes=[..candidate.Graph!.Routes,kv.Value]}},h);
                            return new {durationMs=h.DurationMs,beforeError=Math.Round(a.EnvelopeError,3),afterError=Math.Round(b.EnvelopeError,3),
                                beforeRms=Math.Round(a.Rms,1),afterRms=Math.Round(b.Rms,1),beforePeakDelay=a.PeakDelayMs,afterPeakDelay=b.PeakDelayMs};
                        })};
                })));
                toolSchemas.Add(Schema(new{tool=Choice("measured-event-route"),option=Choice(measuredOptions.Keys.ToArray())},"tool","option"));
            }
            else evidence.Remove("measured-options");
            object[] applicable=editSchemas;
            if(observedOnly)
            {
                var observed=Schema(new{tool=Choice("observed-route"),sample=Indices(observedIndices.Select(x=>x.index)),
                    voice=Indices(Enumerable.Range(0,candidate.Voices.Length)),minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},
                    "tool","sample","voice","minimum","threshold","attackMs","releaseMs");
                // Internal route slot no longer appears in the exact observed
                // tool schema, including nested batches.
                // These samples are expressly allowlisted physical game
                // effects, not an acoustic nuisance corpus. Do not advertise
                // unrelated acoustic classification/physical suppression or
                // declarations in place of the observed source evidence.
                var hasMixed=samples.Values.Any(s=>s.Event==null);
                var hasNuisance=samples.Values.Any(s=>s.Event is {Category:Sound.Dialogue or Sound.Music or Sound.Ambient or Sound.Unknown});
                applicable=[observed,..editSchemas.Where(s=>{
                    string schema=Compact(s);
                    return !schema.Contains("\"event-route\"",StringComparison.Ordinal)&&
                        (hasNuisance||!schema.Contains("\"event-suppress\"",StringComparison.Ordinal))&&
                        !schema.Contains("\"declared-event-route\"",StringComparison.Ordinal)&&
                        (prior?.Cues?.Any(c=>c.EventId!=null)==true||!schema.Contains("\"prior-event-route\"",StringComparison.Ordinal))&&
                        (hasMixed||!schema.Contains("\"learn\"",StringComparison.Ordinal)&&!schema.Contains("\"route\"",StringComparison.Ordinal));
                })];
                toolSchemas.Add(observed);
            }
            else if(capabilities?.DeveloperFeed!=null&&samples.Values.Any(s=>s.Event!=null))
                toolSchemas.AddRange(editSchemas.Where(s=>Compact(s).Contains("\"event-route\"",StringComparison.Ordinal)));
            toolSchemas.AddRange(applicable.Where(s=>!toolSchemas.Contains(s)));
            toolSchemas.Add(Schema(new{tool=Choice("batch"),edits=new{type="array",minItems=1,maxItems=4,items=new{anyOf=applicable}}},"tool","edits"));
            if(lookups<InvestigationBudget){
                var topics=referenceTopics.Where(k=>!investigations.Contains("skill:"+k)).ToArray();
                var targets=inspectTargets.Where(k=>!investigations.Contains("tool:"+k+(k=="compare"?ProfileStore.Fingerprint(candidate):""))).ToArray();
                if(topics.Length>0)toolSchemas.Add(Schema(new{tool=Choice("reference"),topic=Choice(topics)},"tool","topic"));
                if(targets.Length>0)toolSchemas.Add(Schema(new{tool=Choice("inspect"),target=Choice(targets)},"tool","target"));
            }
            string focus=capabilities?.DeveloperFeed!=null&&samples.Values.Any(s=>s.Event!=null)?
                " Real authorized effect evidence is already in observed-summary, with measured-options if available. Physical effects must not be suppressed. Choose measured-event-route by option ID if its measured result is justified, or observed-route by sample index and parameters. For Impact use an Impact voice; for Engine use a Sustained voice. Threshold must stay below the observed quiet level. Do not request references already supplied. Only use another tool for genuinely missing evidence.":"";
            var call = await Call("Current graph " + Compact(candidate.Graph) + " Voices " + Compact(candidate.Voices) + "\n" + feedback +
                "\nPropose one meaningful edit if there is sufficient evidence, or an atomic batch of up to four coordinated edits. Only use an investigation/reference to obtain missing evidence. Batches consume one budget unit per edit. Use actual observed sample indices, previously validated authored cue indices, or explicitly enabled developer-declared effect indices. Declarations are not runtime evidence. Preserve known working effects, stereo fallback and exact units."+focus,
                new {anyOf=toolSchemas.ToArray()});
            string? selectedTool = call.TryGetProperty("tool", out var selected) ? selected.GetString() : "route";
            if (selectedTool is "reference" or "inspect")
            {
                if (++lookups > InvestigationBudget) throw new InvalidDataException("Investigation lookup budget exhausted. Previous profile retained.");
                string target = call.GetProperty(selectedTool == "reference" ? "topic" : "target").GetString()!;
                string key = (selectedTool == "reference" ? "skill:" : "tool:") + target;
                stop.ThrowIfCancellationRequested();
                // Revisit compare only after the candidate changes. Identical
                // requests still consume the global bounded lookup/step budget.
                string revision = target == "compare" ? key + ProfileStore.Fingerprint(candidate) : key;
                if (!investigations.Add(revision))
                {
                    feedback = "Repeated investigation " + target + "; evidence is unchanged. Choose a different tool or meaningful edit.";
                    progress(feedback);
                    continue;
                }
                if (!evidence.ContainsKey(key) || target == "compare")
                    Keep(key, selectedTool == "reference" ? Skill(target) : InspectTool(target));
                progress("Retrieved " + target);
                feedback = "Retrieved " + target + ". Use its bounded evidence to select the next edit.";
                continue;
            }
            var operations=selectedTool=="batch"?call.GetProperty("edits").EnumerateArray().ToArray():[call];
            if(edits+operations.Length>EditBudget)
            {
                edits++;
                feedback="Batch exceeds the remaining edit budget. Choose fewer operations.";
                progress(feedback);
                continue;
            }
            edits+=operations.Length;
            string canonical=Canonical(call), candidateDigest=ProfileStore.Fingerprint(candidate), operationDigest=DigestText(canonical);
            bool validated=false,activationRejected=false;
            try
            {
                var priorFailure=failures.LastOrDefault(r=>r.Candidate==candidateDigest&&r.Operation==operationDigest&&r.Evidence==evidenceDigest);
                if(priorFailure!=null)throw new InvalidDataException("Repeated edit under unchanged evidence. "+priorFailure.Reason);
                string operationKey=candidateDigest+operationDigest;
                if (!attempts.Add(operationKey)) throw new InvalidDataException("Repeated edit. Change source or threshold.");
                var edited=candidate;
                foreach(var op in operations)edited=ApplyEdit(edited,op);
                edited.Validate();
                for(int voice=active.Voices.Length;voice<edited.Voices.Length;voice++)
                    if(!edited.Graph!.Routes.Any(r=>r.Voice==voice&&!r.Suppress))
                        throw new InvalidDataException("New voice is unused. Add a real route in the same batch.");
                if (Compact(edited.Graph) == Compact(candidate.Graph) && Compact(edited.Voices) == Compact(candidate.Voices)) throw new InvalidDataException("Graph unchanged");
                if (!evaluated.Add(ProfileStore.Fingerprint(edited))) throw new InvalidDataException("Candidate already evaluated; choose a new configuration.");
                progress("Replay " + call.GetRawText());
                feedback = Validation.Check(edited, active);
                var before = ProfilingSdk.Replay(active, samples.Values);
                var after = ProfilingSdk.Replay(edited, samples.Values);
                if (after.Limited > before.Limited + 4) throw new InvalidDataException("Increased clipping on observations.");
                ProfilingSdk.ValidateObservedEvents(edited, active, samples.Values);
                ProfilingSdk.ValidateLifecycles(edited,active,histories);
                ProfilingSdk.ValidateDeclaredEffects(edited,active,capabilities?.DeclaredExporter);
                ProfilingSdk.ValidateLearnedEvents(edited,active,prior?.Cues);
                feedback += " observation metrics " + Compact(before) + " -> " + Compact(after);
                Keep("validation", feedback);
                candidate = edited;
                validated=true;
                KeepFailures();
                var checkpoint = new Decision(game.Build, candidate, feedback, edits,
                    samples.Values.Select(s => s.Key).Concat(prior?.Build == game.Build ? prior.Signatures ?? [] : []).Distinct().Take(64).ToArray(), startingProfile,
                    ProfilingSdk.Knowledge(candidate,samples.Values,prior?.Cues),failures.ToArray(),holdoutSeed);
                Files.Save(file, checkpoint);
                progress(feedback);
                var verdict = await Call("Proposed " + call.GetRawText() + " Independent feedback " + feedback +
                    ". Request activation if justified, revise for another edit or stop for missing evidence.",
                    Schema(new { action = Choice("activate", "revise", "stop") }, "action"));
                string? request = verdict.GetProperty("action").GetString();
                if (request == "revise") continue;
                if (request != "activate") throw new OperationCanceledException("Model requested more evidence.");
                stop.ThrowIfCancellationRequested();
                Validation.Check(candidate, active);
                ProfilingSdk.ValidateObservedEvents(candidate, active, samples.Values);
                ProfilingSdk.ValidateLifecycles(candidate,active,histories);
                ProfilingSdk.ValidateDeclaredEffects(candidate,active,capabilities?.DeclaredExporter);
                ProfilingSdk.ValidateLearnedEvents(candidate,active,prior?.Cues);
                if (Compact(candidate.Graph) == Compact(active.Graph) && Compact(candidate.Voices) == Compact(active.Voices))
                    throw new InvalidDataException("No meaningful change remains relative to the starting profile.");
                try { RegressionCorpus.CheckActivationHoldout(candidate,active,holdoutSeed); }
                catch(InvalidDataException error)
                {
                    activationRejected=true;
                    throw new InvalidDataException("Independent activation holdout rejected an established effect. "+error.Message,error);
                }
                checkpoint=checkpoint with {HoldoutPassed=true,Feedback=feedback+"; "+RegressionCorpus.ActivationHoldoutCases+" independent activation cases passed."};
                Files.Save(file,checkpoint);
                if (Compact(store.Load(game.Id)!) != Compact(original!)) throw new IOException("Active profile changed. Re-run.");
                game.RequireCurrentBuild();
                stop.ThrowIfCancellationRequested();
                store.SaveIfUnchanged(game.Id, candidate, startingProfile, ()=>
                    Files.Save(journal, new PendingProfileCommit(game.Build, startingProfile, checkpoint, receipts)));
                progress("Profile committed; finalizing knowledge and cache.");
                if(!FinishPending(game, store, cache, journal, knowledge, file))
                    throw new IOException("Active profile changed before finalization. Newer profile and observations retained.");
                progress($"Activated after {edits} edits. Worker peak {worker.PeakBytes} bytes.");
                return candidate;
            }
            catch (Exception e) when (e is InvalidDataException or FormatException or ArgumentException or OverflowException)
            {
                if((!validated||activationRejected)&&!failures.Any(r=>r.Candidate==candidateDigest&&r.Operation==operationDigest&&r.Evidence==evidenceDigest))
                {
                    string reason=BoundedText(e.Message,256);
                    failures.Add(new(candidateDigest,operationDigest,evidenceDigest,BoundedText(canonical,600),
                        reason.Length==0?"Invalid candidate":reason));
                    if(failures.Count>RejectionLimit)failures.RemoveAt(0);
                }
                KeepFailures();
                feedback = "Rejected " + call.GetRawText() + " " + e.Message;
                progress(feedback);
                Files.Save(file, new Decision(game.Build, candidate, "Rejected edit. " + e.Message, edits,
                    samples.Values.Select(s => s.Key).Concat(prior?.Signatures ?? []).Distinct().Take(64).ToArray(), startingProfile,
                    ProfilingSdk.Knowledge(candidate,samples.Values,prior?.Cues),failures.ToArray(),holdoutSeed));
            }
        }
        throw new InvalidDataException("Edit budget exhausted. Previous profile retained.");
    }
}
