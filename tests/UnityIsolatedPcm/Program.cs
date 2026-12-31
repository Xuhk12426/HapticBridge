using HapticBridge.AuthorizedUnity;
using System.Security.Cryptography;
using System.Text;

static void Check(bool b,string reason){if(!b)throw new Exception(reason);}
static void Wait(Func<bool> ready,string reason){Check(SpinWait.SpinUntil(ready,TimeSpan.FromSeconds(8)),reason);}
const string Game="local-A1",Build="1234-5678+ABCD";
string fingerprint=new string('A',64);
static string Id(int n)=>"unity."+n.ToString("x16")+".192000.48000.2";
void Test(Action<IsolatedPcmGrant,string> action,int n=1,int seconds=1)
{
    string root=Path.Combine(Path.GetTempPath(),"hb-ipcm-test-"+Guid.NewGuid().ToString("N"));
    Directory.CreateDirectory(root);
    try{
        string d=Path.Combine(root,"isolated-pcm");Directory.CreateDirectory(d);
        Guid launch=Guid.NewGuid();string feed=Path.Combine(root,launch.ToString("N")+".jsonl"),marker=Path.Combine(d,"grant.txt");
        string session=IsolatedPcmGrant.SessionFor(launch);
        string scope=string.Join("\n",new[]{seconds==2?"HBIPCM-GRANT-2":"HBIPCM-GRANT-1",Game,Build,"Generic",fingerprint,session,(IsolatedPcmGrant.UtcMs()+120000).ToString(System.Globalization.CultureInfo.InvariantCulture),string.Join(",",Enumerable.Range(1,n).Select(Id)),seconds==2?"2":""})+(seconds==2?"\n":"");
        byte[] b=Encoding.ASCII.GetBytes(scope);File.WriteAllBytes(marker,b);string sha=Convert.ToHexString(SHA256.HashData(b));
        Check(IsolatedPcmGrant.Open(feed,null,IsolatedPcmGrant.UtcMs())==null,"no exact grant hash");
        Check(IsolatedPcmGrant.Open(Path.Combine(root,"wrong.jsonl"),sha,IsolatedPcmGrant.UtcMs())==null,"bad session path");
        Check(IsolatedPcmGrant.Open(feed,sha,IsolatedPcmGrant.UtcMs()+180000)==null,"expired");
        var grant=IsolatedPcmGrant.Open(feed,sha,IsolatedPcmGrant.UtcMs());
        Check(grant!=null&&grant.GameId==Game&&grant.Session==session&&grant.MaxSeconds==seconds&&grant.MarkerBytes==(seconds==2?b.Length:0),"exact versioned grant");
        foreach(string malformed in seconds==2?new[]{scope.Replace("HBIPCM-GRANT-2","HBIPCM-GRANT-1"),scope[..^2]+"3\n",scope[..^2]+"02\n",scope[..^2]+"2\n\n"}:new[]{scope+"2\n",scope.Replace("HBIPCM-GRANT-1","HBIPCM-GRANT-2")})
        {
            byte[] bad=Encoding.ASCII.GetBytes(malformed);File.WriteAllBytes(marker,bad);
            Check(IsolatedPcmGrant.Open(feed,Convert.ToHexString(SHA256.HashData(bad)),IsolatedPcmGrant.UtcMs())==null,"reject malformed version or limit, even with matching hash");
        }
        File.WriteAllBytes(marker,b);
        action(grant,d);
    }finally{Directory.Delete(root,true);}
}
static IsolatedClipPcmCapture New(IsolatedPcmGrant g)=>new(g,Environment.CurrentManagedThreadId);
static void Complete(IsolatedClipPcmCapture c,bool retain=true){c.Close(retain);Wait(()=>c.Done,"writer teardown timeout");}
static string[] Files(string d)=>Directory.GetFiles(d,"*.hbipcm");
static void Receipt(IsolatedPcmGrant g,string d,int expected)
{
    var lines=File.ReadAllLines(Path.Combine(d,"completion.txt"));
    Check(lines.Length==7+expected&&lines[0]=="HBIPCM-COMPLETE-1"&&lines[1]==g.Session&&lines[2]==expected.ToString()&&lines[5]=="settled=1"&&lines[6]=="normal=1","exact settled completion receipt");
    Check(lines.Skip(7).SequenceEqual(Files(d).OrderBy(Path.GetFileName,StringComparer.Ordinal).Select(f=>Path.GetFileName(f)+" "+new FileInfo(f).Length)),"exact completion inventory");
}
static string ReadField(BinaryReader b){int n=b.ReadInt32();Check(n is >0 and <=192,"field length");return Encoding.UTF8.GetString(b.ReadBytes(n));}
void Read(IsolatedPcmGrant g,string d,int instance,int start,int frames,int cause,int windows,int last,float[] expected)
{
    Check(Files(d).Length==1,"one file");Receipt(g,d,1);
    using var f=File.OpenRead(Files(d)[0]);using var b=new BinaryReader(f);
    Check(Encoding.ASCII.GetString(b.ReadBytes(8))=="HBIPCM01"&&b.ReadInt32()==1,"header");
    Check(ReadField(b)==Game&&ReadField(b)==Build&&ReadField(b)=="Generic"&&ReadField(b)==fingerprint&&ReadField(b)==g.Session&&ReadField(b)==Id(1),"scope");
    Check(b.ReadInt64()==instance&&b.ReadInt32()==48000&&b.ReadInt32()==2&&b.ReadInt32()==100,"actual clip");
    Check(b.ReadInt32()==start&&b.ReadInt32()==frames&&b.ReadInt32()==cause&&b.ReadInt32()==windows&&b.ReadInt32()==last,"valid native cursor/termination");
    Check(b.ReadInt32()==1&&b.ReadInt32()==1,"estimated, successful read");
    double dsp1=b.ReadDouble(),dsp2=b.ReadDouble();long utc1=b.ReadInt64(),utc2=b.ReadInt64();
    Check(dsp1==1&&dsp2>=dsp1&&utc1>0&&utc2>=utc1,"actual first/last timestamps");
    Check(b.ReadSingle()==1f&&b.ReadSingle()==.5f&&b.ReadSingle()==.75f&&b.ReadSingle()==.3f,"first gain context kept separately from native samples");
    foreach(float v in expected)Check(BitConverter.SingleToInt32Bits(b.ReadSingle())==BitConverter.SingleToInt32Bits(v),"exact native PCM");
    Check(f.Position==f.Length,"no padding or trailing bytes");
}
Test((g,d)=>{
    var c=New(g);object clip=new();
    Check(c.Begin(Id(99),clip,48000,2,100)==null,"unapproved");
    Check(Task.Run(()=>c.Begin(Id(1),clip,48000,2,100)).Result==null,"wrong thread");
    var l=c.Begin(Id(1),clip,48000,2,100);Check(l!=null,"begin");
    l.Gap(); // leading silence without accepted positive record, no capture
    l.Offer(4,3,4,new[]{-.1f,.1f,.000001f,-.0000002f,.3f,.4f,.5f,.6f,1f,1f},1,1,.5f,.75f,.3f);
    l.Offer(4,5,4,new[]{.3f,.4f,.5f,.6f,-.7f,.8f,.9f,-1f,1f,1f},1.02,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Complete(c);
    Read(g,d,4,3,6,3,2,5,new[]{-.1f,.1f,.000001f,-.0000002f,.3f,.4f,.5f,.6f,-.7f,.8f,.9f,-1f});
    Check(c.Retained==1&&c.Invalid==0,"nominal");
});
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(9,0,2,new[]{.2f,.3f,-.2f,-.3f},1,1,.5f,.75f,.3f);
    l.Offer(9,5,2,new[]{.6f,.7f,.8f,.9f},1.02,1,.5f,.75f,.3f);
    Complete(c);Read(g,d,9,0,2,4,1,0,new[]{.2f,.3f,-.2f,-.3f});
});
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(14,98,2,new[]{.2f,.3f,-.2f,-.3f,999f,999f},1,1,.5f,.75f,.3f);
    Complete(c);Read(g,d,14,98,2,2,1,98,new[]{.2f,.3f,-.2f,-.3f});
});
foreach(float invalid in new[]{float.NaN,float.PositiveInfinity,1.001f,-1.001f})
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(5,0,2,new[]{.1f,.1f,.2f,invalid},1,1,.5f,.75f,.3f);
    Complete(c);Check(Files(d).Length==0&&c.Invalid>0,"invalid native input");
});
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(5,0,2,new[]{.1f,.1f,.2f,.2f},1,1,.5f,.75f,.3f);
    l.Offer(6,2,1,new[]{.3f,.3f},1.02,1,.5f,.75f,.3f);
    Complete(c);Check(Files(d).Length==0,"instance mismatch");
});
Test((g,d)=>{
    var c=New(g);object clip=new();
    var l=c.Begin(Id(1),clip,48000,2,100);
    l.Offer(1,0,2,new[]{.1f,.1f,.2f,.2f},1,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Wait(()=>Files(d).Length==1,"committed first");
    Check(c.Begin(Id(1),clip,48000,2,100)==null,"no duplicate capture");
    Check(c.Begin(Id(1),new object(),48000,2,100)==null,"same id different object conflict");
    Complete(c);Check(Files(d).Length==0,"conflicting object revokes committed capture");
});
Test((g,d)=>{
    var c=New(g);object clip=new();
    var l=c.Begin(Id(1),clip,48000,2,100);
    l.Offer(1,0,2,new[]{.1f,.1f,.2f,.2f},1,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Wait(()=>Files(d).Length==1,"first committed");
    l.Invalidate(); // a later queue failure on the same voice
    Complete(c);Check(Files(d).Length==0,"late rejected voice retracts sidecar");
});
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(2,0,1,new[]{.1f,.1f},1,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Wait(()=>Files(d).Length==1,"file before cancel");
    File.Delete(g.Marker);
    Complete(c,false);Check(Files(d).Length==0&&Directory.GetFiles(d,"*.part").Length==0&&!File.Exists(Path.Combine(d,"completion.txt")),"revocation cleans only own sidecars and no success receipt");
});
Test((g,d)=>{
    var c=New(g);var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(2,0,1,new[]{.1f,.1f},1,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Wait(()=>Files(d).Length==1,"file before grant change");
    File.AppendAllText(g.Marker,"unexpected marker change");
    Wait(()=>Files(d).Length==0,"worker detects modified grant and discards");
    Complete(c);Check(Files(d).Length==0&&!File.Exists(Path.Combine(d,"completion.txt")),"normal close cannot restore revoked evidence");
});
Test((g,d)=>{
    long clock=IsolatedPcmGrant.UtcMs();
    var c=new IsolatedClipPcmCapture(g,Environment.CurrentManagedThreadId,()=>Interlocked.Read(ref clock));
    var l=c.Begin(Id(1),new object(),48000,2,100);
    l.Offer(2,0,1,new[]{.1f,.1f},1,1,.5f,.75f,.3f);
    l.Finish(PcmTermination.VoiceStop);Wait(()=>Files(d).Length==1,"file before expiry");
    Interlocked.Exchange(ref clock,g.ExpiresUtcMs);
    Wait(()=>Files(d).Length==0,"worker expires owned receipt");
    Complete(c);Check(Files(d).Length==0&&!File.Exists(Path.Combine(d,"completion.txt")),"expired receipt absent");
});
Test((g,d)=>{
    var c=New(g);var held=new List<object>();
    for(int i=1;i<=4;i++){object clip=new();held.Add(clip);Check(c.Begin(Id(i),clip,192000,2,300000)!=null,"4 fixed slots");}
    var blocked=new object();Check(c.Begin(Id(5),blocked,192000,2,300000)==null&&c.Unavailable>0,"fifth refused nonblocking");
    Complete(c);GC.KeepAlive(held);Check(Files(d).Length==0,"no accepted samples no evidence");
},6);
Test((g,d)=>{
    var c=New(g);var objects=new List<object>();float[] pcm=Enumerable.Repeat(.00001f,2048).ToArray();
    for(int i=1;i<=5;i++){
        object clip=new();objects.Add(clip);
        var l=c.Begin(Id(i),clip,192000,2,300000);Check(l!=null,"budget admitted");
        for(int offset=0;offset<192000;offset+=1024)
            l.Offer(i,offset,1024,pcm,1+(double)offset/192000,1,.5f,.75f,.3f);
        Wait(()=>Files(d).Length==i,"quota file");
    }
    Check(c.Begin(Id(6),new object(),192000,2,300000)==null,"persistent quota blocks sixth");
    Complete(c);GC.KeepAlive(objects);
    Check(Files(d).Length==5&&Files(d).Sum(f=>new FileInfo(f).Length)+new FileInfo(Path.Combine(d,"completion.txt")).Length<=8L*1024*1024,"8MiB retained quota incl completion");
    Receipt(g,d,5);
},6);
// Full 2-second native window at 11025Hz; high rate stereo still receives only
// 1 second because the existing 384000-float slot allocation is unchanged.
foreach(var shape in new[]{(rate:11025,channels:1,clip:30000,frames:22050),(rate:192000,channels:2,clip:300000,frames:192000),(rate:48000,channels:2,clip:60000,frames:60000)})
Test((g,d)=>{
    var c=New(g);object clip=new();var l=c.Begin(Id(1),clip,shape.rate,shape.channels,shape.clip);Check(l!=null,"v2 begin");
    float[] pcm=Enumerable.Range(0,1024*shape.channels).Select(i=>(i%2==0?1:-1)*.00001f).ToArray();
    for(int offset=0;offset<shape.frames;offset+=1024)
        l.Offer(9,offset,Math.Min(1024,shape.clip-offset),pcm,1+(double)offset/shape.rate,1,.5f,.75f,.3f);
    Complete(c);GC.KeepAlive(clip);Receipt(g,d,1);Check(Files(d).Length==1,"v2 one file");
    using var f=File.OpenRead(Files(d)[0]);using var b=new BinaryReader(f);
    Check(Encoding.ASCII.GetString(b.ReadBytes(8))=="HBIPCM02"&&b.ReadInt32()==2&&b.ReadInt32()==2,"v2 exact version and duration permission");
    Check(ReadField(b)==Game&&ReadField(b)==Build&&ReadField(b)=="Generic"&&ReadField(b)==fingerprint&&ReadField(b)==g.Session&&ReadField(b)==Id(1),"v2 unchanged scope");
    Check(b.ReadInt64()==9&&b.ReadInt32()==shape.rate&&b.ReadInt32()==shape.channels&&b.ReadInt32()==shape.clip,"v2 actual clip");
    Check(b.ReadInt32()==0&&b.ReadInt32()==shape.frames&&b.ReadInt32()==(shape.clip==shape.frames?2:1),"v2 effective capacity and EOF priority");
    Check(b.ReadInt32()==(shape.frames+1023)/1024&&b.ReadInt32()==(shape.frames-1)/1024*1024&&b.ReadInt32()==1&&b.ReadInt32()==1,"v2 cursor and windows");
    Check(b.ReadDouble()==1&&b.ReadDouble()>=1&&b.ReadInt64()>0&&b.ReadInt64()>0,"v2 timestamps");
    Check(b.ReadSingle()==1f&&b.ReadSingle()==.5f&&b.ReadSingle()==.75f&&b.ReadSingle()==.3f,"v2 unchanged gain context");
    for(int i=0;i<shape.frames*shape.channels;i++)Check(BitConverter.SingleToInt32Bits(b.ReadSingle())==BitConverter.SingleToInt32Bits(pcm[i%pcm.Length]),"v2 exact raw PCM");
    Check(f.Position==f.Length&&f.Length+g.MarkerBytes+new FileInfo(Path.Combine(d,"completion.txt")).Length<=8L*1024*1024,"v2 exact length and quota");
},seconds:2);
Console.WriteLine("PASS bounded isolated pre-mix clip sidecar: scope, raw samples, cursor, gap/EOF, invalid, identity, late rejection, cancellation, slots/quota (controlled only)");
