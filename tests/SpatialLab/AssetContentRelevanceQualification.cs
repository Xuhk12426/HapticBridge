using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// New, untouched asset panel only. Distinguish native acoustic recognition
// from relevance; no previous model caption/category enters a later request.
// This is not actual runtime/profile or digital haptic qualification.
internal static class AssetContentRelevanceQualification
{
    internal sealed record Input(string Id,string SemanticSha,JsonElement Measured,JsonElement Binding,byte[]? Wave);
    internal static Input ParseInput(string line,string manifestSha,bool metadataOnly)
    {
        if(line.Length>1500000)throw new InvalidDataException("Asset input exceeds bound");
        using var input=JsonDocument.Parse(line);var p=input.RootElement;
        if(!AssetRelevanceQualification.ExactKeys(p,metadataOnly?["caseId","manifestSha256","semanticSha256","measured","binding"]:
            ["caseId","manifestSha256","semanticSha256","measured","binding","wave"])||
            p.GetProperty("manifestSha256").GetString()!=manifestSha)throw new InvalidDataException("Asset panel binding mismatch");
        string id=p.GetProperty("caseId").GetString()??"",sha=p.GetProperty("semanticSha256").GetString()??"";
        if(id.Length!=13||id[0]!='C'||!id[1..].All(char.IsAsciiHexDigitLower)||!AssetRelevanceQualification.Hex(sha))
            throw new InvalidDataException("Invalid opaque case identity or semantic digest");
        var measured=p.GetProperty("measured");var binding=p.GetProperty("binding");
        if(!AssetRelevanceQualification.ValidMeasurements(measured,true)||!AssetRelevanceQualification.ValidBinding(binding,measured,true)||
            measured.GetRawText().Length>10000)throw new InvalidDataException("Invalid source measurements/binding");
        byte[]? wave=metadataOnly?null:Convert.FromBase64String(p.GetProperty("wave").GetString()??"");
        if(wave!=null&&(!ResearchAudioResolver.ValidWave(wave)||(wave.Length-44)/2!=binding.GetProperty("semanticFrames").GetInt32()||
            Convert.ToHexString(SHA256.HashData(wave))!=sha))throw new InvalidDataException("Semantic waveform differs from verified panel");
        return new(id,sha,measured.Clone(),binding.Clone(),wave);
    }
    internal static async Task<Input[]> ReadPanel(TextReader input,int expected,string manifestSha,bool metadataOnly,CancellationToken stop)
    {
        if(expected is <1 or >20||!ResearchChoiceSchedule.FreshManifest(manifestSha))
            throw new InvalidDataException("Fresh bounded panel required; the exposed V1 manifest is not a holdout");
        var rows=new List<Input>();var ids=new HashSet<string>(StringComparer.Ordinal);var original=new HashSet<string>(StringComparer.Ordinal);
        var decoded=new HashSet<string>(StringComparer.Ordinal);var selected=new HashSet<string>(StringComparer.Ordinal);var semantic=new HashSet<string>(StringComparer.Ordinal);
        for(int i=0;i<expected;i++)
        {
            string line=await input.ReadLineAsync(stop)??throw new EndOfStreamException("Incomplete preregistered panel");
            var row=ParseInput(line,manifestSha,metadataOnly);
            if(!ids.Add(row.Id)||!original.Add(row.Binding.GetProperty("originalSha256").GetString()!)||
                !decoded.Add(row.Binding.GetProperty("decodedNativeSha256").GetString()!)||!selected.Add(row.Binding.GetProperty("selectedNativeSha256").GetString()!)||!semantic.Add(row.SemanticSha))
                throw new InvalidDataException("Repeated original/selected/semantic wave is not an independent source case");
            rows.Add(row);
        }
        if(await input.ReadLineAsync(stop)!=null)throw new InvalidDataException("Unexpected additional panel cases");
        // Exact duplicate guards do not prove family independence: separate
        // independent reference curator and sealed family manifest required.
        return rows.ToArray();
    }
    internal static string AcousticPrompt(IReadOnlyList<ResearchChoice> options)=>
        "What is the predominant audible content of this recording? Base the answer only on what can be heard. "+
        "Choose exactly one: "+ResearchChoiceSchedule.Display(options)+". Reply only with its letter or exact option word. Do not transcribe speech or lyrics.";
    internal static string RelevancePrompt(IReadOnlyList<ResearchChoice> options,JsonElement evidence,bool metadataOnly)=>
        (metadataOnly?"No waveform is available. Assess the role only from the measured evidence, and defer when insufficient. ":
            "Assess the isolated source using the recording and its measured evidence. Do not infer an unavailable gameplay role. ")+
        "Should this source contribute to tactile feedback? Choose exactly one: "+ResearchChoiceSchedule.Display(options)+
        ". Intentional interaction cues may be relevant, including UI; not all environmental textures are physical activity. "+
        "Reply only with its letter or exact option word. Native spectrum is measured only up to sampleRate/2; zero entries in bands beyond that Nyquist limit indicate unavailable frequency coverage, not proven absence of acoustic content.\nActual measured evidence for this source only: "+evidence.GetRawText();

