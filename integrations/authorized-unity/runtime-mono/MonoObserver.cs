using System;
using System.Collections.Generic;
using System.Globalization;
using BepInEx;
using HarmonyLib;
using HapticBridge.AuthorizedLegacy;
using UnityEngine;

namespace HapticBridge.AuthorizedUnity
{
    [BepInPlugin(Guid, "HapticBridge Mono observer", "3.0.0")]
    public sealed class MonoObserver : BaseUnityPlugin
    {
        const string Guid = "org.hapticbridge.mono.observer";
        const int Limit = 32;
        readonly SharedSourceTracker<AudioSource> shared=
            new SharedSourceTracker<AudioSource>(4096,source=>source!=null,(a,b)=>a==b);
        readonly string sessionKey=System.Guid.NewGuid().ToString("N");
        volatile bool unsafeCoverage;
        int gameThread;
        float nextSharedPrune;
        readonly List<Slot> slots = new List<Slot>(Limit);
        // Bounded, session-local cache. Content observations distinguish clips
        // with identical names/formats; no PCM leaves this process.
        readonly Dictionary<int, ClipIdentity> identities = new Dictionary<int,ClipIdentity>();
        readonly float[] fingerprintBuffer = new float[128];
        sealed class ClipIdentity { public WeakReference Clip; public string Key; }

        LegacyEffectFeed feed;
#if HB_EXPERIMENTAL_ISOLATED_PCM
        IsolatedClipPcmCapture isolatedPcm;
#endif
        Harmony monitor;
#if HB_EXPERIMENTAL_AUTHORED_METADATA
        AuthoredClipObserver authoredMetadata;
#endif
        static MonoObserver active;
        int skipped;
        float nextScan;
#if HB_EXPERIMENTAL_NEXT_LAUNCH
        RuntimeNextLaunchClient nextLaunch;
        LegacyEffectFeed pendingFeed;
        bool factoryStarted,experimental;
        volatile bool factoryFailed;
#endif
        bool CaptureAuthorized()
        {
#if HB_EXPERIMENTAL_NEXT_LAUNCH
            if(experimental)return nextLaunch!=null&&nextLaunch.IsAlive;
#endif
            return true;
        }

        // Observe the managed overload both public calls route through. Never
        // suppress the call, replace arguments or infer when one-shots finish.
        static void ObserveShot(AudioSource __instance, AudioClip __0, float __1)
        {
            var observer=active;
            if(observer==null||!observer.CaptureAuthorized())return;
            try
            {
                // Unity object APIs are game-thread-only; don't lock or
                // inspect native sources if an unexpected caller invokes
                // the managed overload from a different thread.
                if(System.Threading.Thread.CurrentThread.ManagedThreadId!=observer.gameThread)
                {observer.unsafeCoverage=true;return;}
                if(observer.unsafeCoverage||__instance==null||!observer.shared.TryMark(__instance.GetInstanceID(),__instance))
                    observer.unsafeCoverage=true;
                else if(!observer.BeginShot(__instance,__0,__1))observer.skipped++;
            }
            catch { observer.unsafeCoverage=true; }
        }

