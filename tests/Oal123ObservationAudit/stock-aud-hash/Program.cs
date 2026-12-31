using System.Security.Cryptography;
using System.Text.Json;
using OpenRA.Mods.Cnc.AudioLoaders;

// Offline, private source-only decoder. Uses exact installed stock AudFormat
// instead of reverse engineering codec data. No utility/game invocation,
// network, archive enumeration, model, soundtrack or bulk extraction here.
// Caller independently authorizes and selects each isolated nonmusic member.
if(args.Length!=4||args[2]!="--hash-only"||!OperatingSystem.IsLinux())throw new InvalidOperationException("Usage: opaque-case-id selected.aud --hash-only expected-AUD-SHA256");
string id=args[0],input=Path.GetFullPath(args[1]),expected=args[3];
if(id.Length!=13||id[0]!='C'||!id[1..].All(char.IsAsciiHexDigitLower)||expected.Length!=64||!expected.All(char.IsAsciiHexDigitUpper)||
   Path.GetFileName(input)!=id+".aud")
    throw new InvalidDataException("Exact opaque selected filenames/hash required");
const UnixFileMode privateMask=UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute;
foreach(string path in new[]{Path.GetDirectoryName(input)!})
    if(new DirectoryInfo(path).LinkTarget!=null||(File.GetUnixFileMode(path)&privateMask)!=0)throw new IOException("Owner-private ordinary input/output directory required");
if(new FileInfo(input) is not {Exists:true,LinkTarget:null} info||info.Length is <=0 or >2097152||
   (File.GetUnixFileMode(input)&privateMask)!=0)
    throw new IOException("Fresh bounded owner-private isolated asset required");
using var source=File.OpenRead(input);
string sourceSha=Convert.ToHexString(SHA256.HashData(source));
if(sourceSha!=expected)throw new InvalidDataException("Selected encoded asset hash mismatch");
source.Position=0;
using var format=new AudFormat(source);
if(format.SampleRate is <8000 or >192000||format.Channels is not (1 or 2)||format.SampleBits is not (8 or 16)||
    !float.IsFinite(format.LengthInSeconds)||format.LengthInSeconds<=0||format.LengthInSeconds>30)
    throw new InvalidDataException("Unsupported isolated native AUD shape/duration");
using var pcmStream=format.GetPCMInputStream();using var pcmBuffer=new MemoryStream();
byte[] block=new byte[8192];int count;
const int MaxPcm=16*1024*1024;
while((count=pcmStream.Read(block,0,block.Length))>0)
{
    if(pcmBuffer.Length+count>MaxPcm)throw new InvalidDataException("Selected native PCM exceeds private decode bound");
    pcmBuffer.Write(block,0,count);
}
byte[] pcm=pcmBuffer.ToArray();int stride=format.Channels*format.SampleBits/8;
if(pcm.Length<=0||pcm.Length%stride!=0)throw new InvalidDataException("Invalid native PCM frame alignment");
int frames=pcm.Length/stride;
double duration=frames/(double)format.SampleRate;
if(duration>30||Math.Abs(duration-format.LengthInSeconds)>.1)throw new InvalidDataException("Complete native decoded duration mismatch");
string pcmSha=Convert.ToHexString(SHA256.HashData(pcm));
    // Exact OpenAL Soft 1.23.1 ordinary observer candidate fingerprint.
    // FNV is bounded/sampled for long sources, NOT cryptographic live proof.
    ulong hash=14695981039346656037UL;
    void Add(byte b){hash=unchecked((hash^b)*1099511628211UL);}
    void Number(ulong n){for(int i=0;i<8;++i){Add((byte)(n&255));n>>=8;}}
    foreach(var b in "HB-ALSOFT-1.23.1-owned-pcm-v1\0"u8)Add(b);
    Number((ulong)format.SampleRate);Number((ulong)format.Channels);Number((ulong)frames);
    Number(format.SampleBits==8?0UL:1UL);Number((ulong)(format.SampleBits/8));Number((ulong)pcm.Length);
    if(pcm.Length<=65536)foreach(byte b in pcm)Add(b);
    else for(int i=0;i<65536;++i)Add(pcm[(int)(i*(long)(pcm.Length-1)/65535)]);
    Console.WriteLine(JsonSerializer.Serialize(new{caseId=id,OriginalAudSha256=sourceSha,NativePcmSha256=pcmSha,
        NativeFrames=frames,NativeSampleRate=format.SampleRate,NativeChannels=format.Channels,NativeBits=format.SampleBits,
        OrdinaryFingerprintCandidate=$"openal.buffer.{hash:x16}",NoNativeResampling=true,HashOnly=true}));
