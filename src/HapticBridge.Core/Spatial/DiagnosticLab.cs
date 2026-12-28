using System.Diagnostics;
using System.Runtime.InteropServices;

namespace HapticBridge.Core.Spatial;

public static class DiagnosticLab
{
    // Bounded offline importer; mono duplicates into both channels, stereo
    // remains independent. No codec execution, arbitrary chunks or bank decoding.
    public static short[] Wave(string path,int maxSeconds=30)
    {
        if(maxSeconds is <1 or >30)throw new ArgumentOutOfRangeException(nameof(maxSeconds));
        using var file=Files.OpenScopedRead(Path.GetDirectoryName(Path.GetFullPath(path))!,path);
        return Wave(file,maxSeconds);
    }
    public static short[] Wave(Stream file,int maxSeconds=30)
    {
        if(maxSeconds is <1 or >30 || !file.CanRead || !file.CanSeek)throw new ArgumentException("Expected bounded seekable WAV stream.");
        file.Position=0;
        using var reader=new BinaryReader(file,System.Text.Encoding.UTF8,leaveOpen:true);
        if(file.Length<12 || reader.ReadUInt32()!=0x46464952)throw new InvalidDataException("Expected RIFF WAV.");
        long end=8L+reader.ReadUInt32();
        if(end>file.Length || end<12 || reader.ReadUInt32()!=0x45564157)throw new InvalidDataException("Invalid WAV container.");
        int format=0,channels=0,rate=0,bits=0,align=0;
        int chunks=0;
        while(file.Position+8<=end)
        {
            if(++chunks>256 || file.Position>1048576)throw new InvalidDataException("Excessive WAV metadata chunks.");
            uint tag=reader.ReadUInt32();long size=reader.ReadUInt32(),start=file.Position;
            if(start+size>end)throw new InvalidDataException("Truncated WAV chunk.");
            if(tag==0x20746d66 && size>=16)
            {
                format=reader.ReadUInt16();channels=reader.ReadUInt16();rate=reader.ReadInt32();
                int byteRate=reader.ReadInt32();align=reader.ReadUInt16();bits=reader.ReadUInt16();
                if(channels is not (1 or 2) || rate is <8000 or >96000 ||
                    !(format==1 && bits is 16 or 24 or 32 || format==3 && bits==32) ||
                    align!=channels*(bits/8) || byteRate!=rate*align)
                    throw new InvalidDataException("Use mono/stereo PCM16/24/32 or float32 WAV at 8–96 kHz.");
            }
            if(tag==0x61746164 && align>0)
            {
                if(size%align!=0 || size<align)throw new InvalidDataException("Incomplete WAV frames.");
                long totalFrames=size/align;
                if(maxSeconds==30 && totalFrames>rate*30L)throw new InvalidDataException("Use a clip under 30 seconds.");
                int frames=(int)Math.Min(totalFrames,rate*(long)maxSeconds);
                byte[] data=reader.ReadBytes(checked(frames*align));
                if(data.Length!=frames*align)throw new InvalidDataException("Truncated WAV samples.");
                var pcm=new short[frames*2];
                int width=bits/8;
                for(int f=0;f<frames;f++)
                for(int ch=0;ch<2;ch++)
                {
                    int i=f*align+Math.Min(ch,channels-1)*width;
                    var bytes=data.AsSpan(i,width);
                    double value=format==3?BitConverter.Int32BitsToSingle(System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(bytes)):
                        bits==16?System.Buffers.Binary.BinaryPrimitives.ReadInt16LittleEndian(bytes)/32768d:
                        bits==24?((data[i]<<8|data[i+1]<<16|data[i+2]<<24)>>8)/8388608d:
                        System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(bytes)/2147483648d;
                    if(!double.IsFinite(value))throw new InvalidDataException("Nonfinite WAV sample.");
                    pcm[f*2+ch]=Quantize(value);
                }
                if(rate==48000)return pcm;
                return Resample(pcm,rate);
            }
            file.Position=start+size+(size&1);
        }
        throw new InvalidDataException("Missing supported WAV format or PCM data.");
    }
    private static short Quantize(double value)=>(short)Math.Clamp(Math.Round(value*32768),short.MinValue,short.MaxValue);
    private static short[] Resample(short[] source,int rate)
    {
        int count=source.Length/2, outCount=checked((int)((long)count*48000/rate));
        if(outCount<240)throw new InvalidDataException("Clip is too short.");
        var output=new short[outCount*2];
        // Precomputed 128-phase, 16-tap Hann-windowed sinc. Apply a
        // proportionate low-pass when downsampling to avoid aliasing.
        const int phases=128,taps=16;
        double[,] kernel=new double[phases,taps];
        double cutoff=Math.Min(1,48000d/rate)*.94;
        for(int phase=0;phase<phases;phase++)
        {
            double sum=0;
            for(int tap=0;tap<taps;tap++)
            {
                double x=tap-7-phase/(double)phases;
                double sinc=Math.Abs(x)<1e-10?cutoff:Math.Sin(Math.PI*x*cutoff)/(Math.PI*x);
                kernel[phase,tap]=sinc*(.5+.5*Math.Cos(Math.PI*x/8));sum+=kernel[phase,tap];
            }
            for(int tap=0;tap<taps;tap++)kernel[phase,tap]/=sum;
        }
        for(int frame=0;frame<outCount;frame++)
        {
            long position=(long)frame*rate;int center=(int)(position/48000),phase=(int)((position%48000)*phases/48000);
            double l=0,r=0;
            for(int tap=0;tap<taps;tap++)
            {
                int index=Math.Clamp(center+tap-7,0,count-1)*2;
                l+=source[index]*kernel[phase,tap];r+=source[index+1]*kernel[phase,tap];
            }
            output[frame*2]=(short)Math.Clamp(Math.Round(l),short.MinValue,short.MaxValue);
            output[frame*2+1]=(short)Math.Clamp(Math.Round(r),short.MinValue,short.MaxValue);
        }
        return output;
    }
    public static short[] Motion(double hz, bool two, bool fullSweep = false)
    {
        if (hz != 0 && hz is not (>= 20 and <= 20000)) throw new ArgumentOutOfRangeException(nameof(hz));
        var data = new short[48000 * 6];
        double phase = 0;
        for (int i = 0; i < data.Length; i += 2)
        {
            double t = i / (double)data.Length;
            double sourceHz = hz == 0 ? (fullSweep ? 20 * Math.Pow(1000, t) : 45 + 160 * t) : hz;
            phase = (phase + Math.Tau * sourceHz / 48000) % Math.Tau;
            double sample = Math.Sin(phase) * 12000 * (.25 + .75 * t);
            data[i] = (short)(sample * (1 - t));
            data[i + 1] = (short)(sample * t + (two ? 7500 * Math.Sin(Math.Tau * 310 * i / 96000) : 0));
        }
        return data;
    }
    // A deliberately short, bounded synthetic diagnostic signal; this is
    // digital PCM evidence, not a measurement of an actuator's frequency response.
    // 120 ms pulse with 15 ms ramps and 180 ms of trailing silence.
    public static short[] CalibrationPulse(double hz, double strength, double pan)
    {
        if (!double.IsFinite(hz) || hz is < 20 or > 20000)
            throw new ArgumentOutOfRangeException(nameof(hz));
        if (!double.IsFinite(strength) || strength is < 0 or > .5)
            throw new ArgumentOutOfRangeException(nameof(strength));
        if (!double.IsFinite(pan) || pan is < -1 or > 1)
            throw new ArgumentOutOfRangeException(nameof(pan));
        const int rate = 48000, pulseFrames = 5760, rampFrames = 720;
        var output = new short[rate * 3 / 10 * 2];
        for (int frame = 0; frame < pulseFrames; frame++)
        {
            double ramp = Math.Min(1, Math.Min(frame, pulseFrames - 1 - frame) / (double)rampFrames);
            double envelope = .5 - .5 * Math.Cos(Math.PI * ramp);
            double sample = Math.Sin(Math.Tau * hz * frame / rate) * envelope * 16000 * strength;
            output[frame * 2] = (short)Math.Round(sample * (1 - Math.Max(0, pan)));
            output[frame * 2 + 1] = (short)Math.Round(sample * (1 + Math.Min(0, pan)));
        }
        return output;
    }

