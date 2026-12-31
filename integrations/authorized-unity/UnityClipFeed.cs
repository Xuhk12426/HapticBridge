// Unity game-owned one-shot source adapter. Captures original, isolated decoded
// AudioClip content on an explicit successful PlayOneShot call; never reads
// the AudioListener/master audio mix and never changes listening output.
// The cursor is an authored playback estimate, NOT sample exact post-mix PCM.
using System;
using System.Collections.Generic;
using UnityEngine;
using HapticBridge.AuthorizedLegacy;

namespace HapticBridge.AuthorizedUnity
{
    public sealed class UnityClipFeed : MonoBehaviour
    {
        LegacyEffectFeed feed;
        readonly List<ClipVoice> voices=new List<ClipVoice>(32);
        readonly Dictionary<AudioSource,MixerVoice> mixer=new Dictionary<AudioSource,MixerVoice>();
        readonly HashSet<AudioSource> ambiguous=new HashSet<AudioSource>();
        readonly List<AudioSource> ended=new List<AudioSource>(32);
        public int UnavailableClips {get;private set;}
        public int CapacityDrops {get;private set;}
        void Awake()
        {
            string path=Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED");
            if(!string.IsNullOrEmpty(path))try{feed=new LegacyEffectFeed(path);}catch(Exception e){Debug.LogWarning("HapticBridge effects exporter disabled: "+e.Message);}
        }
        public bool Begin(AudioSource source,AudioClip clip,Transform listener,Vector3 effectPosition,string id,PhysicalEffect effect)
        {return BeginCore(source,clip,listener,effectPosition,id,effect,null);}
        public bool BeginDiscovered(AudioSource source,AudioClip clip,Transform listener,Vector3 effectPosition,string stableId)
        {return BeginCore(source,clip,listener,effectPosition,stableId,PhysicalEffect.Unknown,clip!=null?clip.name:null);}
        // Developer-owned source instance: track its actual transform only
        // when the source is authored as spatial. Nonspatial sources have
        // no fabricated listener-relative position.
        public bool BeginOwned(AudioSource source,AudioClip clip,Transform listener,string id,PhysicalEffect effect,string assetName,float volumeScale=1f)
        {
            if(source==null)return false;
            bool positioned=listener!=null&&source.spatialBlend>=.5f;
            return BeginCore(source,clip,listener,source.transform.position,id,effect,assetName,positioned,positioned,volumeScale);
        }
        bool BeginCore(AudioSource source,AudioClip clip,Transform listener,Vector3 effectPosition,string id,PhysicalEffect effect,string name,bool positioned=true,bool followSource=false,float volumeScale=1f)
        {
            if(feed==null||source==null||clip==null||(positioned&&listener==null)||float.IsNaN(volumeScale)||float.IsInfinity(volumeScale)||volumeScale<=0)return false;
            // Ambiguous mixer identities are retained until actual idle;
            // they must share the same bounded capacity as active sources.
            if(voices.Count+mixer.Count+ambiguous.Count>=32){CapacityDrops++;return false;}
            if(clip.channels<1||clip.channels>2||clip.frequency<8000||clip.frequency>192000||clip.samples<1||source.pitch<=0)
            {UnavailableClips++;return false;}
            // Unity documents GetData for DecompressOnLoad (not streaming or
            // CompressedInMemory). For a developer-declared dedicated source,
            // actual source mixer data is a qualified alternative ONLY while
            // exactly one one-shot is active. Never read the master mix.
            if(clip.loadType!=AudioClipLoadType.DecompressOnLoad||clip.loadState!=AudioDataLoadState.Loaded)
                return BeginMixer(source,clip,listener,effectPosition,id,effect,name,positioned,followSource);
            try{
                var v=new ClipVoice(source,clip,listener,effectPosition,(effect==PhysicalEffect.Unknown?feed.CreateDiscoveredVoice(id,name):feed.CreateVoice(id,effect)),positioned,followSource,volumeScale);
                if(v.Tick()){voices.Add(v);return true;}v.Dispose();return BeginMixer(source,clip,listener,effectPosition,id,effect,name,positioned,followSource);
            }catch(Exception e){UnavailableClips++;Debug.LogWarning("HapticBridge isolated clip unavailable: "+e.Message);return false;}
        }
        bool BeginMixer(AudioSource source,AudioClip clip,Transform listener,Vector3 position,string id,PhysicalEffect effect,string name,bool positioned,bool followSource)
        {
            if(ambiguous.Contains(source))return false;
            MixerVoice old;
            if(mixer.TryGetValue(source,out old)){
                old.Dispose();mixer.Remove(source);ambiguous.Add(source);
                Debug.LogWarning("HapticBridge dedicated source has overlapping one-shots; ambiguous mixer capture stopped.");
                return false;
            }
            mixer.Add(source,new MixerVoice(source,clip,listener,position,(effect==PhysicalEffect.Unknown?feed.CreateDiscoveredVoice(id,name):feed.CreateVoice(id,effect)),positioned,followSource));return true;
        }
        void Update()
        {
            if(feed==null)return;
            for(int i=voices.Count-1;i>=0;i--)
                try{if(!voices[i].Tick()){voices[i].Dispose();voices.RemoveAt(i);}}
                catch(Exception){voices[i].Dispose();voices.RemoveAt(i);UnavailableClips++;}
            ended.Clear();
            foreach(var pair in mixer)
                try{if(!pair.Value.Tick()){pair.Value.Dispose();ended.Add(pair.Key);}}
                catch(Exception){pair.Value.Dispose();ended.Add(pair.Key);UnavailableClips++;}
            foreach(var source in ended)mixer.Remove(source);
            ended.Clear();foreach(var source in ambiguous)if(source==null||!source.isPlaying)ended.Add(source);
            foreach(var source in ended)ambiguous.Remove(source);
            // The game-owned one-shot registry can attest to idle only if
            // it has no outstanding or ambiguous voices and did not miss
            // an untracked source. Otherwise require fresh measured PCM.
            feed.Pulse(voices.Count==0&&mixer.Count==0&&ambiguous.Count==0&&
                CapacityDrops==0&&UnavailableClips==0&&AudioSettings.outputSampleRate>=8000);
        }
        static double[] Vector(Vector3 v){return new double[]{v.x,v.y,v.z};}
        static bool Publish(LegacyEffectFeed.Voice voice,AudioSource source,Transform listener,Vector3 position,bool positioned,bool followSource,double level,double[] spectrum)
        {
            if(positioned&&listener!=null)
                return voice.UpdatePositioned(level,1,spectrum,Vector(followSource?source.transform.position:position),Vector(listener.position),Vector(listener.right),verifiedSilence:level==0);
            float pan=source.panStereo;
            bool known=!float.IsNaN(pan)&&!float.IsInfinity(pan)&&Math.Abs(pan)>.01f;
            return voice.Update(level,known?1:.25,known?(double?)Mathf.Clamp(pan,-1,1):null,spectrum,verifiedSilence:level==0);
        }
        void OnDestroy(){foreach(var v in voices)v.Dispose();voices.Clear();foreach(var v in mixer.Values)v.Dispose();mixer.Clear();ambiguous.Clear();if(feed!=null)feed.Dispose();feed=null;}