        void Awake()
        {
            string path = Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED");
            if (Type.GetType("Mono.Runtime") == null ||
                (Application.unityVersion != "2019.4.40f1" && Application.unityVersion != "2022.3.5f1")) return;
            gameThread=System.Threading.Thread.CurrentThread.ManagedThreadId;
            if(string.IsNullOrEmpty(path))
            {
#if HB_EXPERIMENTAL_NEXT_LAUNCH
                // No environment feed means dormant unless this separately
                // built Windows candidate receives a fresh explicit grant.
                if(Environment.OSVersion.Platform==PlatformID.Win32NT&&Environment.Is64BitProcess)
                {experimental=true;nextLaunch=RuntimeNextLaunchClient.Start();}
#endif
                return;
            }
            try
            {
                if(!PatchMonitor())return;
                // Direct explicit environment route remains unchanged.
                feed = new LegacyEffectFeed(path, advertiseOwnership:false,
                    runtimeSession:Environment.GetEnvironmentVariable("HB_RUNTIME_FEED_SESSION"));
                active = this;
#if HB_EXPERIMENTAL_ISOLATED_PCM
                // Research-only direct launch. No normal installed package,
                // next-launch path or runtime ownership policy is changed.
                if(Environment.GetEnvironmentVariable("HB_EXPERIMENTAL_ISOLATED_PCM")=="1")
                {
                    var consent=IsolatedPcmGrant.Open(path,Environment.GetEnvironmentVariable("HB_ISOLATED_PCM_GRANT_SHA256"),IsolatedPcmGrant.UtcMs());
                    if(consent!=null)try{isolatedPcm=new IsolatedClipPcmCapture(consent,gameThread);}catch(Exception){isolatedPcm=null;}
                    Logger.LogInfo(isolatedPcm!=null?"Opt-in isolated clip research capture available":"Isolated clip research capture unavailable");
                }
#endif
#if HB_EXPERIMENTAL_AUTHORED_METADATA
                if(Environment.GetEnvironmentVariable("HB_UNITY_AUTHORED_METADATA")=="1")
                    authoredMetadata=AuthoredClipObserver.Start(CaptureAuthorized,Logger,gameThread);
#endif
                Logger.LogInfo("Observing Unity Mono " + Application.unityVersion);
            }
            catch (Exception e) { Shutdown(e.GetType().Name); }
        }

        bool PatchMonitor()
        {
            var method = AccessTools.Method(typeof(AudioSource), "PlayOneShot",
                new Type[] { typeof(AudioClip), typeof(float) });
            if(method==null||method.GetMethodBody()==null)return false;
            monitor=new Harmony(Guid);
            monitor.Patch(method,postfix:new HarmonyMethod(typeof(MonoObserver),"ObserveShot"));
            return true;
        }

#if HB_EXPERIMENTAL_NEXT_LAUNCH
        static void CloseBackground(LegacyEffectFeed writer,Action<string> completed=null)
        {
            if(writer==null)return;
            System.Threading.ThreadStart close=()=>{try{writer.Dispose();if(completed!=null)completed(writer.DropDiagnostics());}catch(Exception){}};
            try{if(System.Threading.ThreadPool.QueueUserWorkItem(_=>close()))return;}catch(Exception){}
            try{new System.Threading.Thread(close){IsBackground=true}.Start();}catch(Exception){}
        }
        // Disk creation and writer startup only after validated authorization,
        // off the game thread. Do not patch or invoke Unity until LateUpdate
        // sees a completed writer and the control connection is still live.
        void PrepareGrantedFeed(RuntimeNextLaunchClient control,RuntimeNextLaunchGrant grant)
        {
            LegacyEffectFeed writer=null;
            try
            {
                if(!control.CanCreateFeed(grant)){factoryFailed=true;return;}
                writer=new LegacyEffectFeed(grant.FeedPath,advertiseOwnership:false,
                    runtimeSession:grant.SessionNonce,verifyOpened:file=>control.VerifyOpenedFeed(grant,file));
                if(!control.IsAlive){factoryFailed=true;return;}
                System.Threading.Interlocked.Exchange(ref pendingFeed,writer);writer=null;
                // Shutdown may race with background publication. The worker
                // also retires any pending writer if authorization disappeared.
                if(!control.IsAlive)
                {
                    var expired=System.Threading.Interlocked.Exchange(ref pendingFeed,null);
                    if(expired!=null)expired.Dispose();
                }
            }catch(Exception){factoryFailed=true;}
            finally{if(writer!=null)try{writer.Dispose();}catch(Exception){}}
        }
        bool AdvanceDormantClient()
        {
            if(!experimental)return feed!=null;
            var control=nextLaunch;
            if(control==null)return false;
            if(factoryFailed||!control.Pending&&!control.IsAlive){Shutdown("runtime handoff revoked");return false;}
            if(feed!=null)return control.IsAlive;
            if(!factoryStarted&&control.TryGetGrant(out var grant))
            {
                factoryStarted=true;
                try{
                    if(!System.Threading.ThreadPool.QueueUserWorkItem(_=>PrepareGrantedFeed(control,grant)))factoryFailed=true;
                }catch(Exception){factoryFailed=true;}
            }
            var writer=System.Threading.Interlocked.Exchange(ref pendingFeed,null);
            if(writer==null)return false;
            if(!control.IsAlive){CloseBackground(writer);Shutdown("runtime handoff revoked");return false;}
            try
            {
                if(!PatchMonitor()||!control.IsAlive){CloseBackground(writer);Shutdown("runtime handoff unavailable");return false;}
                feed=writer;active=this;
                Logger.LogInfo("Observing Unity Mono "+Application.unityVersion+" (experimental explicit handoff)");
                return true;
            }
            catch(Exception e){CloseBackground(writer);Shutdown(e.GetType().Name);return false;}
        }
#endif

