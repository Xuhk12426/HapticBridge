// Compile into the developer's authorized .NET game alongside its own licensed
// FMOD Studio C# bindings. No vendor binaries or code are included here.
using System;
using System.Collections.Generic;
using System.Numerics;
using System.Runtime.InteropServices;
using FMOD.Studio;
using HapticBridge.Core.Spatial;

namespace HapticBridge.Integrations;

/// <summary>One bounded tracker per explicitly selected Studio system and listener.
/// Call only on the game's owning update thread, never the mixer thread.</summary>
public sealed class FmodStudioFeed : IDisposable
{
    private readonly AuthorizedEventPublisher publisher;
    private readonly Func<string, (string Id, Sound Category)?> classify;
    private readonly Dictionary<IntPtr, Tracked> active = new();
    private readonly List<IntPtr> remove = new(32);
    private readonly int listener;
    private readonly bool meter;
    private Vector3? right;
    private long lastTick = long.MinValue, lastHeartbeat = long.MinValue;
    private bool disposed;
    public long UntrackedStarts { get; private set; }
    public long MeterReads { get; private set; }
    public long SpectrumReads { get; private set; }
    public long SpectrumUnavailable { get; private set; }
    public long UnobservedStarts { get; private set; }
    public long VoicesWithoutSpectrum { get; private set; }
    public long MeterUnavailable { get; private set; }
    public int Dropped => publisher.Dropped;
    private sealed class Tracked(EventInstance handle, AuthorizedEventPublisher.Voice voice, bool spatial)
    {
        public readonly EventInstance Handle = handle;
        public readonly AuthorizedEventPublisher.Voice Voice = voice;
        public readonly bool Spatial = spatial;
        public FMOD.DSP Meter, Fft;
        public FMOD.ChannelGroup Group;
        public bool HasFft;
        public float[] FftBuffer = new float[2048];
        public int SampleRate;
        public bool HasMeter, RestoreMeter, PriorInput, PriorOutput, SeenRunning, Published, PublishedSpectrum;
        public long Created = Environment.TickCount64;
    }

    public FmodStudioFeed(string newLog, Func<string, (string Id, Sound Category)?> classify,
        int listener = 0, bool meter = true)
    {
        if (listener is < 0 or > 31) throw new ArgumentOutOfRangeException(nameof(listener));
        this.listener = listener; this.classify = classify ?? throw new ArgumentNullException(nameof(classify));
        this.meter = meter;
        publisher = new(newLog, EventAdapter.FmodStudio, rolling: true);
    }

    // The game supplies the actual right vector in exactly the same basis
    // as the listener position passed to FMOD, not an assumed handedness.
    public void SetListenerRight(Vector3 value)
        => right = float.IsFinite(value.LengthSquared()) && value.LengthSquared() is > .5f and < 1.5f
            ? Vector3.Normalize(value) : null;

    // Call only after the game's own instance.start() returned OK. Track the
    // handle even if the game immediately releases the one-shot; FMOD owns it
    // until playback ends. A reused native pointer gets a new local identity.
    public void Started(EventInstance instance, FMOD.Studio.System? studio = null)
    {
        if (disposed || !instance.isValid()) return;
        if (active.Remove(instance.handle, out var old)) Finish(old);
        if (instance.getDescription(out var description) != FMOD.RESULT.OK ||
            description.getPath(out var path) != FMOD.RESULT.OK ||
            classify(path) is not { } cue || description.is3D(out var spatial) != FMOD.RESULT.OK) return;
        if (active.Count >= 32) { UntrackedStarts++; return; }
        var tracked = new Tracked(instance, publisher.CreateVoice(cue.Id, cue.Category), spatial);
        active.Add(instance.handle, tracked);
        // Try to arm the real analysis before the first mixer update, without
        // forcing Studio to flush its queued commands. Retry when available.
        if (meter && studio is { } system) { EnsureMeter(tracked); EnsureSpectrum(system, tracked); }
    }