        sealed class MixerVoice:IDisposable
        {
            static readonly double[] Centers={32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000};
            readonly AudioSource source;readonly AudioClip clip;readonly Transform listener;readonly Vector3 position;readonly bool positioned,followSource;
            readonly LegacyEffectFeed.Voice voice;readonly float[] wave=new float[1024],fft=new float[1024];readonly double[] bands=new double[14];
            readonly double begun;double next;bool active,measured;
            public MixerVoice(AudioSource s,AudioClip c,Transform l,Vector3 p,LegacyEffectFeed.Voice v,bool positioned,bool followSource)
            {source=s;clip=c;listener=l;position=p;voice=v;this.positioned=positioned;this.followSource=followSource;begun=next=AudioSettings.dspTime;}
            public bool Tick()
            {
                if(source==null||(positioned&&listener==null)||!source.isActiveAndEnabled)return false;
                double now=AudioSettings.dspTime,elapsed=now-begun;
                if(elapsed<0||elapsed>clip.length/Math.Max(.125,source.pitch)+.1)return false;
                if(!source.isPlaying)return !active&&elapsed<.1;
                active=true;if(now<next)return true;next=now+.010;
                int rate=AudioSettings.outputSampleRate;if(rate<8000)return false;
                double energy=0,power=0;Array.Clear(bands,0,bands.Length);
                int levelFrames=Math.Min(wave.Length,rate/200);
                for(int ch=0;ch<clip.channels;ch++){
                    source.GetOutputData(wave,ch);source.GetSpectrumData(fft,ch,FFTWindow.Hanning);
                    for(int i=0;i<levelFrames;i++){double x=wave[i];if(double.IsNaN(x)||double.IsInfinity(x))return false;energy+=x*x;}
                    for(int i=1;i<fft.Length;i++){
                        double hz=(double)i*rate/(2*fft.Length);if(hz>20000)break;
                        double p=fft[i]*fft[i];if(double.IsNaN(p)||double.IsInfinity(p))return false;
                        int k=0;while(k+1<Centers.Length&&hz>=Math.Sqrt(Centers[k]*Centers[k+1]))k++;bands[k]+=p;power+=p;
                    }
                }
                double level=Math.Min(1,Math.Sqrt(energy/(levelFrames*clip.channels)));
                if(level<=0){if(measured)Publish(voice,source,listener,position,positioned,followSource,0,null);return true;}
                if(power<=1e-14)return true;
                for(int i=0;i<bands.Length;i++)bands[i]/=power;
                measured|=Publish(voice,source,listener,position,positioned,followSource,level,bands);return true;
            }
            public void Dispose(){voice.Dispose();}
        }