        sealed class Slot
        {
            public AudioSource Source;
            public AudioListener Listener;
            public AudioClip Clip;
            public UnityEffectVoice Voice;
            public UnityClipFeed.ClipVoice Shot;
            public int Cursor;
            public void Stop() { if (Shot != null) Shot.Dispose(); else Voice.Dispose(); }
        }

        static bool Playing(AudioSource source)
        {
            return source != null && source.isActiveAndEnabled && source.isPlaying &&
                AudioListener.volume > 0 && !source.isVirtual && !source.mute && source.volume > 0 && source.pitch > 0 &&
                (!AudioListener.pause || source.ignoreListenerPause);
        }

        bool Eligible(AudioSource source)
        {
            return Playing(source) &&
                !shared.Contains(source.GetInstanceID(),source) && source.clip != null &&
                source.clip.channels >= 1 && source.clip.channels <= 2;
        }

        ClipIdentity Identity(AudioClip clip)
        {
            int instance=clip.GetInstanceID();
            ClipIdentity existing;
            if(identities.TryGetValue(instance,out existing)&&(existing.Clip.Target as AudioClip)==clip)return existing;
            if(identities.Count>=4096)
            {
                var expired=new List<int>();
                foreach(var pair in identities)if((pair.Value.Clip.Target as AudioClip)==null)expired.Add(pair.Key);
                foreach(int id in expired)identities.Remove(id);
            }
            if(identities.Count>=4096)return null; // fail closed, never grow unbounded
            ulong hash=14695981039346656037UL;
            foreach(char c in clip.name)hash=unchecked((hash^c)*1099511628211UL);
            bool measured=false;
            // GetData is legitimately supported only on decoded loaded clips.
            // Sample <= 512 frames in distinct windows; bounded evidence,
            // never pretend it is a collision-free complete asset identity.
            if(clip.loadType==AudioClipLoadType.DecompressOnLoad&&clip.loadState==AudioDataLoadState.Loaded&&clip.samples>=fingerprintBuffer.Length/clip.channels)
            {
                float[] buffer=fingerprintBuffer;
                measured=true;
                for(int n=0;n<4;n++)
                {
                    int cursor=(int)((long)Math.Max(0,clip.samples-buffer.Length/clip.channels)*n/3);
                    if(!clip.GetData(buffer,cursor)){measured=false;break;}
                    for(int i=0;i<buffer.Length;i++)
                    {
                        float sample=buffer[i];
                        if(float.IsNaN(sample)||float.IsInfinity(sample)){measured=false;break;}
                        int quantized=(int)Math.Round(Math.Max(-1f,Math.Min(1f,sample))*32767f);
                        hash=unchecked((hash^(uint)quantized)*1099511628211UL);
                    }
                    if(!measured)break;
                }
            }
            // Unreadable/short clip data retains session-only observations,
            // never a stable cross-session semantic classification. The
            // receiver rejects certain mappings of this reserved prefix.
            var result=new ClipIdentity{Clip=new WeakReference(clip),Key=measured?
                string.Format(CultureInfo.InvariantCulture,"unity.{0:x16}.{1}.{2}.{3}",hash,clip.samples,clip.frequency,clip.channels):
                string.Format(CultureInfo.InvariantCulture,"unity.session.{0}.{1:x8}",sessionKey,instance)};
            identities[instance]=result;return result;
        }

