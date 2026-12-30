// Actual authorized local vendor runtime + game sound-effect banks, not gameplay.
// No audio assets are distributed with this test.
using System;
using System.IO;
using Thread=System.Threading.Thread;
using FMOD;
using FMOD.Studio;
using HapticBridge.RuntimeFmodStudio;
class Fixture
{
    static void Check(RESULT r){if(r!=RESULT.OK)throw new Exception(r.ToString());}
    static void Assert(bool x,string error){if(!x)throw new Exception(error);}
    static void Transparency(bool observe)
    {
        Assert(!File.Exists("fmodoutput.wav")&&!File.Exists("tone.wav"),"Use fresh private directory");
        // Original synthetic, multiband tone. Verify the actual analysis-node
        // constructor in isolation, not a separately implemented FFT path.
        using(var w=new BinaryWriter(new FileStream("tone.wav",FileMode.CreateNew)))
        {
            const int n=48000;
            w.Write(new byte[]{82,73,70,70});w.Write(36+n*2);
            w.Write(new byte[]{87,65,86,69,102,109,116,32});w.Write(16);w.Write((short)1);w.Write((short)1);
            w.Write(48000);w.Write(96000);w.Write((short)2);w.Write((short)16);
            w.Write(new byte[]{100,97,116,97});w.Write(n*2);
            for(int i=0;i<n;i++)w.Write((short)(8000*Math.Sin(2*Math.PI*220*i/48000)+2500*Math.Sin(2*Math.PI*9000*i/48000)));
        }
        Check(FMOD.Factory.System_Create(out var core));
        Check(core.getVersion(out var version));Assert(version==(uint)VERSION.number,"Exact runtime mismatch");
        Check(core.setOutput(OUTPUTTYPE.WAVWRITER_NRT));Check(core.setSoftwareFormat(48000,SPEAKERMODE.STEREO,0));
        Check(core.setDSPBufferSize(512,4));Check(core.init(32,FMOD.INITFLAGS.NORMAL,IntPtr.Zero));
        Check(core.createSound("tone.wav",MODE.DEFAULT,out var sound));Check(core.createChannelGroup("isolated",out var group));
        DSP dsp=default;
        if(observe)Assert(RuntimeObserver.CreateAnalysisNode(core,group,out dsp),"analysis attachment");
        Check(core.playSound(sound,group,false,out _));
        int rms=0,fft=0;
        for(int i=0;i<120;i++)
        {
            Check(core.update());
            if(observe)
            {
                if(dsp.getMeteringInfo(IntPtr.Zero,out var output)==RESULT.OK&&RuntimeObserver.MeterLevel(output,out var level)&&level>0)rms++;
                if(dsp.getParameterData((int)DSP_FFT.SPECTRUMDATA,out var ptr,out _)==RESULT.OK&&ptr!=IntPtr.Zero)
                {
                    var data=(DSP_PARAMETER_FFT)System.Runtime.InteropServices.Marshal.PtrToStructure(ptr,typeof(DSP_PARAMETER_FFT));
                    if(data.numchannels>0&&data.length>=1024)fft++;
                }
            }
        }
        if(observe){Assert(rms>0&&fft>0,"Both RMS and FFT must contain actual output");Check(group.removeDSP(dsp));Check(dsp.release());}
        Check(sound.release());Check(group.release());Check(core.close());Check(core.release());
        Console.WriteLine("Transparency mode="+observe+" RMS="+rms+" FFT="+fft);
    }
    static int Main(string[] args)
    {
        double level;
        var meter=new DSP_METERING_INFO{numsamples=16,numchannels=2,rmslevel=new float[32]};
        meter.rmslevel[0]=.3f;meter.rmslevel[1]=.4f;
        Assert(RuntimeObserver.MeterLevel(meter,out level)&&Math.Abs(level-.5)<1e-6,"RMS must combine channel power, not gain or arithmetic average");
        meter.rmslevel[0]=float.NaN;Assert(!RuntimeObserver.MeterLevel(meter,out level),"Invalid RMS");
        var l=new ATTRIBUTES_3D{forward=new VECTOR{z=1},up=new VECTOR{y=1}};
        Assert(RuntimeObserver.ListenerRight(l,CoordinateConvention.LeftHanded)[0]==1,"LH +X right");
        Assert(RuntimeObserver.ListenerRight(l,CoordinateConvention.RightHanded)[0]==-1,"RH -X right looking +Z");
        Assert(RuntimeObserver.ListenerRight(l,CoordinateConvention.Unknown)==null,"Unknown convention must not guess");
        Assert(RuntimeObserver.Band(20)==0&&RuntimeObserver.Band(19000)==13,"Full spectral band endpoints");
        if(args.Length==0){Console.WriteLine("Math fixture PASS");return 0;}
        if(args.Length==2&&args[0]=="transparent"){Transparency(args[1]=="observe");return 0;}
        Assert(args.Length==3,"<bank-dir> <event> <baseline|observe>");
        Assert(!File.Exists("fmodoutput.wav")&&!File.Exists("events.jsonl"),"Use fresh private directory");
        FMOD.Memory.GetStats(out _,out _); // documented Core-first library load
        Check(FMOD.Studio.System.create(out var studio));
        RuntimeObserver observer=null;
        try{
            Check(studio.getCoreSystem(out var core));
            Check(core.setOutput(OUTPUTTYPE.WAVWRITER_NRT));
            Check(core.setSoftwareFormat(48000,SPEAKERMODE.STEREO,0));
            Check(core.setDSPBufferSize(512,4));
            Check(studio.initialize(64,FMOD.Studio.INITFLAGS.SYNCHRONOUS_UPDATE,FMOD.INITFLAGS.NORMAL,IntPtr.Zero));
            Check(core.getVersion(out var version));
            Assert(version==(uint)VERSION.number,"Exact local runtime/binding match");
            Check(studio.loadBankFile(Path.Combine(args[0],"Master.bank"),LOAD_BANK_FLAGS.NORMAL,out var master));
            Check(studio.loadBankFile(Path.Combine(args[0],"Master.strings.bank"),LOAD_BANK_FLAGS.NORMAL,out var strings));
            Check(studio.loadBankFile(Path.Combine(args[0],"sfx.bank"),LOAD_BANK_FLAGS.NORMAL,out var sfx));
            Check(studio.getEvent(args[1],out var desc));
            Check(desc.createInstance(out var instance));
            Check(studio.setListenerAttributes(0,l));
            Check(instance.set3DAttributes(new ATTRIBUTES_3D{position=new VECTOR{x=2},forward=l.forward,up=l.up}));
            if(args[2]=="observe")observer=new RuntimeObserver(studio,Path.GetFullPath("events.jsonl"),CoordinateConvention.LeftHanded);
            Check(instance.start());
            for(int i=0;i<160;i++){Check(studio.update());observer?.Tick();Thread.Sleep(23);}
            Check(instance.stop(STOP_MODE.IMMEDIATE));
            Check(instance.release());
            for(int i=0;i<8;i++){Check(studio.update());observer?.Tick();Thread.Sleep(23);}
            if(observer!=null){Console.WriteLine("Measured="+observer.Measured+" Missing="+observer.Missing);Assert(observer.Measured>0,"No source-level measurements");observer.Dispose();observer=null;}
        }finally{observer?.Dispose();Check(studio.release());}
        if(args[2]=="observe"){
            var log=File.ReadAllText("events.jsonl");
            Assert(log.Contains("\"Adapter\":\"FmodStudio\"")&&log.Contains("\"Category\":\"Unknown\""),"Provenance or unknown discovery absent");
            Assert(log.Contains("\"Phase\":\"Start\"")&&log.Contains("\"Phase\":\"Stop\"")&&log.Contains("\"Spectrum\":"),"No measured lifecycle");
            Assert(!log.Contains("\"HapticBridgeEffectsAlive\"")&&!log.Contains("\"Ownership\""),"Partial observer must not claim ownership");
        }
        Console.WriteLine(args[2]+" PASS");return 0;
    }
}