        // Per playing instance, not per AudioSource; overlapping PlayOneShot on
        // the same engine source cannot contaminate this isolated analysis.
        internal sealed class ClipVoice : IDisposable
        {
            const int N=1024;
            static readonly double[] Centers={32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000};
            readonly AudioSource source;readonly AudioClip clip;readonly Transform listener;readonly Vector3 position;readonly bool positioned,followSource;
            readonly LegacyEffectFeed.Voice voice;
#if HB_EXPERIMENTAL_ISOLATED_PCM
            readonly IsolatedClipPcmCapture.Lease isolatedSample;
#endif
            readonly float[] input;readonly double[] real=new double[N],imag=new double[N],bands=new double[14];
            readonly double[] window=new double[N];readonly double begun;readonly float volumeScale;double last,frame,next;bool disposed,started;
            public ClipVoice(AudioSource source,AudioClip clip,Transform listener,Vector3 position,LegacyEffectFeed.Voice voice,bool positioned,bool followSource,float volumeScale
#if HB_EXPERIMENTAL_ISOLATED_PCM
                ,IsolatedClipPcmCapture.Lease isolatedSample=null
#endif
                )
            {
#if HB_EXPERIMENTAL_ISOLATED_PCM
                this.isolatedSample=isolatedSample;
#endif
                this.volumeScale=volumeScale;this.source=source;this.clip=clip;this.listener=listener;this.position=position;this.voice=voice;this.positioned=positioned;this.followSource=followSource;
                input=new float[Math.Min(N,clip.samples)*clip.channels];begun=last=AudioSettings.dspTime;next=begun;
                for(int i=0;i<N;i++)window[i]=.5-.5*Math.Cos(2*Math.PI*i/(N-1));
            }
            public bool Tick()
            {
                if(disposed||source==null||(positioned&&listener==null)||!source.isActiveAndEnabled||source.pitch<=0)return false;
                double now=AudioSettings.dspTime,elapsed=now-last;
                if(elapsed<0||elapsed>.5)return false;
                frame+=elapsed*clip.frequency*source.pitch;last=now;
                if(frame>=clip.samples||(started&&!source.isPlaying&&now-begun>.05))return false;
                if(now<next)return true;next=now+.010;
                int offset=(int)frame,valid=Math.Min(N,clip.samples-offset);
                if(!clip.GetData(input,offset)){
#if HB_EXPERIMENTAL_ISOLATED_PCM
                    if(isolatedSample!=null)isolatedSample.Invalidate();
#endif
                    Debug.LogWarning("HapticBridge cannot read isolated clip PCM: "+clip.name+" / "+clip.loadType);return false;}
                Array.Clear(bands,0,bands.Length);double power=0,energy=0;int levelFrames=Math.Min(valid,Math.Max(1,(int)(clip.frequency*source.pitch*.005)));
                for(int channel=0;channel<clip.channels;channel++)
                {
                    for(int i=0;i<N;i++)
                    {
                        double x=i<valid?input[i*clip.channels+channel]:0;
                        if(double.IsNaN(x)||double.IsInfinity(x)){
#if HB_EXPERIMENTAL_ISOLATED_PCM
                            if(isolatedSample!=null)isolatedSample.Invalidate();
#endif
                            return false;}
                        if(i<levelFrames)energy+=x*x;real[i]=x*window[i];imag[i]=0;
                    }
                    Fft();
                    for(int i=1;i<=N/2;i++)
                    {
                        double hz=(double)i*clip.frequency*source.pitch/N;if(hz>20000)break;
                        int k=0;while(k+1<Centers.Length&&hz>=Math.Sqrt(Centers[k]*Centers[k+1]))k++;
                        double p=real[i]*real[i]+imag[i]*imag[i];bands[k]+=p;power+=p;
                    }
                }
                double level=Math.Min(1,Math.Sqrt(energy/(levelFrames*clip.channels))*source.volume*volumeScale*AudioListener.volume);
                // Zero-energy windows must not create a vibration or invent
                // spectral content; preserve timing for later active windows.
                if(level<=0){
#if HB_EXPERIMENTAL_ISOLATED_PCM
                    if(isolatedSample!=null)isolatedSample.Gap();
#endif
                    if(started)Publish(voice,source,listener,position,positioned,followSource,0,null);return true;}
                if(power<=1e-14){
#if HB_EXPERIMENTAL_ISOLATED_PCM
                    if(isolatedSample!=null)isolatedSample.Gap();
#endif
                    return true;}
                for(int i=0;i<bands.Length;i++)bands[i]/=power;
#if HB_EXPERIMENTAL_ISOLATED_PCM
                bool accepted=Publish(voice,source,listener,position,positioned,followSource,level,bands);
                started|=accepted;
                // Local accepted result, not sticky started. Legacy queued
                // instance is not yet a persisted decoder/lifecycle receipt.
                if(isolatedSample!=null)
                {
                    try
                    {
                        if(accepted&&voice.AuthoredDiagnosticQueuedInstance>0)
                            isolatedSample.Offer(voice.AuthoredDiagnosticQueuedInstance,offset,valid,input,now,source.pitch,source.volume,AudioListener.volume,volumeScale);
                        else isolatedSample.Invalidate();
                    }
                    catch(Exception){isolatedSample.Invalidate();}
                }
#else
                started|=Publish(voice,source,listener,position,positioned,followSource,level,bands);
#endif
                return true;
            }
            void Fft()
            {
                for(int i=1,j=0;i<N;i++){
                    int bit=N>>1;for(; (j&bit)!=0;bit>>=1)j^=bit;j^=bit;
                    if(i<j){double x=real[i];real[i]=real[j];real[j]=x;}
                }
                for(int length=2;length<=N;length<<=1){
                    double angle=-2*Math.PI/length,wr=Math.Cos(angle),wi=Math.Sin(angle);
                    for(int start=0;start<N;start+=length){
                        double r=1,im=0;int half=length/2;
                        for(int k=0;k<half;k++){
                            int a=start+k,b=a+half;double tr=r*real[b]-im*imag[b],ti=r*imag[b]+im*real[b];
                            real[b]=real[a]-tr;imag[b]=imag[a]-ti;real[a]+=tr;imag[a]+=ti;
                            double old=r;r=r*wr-im*wi;im=old*wi+im*wr;
                        }
                    }
                }
            }
            public void Dispose(){if(!disposed){disposed=true;voice.Dispose();
#if HB_EXPERIMENTAL_ISOLATED_PCM
                if(isolatedSample!=null)isolatedSample.Finish(PcmTermination.VoiceStop);
#endif
            }}
        }
    }
}
