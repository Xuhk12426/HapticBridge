using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using HapticBridge.Core.Spatial;

// Private research receipt only: never authorizes a runtime or a game profile.
// Root independently verifies original game/process/adapter and normal exit.
if(args.Length!=7)throw new ArgumentException("feed gameId build fingerprint grantSHA writerReceipt report");
string feed=Path.GetFullPath(args[0]),dir=Path.Combine(Path.GetDirectoryName(feed)!,"isolated-pcm");
string game=args[1],build=args[2],fingerprint=args[3],grantSha=args[4],writerReceipt=Path.GetFullPath(args[5]),report=Path.GetFullPath(args[6]);
Require(!File.Exists(report),"Do not overwrite previous qualification receipt");
Plain(Path.GetDirectoryName(report)!);
if(!OperatingSystem.IsWindows())Require((File.GetUnixFileMode(Path.GetDirectoryName(report)!) & (UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))==0,"Report parent must be owner-private");
Require(Safe(game,128)&&Safe(build,192)&&Hex(fingerprint)&&Hex(grantSha),"Malformed expected scope");
Guid launch; if(!Guid.TryParseExact(Path.GetFileNameWithoutExtension(feed),"N",out launch)||launch==Guid.Empty||Path.GetExtension(feed)!=".jsonl"||Path.GetFileNameWithoutExtension(feed)!=launch.ToString("N"))throw new InvalidDataException("Exact launch filename required");
string session=new Guid(SHA256.HashData(Encoding.ASCII.GetBytes("HB-context-v1/"+Path.GetFileNameWithoutExtension(feed)))[..16]).ToString("N");
Plain(feed);Plain(dir);
if(!OperatingSystem.IsWindows())Require((File.GetUnixFileMode(dir)&(UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute))==0,"Capture directory must be owner-private");
byte[] feedBytes=Bounded(feed,8_000_000);
string feedHash=Convert.ToHexString(SHA256.HashData(feedBytes));
using var wr=JsonDocument.Parse(Bounded(writerReceipt,65536));
var wv=wr.RootElement;
string[] expectedKeys=["Launch","FeedHash","ExitCode","WriterSettled","WriterFailed","WriterAgeDrops","WriterOrphanDrops","WriterAbandonedDrops","GrantCreatedUtcMs"];
Require(wv.ValueKind==JsonValueKind.Object&&wv.EnumerateObject().Select(x=>x.Name).Order(StringComparer.Ordinal).SequenceEqual(expectedKeys.Order(StringComparer.Ordinal)),"Invalid independent writer receipt");
Require(wv.GetProperty("Launch").GetString()==launch.ToString("N")&&wv.GetProperty("FeedHash").GetString()==feedHash&&
        wv.GetProperty("ExitCode").GetInt32()==0&&wv.GetProperty("WriterSettled").GetBoolean()&&!wv.GetProperty("WriterFailed").GetBoolean()&&
        wv.GetProperty("WriterAgeDrops").GetInt64()==0&&wv.GetProperty("WriterOrphanDrops").GetInt64()==0&&wv.GetProperty("WriterAbandonedDrops").GetInt64()==0,"Unsettled/failed or lossy accepted writer records");
long grantCreated=wv.GetProperty("GrantCreatedUtcMs").GetInt64();Require(grantCreated>0,"Invalid grant creation");
string marker=Path.Combine(dir,"grant.txt"),complete=Path.Combine(dir,"completion.txt");
var markerBytes=Bounded(marker,8192);
var grant=Lines(markerBytes);
Require(Convert.ToHexString(SHA256.HashData(markerBytes))==grantSha.ToUpperInvariant(),"Grant hash mismatch");
int maxSeconds=grant.Length==8&&grant[0]=="HBIPCM-GRANT-1"?1:
    grant.Length==9&&grant[0]=="HBIPCM-GRANT-2"&&grant[8]=="2"?2:0;
