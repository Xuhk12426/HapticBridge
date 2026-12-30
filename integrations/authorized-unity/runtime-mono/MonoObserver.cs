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
        static volatile bool unsafeCoverage;
        readonly List<Slot> slots = new List<Slot>(Limit);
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
                feed = new LegacyEffectFeed(path, advertiseOwnership:false);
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

        static string Identity(AudioClip clip)
        {
            // A discovery key only. Different assets can share metadata.
            ulong hash = 14695981039346656037UL;
            foreach (char c in clip.name) hash = unchecked((hash ^ c) * 1099511628211UL);
            return string.Format(CultureInfo.InvariantCulture, "unity.{0:x16}.{1}.{2}.{3}",
                hash, clip.samples, clip.frequency, clip.channels);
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
            var shot = new UnityClipFeed.ClipVoice(source, clip, listener.transform, source.transform.position,
                feed.CreateDiscoveredVoice(Identity(clip), clip.name), spatial, spatial, gain);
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
                if (listener == null || slots.Count == Limit) return;
                foreach (var source in FindObjectsOfType<AudioSource>())
                {
                    if (!Eligible(source)) continue;
                    bool exists = false;
                    foreach (var slot in slots) if (slot.Source == source) { exists = true; break; }
                    if (exists) continue;
                    var clip = source.clip;
                    var voice = new UnityEffectVoice(source, listener.transform,
                        feed.CreateDiscoveredVoice(Identity(clip), clip.name), clip.channels);
                    if (!voice.Tick()) continue;
                    slots.Add(new Slot { Source = source, Clip = clip, Listener = listener,
                        Voice = voice, Cursor = source.timeSamples });
                    if (slots.Count == Limit) break;
                }
                // Partial adapter never advertises complete ownership.
            }
            catch (Exception e) { Shutdown(e.GetType().Name); }
        }

        void OnDestroy() { Shutdown("destroyed"); }
        void Shutdown(string reason)
        {
            active = null;
            foreach (var slot in slots) slot.Stop();
            slots.Clear();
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
