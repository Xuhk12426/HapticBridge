using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

internal sealed record ResearchChoice(string Token,string Explanation);

/// <summary>Preregisterable, label-free cyclic option schedule. No inference, role or truth inputs.</summary>
internal static class ResearchChoiceSchedule
{
    internal const string ExposedAssetV1Manifest="C12FAEE0BB892C2464D3FB0EB2F1DC3E75EF7B2824EBA638CB5740EBB6314FDB";
    internal static bool FreshManifest(string sha)=>sha is {Length:64}&&sha.All(char.IsAsciiHexDigitUpper)&&sha!=ExposedAssetV1Manifest;

    internal static readonly ResearchChoice[] Acoustic=[
        new("SPEECH","spoken human voice"),
        new("MUSIC","instrumental or sung musical performance"),
        new("EFFECT","distinct nonmusical contact, mechanical, creature or environmental sound event"),
        new("AMBIENT","ongoing nonmusical background or environmental texture"),
        new("UNCERTAIN","unclear, ambiguous or multiple sources without a dominant category")];
    internal static readonly ResearchChoice[] Relevance=[
        new("INCLUDE","meaningful physical activity or intentional interaction cue"),
        new("EXCLUDE","dialogue, music or irrelevant sound"),
        new("DEFER","role uncertain")];

    internal static Dictionary<string,ResearchChoice[]> Build(string panelSha,IReadOnlyList<string> ids,string domain,IReadOnlyList<ResearchChoice> options)
    {
        if(!FreshManifest(panelSha)||domain is not ("acoustic" or "relevance")||ids.Count is <1 or >20||
            ids.Any(id=>id.Length!=13||id[0]!='C'||!id[1..].All(char.IsAsciiHexDigitLower))||
            ids.Distinct(StringComparer.Ordinal).Count()!=ids.Count||options.Count is <2 or >8||
            options.Select(o=>o.Token).Distinct(StringComparer.Ordinal).Count()!=options.Count)
            throw new InvalidDataException("Invalid blinded choice schedule scope");
        // Hash-sort only opaque IDs, not the audio, labels or display order.
        // A complete cyclic rotation is a Latin square; any remainder is
        // balanced overall to within one occurrence in every answer slot.
        string Rank(string id)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes("HB-choice-v2\0"+domain+"\0"+panelSha+"\0"+id)));
        var ordered=ids.OrderBy(Rank,StringComparer.Ordinal).ThenBy(id=>id,StringComparer.Ordinal).ToArray();
        var schedule=new Dictionary<string,ResearchChoice[]>(StringComparer.Ordinal);
        for(int rank=0;rank<ordered.Length;rank++)
            schedule.Add(ordered[rank],Enumerable.Range(0,options.Count).Select(i=>options[(i+rank)%options.Count]).ToArray());
        return schedule;
    }
    internal static string Display(IReadOnlyList<ResearchChoice> options)=>
        string.Join("; ",options.Select((c,i)=>((char)('A'+i))+". "+c.Token+" ("+c.Explanation+")"));
    internal static (string Token,int Position)? Parse(string? text,IReadOnlyList<ResearchChoice> options)
    {
        if(text==null)return null;
        text=text.Trim();
        for(int i=0;i<options.Count;i++)
        {
            string letter=((char)('A'+i)).ToString(),token=options[i].Token;
            if(text.Equals(letter,StringComparison.OrdinalIgnoreCase)||text.Equals(token,StringComparison.OrdinalIgnoreCase)||
                text.Equals(letter+". "+token,StringComparison.OrdinalIgnoreCase))return (token,i);
        }
        return null;
    }
    internal static string Digest(IReadOnlyDictionary<string,ResearchChoice[]> acoustic,IReadOnlyDictionary<string,ResearchChoice[]> relevance)
    {
        // Canonical sorted keys, independent of input ordering.
        var canonical=acoustic.Keys.Order(StringComparer.Ordinal).Select(id=>new{Id=id,
            Acoustic=acoustic[id].Select(c=>c.Token).ToArray(),Relevance=relevance[id].Select(c=>c.Token).ToArray()}).ToArray();
        return Convert.ToHexString(SHA256.HashData(JsonSerializer.SerializeToUtf8Bytes(canonical)));
    }
}
