using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

// Explicit owner-private, nonproduction native audio understanding diagnostic.
// This asks a natural question about a genuine complete recording, not a
// category, output grammar, haptic-role decision, or benchmark ranking.
internal static class LiquidNaturalDescriptionDiagnostic
{
    internal const string Prompt="What is happening in this recording? Briefly describe what you hear and how it changes.";
    internal static bool HasPrivateFinalText(LiquidFinal final)=>!final.CarriesAudioOrTool&&
        final.Content is {Length:>0 and <=8192} text&&!string.IsNullOrWhiteSpace(text)&&
        !text.Contains("<think>",StringComparison.OrdinalIgnoreCase)&&!text.Contains("</think>",StringComparison.OrdinalIgnoreCase);
    internal static bool IsCompletedText(LiquidFinal final)=>final.FinishReason=="stop"&&HasPrivateFinalText(final);
    internal static void RequireScope(string scopePath,string scopeSha,string manifestSha,string report)
    {
        string path=Path.GetFullPath(scopePath),root=Path.GetDirectoryName(path)!;
        ResearchCollectorReceipt.RequirePrivateDirectory(root);
        if(Path.GetDirectoryName(Path.GetFullPath(report))!=root||File.Exists(Path.Combine(root,"revoke")))
            throw new InvalidDataException("Natural diagnostic scope revoked or mismatched");
        using var f=HapticBridge.Core.Spatial.Files.OpenScopedRead(root,path);
        if(f.Length>32768||!AssetRelevanceQualification.Hex(scopeSha))throw new InvalidDataException("Invalid natural diagnostic scope");
        using var data=new MemoryStream();f.CopyTo(data);byte[] bytes=data.ToArray();
        if(Convert.ToHexString(SHA256.HashData(bytes))!=scopeSha)throw new InvalidDataException("Natural diagnostic scope changed");
        using var doc=JsonDocument.Parse(bytes);var e=doc.RootElement;
        if(!AssetRelevanceQualification.ExactKeys(e,["schema","expiresUtc","manifestSha256","files"])||
            e.GetProperty("schema").GetString()!="HB-LIQUID-NATURAL-PRIVATE-SCOPE-1"||e.GetProperty("manifestSha256").GetString()!=manifestSha||
            e.GetProperty("expiresUtc").GetInt64()<=DateTimeOffset.UtcNow.ToUnixTimeSeconds()||
            !e.GetProperty("files").EnumerateArray().Any(x=>x.GetString()==Path.GetFileName(report)))
            throw new InvalidDataException("Natural diagnostic consent expired or report outside scope");
    }
    public static async Task Run(string package,string archive,string staging,string report,int expected,string manifestSha,string familyGatePath,string familyGateSha,string scopePath,string scopeSha)
    {
        if(expected is <1 or >8||File.Exists(report)||!ResearchChoiceSchedule.FreshManifest(manifestSha))
            throw new InvalidDataException("Fresh bounded natural-description diagnostic required");
        void CheckScope()=>RequireScope(scopePath,scopeSha,manifestSha,report);
        CheckScope();
        using var stop=new CancellationTokenSource(TimeSpan.FromMinutes(12));
        ConsoleCancelEventHandler cancel=(_,e)=>{e.Cancel=true;stop.Cancel();};Console.CancelKeyPress+=cancel;
        try
        {
            // Same full native source/hash/shape verifier and separate
            // independent provenance gate. No labels, source names, identity,
            // metadata, previous responses or categories reach the model.
            var inputs=await AssetContentRelevanceQualification.ReadPanel(Console.In,expected,manifestSha,false,stop.Token);
            if(inputs.Any(x=>x.Binding.GetProperty("windowKind").GetString()!="full-source"))
                throw new InvalidDataException("Natural description requires complete selected sources");
            var gate=AssetFamilyGate.Read(familyGatePath,familyGateSha,manifestSha,inputs);
            var transport=new LiquidPinnedResearchTransport(archive,staging,nativeNaturalDescription:true);
            var rows=new List<object>();var clock=Stopwatch.StartNew();string? failure=null;
            try
            {
                CheckScope();await transport.Start(package,stop.Token);
                foreach(var row in inputs)
                {
                    CheckScope();var sw=Stopwatch.StartNew();var final=await transport.Complete(Prompt,row.Wave,stop.Token);CheckScope();
                    bool completed=IsCompletedText(final);
                    // Final response only, never reasoning or model logs. The
                    // private receipt is deliberately retained for independent
                    // human assessment under the caller's bounded scope;
                    // even accidental transcription remains owner-private.
                    rows.Add(new {CaseId=row.Id,SemanticSha256=row.SemanticSha,Binding=row.Binding,
                        HasAudio=row.Wave!=null,Status=completed?"completed-final":"invalid-final",
                        FinishReason=final.FinishReason is "stop" or "length"?final.FinishReason:"other",
                        FinalText=HasPrivateFinalText(final)?final.Content:null,Chars=final.Content?.Length,
                        FinalSha256=final.Content==null?null:Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(final.Content))),
                        Milliseconds=sw.Elapsed.TotalMilliseconds,transport.LastMetrics});
                }
                CheckScope();transport.ValidateCommit(stop.Token);
            }
            catch(Exception ex){failure=ex.GetType().Name;}
            finally{await transport.DisposeAsync();}
            if(!transport.Exited)failure??="WorkerNotExited";
            var receipt=JsonSerializer.SerializeToUtf8Bytes(new{
                Schema="HB-LIQUID-NATURAL-DESCRIPTION-DIAGNOSTIC-1",ManifestSha256=manifestSha,FamilyGate=gate,ScopeSha256=scopeSha,
                PromptSha256=Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Prompt))),
                SystemMode="official-natural-user-only",ExpectedCases=expected,
                ModelSha256="9A773289BD321ED879CD3A76545F6ACA506E403851A45FB315420AEE45625BE2",
                ArchiveSha256="20BC773E5520FD593DF1CD7F51D9845F4B7E565296FBDA940DB739727358BA83",
                ProjectorSha256="BD0FCE0670C96E405A753F996701DEE6568BC6A1318A80091D74FB58F7510D79",
                Rows=rows,Failure=failure,transport.Exited,transport.LoadMilliseconds,transport.PeakBytes,ElapsedMs=clock.ElapsedMilliseconds,
                Scope="Owner-private complete asset-only natural audio description. No category, haptic role or production qualification. No raw response publication."},
                new JsonSerializerOptions{WriteIndented=true});
            ResearchCollectorReceipt.WritePrivateChecked(report,receipt,CheckScope);
            if(failure!=null)throw new InvalidDataException("Natural audio diagnostic incomplete: "+failure);
        }
        finally{Console.CancelKeyPress-=cancel;}
    }
}