    public static (int Left, int Right) Peaks(ReadOnlySpan<short> samples)
    {
        int l = 0, r = 0;
        for (int i = 0; i + 1 < samples.Length; i += 2)
        {
            l = Math.Max(l, Math.Abs((int)samples[i]));
            r = Math.Max(r, Math.Abs((int)samples[i + 1]));
        }
        return (l, r);
    }

    public static (short[] Output, string Summary) Render(SpatialProfile profile, short[] source,
        double? cuePan = null, CancellationToken stop = default)
    {
        if (source.Length < 480 || source.Length % 2 != 0 || cuePan is double pan && !(pan >= -1 && pan <= 1))
            throw new InvalidDataException("Expected complete stereo frames and a valid cue projection.");
        var engine = new SpatialEngine(profile);
        short[] output = new short[source.Length];
        int left = 0, right = 0, limits = 0;
        double confidence = 0;
        var watch = Stopwatch.StartNew();
        int blocks = (source.Length + 479) / 480;
        Span<short> padded = stackalloc short[480], rendered = stackalloc short[480];
        for (int i = 0; i < blocks; i++)
        {
            int count = Math.Min(480, source.Length - i * 480);
            var block = output.AsSpan(i * 480, count);
            stop.ThrowIfCancellationRequested();
            Emitter[] events = cuePan.HasValue && i % 100 == 0
                ? [new("cue", i + 1, Phase.Start, i * 5, Sound.Impact, cuePan, 1, .45, "Lab")] : [];
            if (count == 480)
                confidence += engine.Render(source.AsSpan(i * 480, count), block, events, i * 5).Confidence;
            else
            {
                padded.Clear();
                source.AsSpan(i * 480, count).CopyTo(padded);
                confidence += engine.Render(padded, rendered, events, i * 5).Confidence;
                rendered[..count].CopyTo(block);
            }
            for (int j = 0; j < count; j += 2)
            {
                int a = Math.Abs((int)block[j]), b = Math.Abs((int)block[j + 1]);
                left = Math.Max(left, a); right = Math.Max(right, b);
                if (Math.Max(a, b) > 0 && Math.Max(a, b) >= (int)(16000 * profile.Strength)) limits++;
            }
        }
        return (output, $"v{profile.Version} · L {left} R {right} · {limits} limited frames · confidence {confidence / blocks:F2} · {watch.Elapsed.TotalMicroseconds / blocks:F1} µs/block");
    }
}