Require(maxSeconds>0&&grant[1]==game&&grant[2]==build&&grant[3]=="Generic"&&grant[4]==fingerprint&&grant[5]==session,"Scope mismatch");
long expiry=Number(grant[6]);
Require(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()<expiry,"Grant expired or revoked before consumption");
var permitted=grant[7].Split(',');
Require(grantCreated<expiry&&expiry-grantCreated<=3600000,"Invalid grant interval");
Require(permitted.Length is >=1 and <=16&&permitted.Distinct(StringComparer.Ordinal).Count()==permitted.Length&&permitted.All(x=>Safe(x,128)&&x.StartsWith("unity.",StringComparison.Ordinal)&&!x.StartsWith("unity.session.",StringComparison.Ordinal)),"Invalid consent identity list");
var ends=Lines(Bounded(complete,4096));
Require(ends.Length>=7&&ends[0]=="HBIPCM-COMPLETE-1"&&ends[1]==session&&ends[5]=="settled=1"&&ends[6]=="normal=1","Clean completion receipt required");
long retained=Number(ends[2]),invalid=Number(ends[3]),unavailable=Number(ends[4]);
Require(retained>=0&&retained<=16&&invalid>=0&&unavailable>=0&&ends.Length==7+retained,"Completion counts"); 
var files=new SortedDictionary<string,long>(StringComparer.Ordinal);
foreach(string line in ends.Skip(7))
{
    var pair=line.Split(' ');
    Require(pair.Length==2&&Path.GetExtension(pair[0])==".hbipcm"&&Guid.TryParseExact(Path.GetFileNameWithoutExtension(pair[0]),"N",out var fileGuid)&&Path.GetFileNameWithoutExtension(pair[0])==fileGuid.ToString("N")&&files.TryAdd(pair[0],Number(pair[1])),"Invalid completion filename");
}
Require(files.Keys.SequenceEqual(ends.Skip(7).Select(x=>x.Split(' ')[0])),"Completion ordering");
var actual=Directory.EnumerateFileSystemEntries(dir).Select(Path.GetFileName).Order(StringComparer.Ordinal).ToArray();
Require(actual.SequenceEqual(files.Keys.Concat(new[]{"grant.txt","completion.txt"}).Order(StringComparer.Ordinal)),"Unexpected, partial or missing capture files");
Require(files.Values.All(x=>x>0&&x<=8*1024*1024)&&files.Values.Sum()+new FileInfo(complete).Length+new FileInfo(marker).Length<=8*1024*1024,"Capture storage bound");
// Use the actual shared event decoder, not an invented source classification.
var lifecycles=new Dictionary<long,Lifecycle>();long seq=0;bool epoch=false;
string feedText=new UTF8Encoding(false,true).GetString(feedBytes);
Require(feedText.EndsWith('\n'),"Incomplete final wire record");
foreach(var line in feedText.Split('\n')[..^1])
{
    if(line=="{\"HapticBridgeEpoch\":1}"&&!epoch&&seq==0){epoch=true;continue;}
    Require(epoch&&AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.Generic,0,out _,out _),"Invalid actual event packet");
    AuthorizedEventFeed.TryDecodePacket(line,EventAdapter.Generic,0,out var e,out var wireSeq);
    Require(wireSeq==++seq&&e.Category==Sound.Unknown&&e.Discovery!=null,"Sequence or classification mismatch");
    if(e.Phase==Phase.Start)
    {
        if(!lifecycles.TryGetValue(e.Instance,out var existing))lifecycles.Add(e.Instance,new Lifecycle(e.Id));
        else Require(!existing.Closed&&existing.Id==e.Id,"Instance alias or restart");
    }
    Require(lifecycles.TryGetValue(e.Instance,out var track)&&track.Id==e.Id&&!track.Closed,"Unbound or stale instance");
    if(e.Level>0&&e.Spectrum!=null&&e.Phase!=Phase.Stop)track!.Positive++;
    if(e.Phase==Phase.Stop)track!.Closed=true;
}
Require(epoch&&seq>0,"Empty actual feed");
var read=new List<object>();var seenSources=new HashSet<string>(StringComparer.Ordinal);
foreach(var f in files)
{
    var p=Path.Combine(dir,f.Key);Plain(p);
    Require(new FileInfo(p).Length==f.Value,"Capture length mismatch");
    byte[] pcmBytes=Bounded(p,8*1024*1024);Require(pcmBytes.LongLength==f.Value,"Capture changed during read");
    using var reader=new BinaryReader(new MemoryStream(pcmBytes,false),new UTF8Encoding(false,true));
    string magic=Encoding.ASCII.GetString(reader.ReadBytes(8));int version=reader.ReadInt32();
Require(maxSeconds==1&&magic=="HBIPCM01"&&version==1||maxSeconds==2&&magic=="HBIPCM02"&&version==2&&reader.ReadInt32()==2,"PCM version/grant mismatch");
    Require(Field(reader,128)==game&&Field(reader,192)==build&&Field(reader,16)=="Generic"&&Field(reader,64)==fingerprint&&Field(reader,32)==session,"PCM header scope mismatch");
    string id=Field(reader,128);long instance=reader.ReadInt64();
    Require(permitted.Contains(id,StringComparer.Ordinal)&&seenSources.Add(id)&&instance>0,"Invalid/repeated captured source");
    int rate=reader.ReadInt32(),channels=reader.ReadInt32(),clipFrames=reader.ReadInt32(),start=reader.ReadInt32(),frames=reader.ReadInt32();
    int capacity=(rate is >=8000 and <=192000&&channels is 1 or 2&&clipFrames>0)?Math.Min(Math.Min(rate*maxSeconds,clipFrames),384000/channels):0;
    int termination=reader.ReadInt32(),windows=reader.ReadInt32(),last=reader.ReadInt32(),cursor=reader.ReadInt32(),readOk=reader.ReadInt32();
    double firstDsp=reader.ReadDouble(),lastDsp=reader.ReadDouble();long firstUtc=reader.ReadInt64(),lastUtc=reader.ReadInt64();
    float pitch=reader.ReadSingle(),volume=reader.ReadSingle(),listener=reader.ReadSingle(),gain=reader.ReadSingle();
    Require(rate is >=8000 and <=192000&&channels is 1 or 2&&clipFrames>0&&start>=0&&frames>0&&frames<=capacity&&start<=(long)clipFrames-frames&&last>=start&&last<(long)start+frames&&termination is >=1 and <=4&&windows>0&&frames<=(long)windows*1024&&(termination!=1||frames==capacity)&&(termination!=2||(long)start+frames==clipFrames)&&cursor==1&&readOk==1&&
            double.IsFinite(firstDsp)&&double.IsFinite(lastDsp)&&firstDsp>=0&&lastDsp>=firstDsp&&firstUtc>=grantCreated&&lastUtc>=firstUtc&&lastUtc<expiry&&
            float.IsFinite(pitch)&&pitch>0&&float.IsFinite(volume)&&volume>=0&&float.IsFinite(listener)&&listener>=0&&float.IsFinite(gain)&&gain>0,"Invalid PCM measurements");
    Require(lifecycles.TryGetValue(instance,out var track)&&track.Id==id&&track.Closed&&track.Positive>=windows,"No exact complete positive written lifecycle");
    long pcmOffset=reader.BaseStream.Position;
    Require(reader.BaseStream.Length-pcmOffset==(long)frames*channels*4,"Raw frame length mismatch");
    double[] energy=new double[channels];float[] peak=new float[channels];
    for(int i=0;i<frames;i++)for(int c=0;c<channels;c++)
    {
        float value=reader.ReadSingle();Require(float.IsFinite(value)&&value>=-1&&value<=1,"Invalid native PCM");
        energy[c]+=(double)value*value;peak[c]=Math.Max(peak[c],Math.Abs(value));
    }
    Require(reader.BaseStream.Position==reader.BaseStream.Length,"Trailing PCM");
    // Raw original remains private; this aggregate receipt and offset permit
    // a separately authorized semantic resample only after validation.
    read.Add(new{file=f.Key,sha256=Convert.ToHexString(SHA256.HashData(pcmBytes)),id,instance,rate,channels,clipFrames,start,frames,termination,acceptedWindows=windows,positiveWritten=track!.Positive,
        firstDsp,lastDsp,firstUtc,lastUtc,pitch,volume,listener,gain,pcmOffset,peak,rms=energy.Select(x=>Math.Sqrt(x/frames)).ToArray()});
}
Require(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()<expiry&&Hash(marker)==grantSha.ToUpperInvariant(),"Grant revoked during consumption");
var result=new {MaximumConsentSeconds=maxSeconds, Scope="isolated playback-bound pre-mix clip windows; estimated cursor; no semantic, exact post-mix, or persistent profile authority",
    game,build,fingerprint,session,FeedHash=feedHash,Retained=retained,Invalid=invalid,Unavailable=unavailable,WrittenRecords=seq,Captures=read};
