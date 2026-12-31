using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using OpenRA.Mods.Cnc.AudioLoaders;

// Offline, private source-only decoder. Uses exact installed stock AudFormat
// instead of reverse engineering codec data. No utility/game invocation,
// network, archive enumeration, model, soundtrack or bulk extraction here.
// Caller independently authorizes and selects each isolated nonmusic member.
if(args.Length!=4||!OperatingSystem.IsLinux())throw new InvalidOperationException("Usage: opaque-case-id selected.aud output.wav expected-AUD-SHA256");
string id=args[0],input=Path.GetFullPath(args[1]),expected=args[3];
bool hashOnly=args[2]=="--hash-only",headerOnly=args[2]=="--header-only";
bool noWave=hashOnly||headerOnly;
string? output=noWave?null:Path.GetFullPath(args[2]);
if(id.Length!=13||id[0]!='C'||!id[1..].All(char.IsAsciiHexDigitLower)||expected.Length!=64||!expected.All(char.IsAsciiHexDigitUpper)||
   Path.GetFileName(input)!=id+".aud"||!noWave&&Path.GetFileName(output)!=id+".wav")
    throw new InvalidDataException("Exact opaque selected filenames/hash required");
const UnixFileMode privateMask=UnixFileMode.GroupRead|UnixFileMode.GroupWrite|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherWrite|UnixFileMode.OtherExecute;
foreach(string path in noWave?new[]{Path.GetDirectoryName(input)!}:new[]{Path.GetDirectoryName(input)!,Path.GetDirectoryName(output!)!})
    if(new DirectoryInfo(path).LinkTarget!=null||(File.GetUnixFileMode(path)&privateMask)!=0)throw new IOException("Owner-private ordinary input/output directory required");
if(new FileInfo(input) is not {Exists:true,LinkTarget:null} info||info.Length is <=0 or >2097152||
   (File.GetUnixFileMode(input)&privateMask)!=0||!noWave&&File.Exists(output))
    throw new IOException("Fresh bounded owner-private isolated asset required");
using var source=File.OpenRead(input);
string sourceSha=Convert.ToHexString(SHA256.HashData(source));
if(sourceSha!=expected)throw new InvalidDataException("Selected encoded asset hash mismatch");
source.Position=0;
using var format=new AudFormat(source);
if(format.SampleRate is <8000 or >192000||format.Channels is not (1 or 2)||format.SampleBits is not (8 or 16)||
    !float.IsFinite(format.LengthInSeconds)||format.LengthInSeconds<=0||format.LengthInSeconds>30)
    throw new InvalidDataException("Unsupported isolated native AUD shape/duration");
if(headerOnly)
{
    Console.WriteLine(JsonSerializer.Serialize(new{caseId=id,OriginalAudSha256=sourceSha,OriginalAudBytes=info.Length,
        ReportedDurationSeconds=format.LengthInSeconds,NativeSampleRate=format.SampleRate,NativeChannels=format.Channels,
        NativeBits=format.SampleBits,HeaderOnly=true}));
    return;
}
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
if(hashOnly)
{
    Console.WriteLine(JsonSerializer.Serialize(new{caseId=id,OriginalAudSha256=sourceSha,NativePcmSha256=pcmSha,
        NativeFrames=frames,NativeSampleRate=format.SampleRate,NativeChannels=format.Channels,NativeBits=format.SampleBits,
        NoNativeResampling=true,HashOnly=true}));
    return;
}
using var waveMem=new MemoryStream();using(var writer=new BinaryWriter(waveMem,Encoding.ASCII,true))
{
    // PCM container only: same native bits, sample rate, channels and bytes,
    // no normalization, resampling or waveform processing.
    writer.Write("RIFF"u8);writer.Write(36+pcm.Length+(pcm.Length&1));writer.Write("WAVEfmt "u8);
    writer.Write(16);writer.Write((short)1);writer.Write((short)format.Channels);writer.Write(format.SampleRate);
    writer.Write(format.SampleRate*stride);writer.Write((short)stride);writer.Write((short)format.SampleBits);
    writer.Write("data"u8);writer.Write(pcm.Length);writer.Write(pcm);if((pcm.Length&1)!=0)writer.Write((byte)0);
}
byte[] wav=waveMem.ToArray();string wavSha=Convert.ToHexString(SHA256.HashData(wav));
using(var file=new FileStream(output!,new FileStreamOptions{Mode=FileMode.CreateNew,Access=FileAccess.Write,Share=FileShare.None,
    UnixCreateMode=UnixFileMode.UserRead|UnixFileMode.UserWrite})){file.Write(wav);file.Flush(true);}
Console.WriteLine(JsonSerializer.Serialize(new{caseId=id,OriginalAudSha256=sourceSha,OriginalAudBytes=info.Length,
    NativePcmSha256=pcmSha,NativePcmBytes=pcm.Length,NativeFrames=frames,NativeSampleRate=format.SampleRate,
    NativeChannels=format.Channels,NativeBits=format.SampleBits,NativeDurationSeconds=duration,
    WavSha256=wavSha,WavBytes=wav.Length,Decoder="OpenRA.Mods.Cnc.AudioLoaders.AudFormat",NoNativeResampling=true}));
