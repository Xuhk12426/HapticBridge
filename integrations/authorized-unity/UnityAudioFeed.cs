// Developer-owned Unity source component (not a universal mod, injection or
// compiled SDK support claim). Target Unity .NET 4.x/.NET Standard scripting
// profiles; use actual compatible Unity references for each game release.
using System;
using System.Collections.Generic;
using UnityEngine;
using HapticBridge.AuthorizedLegacy;

namespace HapticBridge.AuthorizedUnity
{
    public sealed class UnityAudioFeed : MonoBehaviour
    {
        LegacyEffectFeed feed;
        readonly List<UnityEffectVoice> voices=new List<UnityEffectVoice>(32);
        public int UntrackedStarts {get;private set;}
        void Awake()
        {
            string path=Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED");
            if(!string.IsNullOrEmpty(path))try{feed=new LegacyEffectFeed(path);}catch(Exception e){Debug.LogWarning("HapticBridge effects exporter disabled: "+e.Message);}
        }
        void Update()
        {
            if(feed==null)return;
            for(int i=voices.Count-1;i>=0;i--)if(!voices[i].Tick())voices.RemoveAt(i);
            feed.Pulse(voices.Count==0&&UntrackedStarts==0&&AudioSettings.outputSampleRate>=8000);
        }
        void OnDestroy(){foreach(var v in voices)v.Dispose();voices.Clear();if(feed!=null){feed.Dispose();feed=null;}}
        // Call in the game's explicit physical-effect start logic, after
        // successful Play(), with a dedicated (one playing effect) AudioSource.
        // Do not register shared PlayOneShot emitters, dialogue/music sources,
        // or the AudioListener/master mix. The game owns authorization and
        // stable identity; source pooling must call End() before reuse.
        public UnityEffectVoice Begin(AudioSource source,Transform listener,string id,PhysicalEffect effect,int channels=1)
        {return BeginCore(source,listener,id,effect,channels,null);}
        public UnityEffectVoice BeginDiscovered(AudioSource source,Transform listener,string stableId,int channels=1)
        {return BeginCore(source,listener,stableId,PhysicalEffect.Unknown,channels,source!=null&&source.clip!=null?source.clip.name:null);}
        UnityEffectVoice BeginCore(AudioSource source,Transform listener,string id,PhysicalEffect effect,int channels,string name)
        {
            if(feed==null||source==null||listener==null||channels<1||channels>2)return null;
            if(voices.Count>=32){UntrackedStarts++;return null;}
            try{var voice=new UnityEffectVoice(source,listener,(effect==PhysicalEffect.Unknown?feed.CreateDiscoveredVoice(id,name):feed.CreateVoice(id,effect)),channels);voices.Add(voice);return voice;}
            catch(Exception e){Debug.LogWarning("HapticBridge effect unavailable: "+e.Message);return null;}
        }
    }
    public sealed class UnityEffectVoice : IDisposable
    {
        readonly AudioSource source;readonly Transform listener;readonly LegacyEffectFeed.Voice voice;readonly int channels;
        readonly float[] wave=new float[1024],fft=new float[1024];readonly double[] bands=new double[14];
        static readonly double[] centers={32,70,145,220,340,540,820,1300,2100,3400,5500,9000,14500,19000};
        float next;bool ended,measured;public int MissingSpectra{get;private set;}
        internal UnityEffectVoice(AudioSource source,Transform listener,LegacyEffectFeed.Voice voice,int channels)
        {this.source=source;this.listener=listener;this.voice=voice;this.channels=channels;}
        // Drive from the game owner at its update rate; source FFT/RMS are
        // independent engine observations, not a sample-accurate audio tap.
        public bool Tick()
        {
            try{return TickCore();}catch(Exception e){Debug.LogWarning("HapticBridge effect exporter stopped: "+e.Message);Dispose();return false;}
        }
        bool TickCore()
        {
            if(ended)return false;
            if(source==null||listener==null||!source.isPlaying||!source.isActiveAndEnabled){Dispose();return false;}
            float now=Time.realtimeSinceStartup;if(now<next)return true;next=now+.020f;
            Array.Clear(bands,0,bands.Length);double power=0,energy=0;int sampleRate=AudioSettings.outputSampleRate;
            if(sampleRate<8000)return true;
            for(int ch=0;ch<channels;ch++)
            {
                // Unity's preallocated spectrum API uses outputSampleRate,
                // not source clip sample rate. Confirm bin calibration on
                // the exact engine version before promoting to qualified.
                source.GetOutputData(wave,ch);source.GetSpectrumData(fft,ch,FFTWindow.Hanning);
                foreach(float v in wave){if(float.IsNaN(v)||float.IsInfinity(v))return true;energy+=v*v;}
                for(int i=1;i<fft.Length;i++)
                {
                    double hz=(double)i*sampleRate/(2*fft.Length);if(hz>20000)break;
                    double v=fft[i];if(double.IsNaN(v)||double.IsInfinity(v)||v<0)return true;
                    int k=0;while(k+1<centers.Length&&hz>=Math.Sqrt(centers[k]*centers[k+1]))k++;
                    bands[k]+=v*v;power+=v*v;
                }
            }
            double level=Math.Min(1,Math.Sqrt(energy/(wave.Length*channels)));
            double[] spectrum=null;if(power>1e-14&&level>0){for(int i=0;i<bands.Length;i++)bands[i]/=power;spectrum=bands;}
            else if(level>0){MissingSpectra++;return true;}
            else if(!measured)return true;
            // Unity's author-controlled spatial blend and 2D stereo pan are
            // evidence, not exact distance, elevation, or HRTF attenuation.
            Vector3 delta=source.transform.position-listener.position;
            double direction=delta.sqrMagnitude>1e-10?Vector3.Dot(delta.normalized,listener.right):0;
            double blend=Mathf.Clamp01(source.spatialBlend);double pan=Math.Max(-1,Math.Min(1,direction*blend+source.panStereo*(1-blend)));
            bool accepted=blend>=.99f?voice.UpdatePositioned(level,.8,spectrum,Vector(source.transform.position),Vector(listener.position),Vector(listener.right),verifiedSilence:level==0)
                :voice.Update(level,.8,pan,spectrum,verifiedSilence:level==0);
            if(accepted&&spectrum!=null)measured=true;
            return true;
        }
        static double[] Vector(Vector3 v){return new double[]{v.x,v.y,v.z};}
        public void Dispose(){if(ended)return;ended=true;voice.Dispose();}
    }
}