    public void Tick(FMOD.Studio.System studio)
    {
        if (disposed) return;
        long now = Environment.TickCount64;
        if (lastTick != long.MinValue && now-lastTick < 10) return;
        lastTick = now;
        if(lastHeartbeat==long.MinValue||now-lastHeartbeat>=200)
        {if(publisher.Pulse())lastHeartbeat=now;}
        bool haveListener = studio.getListenerAttributes(listener, out var listenerAttr) == FMOD.RESULT.OK;
        remove.Clear();
        foreach (var entry in active)
        {
            var t = entry.Value; var h = t.Handle;
            if (!h.isValid() || h.getPlaybackState(out var state) != FMOD.RESULT.OK)
            { remove.Add(entry.Key); continue; }
            if (state == PLAYBACK_STATE.STOPPED)
            {
                // A start request can remain queued until Studio updates.
                if (!t.SeenRunning && now-t.Created < 100) continue;
                remove.Add(entry.Key); continue;
            }
            if (h.getPaused(out var paused) != FMOD.RESULT.OK || paused ||
                h.isVirtual(out var virtualized) != FMOD.RESULT.OK || virtualized)
            { t.Voice.Stop(); continue; }
            // A spectrum node can be ready before the first nonzero RMS.
            // Attaching only once an RMS reading is positive misses short cues.
            if (meter) { EnsureMeter(t); EnsureSpectrum(studio,t); }
            if (state == PLAYBACK_STATE.STARTING) continue;
            t.SeenRunning = true;
            if (h.getListenerMask(out uint mask) != FMOD.RESULT.OK || (mask & (1u << listener)) == 0)
            { t.Voice.Stop(); continue; }
            // Metering the existing channel group's tail DSP is optional;
            // it adds no DSP or waveform changes. No claim of calibrated SPL.
            double level;
            if (meter)
            {
                if (!TryRms(t, out level)) { MeterUnavailable++; t.Voice.Stop(); continue; }
                MeterReads++;
            }
            else
            {
                if (h.getVolume(out _, out float gain) != FMOD.RESULT.OK || !float.IsFinite(gain))
                { t.Voice.Stop(); continue; }
                level = Math.Clamp(gain, 0, 1); // authored volume only, not RMS
            }
            double[]? spectrum = null;
            if (meter && level > 0)
            {
                if (TrySpectrum(studio,t,out spectrum)) SpectrumReads++;
                else SpectrumUnavailable++;
            }
            bool published;
            if (t.Spatial && haveListener && right is { } r &&
                h.get3DAttributes(out var source) == FMOD.RESULT.OK)
                published = t.Voice.Update(level, 1, source: Vector(source.position), listener: Vector(listenerAttr.position), listenerRight: r, spectrum: spectrum);
            else
                published = t.Voice.Update(level, .25, spectrum: spectrum);
            t.Published |= published; t.PublishedSpectrum |= published && spectrum is not null;
        }
        foreach (var key in remove) { Finish(active[key]); active.Remove(key); }
    }

    private static Vector3 Vector(FMOD.VECTOR v) => new(v.x, v.y, v.z);
    private static bool EnsureMeter(Tracked t)
    {
        if (!t.HasMeter)
        {
            if (t.Handle.getChannelGroup(out var group) != FMOD.RESULT.OK ||
                group.getDSP(FMOD.CHANNELCONTROL_DSP_INDEX.TAIL, out var dsp) != FMOD.RESULT.OK ||
                dsp.getMeteringEnabled(out t.PriorInput, out t.PriorOutput) != FMOD.RESULT.OK) return false;
            if (!t.PriorOutput && dsp.setMeteringEnabled(t.PriorInput, true) != FMOD.RESULT.OK) return false;
            t.Meter = dsp; t.HasMeter = true; t.RestoreMeter = !t.PriorOutput;
        }
        return true;
    }
    private static bool TryRms(Tracked t, out double level)
    {
        level = 0;
        if (!EnsureMeter(t)) return false;
        if (t.Meter.getMeteringInfo(IntPtr.Zero, out var output) != FMOD.RESULT.OK ||
            output.numsamples <= 0 || output.numchannels is < 1 or > 32 || output.rmslevel == null ||
            output.rmslevel.Length < output.numchannels) return false;
        double power = 0;
        for (int i = 0; i < output.numchannels; i++)
        { float v = output.rmslevel[i]; if (!float.IsFinite(v) || v < 0) return false; power += v*v; }
        level = Math.Clamp(Math.Sqrt(power), 0, 1); // energy across actual output channels
        return true;
    }