        static string SourceContext(AudioSource source)
        {
            // Real runtime object metadata, not a category or an inferred
            // authored event ID. Generic/unavailable names are not useful.
            if(source==null||source.gameObject==null)return null;
            string name=source.gameObject.name;
            if(string.IsNullOrEmpty(name)||name=="GameObject"||name=="AudioSource")return null;
            return "Unity audio object "+name;
        }

        string SourceContext(AudioSource source,AudioClip clip)
        {
            string owner=SourceContext(source);
#if HB_EXPERIMENTAL_AUTHORED_METADATA
            try{if(authoredMetadata!=null)authoredMetadata.ObservePlayback(clip);}
            catch(Exception){}
#endif
            return owner; // Diagnostic provenance must never enter semantic SourceHint.
        }

        static AudioListener Listener()
        {
            AudioListener listener = null;
            foreach (var item in FindObjectsOfType<AudioListener>())
            {
                if (!item.isActiveAndEnabled) continue;
                if (listener != null) return null;
                listener = item;
            }
            return listener;
        }

        // One separate decoded PCM cursor per observed call, even on the
        // same component. Never fall back to that component's mixed output.
        bool BeginShot(AudioSource source, AudioClip clip, float gain)
        {
            if (!CaptureAuthorized() || feed==null || slots.Count == Limit || !Playing(source) || clip == null ||
                !(gain > 0 && gain <= float.MaxValue) || clip.samples < 1 || clip.channels < 1 || clip.channels > 2 ||
                clip.loadType != AudioClipLoadType.DecompressOnLoad ||
                clip.loadState != AudioDataLoadState.Loaded) return false;
            var listener = Listener();
            if (listener == null) return false;
            bool spatial = source.spatialBlend >= .99f;
            var identity=Identity(clip);if(identity==null||!CaptureAuthorized())return false;
#if HB_EXPERIMENTAL_AUTHORED_METADATA
            var diagnosticVoice=feed.CreateDiscoveredVoice(identity.Key,clip.name,SourceContext(source,clip));
#if HB_EXPERIMENTAL_ISOLATED_PCM
            // This is the already observed exact decoded clip for this
            // one-shot. Never call GetOutputData on a shared AudioSource.
            IsolatedClipPcmCapture.Lease sample=null;
            try{if(isolatedPcm!=null)sample=isolatedPcm.Begin(identity.Key,clip,clip.frequency,clip.channels,clip.samples);}catch(Exception){}
            var shot = new UnityClipFeed.ClipVoice(source,clip,listener.transform,source.transform.position,diagnosticVoice,spatial,spatial,gain,sample);
#else
            var shot = new UnityClipFeed.ClipVoice(source,clip,listener.transform,source.transform.position,diagnosticVoice,spatial,spatial,gain);
#endif
#else
            var shot = new UnityClipFeed.ClipVoice(source, clip, listener.transform, source.transform.position,
                feed.CreateDiscoveredVoice(identity.Key, clip.name, SourceContext(source,clip)), spatial, spatial, gain);
#endif
            if (!CaptureAuthorized()||!shot.Tick()) { shot.Dispose(); return false; }
            slots.Add(new Slot { Source = source, Listener = listener, Clip = clip, Shot = shot });
#if HB_EXPERIMENTAL_AUTHORED_METADATA
            if(authoredMetadata!=null)authoredMetadata.ObserveCallsite(source,clip,identity.Key,diagnosticVoice.AuthoredDiagnosticQueuedInstance);
#endif
            return true;
        }

