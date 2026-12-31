using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Actual shared packet decoder, discovery-only evidence. This doesn't
// call OpenALQualification (which is explicitly pinned to 1.25.2).
if(args.Length!=1)throw new ArgumentException("one exact ordinary observation JSONL");
using var f=File.OpenRead(args[0]);
if(f.Length is <1 or >8000000)throw new InvalidDataException("feed bound");
byte[] bytes=new byte[f.Length];f.ReadExactly(bytes);
if(bytes[^1]!=10||f.ReadByte()!=-1)throw new InvalidDataException("incomplete feed");
var lines=new UTF8Encoding(false,true).GetString(bytes).Split('\n');
var life=new Dictionary<long,Voice>();var ids=new HashSet<string>(StringComparer.Ordinal);
int epoch=0,records=0,rejected=0,gaps=0,positive=0,positioned=0,orphans=0,refresh=0,heartbeat=0,starts=0,updates=0,stops=0,maxConcurrent=0;
long last=0;
foreach(var line in lines[..^1])
{
    if(line=="{\"HapticBridgeEpoch\":1}"&&epoch==0&&records==0){epoch=1;continue;}
    if(line=="{\"HapticBridgeEffectsAlive\":1}"){heartbeat++;continue;}
    if(epoch!=1||!AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,0,out var e,out var seq)){rejected++;continue;}
    records++;if(seq!=last+1)gaps++;last=seq;
    if(e.Category!=Sound.Unknown||!e.Id.StartsWith("openal.buffer.",StringComparison.Ordinal))
        throw new InvalidDataException("unqualified authored or nonstatic observation");
    ids.Add(e.Id);
    life.TryGetValue(e.Instance,out var state);
    if(e.Phase==Phase.Start)
    {
        starts++;
        if(state==null){state=new(e.Id);life.Add(e.Instance,state);}
        else if(state.Closed||state.Id!=e.Id){orphans++;continue;}
        else refresh++;
    }
    else if(state==null||state.Closed||state.Id!=e.Id){orphans++;continue;}
    else if(e.Phase==Phase.Stop){stops++;state.Closed=true;}
    else updates++;
    if(e.Phase!=Phase.Stop&&e.Level>0&&e.Spectrum!=null){positive++;state!.Positive++;if(e.Position!=null)positioned++;}
    maxConcurrent=Math.Max(maxConcurrent,life.Values.Count(x=>!x.Closed));
}
var receipt=new{feedSha256=Convert.ToHexString(SHA256.HashData(bytes)),decoded=records,rejected,gaps,heartbeat,starts,updates,stops,refresh,positive,positioned,stableIds=ids.Count,
    instances=life.Count,closed=life.Values.Count(x=>x.Closed),closedPositive=life.Values.Count(x=>x.Closed&&x.Positive>0),maxConcurrent,orphans};
Console.WriteLine(JsonSerializer.Serialize(receipt,new JsonSerializerOptions{WriteIndented=true}));
if(epoch!=1||records==0||rejected!=0||gaps!=0||heartbeat!=0||orphans!=0||positive==0||life.Values.Any(v=>!v.Closed))
    Environment.ExitCode=2;
sealed class Voice(string id){public readonly string Id=id;public bool Closed;public int Positive;}
