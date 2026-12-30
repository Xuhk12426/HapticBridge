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
        static readonly HashSet<int> shared = new HashSet<int>();
        readonly string sessionKey=System.Guid.NewGuid().ToString("N");
        static volatile bool unsafeCoverage;
        readonly List<Slot> slots = new List<Slot>(Limit);
        // Bounded, session-local cache. Content observations distinguish clips
        // with identical names/formats; no PCM leaves this process.
        readonly Dictionary<int, ClipIdentity> identities = new Dictionary<int,ClipIdentity>();
        readonly float[] fingerprintBuffer = new float[128];
        sealed class ClipIdentity { public WeakReference Clip; public string Key; }

        LegacyEffectFeed feed;
        Harmony monitor;
        static MonoObserver active;
        int skipped;
        float nextScan;

        // Observe the managed overload both public calls route through. Never
        // suppress the call, replace arguments or infer when one-shots finish.
        static void ObserveShot(AudioSource __instance, AudioClip __0, float __1)
        {
            try
            {
                if (unsafeCoverage || shared.Count >= 4096) unsafeCoverage = true;
                else
                {
                    shared.Add(__instance.GetInstanceID());
                    if (active != null && !active.BeginShot(__instance, __0, __1)) active.skipped++;
                }
            }
            catch { unsafeCoverage = true; }
        }

        void Awake()
        {
            string path = Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED");
            if (string.IsNullOrEmpty(path) || Type.GetType("Mono.Runtime") == null ||
                (Application.unityVersion != "2019.4.40f1" && Application.unityVersion != "2022.3.5f1")) return;
            try
            {
                var method = AccessTools.Method(typeof(AudioSource), "PlayOneShot",
                    new Type[] { typeof(AudioClip), typeof(float) });
                if (method == null || method.GetMethodBody() == null) return;
                monitor = new Harmony(Guid);
                monitor.Patch(method, postfix: new HarmonyMethod(typeof(MonoObserver), "ObserveShot"));
                // A measured subset does not establish complete isolated-source coverage.
                feed = new LegacyEffectFeed(path, advertiseOwnership:false,
                    runtimeSession:Environment.GetEnvironmentVariable("HB_RUNTIME_FEED_SESSION"));
                active = this;
                Logger.LogInfo("Observing Unity Mono " + Application.unityVersion);
            }
            catch (Exception e) { Shutdown(e.GetType().Name); }
        }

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

        static bool Eligible(AudioSource source)
        {
            return Playing(source) &&
                !shared.Contains(source.GetInstanceID()) && source.clip != null &&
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
            if (slots.Count == Limit || !Playing(source) || clip == null ||
                !(gain > 0 && gain <= float.MaxValue) || clip.samples < 1 || clip.channels < 1 || clip.channels > 2 ||
                clip.loadType != AudioClipLoadType.DecompressOnLoad ||
                clip.loadState != AudioDataLoadState.Loaded) return false;
            var listener = Listener();
            if (listener == null) return false;
            bool spatial = source.spatialBlend >= .99f;
            var identity=Identity(clip);if(identity==null)return false;
            var shot = new UnityClipFeed.ClipVoice(source, clip, listener.transform, source.transform.position,
                feed.CreateDiscoveredVoice(identity.Key, clip.name, SourceContext(source)), spatial, spatial, gain);
            if (!shot.Tick()) { shot.Dispose(); return false; }
            slots.Add(new Slot { Source = source, Listener = listener, Clip = clip, Shot = shot });
            return true;
        }

        void LateUpdate()
        {
            if (feed == null) return;
            try
            {
                if (unsafeCoverage || feed.Failed) { Shutdown("coverage or writer unavailable"); return; }
                float now = Time.realtimeSinceStartup;
                if (now < nextScan) return;
                nextScan = now + .02f;
                var listener = Listener();
                for (int i = slots.Count - 1; i >= 0; --i)
                {
                    var slot = slots[i];
                    var source = slot.Source;
                    if (listener != null && listener == slot.Listener && slot.Shot != null &&
                        slot.Clip != null && Playing(source) && slot.Shot.Tick()) continue;
                    if (slot.Shot == null && listener != null && listener == slot.Listener && Eligible(source) &&
                        source.clip == slot.Clip && (source.loop || source.timeSamples >= slot.Cursor))
                    {
                        slot.Cursor = source.timeSamples;
                        if (slot.Voice.Tick()) continue;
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
                    // Scan every source even at capacity. Only a genuinely
                    // idle runtime may keep health alive without measured
                    // source updates; unsupported active sources are not idle.
                    if (source != null && Playing(source)) playing = true;
                    if (slots.Count == Limit || !Eligible(source)) continue;
                    bool exists = false;
                    foreach (var slot in slots) if (slot.Source == source) { exists = true; break; }
                    if (exists) continue;
                    var clip = source.clip;
                    var identity=Identity(clip);if(identity==null)continue;
                    var voice = new UnityEffectVoice(source, listener.transform,
                        feed.CreateDiscoveredVoice(identity.Key, clip.name, SourceContext(source)), clip.channels);
                    if (!voice.Tick()) { voice.Dispose(); continue; }
                    slots.Add(new Slot { Source = source, Clip = clip, Listener = listener,
                        Voice = voice, Cursor = source.timeSamples });
                }
                // A fresh scan and recent accepted measurements, or a truly
                // idle scan after a positive measurement, can renew the
                // session-bound partial health record. Never claim full coverage.
                feed.RuntimeHealth(verifiedHealthyIdle:!playing);
            }
            catch (Exception e) { Shutdown(e.GetType().Name); }
        }

        void OnDestroy() { Shutdown("destroyed"); }
        void Shutdown(string reason)
        {
            active = null;
            foreach (var slot in slots) slot.Stop();
            slots.Clear();identities.Clear();
            if (feed != null)
            {
                feed.Dispose();
                Logger.LogInfo("Stopped " + reason + " shared=" + shared.Count + " skipped=" + skipped + " drops=" + feed.Dropped);
                feed = null;
            }
            if (monitor != null)
            {
                try { monitor.UnpatchSelf(); }
                catch (Exception e) { Logger.LogWarning(e.GetType().Name); }
                monitor = null;
            }
        }
    }
}