        void LateUpdate()
        {
#if HB_EXPERIMENTAL_NEXT_LAUNCH
            if(experimental&&!AdvanceDormantClient())return;
#endif
            if (feed == null) return;
            if(!CaptureAuthorized()){Shutdown("runtime handoff revoked");return;}
            try
            {
                if (unsafeCoverage || feed.Failed) { Shutdown("coverage or writer unavailable"); return; }
                float now = Time.realtimeSinceStartup;
                if (now < nextScan) return;
                nextScan = now + .02f;
                if(now>=nextSharedPrune){shared.PruneDestroyed();nextSharedPrune=now+1f;}
                var listener = Listener();
                for (int i = slots.Count - 1; i >= 0; --i)
                {
                    if(!CaptureAuthorized()){Shutdown("runtime handoff revoked");return;}
                    var slot = slots[i];
                    var source = slot.Source;
                    if (listener != null && listener == slot.Listener && slot.Shot != null &&
                        slot.Clip != null && Playing(source) && CaptureAuthorized() && slot.Shot.Tick()) continue;
                    if (slot.Shot == null && listener != null && listener == slot.Listener && Eligible(source) &&
                        source.clip == slot.Clip && (source.loop || source.timeSamples >= slot.Cursor))
                    {
                        slot.Cursor = source.timeSamples;
                        if (CaptureAuthorized()&&slot.Voice.Tick()) continue;
                    }
                    slot.Stop();
                    slots.RemoveAt(i);
                }
                // Missing listener or unusable audio settings are not a
                // verified healthy scan (even if no sources are tracked).
                if (listener == null || AudioSettings.outputSampleRate < 8000) return;
                bool playing = slots.Count != 0;
                foreach (var source in FindObjectsOfType<AudioSource>())
                {
                    if(!CaptureAuthorized()){Shutdown("runtime handoff revoked");return;}
                    // Scan every source even at capacity. Only a genuinely
                    // idle runtime may keep health alive without measured
                    // source updates; unsupported active sources are not idle.
                    if (source != null && Playing(source)) playing = true;
                    if (slots.Count == Limit || !Eligible(source)) continue;
                    bool exists = false;
                    foreach (var slot in slots) if (slot.Source == source) { exists = true; break; }
                    if (exists) continue;
                    var clip = source.clip;
                    var identity=Identity(clip);if(identity==null||!CaptureAuthorized())continue;
                    var voice = new UnityEffectVoice(source, listener.transform,
                        feed.CreateDiscoveredVoice(identity.Key, clip.name, SourceContext(source,clip)), clip.channels);
                    if (!CaptureAuthorized()||!voice.Tick()) { voice.Dispose(); continue; }
                    slots.Add(new Slot { Source = source, Clip = clip, Listener = listener,
                        Voice = voice, Cursor = source.timeSamples });
                }
                // A fresh scan and recent accepted measurements, or a truly
                // idle scan after a positive measurement, can renew the
                // session-bound partial health record. Never claim full coverage.
                if(!CaptureAuthorized()){Shutdown("runtime handoff revoked");return;}
                feed.RuntimeHealth(verifiedHealthyIdle:!playing);
            }
            catch (Exception e) { Shutdown(e.GetType().Name); }
        }

        void OnDestroy() { Shutdown("destroyed"); }
        void Shutdown(string reason)
        {
            active = null;
#if HB_EXPERIMENTAL_AUTHORED_METADATA
            if(authoredMetadata!=null){authoredMetadata.Dispose();authoredMetadata=null;}
#endif
#if HB_EXPERIMENTAL_NEXT_LAUNCH
            if(experimental)
            {
                var control=nextLaunch;nextLaunch=null;
                if(control!=null)control.Dispose();
                CloseBackground(System.Threading.Interlocked.Exchange(ref pendingFeed,null));
            }
#endif
            foreach (var slot in slots) slot.Stop();
            slots.Clear();identities.Clear();
#if HB_EXPERIMENTAL_ISOLATED_PCM
            if(isolatedPcm!=null){var capture=isolatedPcm;isolatedPcm=null;capture.Close(reason=="destroyed"&&CaptureAuthorized()&&feed!=null&&!feed.Failed);}
#endif
            if (feed != null)
            {
                var old=feed;feed=null;
#if HB_EXPERIMENTAL_NEXT_LAUNCH
                if(experimental)CloseBackground(old,summary=>Logger.LogInfo("Producer loss final: "+summary));
                else old.Dispose();
#else
                old.Dispose();
#endif
                Logger.LogInfo("Stopped " + reason + " shared=" + shared.Count + " skipped=" + skipped + " drops=" + old.Dropped + " producer loss: " + old.DropDiagnostics());
            }
            shared.Clear();
            if (monitor != null)
            {
                try { monitor.UnpatchSelf(); }
                catch (Exception e) { Logger.LogWarning(e.GetType().Name); }
                monitor = null;
            }
        }
    }
}