    public static async Task Run(string package,string archive,string staging,string report,bool metadataOnly,int expected,string manifestSha,string familyGatePath,string familyGateSha)
    {
        if(File.Exists(report)||!ResearchChoiceSchedule.FreshManifest(manifestSha))
            throw new InvalidDataException("Fresh isolated asset diagnostic required");
        ResearchCollectorReceipt.RequirePrivateDirectory(Path.GetDirectoryName(Path.GetFullPath(report))!);
        using var stop=new CancellationTokenSource(TimeSpan.FromMinutes(20));
        ConsoleCancelEventHandler cancel=(_,e)=>{e.Cancel=true;stop.Cancel();};Console.CancelKeyPress+=cancel;
        try
        {
            // All rows, hashes, bounds and exact case count validated before
            // loading the model; prior reference labels are never loaded here.
            var inputs=await ReadPanel(Console.In,expected,manifestSha,metadataOnly,stop.Token);
            var familyGate=AssetFamilyGate.Read(familyGatePath,familyGateSha,manifestSha,inputs);
            var ids=inputs.Select(r=>r.Id).ToArray();
            var acoustic=ResearchChoiceSchedule.Build(manifestSha,ids,"acoustic",ResearchChoiceSchedule.Acoustic);
            var relevance=ResearchChoiceSchedule.Build(manifestSha,ids,"relevance",ResearchChoiceSchedule.Relevance);
            string scheduleSha=ResearchChoiceSchedule.Digest(acoustic,relevance);
            var transport=new LiquidPinnedResearchTransport(archive,staging,true,metadataOnly);
            var rows=new List<object>();var clock=Stopwatch.StartNew();string? failure=null;
            try
            {
                await transport.Start(package,stop.Token);
                foreach(var row in inputs)
                {
                    var audits=new List<object>();
                    async Task<(string Token,int Position)?> Query(string phase,string prompt,ResearchChoice[] choices)
                    {
                        for(int attempt=0;attempt<2;attempt++)
                        {
                            var sw=Stopwatch.StartNew();var final=await transport.Complete(prompt,row.Wave,stop.Token);
                            var accepted=final.FinishReason=="stop"&&!final.CarriesAudioOrTool&&final.Content is {Length:>0 and <=240}?
                                ResearchChoiceSchedule.Parse(final.Content,choices):null;
                            audits.Add(new{Phase=phase,HasAudio=row.Wave!=null,Accepted=accepted!=null,Position=accepted?.Position,
                                FinishReason=final.FinishReason is "stop" or "length"?final.FinishReason:"other",
                                Chars=final.Content?.Length,FinalSha256=final.Content==null?null:
                                    Convert.ToHexString(SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(final.Content))),
                                Milliseconds=sw.Elapsed.TotalMilliseconds,transport.LastMetrics});
                            if(accepted!=null)return accepted;
                        }
                        return null;
                    }
                    // No metadata or game framing in the native acoustic
                    // question. No fabricated acoustic score for text-only Qwen.
                    var acousticResult=metadataOnly?null:await Query("acoustic",AcousticPrompt(acoustic[row.Id]),acoustic[row.Id]);
                    // Separate stateless request: no previous answer, caption,
                    // truth label, or transcript forwarded into the role task.
                    var relevanceResult=await Query("relevance",RelevancePrompt(relevance[row.Id],row.Measured,metadataOnly),relevance[row.Id]);
                    rows.Add(new{CaseId=row.Id,SemanticSha256=row.SemanticSha,Measured=row.Measured,Binding=row.Binding,
                        AcousticOrder=acoustic[row.Id].Select(c=>c.Token),Acoustic=acousticResult?.Token,AcousticPosition=acousticResult?.Position,
                        AcousticStatus=metadataOnly?"not-applicable-no-waveform":acousticResult==null?"invalid-final":"complete",
                        RelevanceOrder=relevance[row.Id].Select(c=>c.Token),Relevance=relevanceResult?.Token,RelevancePosition=relevanceResult?.Position,
                        RelevanceStatus=relevanceResult==null?"invalid-final":"complete",Requests=audits});
                }
                transport.ValidateCommit(stop.Token);
            }
            catch(Exception e){failure=e.GetType().Name;}
            finally {await transport.DisposeAsync();}
            var receipt=JsonSerializer.SerializeToUtf8Bytes(new{Schema="HB-ASSET-CONTENT-RELEVANCE-RESULT-2",
                Arm=metadataOnly?"Qwen metadata-only relevance":"Liquid native acoustic and relevance",
                ModelSha256=metadataOnly?LocalWorker.Digest:"9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2",
                ArchiveSha256="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83",
                ProjectorSha256=metadataOnly?null:"BD0FCE0670C96E405A753F996701DEE6568BC6A1318A80091D74FB58F7510D79",
                ManifestSha256=manifestSha,FamilyGate=familyGate,ScheduleSha256=scheduleSha,ExpectedCases=expected,Failure=failure,Rows=rows,
                transport.LoadMilliseconds,transport.PeakBytes,transport.Exited,ElapsedMs=clock.ElapsedMilliseconds,
                Scope="Untouched blinded asset-only evaluation; independent family/source label seal required; no production profiler or renderer qualification."},
                new JsonSerializerOptions{WriteIndented=true});
            ResearchCollectorReceipt.WritePrivateChecked(report,receipt,()=>{});
            if(failure!=null)throw new InvalidDataException("Asset diagnostic incomplete; inspect private sanitized receipt ("+failure+")");
        }
        finally{Console.CancelKeyPress-=cancel;}
    }
}
