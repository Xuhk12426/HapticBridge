using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

internal static class AssetContentProtocolTests
{
    private static void Check(bool ok,string reason){if(!ok)throw new Exception("Asset content protocol: "+reason);}
    private static string Sha(string s)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(s)));
    private static void Reject(Action run,string reason)
    {
        try {run();}catch(InvalidDataException){return;}throw new Exception("Accepted invalid controlled "+reason);
    }
    private static async Task RejectAsync(Func<Task> run,string reason)
    {
        try{await run();}catch(Exception e)when(e is InvalidDataException or EndOfStreamException){return;}
        throw new Exception("Accepted invalid controlled "+reason);
    }
    internal static async Task Run()
    {
        string manifest=Sha("fresh-controlled-manifest");string[] ids=Enumerable.Range(0,11).Select(i=>"C"+i.ToString("x12")).ToArray();
        var a=ResearchChoiceSchedule.Build(manifest,ids,"acoustic",ResearchChoiceSchedule.Acoustic);
        var r=ResearchChoiceSchedule.Build(manifest,ids,"relevance",ResearchChoiceSchedule.Relevance);
        var aReverse=ResearchChoiceSchedule.Build(manifest,ids.Reverse().ToArray(),"acoustic",ResearchChoiceSchedule.Acoustic);
        var rReverse=ResearchChoiceSchedule.Build(manifest,ids.Reverse().ToArray(),"relevance",ResearchChoiceSchedule.Relevance);
        Check(ResearchChoiceSchedule.Digest(a,r)=="470003D7929510365971DFA6C4232576FAD6D84205488FFD7401C632A100A2F3"&&
            ResearchChoiceSchedule.Digest(a,r)==ResearchChoiceSchedule.Digest(aReverse,rReverse),"cross-language deterministic schedule");
        foreach(var schedule in new[]{a,r})
        {
            var options=schedule.Values.First();
            foreach(var token in options.Select(c=>c.Token))
            {
                int[] counts=Enumerable.Range(0,options.Length).Select(p=>schedule.Values.Count(o=>o[p].Token==token)).ToArray();
                Check(counts.Max()-counts.Min()<=1,"balanced option positions");
            }
            foreach(var entry in schedule)
            {
                for(int i=0;i<entry.Value.Length;i++)
                {
                    string letter=((char)('A'+i)).ToString(),token=entry.Value[i].Token;
                    var parsed=ResearchChoiceSchedule.Parse(letter,entry.Value);
                    Check(parsed?.Token==token&&parsed?.Position==i&&ResearchChoiceSchedule.Parse(token,entry.Value)==parsed&&
                        ResearchChoiceSchedule.Parse(letter+". "+token,entry.Value)==parsed,"exact displayed option binding");
                    Check(ResearchChoiceSchedule.Parse(letter+". "+entry.Value[(i+1)%entry.Value.Length].Token,entry.Value)==null,"mismatched letter/token accepted");
                }
                Check(ResearchChoiceSchedule.Parse("probably "+entry.Value[0].Token,entry.Value)==null,"fuzzy answer accepted");
            }
        }
        Reject(()=>ResearchChoiceSchedule.Build(ResearchChoiceSchedule.ExposedAssetV1Manifest,ids,"acoustic",ResearchChoiceSchedule.Acoustic),"old exposed panel");
        Reject(()=>ResearchChoiceSchedule.Build(manifest,[ids[0],ids[0]],"acoustic",ResearchChoiceSchedule.Acoustic),"duplicate opaque ID");
        byte[] wave;
        using(var mem=new MemoryStream()){using(var w=new BinaryWriter(mem,Encoding.ASCII,true)){
            w.Write("RIFF"u8);w.Write(356);w.Write("WAVEfmt "u8);w.Write(16);w.Write((short)1);w.Write((short)1);
            w.Write(16000);w.Write(32000);w.Write((short)2);w.Write((short)16);w.Write("data"u8);w.Write(320);
            for(int i=0;i<160;i++)w.Write((short)(i==5?500:0));
        }wave=mem.ToArray();}
        string waveHash=Convert.ToHexString(SHA256.HashData(wave));
        var measure=new{durationSeconds=.01,sampleRate=44100,channels=1,frames=441,rmsDbFS=-20d,peakDbFS=-10d,
            envelope20msQuantileDbFS=new[]{-30d,-25,-20,-15,-10},envelopeOrderedSegmentRmsDbFS=new[]{-20d},
            nativeSpectrumBandEdgesHz=new[]{0,80,250,1000,4000,8000,16000,22051},nativeSpectrumBandPowerFractions=new[]{1d,0,0,0,0,0,0},stereoCorrelation=(double?)null};
        object Binding(int i,string? decoded=null)=>new{originalSha256=Sha("original "+i),decodedNativeSha256=decoded??Sha("decoded "+i),
            selectedNativeSha256=Sha("selected "+i),fullSourceFrames=441,windowStartFrame=0,windowKind="full-source",semanticFrames=160,semanticSampleRate=16000};
        string Row(int i,string? decoded=null)=>JsonSerializer.Serialize(new{caseId=ids[i],manifestSha256=manifest,
            semanticSha256=Sha("semantic "+i),measured=measure,binding=Binding(i,decoded)});
        var native=JsonSerializer.Serialize(new{caseId=ids[0],manifestSha256=manifest,semanticSha256=waveHash,measured=measure,binding=Binding(0),wave=Convert.ToBase64String(wave)});
        Check(AssetContentRelevanceQualification.ParseInput(native,manifest,false).Wave!.SequenceEqual(wave),"native waveform validated");
        Reject(()=>AssetContentRelevanceQualification.ParseInput(native,manifest,true),"audio leaked to metadata comparator");
        Reject(()=>AssetContentRelevanceQualification.ParseInput(native.Replace(waveHash,Sha("wrong")),manifest,false),"mismatched native SHA");
        var rows=await AssetContentRelevanceQualification.ReadPanel(new StringReader(Row(0)+"\n"+Row(1)),2,manifest,true,default);
        Check(rows.Length==2&&rows.All(x=>x.Wave==null),"complete metadata preflight");
        await RejectAsync(async()=>{await AssetContentRelevanceQualification.ReadPanel(new StringReader(Row(0)),2,manifest,true,default);},"incomplete panel");
        await RejectAsync(async()=>{await AssetContentRelevanceQualification.ReadPanel(new StringReader(Row(0)+"\n"+Row(1,Sha("decoded 0"))),2,manifest,true,default);},"duplicate decoded full source");
        await RejectAsync(async()=>{await AssetContentRelevanceQualification.ReadPanel(new StringReader(Row(0)+"\n"+Row(1)),1,manifest,true,default);},"extra rows");
        string priorFamily=Sha("prior family"),priorOrigin=Sha("prior origin");
        object Case(int i,string family,string origin)=>new{caseId=rows[i].Id,familySha256=family,originSha256=origin,
            originalSha256=rows[i].Binding.GetProperty("originalSha256").GetString(),
            selectedNativeSha256=rows[i].Binding.GetProperty("selectedNativeSha256").GetString(),semanticSha256=rows[i].SemanticSha};
        JsonElement Gate(string mode,string[] prior,string[] origins,object[] cases)=>JsonSerializer.SerializeToElement(new{schema="HB-INDEPENDENT-ASSET-FAMILY-GATE-2",
            manifestSha256=manifest,sealedReferenceSha256=Sha("sealed fictional controlled labels"),priorExposureMode=mode,
            originEvidenceSha256=Sha("controlled origin proof"),priorFamilyInventorySha256=AssetFamilyGate.InventoryDigest(prior),
            priorFamilies=prior,priorOrigins=origins,cases});
        var freshCases=new[]{Case(0,Sha("family0"),Sha("origin0")),Case(1,Sha("family1"),Sha("origin1"))};
        Check(AssetFamilyGate.Validate(Gate("complete-family-inventory",[priorFamily],[priorOrigin],freshCases),Sha("gate"),manifest,rows).UniqueFamilies==2,
            "complete family inventory binding");
        Check(AssetFamilyGate.Validate(Gate("independent-disjoint-origin",[],[priorOrigin],freshCases),Sha("gate"),manifest,rows).UniqueFamilies==2,
            "independent origin alternative");
        Reject(()=>AssetFamilyGate.Validate(Gate("complete-family-inventory",[priorFamily],[priorOrigin],[Case(0,priorFamily,Sha("origin0")),freshCases[1]]),Sha("gate"),manifest,rows),"prior family collision");
        Reject(()=>AssetFamilyGate.Validate(Gate("independent-disjoint-origin",[],[priorOrigin],[Case(0,Sha("family0"),priorOrigin),freshCases[1]]),Sha("gate"),manifest,rows),"prior origin collision");
        Reject(()=>AssetFamilyGate.Validate(Gate("complete-family-inventory",[priorFamily],[],[Case(0,Sha("family0"),Sha("origin0")),Case(1,Sha("family0"),Sha("origin1"))]),Sha("gate"),manifest,rows),"same family twice");
        foreach(int sampleRate in new[]{8000,16000,22050,44100,48000,96000,192000})
        {
            int frames=sampleRate/10,semanticFrames=frames*16000/sampleRate;
            var variableMeasure=JsonSerializer.SerializeToElement(new{durationSeconds=frames/(double)sampleRate,sampleRate,channels=2,frames,
                rmsDbFS=-20d,peakDbFS=-10d,envelope20msQuantileDbFS=new[]{-30d,-25,-20,-15,-10},envelopeOrderedSegmentRmsDbFS=new[]{-20d},
                nativeSpectrumBandEdgesHz=new[]{0,80,250,1000,4000,8000,16000,Math.Max(16001,sampleRate/2+1)},
                nativeSpectrumBandPowerFractions=new[]{1d,0,0,0,0,0,0},stereoCorrelation=.75});
            JsonElement VariableBinding(int total,int semFrames)=>JsonSerializer.SerializeToElement(new{originalSha256=Sha("controlled original"),
                decodedNativeSha256=Sha("controlled decoded"),selectedNativeSha256=Sha("controlled selected"),fullSourceFrames=total,
                windowStartFrame=(total-frames)/2,windowKind="centered-contiguous",semanticFrames=semFrames,semanticSampleRate=16000});
            Check(AssetRelevanceQualification.ValidMeasurements(variableMeasure,true)&&
                AssetRelevanceQualification.ValidBinding(VariableBinding(frames*2,semanticFrames),variableMeasure,true),"variable native rate/frame proof "+sampleRate);
            Check(sampleRate==44100||!AssetRelevanceQualification.ValidMeasurements(variableMeasure),"legacy rate constraint unchanged");
            Check(!AssetRelevanceQualification.ValidBinding(VariableBinding(frames*2,semanticFrames+1),variableMeasure,true)&&
                !AssetRelevanceQualification.ValidBinding(VariableBinding(128*1024*1024/8+2,semanticFrames),variableMeasure,true),"semantic count/native memory cap");
        }
        Check(!AssetContentRelevanceQualification.AcousticPrompt(a[ids[0]]).Contains("tactile",StringComparison.OrdinalIgnoreCase)&&
            !AssetContentRelevanceQualification.RelevancePrompt(r[ids[0]],rows[0].Measured,false).Contains("caption",StringComparison.OrdinalIgnoreCase)&&
            AssetContentRelevanceQualification.RelevancePrompt(r[ids[0]],rows[0].Measured,false).Contains("unavailable frequency coverage",StringComparison.Ordinal),
            "separate stateless prompts");
        var natural=JsonSerializer.SerializeToElement(LiquidPinnedResearchTransport.BuildNativeMessages(
            LiquidNaturalDescriptionDiagnostic.Prompt,[1,2,3],false,false,true));
        Check(natural.GetArrayLength()==1&&natural[0].GetProperty("role").GetString()=="user"&&
            natural[0].GetProperty("content").GetArrayLength()==2&&natural[0].GetProperty("content")[0].GetProperty("type").GetString()=="input_audio"&&
            natural[0].GetProperty("content")[0].GetProperty("input_audio").GetProperty("data").GetString()=="AQID"&&
            natural[0].GetProperty("content")[1].GetProperty("text").GetString()==LiquidNaturalDescriptionDiagnostic.Prompt&&
            !LiquidNaturalDescriptionDiagnostic.Prompt.Contains("category",StringComparison.OrdinalIgnoreCase),"official natural user audio-before-text, no system or labels");
        Reject(()=>LiquidPinnedResearchTransport.BuildNativeMessages("question",null,false,false,true),"missing natural audio");
        Reject(()=>LiquidPinnedResearchTransport.BuildNativeMessages("question",[1],false,true,true),"text-only natural audio mode");
        Check(LiquidNaturalDescriptionDiagnostic.IsCompletedText(new("A natural, free description.","stop"))&&
            !LiquidNaturalDescriptionDiagnostic.IsCompletedText(new("A truncated response.","length"))&&
            !LiquidNaturalDescriptionDiagnostic.IsCompletedText(new("<think>not final</think>","stop"))&&
            !LiquidNaturalDescriptionDiagnostic.IsCompletedText(new("audio response","stop",true)),"natural final text validity only; no classification parser");
        if(OperatingSystem.IsLinux())
        {
            var scopeRoot=Path.Combine(Path.GetTempPath(),"HB-natural-scope-"+Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(scopeRoot,UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute);
            try
            {
                string report=Path.Combine(scopeRoot,"private-result.json"),scopePath=Path.Combine(scopeRoot,"scope.json");
                string scope=JsonSerializer.Serialize(new{schema="HB-LIQUID-NATURAL-PRIVATE-SCOPE-1",expiresUtc=DateTimeOffset.UtcNow.ToUnixTimeSeconds()+30,manifestSha256=manifest,files=new[]{"private-result.json"}});
                File.WriteAllText(scopePath,scope);File.SetUnixFileMode(scopePath,UnixFileMode.UserRead|UnixFileMode.UserWrite);
                LiquidNaturalDescriptionDiagnostic.RequireScope(scopePath,Sha(scope),manifest,report);
                Reject(()=>LiquidNaturalDescriptionDiagnostic.RequireScope(scopePath,Sha(scope),manifest,Path.Combine(scopeRoot,"other.json")),"natural report outside consent");
                File.WriteAllText(Path.Combine(scopeRoot,"revoke"),"");
                Reject(()=>LiquidNaturalDescriptionDiagnostic.RequireScope(scopePath,Sha(scope),manifest,report),"revoked natural consent");
            }
            finally{Directory.Delete(scopeRoot,true);}
        }
        Console.WriteLine("PASS controlled counterbalanced exact parser, holdout and duplicate guards, complete panel before startup, independent family/origin binding and no audio for text arm; no model or media evaluation.");
    }
}
