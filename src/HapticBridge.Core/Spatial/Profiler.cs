using System.Diagnostics;
using System.Text.Json;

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

public sealed record Decision(string Build, SpatialProfile Candidate, string Feedback, int Revisions, string[]? Signatures = null, string? StartingProfile = null);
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

    public static object Inspect(Game game)
    {
        var assets = new Dictionary<string, int>();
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
        return new { game.Id, game.Build, assets, access = "Inventory hints are not runtime capabilities. Stereo fallback or explicitly configured private Luanti V1/V2 event log only; no FMOD/Wwise event acquisition or bank decoding." };
    }

    private static object Choice(params string[] values) => new { type = "string", @enum = values };
    private static object Schema(object properties, params string[] required) => new { type = "object", properties, required, additionalProperties = false };
    private static object Number() => new { type = "number" };
    private static string Compact(object? value) => JsonSerializer.Serialize(value, SpatialProfile.Options);

    // A journal is written before the active profile is replaced. Interrupted
    // activation must never publish knowledge for a different active profile.
    private static void FinishPending(Game game, ProfileStore store, Observations cache, string journal, string knowledge, string checkpoint)
    {
        var pending = Files.Load<PendingProfileCommit>(journal);
        if (pending == null) return;
        if (pending.Build == game.Build && pending.Decision.Build == game.Build &&
            pending.Decision.Candidate.GameId == game.Id && pending.Decision.Candidate.Build == game.Build &&
            ProfileStore.Fingerprint(store.Load(game.Id)) == ProfileStore.Fingerprint(pending.Decision.Candidate))
        {
            Files.Save(knowledge, pending.Decision);
            cache.ClearProcessed(pending.Receipts);
            File.Delete(checkpoint);
        }
        // If activation never happened or the profile was rolled back, keep
        // observations and checkpoint available; do not resurrect stale learning.
        File.Delete(journal);
    }

    public static async Task RecoverPending(string root, Game game)
    {
        if (!System.Text.RegularExpressions.Regex.IsMatch(game.Id, @"\A[a-z0-9A-F-]{1,80}\z"))
            throw new InvalidDataException("Invalid profile identity");
        string journal = Path.Combine(root, game.Id + ".commit");
        if (!File.Exists(journal)) return;
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        FinishPending(game, new ProfileStore(root), cache, journal,
            Path.Combine(root, game.Id + ".knowledge"), Path.Combine(root, game.Id + ".checkpoint"));
    }

    public async Task<SpatialProfile> Run(CancellationToken token)
    {
        using var budget = CancellationTokenSource.CreateLinkedTokenSource(token);
        budget.CancelAfter(TimeSpan.FromMinutes(20));
        var stop = budget.Token;
        game.RequireCurrentBuild();
        var store = new ProfileStore(root);
        string file = Path.Combine(root, game.Id + ".checkpoint");
        string knowledge = Path.Combine(root, game.Id + ".knowledge");
        string journal = Path.Combine(root, game.Id + ".commit");
        await using var cache = new Observations(Path.Combine(root, "cache"), game);
        FinishPending(game, store, cache, journal, knowledge, file);
        var original = store.Load(game.Id);
        var startingProfile = ProfileStore.Fingerprint(original);
        var active = original?.Version == 2 && original.Build == game.Build ? original : SpatialProfile.Universal with { Strength = original?.Strength ?? .35 };
        if (capabilities?.DeveloperFeed != null) active = active.WithAuthorizedEventDefaults();
        var prior = Files.Load<Decision>(knowledge);
        if (prior?.Build != game.Build || ProfileStore.Fingerprint(prior.Candidate) != startingProfile) prior = null;
        var resume = Files.Load<Decision>(file);
        if (resume?.Build != game.Build || resume.StartingProfile != startingProfile) resume = null;
        var candidate = resume?.Candidate ?? active;
        candidate.Validate();
        var samples = cache.Read(out var receipts);
        progress($"Verifying shared model · {samples.Count} unresolved snapshots");
        await using var worker = workerFactory?.Invoke() ?? new LocalWorker();
        await worker.Start(package, stop);
        string system = Skill("SKILL");
        string state = Compact(new
        {
            workflow = prior?.Build == game.Build ? "incremental" : "initial",
            game.Id,
            game.Build,
            previous = prior?.Build == game.Build ? prior.Feedback : null,
            signatures = prior?.Build == game.Build ? prior.Signatures : null,
            resuming = resume?.Build == game.Build ? resume.Feedback : null,
            observations = samples.Count
        });
        async Task<JsonElement> Call(string instruction, object schema)
        {
            stop.ThrowIfCancellationRequested();
            var definition = JsonSerializer.SerializeToElement(schema);
            for (int retry = 0; retry < 3; retry++)
            {
                if (state.Length + instruction.Length > 30000) throw new InvalidDataException("Context exhausted. Resume the checkpoint.");
                string text = await worker.Ask(system, state + "\n" + instruction, schema, stop);
                if (text.Length > 4096) throw new InvalidDataException("Tool call too large");
                try
                {
                    var result = JsonSerializer.Deserialize<JsonElement>(text, SpatialProfile.Options);
                    if (ProfilingSdk.Accepts(definition, result)) return result;
                }
                catch (JsonException) { }
                progress("Malformed tool request. Retrying within the call budget.");
                instruction += " Reply with valid schema fields only.";
            }
            throw new InvalidDataException("Tool format retry limit reached.");
        }
        var plan = await Call("Plan the investigation. Choose the first tool, second tool and skill. All remaining safety checks also run.",
            Schema(new { first = Choice("inventory", "spectrum", "capabilities", "assets", "timing", "resources", "compare"), second = Choice("inventory", "spectrum", "capabilities", "assets", "timing", "resources", "compare"), skill = Choice("routing", "acoustics", "providers") }, "first", "second", "skill"));
        string name = plan.GetProperty("skill").GetString()!;
        if (name is not ("routing" or "acoustics" or "providers")) throw new InvalidDataException("Unsupported skill");
        state += "\n" + Skill(name);
        progress("Retrieved " + name);
        foreach (string tool in new[] { plan.GetProperty("first").GetString(), plan.GetProperty("second").GetString(), "inventory", "spectrum", "capabilities" }.Distinct()!)
        {
            stop.ThrowIfCancellationRequested();
            progress("Inspect " + tool);
            state += "\n" + tool + " " + (tool switch
            {
                "inventory" => Compact(Inspect(game)),
                "assets" => Compact(ProfilingSdk.Assets(game, stop).Take(6).Select(a => new
                {
                    a.Format,
                    a.Bytes,
                    a.PrefixHash,
                    bands = a.Spectrum?.Select(f => Math.Round(f.Energy, 3))
                })),
                "timing" => Compact(samples.Values.Take(12).Select(s => new { s.Key, delay = Interchannel.Estimate(s.Pcm) })),
                "resources" => Compact(new
                {
                    memoryBudget = GC.GetGCMemoryInfo().TotalAvailableMemoryBytes,
                    disk = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(root))!).AvailableFreeSpace,
                    routes = 16,
                    turns = 5
                }),
                "compare" => Compact(new { before = ProfilingSdk.Replay(active, samples.Values), current = ProfilingSdk.Replay(candidate, samples.Values) }),
                "spectrum" => Compact(samples.Values.Take(8).Select((s, index) => new
                {
                    index,
                    s.Key,
                    effect = s.Event is { } e ? new { e.Id, e.Pan, e.Confidence, e.Level } : null,
                    bands = s.Bands.Select(f => new[]{
                    Math.Round(f.Energy,3),Math.Round(f.Pan,2),Math.Round(f.Direct,2),Math.Round(f.Flux,3)})
                })),
                "capabilities" => Compact(capabilities) + " " + Skill("providers"),
                _ => throw new InvalidDataException("Unsupported operation")
            });
        }
        state += "\n" + Skill("routing") + "\nBaseline " + Compact(ProfileLab.Replay(active));
        string feedback = resume?.Build == game.Build ? resume.Feedback : "";
        var attempts = new HashSet<string>();
        for (int i = 0; i < 5; i++)
        {
            stop.ThrowIfCancellationRequested();
            progress("Edit and replay · attempt " + (i + 1));
            var call = await Call("Current graph " + Compact(candidate.Graph) + " Voices " + Compact(candidate.Voices) + "\n" + feedback +
                "\nChoose one meaningful route edit. Set index to an existing route or length to append. Use exact units. Preserve Low impact and Event dig.",
                new
                {
                    anyOf = new object[]{
                Schema(new{tool=Choice("reference"),topic=Choice("workflow","troubleshooting","acoustics","validation","integration","tools")},"tool","topic"),
                Schema(new{tool=Choice("steering"),timing=Choice("on","off"),ambient=Choice("separate","retain")},"tool","timing","ambient"),
                Schema(new{tool=Choice("learn"),index=new{type="integer"},effect=Choice("suppress","impact","sustain")},"tool","index","effect"),
                Schema(new{tool=Choice("voice"),index=new{type="integer"},width=Number(),carrierHz=Number()},"tool","index","width","carrierHz"),
                Schema(new{tool=Choice("remove"),index=new{type="integer"}},"tool","index"),
                Schema(new{index=new{type="integer"},source=Choice("Low","Body","Presence","Air","Event"),match=Choice("Impact","Engine","Any","Bright","Ambient","Dig"),
                    voice=new{type="integer"},minimum=Number(),threshold=Number(),attackMs=Number(),releaseMs=Number()},
                    "index","source","match","voice","minimum","threshold","attackMs","releaseMs")}
                });
            try
            {
                if (!attempts.Add(call.GetRawText())) throw new InvalidDataException("Repeated edit. Change source or threshold.");
                JsonElement Required(string key) => call.TryGetProperty(key, out var value)
                    ? value : throw new InvalidDataException("Missing required field: " + key);
                double Read(string key)
                {
                    var value = Required(key);
                    if (value.ValueKind != JsonValueKind.Number || !value.TryGetDouble(out double number))
                        throw new InvalidDataException("Expected numeric field: " + key);
                    return number;
                }
                if (call.TryGetProperty("topic", out var topic))
                {
                    state += "\n" + Skill(topic.GetString()!);
                    continue;
                }
                var graph = candidate.Graph!;
                var routes = graph.Routes.ToList();
                var voices = candidate.Voices.ToArray();
                var op = call.TryGetProperty("tool", out var tool) ? tool.GetString() : "route";
                int index = op == "steering" ? -1 : Required("index").GetInt32();
                if (op == "steering")
                {
                    graph = graph with
                    {
                        Timing = Required("timing").GetString() == "on",
                        SeparateAmbient = Required("ambient").GetString() == "separate"
                    };
                }
                else if (op == "learn")
                {
                    if (index < 0 || index >= Math.Min(8, samples.Count)) throw new InvalidDataException("Choose an observed spectrum index.");
                    var sample = samples.Values.ElementAt(index);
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
                var edited = candidate with { Graph = graph with { Routes = routes.ToArray() }, Voices = voices, Build = game.Build, GameId = game.Id };
                edited.Validate();
                if (Compact(edited.Graph) == Compact(active.Graph) && Compact(edited.Voices) == Compact(active.Voices)) throw new InvalidDataException("Graph unchanged");
                progress("Replay " + call.GetRawText());
                feedback = Validation.Check(edited, active);
                var before = ProfilingSdk.Replay(active, samples.Values);
                var after = ProfilingSdk.Replay(edited, samples.Values);
                if (after.Limited > before.Limited + 4) throw new InvalidDataException("Increased clipping on observations.");
                feedback += " observation metrics " + Compact(before) + " -> " + Compact(after);
                candidate = edited;
                var checkpoint = new Decision(game.Build, candidate, feedback, i + 1,
                    samples.Values.Select(s => s.Key).Concat(prior?.Build == game.Build ? prior.Signatures ?? [] : []).Distinct().Take(64).ToArray(), startingProfile);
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
                if (Compact(store.Load(game.Id)!) != Compact(original!)) throw new IOException("Active profile changed. Re-run.");
                game.RequireCurrentBuild();
                stop.ThrowIfCancellationRequested();
                Files.Save(journal, new PendingProfileCommit(game.Build, startingProfile, checkpoint, receipts));
                store.SaveIfUnchanged(game.Id, candidate, startingProfile);
                progress("Profile committed; finalizing knowledge and cache.");
                FinishPending(game, store, cache, journal, knowledge, file);
                progress($"Activated after {i + 1} edits. Worker peak {worker.PeakBytes} bytes.");
                return candidate;
            }
            catch (Exception e) when (e is InvalidDataException or FormatException or ArgumentException or OverflowException)
            {
                feedback = "Rejected " + call.GetRawText() + " " + e.Message;
                progress(feedback);
                Files.Save(file, new Decision(game.Build, candidate, "Rejected edit. " + e.Message, i + 1, StartingProfile: startingProfile));
            }
        }
        throw new InvalidDataException("Edit budget exhausted. Previous profile retained.");
    }
}