    // SDK's built-in FFT is an analysis/pass-through DSP attached only to
    // developer-allowlisted effect instances, not the mixed master output.
    // Read at the owning game update thread and release only our own DSP.
    private const int SpectrumWindow=2048;
    private static bool EnsureSpectrum(FMOD.Studio.System studio, Tracked t)
    {
        const int window=SpectrumWindow;
        if(!t.HasFft)
        {
            if(t.Handle.getChannelGroup(out var group)!=FMOD.RESULT.OK ||
                studio.getCoreSystem(out var core)!=FMOD.RESULT.OK ||
                core.getSoftwareFormat(out int rate,out _,out _)!=FMOD.RESULT.OK || rate<40000 ||
                core.createDSPByType(FMOD.DSP_TYPE.FFT,out var fft)!=FMOD.RESULT.OK)return false;
            // FMOD 2.03 changed both FFT enum names and numeric parameter
            // indices. Compile with matching vendor bindings; never guess
            // numeric offsets or load a different SDK version into a game.
#if HB_FMOD_203_PLUS
            const int windowParameter=(int)FMOD.DSP_FFT.WINDOW;
            const int hann=(int)FMOD.DSP_FFT_WINDOW_TYPE.HANNING;
#else
            const int windowParameter=(int)FMOD.DSP_FFT.WINDOWTYPE;
            const int hann=(int)FMOD.DSP_FFT_WINDOW.HANNING;
#endif
            if(fft.setParameterInt((int)FMOD.DSP_FFT.WINDOWSIZE,window)!=FMOD.RESULT.OK ||
                fft.setParameterInt(windowParameter,hann)!=FMOD.RESULT.OK ||
                group.addDSP((int)FMOD.CHANNELCONTROL_DSP_INDEX.TAIL,fft)!=FMOD.RESULT.OK)
            {fft.release();return false;}
            t.Fft=fft;t.Group=group;t.SampleRate=rate;t.HasFft=true;
        }
        return true;
    }
    private static bool TrySpectrum(FMOD.Studio.System studio,Tracked t,out double[]? spectrum)
    {
        spectrum=null;
        const int window=SpectrumWindow;
        if (!EnsureSpectrum(studio,t)) return false;
        if(t.Fft.getParameterData((int)FMOD.DSP_FFT.SPECTRUMDATA,out var ptr,out _)!=FMOD.RESULT.OK||ptr==IntPtr.Zero)return false;
        var f=Marshal.PtrToStructure<FMOD.DSP_PARAMETER_FFT>(ptr);
        if(f.length<window/2||f.numchannels is <1 or >32)return false;
        var bands=new double[EventSpectrum.Count];double power=0;
        for(int ch=0;ch<f.numchannels;ch++)
        {
            f.getSpectrum(ch,ref t.FftBuffer);
            for(int i=1;i<window/2;i++)
            {
                double hz=(double)i*t.SampleRate/window;
                if(hz>20000)break;
                double x=t.FftBuffer[i];if(!double.IsFinite(x)||x<0)return false;
                double p=x*x;bands[EventSpectrum.Band(hz)]+=p;power+=p;
            }
        }
        if(power<=1e-14)return false;
        // Round modestly to keep event packets bounded; renormalization error
        // is tiny compared with spectral estimates and has no amplitude gain.
        for(int i=0;i<bands.Length;i++)bands[i]=Math.Round(bands[i]/power,7);
        if(!EventSpectrum.Valid(bands))return false;spectrum=bands;return true;
    }

    private void Finish(Tracked t)
    {
        if(!t.Published) UnobservedStarts++;
        if(meter && !t.PublishedSpectrum) VoicesWithoutSpectrum++;
        t.Voice.Dispose();
        if(t.HasFft)
        {
            if(t.Group.hasHandle())t.Group.removeDSP(t.Fft);
            t.Fft.release();
        }
        if (t.RestoreMeter && t.Handle.isValid() && t.Meter.hasHandle())
            t.Meter.setMeteringEnabled(t.PriorInput, t.PriorOutput);
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        foreach (var t in active.Values) Finish(t);
        active.Clear();
        // Call on shutdown, never mixer callback. Capture stays unaffected.
        publisher.DisposeAsync().AsTask().GetAwaiter().GetResult();
    }
}
