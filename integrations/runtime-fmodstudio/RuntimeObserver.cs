// Optional observer for a supported, user-authorized managed mod host.
// Compile against the game's own FMOD managed assembly, never duplicate it.
using System;
using System.Collections.Generic;
using Stopwatch = System.Diagnostics.Stopwatch;
using System.Runtime.InteropServices;
using HapticBridge.AuthorizedLegacy;
using FMOD;
using FMOD.Studio;

namespace HapticBridge.RuntimeFmodStudio
{
    public enum CoordinateConvention { Unknown, LeftHanded, RightHanded }
    public sealed class RuntimeObserver : IDisposable
    {
        const int Window=2048, MaxBanks=64, MaxEvents=512, MaxInstances=64, MaxTracked=32;
        static readonly double[] Centers={32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000};
        readonly LegacyEffectFeed feed;
        readonly FMOD.Studio.System studio;
        readonly FMOD.System core;
        readonly CoordinateConvention coordinates;
        readonly int listener, sampleRate;
        readonly Dictionary<IntPtr,Tracked> active=new Dictionary<IntPtr,Tracked>();
        readonly List<IntPtr> remove=new List<IntPtr>();
        readonly List<EventDescription> inventory=new List<EventDescription>();
        readonly Stopwatch clock=Stopwatch.StartNew();
        long lastTick=-100, lastInventory=-5000;
        int cursor;
        bool disposed;
        public long Measured, Missing, CapacityLimited;
        sealed class Tracked
        {
            public EventInstance Handle;
            public IntPtr Description;
            public bool Spatial, Published, HasFft;
            public ChannelGroup Group;
            public DSP Fft;
            public LegacyEffectFeed.Voice Voice;
            public float[] Buffer=new float[Window/2];
        }
        public RuntimeObserver(FMOD.Studio.System alreadyInitialized,string newFeed,CoordinateConvention coordinates,int listener=0,string runtimeSession=null)
        {
            if(listener<0||listener>31||!alreadyInitialized.isValid() ||
               alreadyInitialized.getCoreSystem(out core)!=RESULT.OK ||
               core.getVersion(out var version)!=RESULT.OK ||
               version!=(uint)FMOD.VERSION.number)
                throw new InvalidOperationException("Initialized runtime does not exactly match compiled managed FMOD binding");
            int ignored; SPEAKERMODE speaker;
            if(core.getSoftwareFormat(out sampleRate,out speaker,out ignored)!=RESULT.OK || sampleRate<40000 || sampleRate>192000)
                throw new InvalidOperationException("Unsupported FMOD mixer sample rate");
            this.studio=alreadyInitialized; this.coordinates=coordinates; this.listener=listener;
            // Bounded polling cannot guarantee complete per-effect acquisition.
            feed=new LegacyEffectFeed(newFeed,advertiseOwnership:false,adapter:"FmodStudio",runtimeSession:runtimeSession);
        }
        static bool Valid(double value){return !double.IsNaN(value)&&!double.IsInfinity(value);}
        static double[] Vec(VECTOR v){return new double[]{v.x,v.y,v.z};}
        public static double[] ListenerRight(ATTRIBUTES_3D value,CoordinateConvention c)
        {
            if(c==CoordinateConvention.Unknown)return null;
            VECTOR a=value.up,b=value.forward;
            double sign=c==CoordinateConvention.LeftHanded?1:-1;
            var r=new double[]{sign*(a.y*b.z-a.z*b.y),sign*(a.z*b.x-a.x*b.z),sign*(a.x*b.y-a.y*b.x)};
            double n=Math.Sqrt(r[0]*r[0]+r[1]*r[1]+r[2]*r[2]);
            if(!Valid(n)||n<.5||n>1.5)return null;
            for(int i=0;i<3;i++)r[i]/=n;
            return r;
        }
        public static int Band(double hz)
        {
            for(int i=0;i<Centers.Length-1;i++)if(hz<Math.Sqrt(Centers[i]*Centers[i+1]))return i;
            return Centers.Length-1;
        }
        public static bool MeterLevel(DSP_METERING_INFO info,out double level)
        {
            level=0;
            if(info.numsamples<=0||info.numchannels<1||info.numchannels>32)return false;
            var levels=info.rmslevel;
            #if !HB_FMOD_203_PLUS
            if(levels==null)return false;
#endif
            if(levels.Length<info.numchannels)return false;
            double p=0;
            for(int i=0;i<info.numchannels;i++){double v=levels[i];if(!Valid(v)||v<0)return false;p+=v*v;}
            level=Math.Min(1,Math.Sqrt(p));return true;
        }
        static string StableGuid<T>(T g) where T:struct
        {
            // The supported wrappers use a 16-byte sequential GUID, checked
            // by byte layout rather than relying on wrapper field spelling.
            int size=Marshal.SizeOf(typeof(T));if(size!=16 || !BitConverter.IsLittleEndian)return null;
            IntPtr ptr=Marshal.AllocHGlobal(size);
            try{
                Marshal.StructureToPtr(g,ptr,false);
                return "fmod."+unchecked((uint)Marshal.ReadInt32(ptr,0)).ToString("X8")+
                    unchecked((uint)Marshal.ReadInt32(ptr,4)).ToString("X8")+
                    unchecked((uint)Marshal.ReadInt32(ptr,8)).ToString("X8")+
                    unchecked((uint)Marshal.ReadInt32(ptr,12)).ToString("X8");
            }finally{Marshal.FreeHGlobal(ptr);}
        }
        void Inventory(long now)
        {
            if(now-lastInventory<5000)return;
            lastInventory=now;inventory.Clear();cursor=0;
            if(studio.getBankCount(out var count)!=RESULT.OK||count<0||count>MaxBanks){CapacityLimited++;return;}
            if(studio.getBankList(out var banks)!=RESULT.OK||banks.Length>MaxBanks)return;
            foreach(var bank in banks)
            {
                if(!bank.isValid()||bank.getEventCount(out var n)!=RESULT.OK||n<0||n>MaxEvents-inventory.Count){CapacityLimited++;continue;}
                if(bank.getEventList(out var events)!=RESULT.OK||events.Length>MaxEvents-inventory.Count)continue;
                foreach(var description in events)
                    if(description.isValid()&&description.isSnapshot(out var snapshot)==RESULT.OK&&!snapshot)
                        inventory.Add(description);
            }
        }
        void Discover()
        {
            for(int i=0;i<Math.Min(8,inventory.Count);i++)
            {
                EventDescription d=inventory[cursor];cursor=(cursor+1)%inventory.Count;
                if(!d.isValid()||d.getInstanceCount(out var count)!=RESULT.OK||count<=0)continue;
                if(count>MaxInstances){CapacityLimited++;continue;}
                if(d.getInstanceList(out var list)!=RESULT.OK||list.Length>MaxInstances)continue;
                foreach(var instance in list)
                {
                    if(!instance.isValid()||active.ContainsKey(instance.handle))continue;
                    if(active.Count==MaxTracked){CapacityLimited++;return;}
                    if(instance.getPlaybackState(out var state)!=RESULT.OK||state==PLAYBACK_STATE.STOPPED||
                       d.getID(out var id)!=RESULT.OK||d.is3D(out var spatial)!=RESULT.OK)continue;
                    string stable=StableGuid(id);if(stable==null)continue;
                    string name; if(d.getPath(out name)!=RESULT.OK)name=null;
                    active.Add(instance.handle,new Tracked{Handle=instance,Description=d.handle,Spatial=spatial,
                        Voice=feed.CreateDiscoveredVoice(stable,name,"FMOD Studio event")});
                }
            }
        }
        bool Attach(Tracked t, ChannelGroup group)
        {
            if(t.HasFft&&t.Group.handle==group.handle&&t.Fft.hasHandle())return true;
            Detach(t);
            if(!CreateAnalysisNode(core,group,out var fft))return false;
            t.HasFft=true;t.Fft=fft;t.Group=group;t.Published=false;return true;
        }
        internal static bool CreateAnalysisNode(FMOD.System core,ChannelGroup group,out DSP fft)
        {
            if(core.createDSPByType(DSP_TYPE.FFT,out fft)!=RESULT.OK)return false;
#if HB_FMOD_203_PLUS
            const int windowParameter=(int)DSP_FFT.WINDOW;
            const int hann=(int)DSP_FFT_WINDOW_TYPE.HANNING;
#else
            const int windowParameter=(int)DSP_FFT.WINDOWTYPE;
            const int hann=(int)DSP_FFT_WINDOW.HANNING;
#endif
            // FMOD's built-in FFT is pass-through; meter only our own node.
            if(fft.setParameterInt((int)DSP_FFT.WINDOWSIZE,Window)!=RESULT.OK||
               fft.setParameterInt(windowParameter,hann)!=RESULT.OK||
               fft.setMeteringEnabled(false,true)!=RESULT.OK||
               group.addDSP((int)CHANNELCONTROL_DSP_INDEX.TAIL,fft)!=RESULT.OK)
            {fft.release();return false;}
            return true;
        }
        void Detach(Tracked t)
        {
            if(!t.HasFft)return;
            if(t.Group.hasHandle())t.Group.removeDSP(t.Fft);
            if(t.Fft.hasHandle())t.Fft.release();
            t.HasFft=false;t.Published=false;
        }
        bool Spectrum(Tracked t,out double[] power)
        {
            power=null;
            if(t.Fft.getParameterData((int)DSP_FFT.SPECTRUMDATA,out var ptr,out var len)!=RESULT.OK||ptr==IntPtr.Zero)return false;
            var fft=(DSP_PARAMETER_FFT)Marshal.PtrToStructure(ptr,typeof(DSP_PARAMETER_FFT));
            if(fft.length<Window/2||fft.length>Window||fft.numchannels<1||fft.numchannels>32)return false;
            var bands=new double[Centers.Length];double total=0;
            for(int c=0;c<fft.numchannels;c++)
            {
                fft.getSpectrum(c,ref t.Buffer);
                for(int i=1;i<Window/2;i++)
                {
                    double hz=(double)i*sampleRate/Window;if(hz>20000)break;
                    double a=t.Buffer[i];if(!Valid(a)||a<0)return false;
                    double p=a*a;bands[Band(hz)]+=p;total+=p;
                }
            }
            if(total<=1e-14)return false;
            for(int i=0;i<bands.Length;i++)bands[i]/=total;
            power=bands;return true;
        }
        // Game update thread only, never from the mixer or a background timer.
        public void Tick()
        {
            if(disposed)return;
            long now=clock.ElapsedMilliseconds;if(now-lastTick<20)return;lastTick=now;
            if(!studio.isValid()){Dispose();return;}
            Inventory(now);Discover();remove.Clear();
            var attr=new ATTRIBUTES_3D();
            bool haveListener=studio.getNumListeners(out var count)==RESULT.OK&&count==1&&listener==0&&
                studio.getListenerAttributes(listener,out attr)==RESULT.OK;
            var right=haveListener?ListenerRight(attr,coordinates):null;
            foreach(var entry in active)
            {
                var t=entry.Value;var h=t.Handle;
                if(!h.isValid()||h.getDescription(out var description)!=RESULT.OK||description.handle!=t.Description||
                    h.getPlaybackState(out var state)!=RESULT.OK||state==PLAYBACK_STATE.STOPPED)
                {remove.Add(entry.Key);continue;}
                if(h.getPaused(out var paused)!=RESULT.OK||paused||
                    h.isVirtual(out var virtualized)!=RESULT.OK||virtualized||
                    h.getListenerMask(out var mask)!=RESULT.OK||(mask&(1u<<listener))==0)
                {t.Voice.Stop();t.Published=false;continue;}
                if(state==PLAYBACK_STATE.STARTING||h.getChannelGroup(out var group)!=RESULT.OK||!Attach(t,group)||
                    t.Fft.getMeteringInfo(IntPtr.Zero,out var output)!=RESULT.OK||!MeterLevel(output,out var level))
                {Missing++;continue;}
                if(level<=0){if(t.Published)t.Voice.Update(0,.25,null,null,true);continue;}
                if(!Spectrum(t,out var bands)){Missing++;continue;}
                bool published=t.Spatial&&right!=null&&h.get3DAttributes(out var source)==RESULT.OK
                    ? t.Voice.UpdatePositioned(level,1,bands,Vec(source.position),Vec(attr.position),right)
                    : t.Voice.Update(level,.25,null,bands);
                if(published){t.Published=true;Measured++;feed.RuntimeHealth();}
            }
            foreach(var key in remove){Tracked t=active[key];t.Voice.Dispose();Detach(t);active.Remove(key);}
        }
        public void Dispose()
        {
            if(disposed)return;disposed=true;
            // RuntimeManager may have already destroyed its entire graph.
            // Do not invoke Core DSP functions on stale native handles.
            bool stillValid=studio.isValid();
            foreach(var t in active.Values){t.Voice.Dispose();if(stillValid)Detach(t);}
            active.Clear();feed.Dispose();
        }
    }
}