var opts=new FileStreamOptions{Mode=FileMode.CreateNew,Access=FileAccess.Write};
if(!OperatingSystem.IsWindows())opts.UnixCreateMode=UnixFileMode.UserRead|UnixFileMode.UserWrite;
using(var w=new FileStream(report,opts))JsonSerializer.Serialize(w,result,new JsonSerializerOptions{WriteIndented=true});
Console.WriteLine(JsonSerializer.Serialize(new{result.Retained,result.Invalid,result.Unavailable,result.WrittenRecords,AcceptedResearchCaptureCount=read.Count}));
static void Require(bool ok,string why){if(!ok)throw new InvalidDataException(why);}
static long Number(string value){Require(long.TryParse(value,NumberStyles.None,CultureInfo.InvariantCulture,out long n)&&n>=0,"Invalid receipt number");return n;}
static bool Hex(string s)=>s.Length==64&&s.All(c=>c is >= '0' and <= '9' or >= 'A' and <= 'F');
static bool Safe(string s,int max)=>s.Length>0&&s.Length<=max&&s.All(c=>c is >= 'A' and <= 'Z' or >= 'a' and <= 'z' or >= '0' and <= '9' or '.' or '_' or '+' or '-');
static byte[] Bounded(string p,int max){Plain(p);using var f=File.OpenRead(p);Require(f.Length>0&&f.Length<=max,"File size bound");byte[] b=new byte[f.Length];f.ReadExactly(b);Require(f.ReadByte()==-1,"File changed");return b;}
static string Hash(string p){using var f=File.OpenRead(p);return Convert.ToHexString(SHA256.HashData(f));}
static void Plain(string p)
{
    for(string? x=Path.GetFullPath(p);!string.IsNullOrEmpty(x);x=Path.GetDirectoryName(x))
        Require((File.GetAttributes(x)&FileAttributes.ReparsePoint)==0,"Reparse path refused");
}
static string[] Lines(byte[] data)
{
    Require(data.Length>0&&data[^1]==10&&data.All(b=>b<=127&&b!=13&&b!=0),"Receipt ASCII/LF");
    return Encoding.ASCII.GetString(data).Split('\n')[..^1];
}
static string Field(BinaryReader r,int max)
{
    int n=r.ReadInt32();Require(n>0&&n<=max,"Invalid field size");byte[] bytes=r.ReadBytes(n);Require(bytes.Length==n&&bytes.All(b=>b>=32&&b<=126),"Invalid field");return Encoding.ASCII.GetString(bytes);
}
internal sealed class Lifecycle(string id){internal readonly string Id=id;internal int Positive;internal bool Closed;}
