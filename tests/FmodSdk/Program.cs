// Controlled vendor-runtime fixture, not an actual game qualification. Original
// synthetic isolated signal only; no soundtrack or proprietary audio assets.
static void Check(FMOD.RESULT result){if(result!=FMOD.RESULT.OK)throw new Exception(result.ToString());}
if(args is not ["baseline" or "fft"])return 2;
bool analysis=args[0]=="fft";
if(File.Exists("fmodoutput.wav"))throw new IOException("Use a new private fixture directory.");
using(var file=new BinaryWriter(new FileStream("reference-tone.wav",FileMode.CreateNew,FileAccess.Write,FileShare.None)))
{
    const int n=48000;file.Write("RIFF"u8.ToArray());file.Write(36+n*2);file.Write("WAVEfmt "u8.ToArray());file.Write(16);file.Write((short)1);file.Write((short)1);file.Write(48000);file.Write(96000);file.Write((short)2);file.Write((short)16);file.Write("data"u8.ToArray());file.Write(n*2);
    for(int i=0;i<n;i++)file.Write((short)(8000*Math.Sin(Math.Tau*220*i/48000)+2500*Math.Sin(Math.Tau*9000*i/48000)));
}
Check(FMOD.Factory.System_Create(out var core));
Check(core.getVersion(out uint version));Console.WriteLine($"FMOD runtime 0x{version:x8}");if(version!=0x00020218)throw new InvalidDataException("This fixture is qualified only with FMOD 2.02.18; add version-specific coverage separately.");
Check(core.setOutput(FMOD.OUTPUTTYPE.WAVWRITER_NRT));Check(core.setSoftwareFormat(48000,FMOD.SPEAKERMODE.STEREO,0));Check(core.setDSPBufferSize(512,4));Check(core.init(32,FMOD.INITFLAGS.NORMAL,IntPtr.Zero));
Check(core.createSound("reference-tone.wav",FMOD.MODE.DEFAULT,out var sound));Check(core.createChannelGroup("isolated.effect",out var group));
FMOD.DSP meter=default,fft=default;
if(analysis)
{
    Check(group.getDSP(FMOD.CHANNELCONTROL_DSP_INDEX.TAIL,out meter));Check(meter.setMeteringEnabled(false,true));
    Check(core.createDSPByType(FMOD.DSP_TYPE.FFT,out fft));Check(fft.setParameterInt((int)FMOD.DSP_FFT.WINDOWSIZE,2048));Check(fft.setParameterInt((int)FMOD.DSP_FFT.WINDOWTYPE,(int)FMOD.DSP_FFT_WINDOW.HANNING));Check(group.addDSP((int)FMOD.CHANNELCONTROL_DSP_INDEX.TAIL,fft));
}
Check(core.playSound(sound,group,false,out _));int measured=0;
for(int i=0;i<120;i++)
{
    Check(core.update());
    if(analysis && fft.getParameterData((int)FMOD.DSP_FFT.SPECTRUMDATA,out var ptr,out _)==FMOD.RESULT.OK&&ptr!=IntPtr.Zero)
    {
        var data=System.Runtime.InteropServices.Marshal.PtrToStructure<FMOD.DSP_PARAMETER_FFT>(ptr);
        if(data.numchannels>0&&data.length>=1024&&data.spectrum[0].Any(x=>x>0))measured++;
    }
}
if(analysis){if(measured==0)throw new Exception("No real FFT measurements");Check(group.removeDSP(fft));Check(fft.release());Check(meter.setMeteringEnabled(false,false));}
Check(sound.release());Check(group.release());Check(core.close());Check(core.release());Console.WriteLine($"{args[0]} measured nonzero FFT hops={measured}");return 0;
