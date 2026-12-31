using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Actual shared packet decoder, discovery-only evidence. This doesn't
// call OpenALQualification (which is explicitly pinned to 1.25.2).
var allowRetainedTail=args.Length==2&&args[1]=="--retained-epoch";
if(args.Length!=1&&!allowRetainedTail)throw new ArgumentException("one exact ordinary observation JSONL; optional --retained-epoch for nonqualifying rollover diagnosis");
using var f=File.OpenRead(args[0]);
if(f.Length is <1 or >8000000)throw new InvalidDataException("feed bound");
byte[] bytes=new byte[f.Length];f.ReadExactly(bytes);
if(bytes[^1]!=10||f.ReadByte()!=-1)throw new InvalidDataException("incomplete feed");
var lines=new UTF8Encoding(false,true).GetString(bytes).Split('\n');
var life=new Dictionary<long,Voice>();var ids=new HashSet<string>(StringComparer.Ordinal);
int epoch=0,records=0,rejected=0,gaps=0,positive=0,positioned=0,orphans=0,refresh=0,heartbeat=0,starts=0,updates=0,stops=0,maxConcurrent=0;
long first=0,last=0;int carryInPackets=0,noncentral=0,left=0,right=0,spectrum14=0;
double minLevel=double.PositiveInfinity,maxLevel=0;
foreach(var line in lines[..^1])
{
    if(line=="{\"HapticBridgeEpoch\":1}"&&epoch==0&&records==0){epoch=1;continue;}
    if(allowRetainedTail&&epoch==0&&records==0&&line.StartsWith("{\"HapticBridgeEpoch\":"))
    {
        const string prefix="{\"HapticBridgeEpoch\":";
        if(line.EndsWith('}')&&int.TryParse(line.AsSpan(prefix.Length,line.Length-prefix.Length-1),out var value)&&value>1&&line==prefix+value+"}")
        {epoch=value;continue;}
    }
    if(line=="{\"HapticBridgeEffectsAlive\":1}"){heartbeat++;continue;}
    if((epoch==0||(!allowRetainedTail&&epoch!=1))||!AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.OpenAL,0,out var e,out var seq)){rejected++;continue;}
    records++;if(records==1)first=seq;
    if((records>1||epoch==1)&&seq!=last+1)gaps++;last=seq;
    if(e.Category!=Sound.Unknown||!e.Id.StartsWith("openal.buffer.",StringComparison.Ordinal))
        throw new InvalidDataException("unqualified authored or nonstatic observation");
    ids.Add(e.Id);
    life.TryGetValue(e.Instance,out var state);
    if(e.Phase==Phase.Start)
    {
        starts++;
        if(state==null){state=new(e.Id,false);life.Add(e.Instance,state);}
        else if(state.Closed||state.Id!=e.Id){orphans++;continue;}
        else {refresh++;state.SeenStart=true;}
    }
    else if(state==null&&allowRetainedTail&&epoch>1)
    {state=new(e.Id,true);life.Add(e.Instance,state);carryInPackets++;if(e.Phase==Phase.Stop){stops++;state.Closed=true;}else updates++;}
    else if(state==null||state.Closed||state.Id!=e.Id){orphans++;continue;}
    else if(e.Phase==Phase.Stop){stops++;state.Closed=true;}
    else {updates++;if(!state.SeenStart)carryInPackets++;}
    if(e.Phase!=Phase.Stop&&e.Level>0&&e.Spectrum!=null)
    {
        positive++;state!.Positive++;if(e.Position!=null)positioned++;
        if(e.Position is {} source&&e.Listener is {} listener&&source!=listener)noncentral++;
        if(e.Pan<0)left++;else if(e.Pan>0)right++;
        if(e.Spectrum.Length==14)spectrum14++;
        minLevel=Math.Min(minLevel,e.Level);maxLevel=Math.Max(maxLevel,e.Level);
    }
    maxConcurrent=Math.Max(maxConcurrent,life.Values.Count(x=>!x.Closed));
}
var receipt=new{feedSha256=Convert.ToHexString(SHA256.HashData(bytes)),decoded=records,rejected,gaps,heartbeat,starts,updates,stops,refresh,positive,positioned,stableIds=ids.Count,
    instances=life.Count,closed=life.Values.Count(x=>x.Closed),closedPositive=life.Values.Count(x=>x.Closed&&x.Positive>0),maxConcurrent,orphans,
    epoch,firstSequence=first,lastSequence=last,retainedTailOnly=epoch>1,carryInInstances=life.Values.Count(x=>x.CarryIn),preRefreshCarryInPackets=carryInPackets,
    // A first retained Start may itself be periodic refresh; no original onset proof.
    startMarkerAndStopWithinEpoch=life.Values.Count(x=>x.Closed&&!x.CarryIn),noncentral,left,right,spectrum14,minLevel=positive>0?(double?)minLevel:null,maxLevel=positive>0?(double?)maxLevel:null};
Console.WriteLine(JsonSerializer.Serialize(receipt,new JsonSerializerOptions{WriteIndented=true}));
if(epoch!=1||records==0||rejected!=0||gaps!=0||heartbeat!=0||orphans!=0||positive==0||life.Values.Any(v=>!v.Closed))
    Environment.ExitCode=2;
// A retained epoch is NEVER a full-session qualification, even if its tail
// contains only complete in-epoch lifecycles. Exit 3 is explicitly diagnostic.
if(allowRetainedTail&&epoch>1&&records>0&&rejected==0&&gaps==0&&heartbeat==0&&orphans==0&&positive>0&&life.Values.All(v=>v.Closed))
    Environment.ExitCode=3;
sealed class Voice(string id,bool carryIn){public readonly string Id=id;public readonly bool CarryIn=carryIn;public bool SeenStart=!carryIn;public bool Closed;public int Positive;}
