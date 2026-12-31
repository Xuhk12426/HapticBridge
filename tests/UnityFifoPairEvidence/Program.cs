using System.Security.Cryptography;
using System.Text.Json;
using HapticBridge.Core.Spatial;
// Private read-only actual wire qualification through the shared Core decoder.
// No package, runtime activation, profile, haptics output or raw audio.
if(args.Length!=2)throw new ArgumentException("two exact ordinary observation feed paths");
var first=Read(args[0]);var second=Read(args[1]);
Console.WriteLine(JsonSerializer.Serialize(new{ordinary=first.Receipt,spsc=second.Receipt,
    overlap=new{intersection=first.Ids.Intersect(second.Ids,StringComparer.Ordinal).Count(),
        ordinaryOnly=first.Ids.Except(second.Ids,StringComparer.Ordinal).Count(),spscOnly=second.Ids.Except(first.Ids,StringComparer.Ordinal).Count()}},new JsonSerializerOptions{WriteIndented=true}));
static (object Receipt,HashSet<string> Ids) Read(string name)
{
    var path=Path.GetFullPath(name);using var f=File.OpenRead(path);
    if(f.Length is <1 or >8000000)throw new InvalidDataException("feed length");byte[] bytes=new byte[f.Length];f.ReadExactly(bytes);if(f.ReadByte()!=-1||bytes[^1]!=10)throw new InvalidDataException("feed incomplete");
    int rejected=0,positive=0,positioned=0,orphans=0,refresh=0,unknown=0,epoch=0,gaps=0;long last=0,records=0;
    var life=new Dictionary<long,Life>();var ids=new HashSet<string>(StringComparer.Ordinal);
    foreach(var line in new System.Text.UTF8Encoding(false,true).GetString(bytes).Split('\n')[..^1])
    {
        if(line=="{\"HapticBridgeEpoch\":1}"&&epoch==0&&records==0){epoch=1;continue;}
        if(epoch!=1)throw new InvalidDataException("Missing/faulted epoch");
        if(!AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.Generic,0,out var e,out long seq)){rejected++;continue;}
        records++;if(seq!=last+1)gaps++;last=seq;
        if(e.Category==Sound.Unknown)unknown++;else throw new InvalidDataException("unexpected authored classification");
        ids.Add(e.Id);life.TryGetValue(e.Instance,out var state);
        if(e.Phase==Phase.Start)
        {
            if(state==null){state=new(e.Id);life.Add(e.Instance,state);}
            else if(state.Closed||state.Id!=e.Id){orphans++;continue;}
            else refresh++;
        }
        else if(state==null||state.Closed||state.Id!=e.Id){orphans++;continue;}
        if(e.Level>0&&e.Spectrum!=null&&e.Phase!=Phase.Stop){positive++;state!.Positive++;if(e.Position!=null)positioned++;}
        if(e.Phase==Phase.Stop)state!.Closed=true;
    }
    if(epoch!=1||records==0)throw new InvalidDataException("No decoded source data");
    return(new{feedSha256=Convert.ToHexString(SHA256.HashData(bytes)),decoded=records,rejected,gaps,unknown,positive,positioned,stableIds=ids.Count,instances=life.Count,refresh,
        closed=life.Values.Count(x=>x.Closed),closedPositive=life.Values.Count(x=>x.Closed&&x.Positive>0),orphans},ids);
}
sealed class Life(string id){public readonly string Id=id;public int Positive;public bool Closed;}
