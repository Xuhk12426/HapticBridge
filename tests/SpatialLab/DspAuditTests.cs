using System.Diagnostics;
using HapticBridge.Core.Spatial;

// Fixed seed independent from the profile optimizer. This is a digital
// audit, not a labeled natural-audio or actuator qualification dataset.
internal static class DspAuditTests
{
    public static void Run()
    {
        const int Blocks=12000; // 60 seconds of continuous audio, per renderer.
        var random=new Random(196103);
        var input=new short[480]; var output=new short[480];
        var scenarios=new (double Hz,double Pan,double Phase,double Amp,int Noise)[120];
        for(int i=0;i<scenarios.Length;i++)
            scenarios[i]=(25*Math.Pow(18000d/25,random.NextDouble()),random.NextDouble()*2-1,
                random.NextDouble()*Math.Tau,.03+random.NextDouble()*.75,random.Next(0,1200));
        foreach(var (name,profile) in FullSpectrumAudit.Profiles())
        {
            var engine=new SpatialEngine(profile);
            var timings=new long[Blocks];
            var noiseRandom=new Random(718);
            double panError=0, inputEnergy=0, outputEnergy=0, silenceEnergy=0;
            long clip=0, measured=0;
            for(int b=0;b<200;b++)engine.Render(input,output);
            using var process=Process.GetCurrentProcess();
            var cpuStart=process.TotalProcessorTime;long workingBefore=process.WorkingSet64;
            long alloc=GC.GetAllocatedBytesForCurrentThread();
            for(int b=0;b<Blocks;b++)
            {
                var (hz,pan,phase,amp,noise)=scenarios[b/100];
                int segment=b%100;
                // Alternating single coherent sources, independent overlapping
                // tones, variable phase and quiet releases. Measure pan only
                // for the coherent subset; no ground truth 3D for mixtures.
                bool coherent=b/100%3==0, quiet=segment>=80;
                for(int i=0;i<240;i++)
                {
                    double t=(b*240+i)/48000d;
                    double envelope=quiet?0:Math.Min(1,(segment*240+i)/1000d);
                    double a=amp*32767*Math.Sin(Math.Tau*hz*t)*envelope;
                    double c=coherent?a:amp*32767*.8*Math.Sin(Math.Tau*hz*1.37*t+phase)*envelope;
                    input[2*i]=(short)Math.Clamp(a*Math.Sqrt((1-pan)/2)+(quiet?0:noiseRandom.Next(-noise,noise+1)),short.MinValue,short.MaxValue);
                    input[2*i+1]=(short)Math.Clamp(c*Math.Sqrt((1+pan)/2)+(quiet?0:noiseRandom.Next(-noise,noise+1)),short.MinValue,short.MaxValue);
                }
                long start=Stopwatch.GetTimestamp();
                engine.Render(input,output);
                timings[b]=Stopwatch.GetTimestamp()-start;
                double l=0,r=0;
                for(int i=0;i<480;i+=2)
                {
                    double x=output[i],y=output[i+1]; l+=x*x;r+=y*y;
                    inputEnergy+=(double)input[i]*input[i]+(double)input[i+1]*input[i+1];
                    if(Math.Abs(x)>5600 || Math.Abs(y)>5600)throw new Exception("Digital strength bound exceeded");
                    if(Math.Abs(x)==5600 || Math.Abs(y)==5600)clip++;
                }
                outputEnergy+=l+r;
                if(segment>=95)silenceEnergy+=l+r;
                if(coherent && segment>=20 && segment<70 && hz<500 && l+r>1e5)
                {panError+=Math.Abs((r-l)/(r+l)-pan);measured++;}
            }
            long bytes=GC.GetAllocatedBytesForCurrentThread()-alloc;
            process.Refresh();double cpuMs=(process.TotalProcessorTime-cpuStart).TotalMilliseconds;long workingAfter=process.WorkingSet64;
            Array.Sort(timings);
            double Us(long ticks)=>ticks*1e6/Stopwatch.Frequency;
            Console.WriteLine($"{name}: 60s simulated; digital pan MAE {panError/Math.Max(1,measured):F3} ({measured} coherent active blocks), RMS output/input {Math.Sqrt(outputEnergy/inputEnergy):F4}, late-silence RMS {Math.Sqrt(silenceEnergy/(120*5*480)):F2}, limiter frames {clip}, us p50/p95/p99/max {Us(timings[Blocks/2]):F2}/{Us(timings[Blocks*95/100]):F2}/{Us(timings[Blocks*99/100]):F2}/{Us(timings[^1]):F2}, hot-loop allocated {bytes}; process CPU ms (includes fixture and measurement) {cpuMs:F1}; working-set MiB {workingBefore/1048576d:F1}->{workingAfter/1048576d:F1}");
            if(bytes>1024)throw new Exception("Unexpected steady state allocation");
            if(name=="fine"&&(measured<500||panError/Math.Max(1,measured)>.07))
                throw new Exception("Coherent power-pan projection accuracy or active coverage regressed");
        }
    }
}
