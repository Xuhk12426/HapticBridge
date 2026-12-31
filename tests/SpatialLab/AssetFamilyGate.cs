using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Separate private, label-free receipt created by an independent source
// curator. Hash binding verifies the declared inventory, not its truth.
// A real curator must establish recording-family identity and a complete
// prior-exposure inventory before issuing it. Never pass it to the model.
internal static class AssetFamilyGate
{
    internal sealed record Result(string GateSha256,string SealedReferenceSha256,string PriorFamilyInventorySha256,string PriorExposureMode,string OriginEvidenceSha256,int UniqueFamilies);
    internal static string InventoryDigest(IEnumerable<string> families)=>
        Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(families.Order(StringComparer.Ordinal).ToArray())));

    internal static Result Validate(JsonElement gate,string gateSha,string manifestSha,IReadOnlyList<AssetContentRelevanceQualification.Input> rows)
    {
        if(!AssetRelevanceQualification.Hex(gateSha)||
            !AssetRelevanceQualification.ExactKeys(gate,["schema","manifestSha256","sealedReferenceSha256","priorExposureMode","originEvidenceSha256","priorFamilyInventorySha256","priorFamilies","priorOrigins","cases"])||
            gate.GetProperty("schema").GetString()!="HB-INDEPENDENT-ASSET-FAMILY-GATE-2"||
            gate.GetProperty("manifestSha256").GetString()!=manifestSha)
            throw new InvalidDataException("Independent family receipt scope mismatch");
        string sealedSha=gate.GetProperty("sealedReferenceSha256").GetString()??"",priorSha=gate.GetProperty("priorFamilyInventorySha256").GetString()??"",
            mode=gate.GetProperty("priorExposureMode").GetString()??"",originEvidence=gate.GetProperty("originEvidenceSha256").GetString()??"";
        if(!AssetRelevanceQualification.Hex(sealedSha)||!AssetRelevanceQualification.Hex(priorSha)||!AssetRelevanceQualification.Hex(originEvidence)||
            mode is not ("complete-family-inventory" or "independent-disjoint-origin"))
            throw new InvalidDataException("Missing independent reference or prior exposure digest");
        var priorNode=gate.GetProperty("priorFamilies");var priorOrigins=gate.GetProperty("priorOrigins");var cases=gate.GetProperty("cases");
        if(priorNode.ValueKind!=JsonValueKind.Array||priorNode.GetArrayLength()>4096||
            priorOrigins.ValueKind!=JsonValueKind.Array||priorOrigins.GetArrayLength()>256||
            mode=="complete-family-inventory"&&priorNode.GetArrayLength()==0||mode=="independent-disjoint-origin"&&priorOrigins.GetArrayLength()==0||
            cases.ValueKind!=JsonValueKind.Array||cases.GetArrayLength()!=rows.Count)
            throw new InvalidDataException("Missing complete prior exposure inventory or exact panel binding");
        string[] prior=priorNode.EnumerateArray().Select(x=>x.GetString()??"").ToArray();
        if(prior.Any(x=>!AssetRelevanceQualification.Hex(x))||prior.Distinct(StringComparer.Ordinal).Count()!=prior.Length||
            InventoryDigest(prior)!=priorSha)
            throw new InvalidDataException("Independent prior inventory digest/uniqueness mismatch");
        string[] origins=priorOrigins.EnumerateArray().Select(x=>x.GetString()??"").ToArray();
        if(origins.Any(x=>!AssetRelevanceQualification.Hex(x))||origins.Distinct(StringComparer.Ordinal).Count()!=origins.Length)
            throw new InvalidDataException("Invalid independently verified prior origins");
        var exposed=prior.ToHashSet(StringComparer.Ordinal);var priorOriginSet=origins.ToHashSet(StringComparer.Ordinal);var fresh=new HashSet<string>(StringComparer.Ordinal);
        var byId=rows.ToDictionary(x=>x.Id,StringComparer.Ordinal);var seen=new HashSet<string>(StringComparer.Ordinal);
        foreach(var c in cases.EnumerateArray())
        {
            if(!AssetRelevanceQualification.ExactKeys(c,["caseId","familySha256","originSha256","originalSha256","selectedNativeSha256","semanticSha256"]))
                throw new InvalidDataException("Independent family receipt contains unsupported fields");
            string id=c.GetProperty("caseId").GetString()??"",family=c.GetProperty("familySha256").GetString()??"",origin=c.GetProperty("originSha256").GetString()??"";
            if(!seen.Add(id)||!byId.TryGetValue(id,out var row)||!AssetRelevanceQualification.Hex(family)||
                !fresh.Add(family)||exposed.Contains(family)||!AssetRelevanceQualification.Hex(origin)||
                mode=="independent-disjoint-origin"&&priorOriginSet.Contains(origin)||
                c.GetProperty("originalSha256").GetString()!=row.Binding.GetProperty("originalSha256").GetString()||
                c.GetProperty("selectedNativeSha256").GetString()!=row.Binding.GetProperty("selectedNativeSha256").GetString()||
                c.GetProperty("semanticSha256").GetString()!=row.SemanticSha)
                throw new InvalidDataException("Repeated/prior family or mismatched source binding");
        }
        return new(gateSha,sealedSha,priorSha,mode,originEvidence,fresh.Count);
    }

    internal static Result Read(string path,string expectedSha,string manifestSha,IReadOnlyList<AssetContentRelevanceQualification.Input> rows)
    {
        if(!OperatingSystem.IsLinux())throw new PlatformNotSupportedException("Private research lab requires Linux");
        path=Path.GetFullPath(path);string directory=Path.GetDirectoryName(path)!;
        ResearchCollectorReceipt.RequirePrivateDirectory(directory);
        if((File.GetUnixFileMode(path)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|
            UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))!=0)
            throw new IOException("Independent family gate must be owner-private");
        using var file=Files.OpenScopedRead(directory,path);
        if(file.Length is <=0 or >1048576)throw new InvalidDataException("Independent family receipt exceeds bound");
        byte[] data=new byte[(int)file.Length];file.ReadExactly(data);
        if(file.ReadByte()!=-1||Convert.ToHexString(SHA256.HashData(data))!=expectedSha)
            throw new InvalidDataException("Independent family receipt changed");
        using var parsed=JsonDocument.Parse(data);
        return Validate(parsed.RootElement,expectedSha,manifestSha,rows);
    }
}
