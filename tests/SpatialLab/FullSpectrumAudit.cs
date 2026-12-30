using System.Diagnostics;
using System.Globalization;
using HapticBridge.Core.Spatial;

// Evaluation inputs are deliberately not filter center frequencies. All
// metrics concern digital PCM, not actuator displacement or perception.
internal static class FullSpectrumAudit
{
    private const int Hop=240, Samples=480, Rate=48000;
    private static readonly double[] Frequencies=[20,47,77,110,193,265,475,730,970,1560,1950,2800,3900,6200,7800,11200,15800,17800,20000,21800];
    private record Result(double L,double R,int Peak,double Late,double Carrier,double OnsetMs,int Limit);
    private static double Sin(double hz,int n)=>Math.Sin(Math.Tau*hz*n/Rate);
    private static short S(double x)=>(short)Math.Clamp(Math.Round(x*32767),short.MinValue,short.MaxValue);

    private static Result Render(SpatialProfile profile,Func<int,(double L,double R)> generate,int blocks=240,
        int start=10,int end=180,int lateStart=210)
    {
        var engine=new SpatialEngine(profile);
        var input=new short[Samples];var output=new short[Samples];
        double l=0,r=0,late=0,carrier=0;int peak=0,norm=0,lateNorm=0,limit=0,active=-1;
        // Spectrum estimate by fixed 5 Hz bins on the active window. This
        // measures the actual PCM, rather than reading configured carrier IDs.
        var previous=new double[41];var prior=new double[41];
        var coefficients=Enumerable.Range(0,41).Select(k=>2*Math.Cos(Math.Tau*(25+5*k)/Rate)).ToArray();
        for(int b=0;b<blocks;b++)
        {
            for(int i=0;i<Hop;i++){var x=generate(b*Hop+i);input[2*i]=S(x.L);input[2*i+1]=S(x.R);}
            engine.Render(input,output);
            for(int i=0;i<Hop;i++)
            {
                double a=output[2*i],c=output[2*i+1];
                peak=Math.Max(peak,(int)Math.Max(Math.Abs(a),Math.Abs(c)));
                if(Math.Max(Math.Abs(a),Math.Abs(c))>=16000*profile.Strength)limit++;
                if(active<0&&Math.Max(Math.Abs(a),Math.Abs(c))>=20)active=b*Hop+i;
                if(b>=start&&b<end)
                {
                    l+=a*a;r+=c*c;norm++;
                    for(int k=0;k<previous.Length;k++)
                    {
                        double next=a+c+coefficients[k]*previous[k]-prior[k];
                        prior[k]=previous[k];previous[k]=next;
                    }
                }
                if(b>=lateStart){late+=a*a+c*c;lateNorm+=2;}
            }
        }
        int best=0;double power=0;
        for(int k=0;k<previous.Length;k++){double p=previous[k]*previous[k]+prior[k]*prior[k]-coefficients[k]*previous[k]*prior[k];if(p>power){power=p;best=k;}}
        if(power>0)carrier=25+best*5;
        return new(Math.Sqrt(l/Math.Max(1,norm)),Math.Sqrt(r/Math.Max(1,norm)),peak,
            Math.Sqrt(late/Math.Max(1,lateNorm)),carrier,active<0?-1:active*1000d/Rate,limit);
    }
    private static double Window(int n,bool pulsed)
    {
        if(n>=21600)return 0;
        if(!pulsed)return Math.Min(1,n/960d);
        int p=n%4800;
        return p>=1920?0:Math.Min(1,Math.Min(p/120d,(1920-p)/240d));
    }
    internal static IEnumerable<(string,SpatialProfile)> Profiles()
    {
        yield return ("v1",SpatialProfile.Default);
        yield return ("coarse",SpatialProfile.Universal with{Graph=ProgramGraph.Universal with{FineSteering=false}});
        yield return ("fine-legacy",SpatialProfile.Universal with{Graph=ProgramGraph.Universal with{HighDetail=false}});
        yield return ("fine",SpatialProfile.Universal);
        // Explicit, manually authored high-band impact routing. NOT Qwen.
        var p=SpatialProfile.Universal;
        yield return ("manual",p with{Voices=[..p.Voices,new(Texture.Impact,.10,1,175),new(Texture.Impact,.08,1,210)],
            Graph=p.Graph! with{Routes=[..p.Graph.Routes,new(SourceBand.Presence,Sound.Impact,2,.5,1,12,Threshold:.03),
                new(SourceBand.Air,Sound.Impact,3,.5,1,12,Threshold:.03)]}});
    }
    public static void Run()
    {
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        Console.WriteLine("kind,renderer,hz,amplitude,side,left_rms,right_rms,peak,late_rms,dominant_hz,onset_ms,ceiling_frames");
        foreach(var (name,profile) in Profiles())
        {
            foreach(double hz in Frequencies)
                foreach(bool pulse in new[]{false,true})
                    foreach(double amp in new[]{.035,.12,.32})
                    {
                        var score=Render(profile,n=>(0,amp*Window(n,pulse)*Sin(hz,n)),blocks:120,start:0,end:90,lateStart:110);
                        Row(pulse?"pulse":"ramp",name,hz,amp,"right",score);
                    }
            // Center and opposite direction, moving sources, quiet and clipping
            // use separate generated signals; harmonic bed is not labeled speech.
            foreach(double hz in new[]{730d,3900,11200,20000})
            {
                Row("pulse",name,hz,.32,"center",Render(profile,n=>{double x=.32*Window(n,true)*Sin(hz,n);return(x,x);},120,0,90,110));
                Row("pulse",name,hz,.32,"left",Render(profile,n=>(.32*Window(n,true)*Sin(hz,n),0),120,0,90,110));
            }
        }
    }
    // Controlled mixtures: labels describe the constructed signal roles,
    // not a claim that sine waves are natural speech, music or explosions.
    internal static void Mixtures()
    {
        CultureInfo.CurrentCulture=CultureInfo.InvariantCulture;
        Console.WriteLine("renderer,fixture,role,left_rms,right_rms,peak,late_rms,carrier,onset_ms,ceiling_frames");
        double Active(int n)=>n<43200?1:0;
        double Bed(int n)=>Active(n)*(.07+.05*Math.Pow(Sin(4.3,n),2))*(Sin(132,n)+.45*Sin(264,n)+.25*Sin(1056,n));
        double Pitched(int n)=>Active(n)*(.085*Sin(246,n)+.045*Sin(372,n)+.035*Sin(744,n));
        double Engine(int n)=>Active(n)*(.16*Sin(93,n)+.07*Sin(186,n)+.035*Sin(558,n))*(.8+.2*Sin(2,n));
        double Hit(int n)
        {
            int p=n-12000;
            if(p<0||p>=1440)return 0;
            double e=Math.Min(1,p/80d)*Math.Exp(-p/500d);
            return .38*e*(.4*Sin(83,n)+.35*Sin(3800,n)+.25*Sin(12900,n));
        }
        double Step(int n)
        {
            if(n>=43200)return 0;int p=n%8000;if(p>=1500)return 0;
            return .23*Math.Min(1,p/80d)*Math.Exp(-p/500d)*(.65*Sin(105,n)+.35*Sin(1800,n));
        }
        double Ui(int n)=>n>=14000&&n<16000?.2*Sin(2300,n):0;
        static double Noise(int n,int seed)
        {
            uint x=unchecked((uint)(n+seed)*2654435761u);x^=x>>16;x*=2246822519u;x^=x>>13;
            return ((x&65535)/32768d-1)*.075;
        }
        foreach(var (name,profile) in Profiles())
        {
            void Measure(string fixture,string role,Func<int,(double,double)> generator)
            {
                var r=Render(profile,generator,240,0,180,220);
                Console.WriteLine(FormattableString.Invariant($"{name},{fixture},{role},{r.L:F3},{r.R:F3},{r.Peak},{r.Late:F3},{r.Carrier},{r.OnsetMs:F3},{r.Limit}"));
            }
            Measure("voice-like-centred","unwanted-proxy",n=>(Bed(n),Bed(n)));
            Measure("pitched-directional-bed","unwanted-proxy",n=>(Pitched(n),0));
            Measure("engine-centred","relevant",n=>(Engine(n),Engine(n)));
            Measure("repeated-footstep","relevant",n=>(0,Step(n)));
            Measure("broadband-impact","relevant",n=>(0,Hit(n)));
            Measure("UI-tone","unwanted-proxy",n=>(Ui(n),Ui(n)));
            Measure("diffuse-noise","ambient",n=>(Active(n)*Noise(n,947),Active(n)*Noise(n,3797)));
            Measure("silence","quiet",n=>(0,0));
            Measure("bed-plus-engine","mixture-base",n=>(Bed(n)+Pitched(n)+Engine(n),Bed(n)+Engine(n)));
            Measure("bed-plus-engine-impact","mixture",n=>(Bed(n)+Pitched(n)+Engine(n),Bed(n)+Engine(n)+Hit(n)));
            Measure("left-engine-right-impact","mixture",n=>(Engine(n),Hit(n)));
            // Same spectral content with a moving stereo power pan.
            Measure("moving-bright-pulses","relevant",n=>{
                double pan=2*Math.Clamp(n/43200d,0,1)-1;
                double x=.32*Window(n,true)*Sin(8500,n);
                return(x*Math.Sqrt((1-pan)/2),x*Math.Sqrt((1+pan)/2));
            });
        }
    }

    // Export only original diagnostic PCM for the existing mobile provider
    // host harness. Do not export protected recordings or native game audio.
    internal static void Export(string directory)
    {
        Directory.CreateDirectory(directory);
        foreach(var (name,hz) in new[]{("bass-left",85d),("presence-right",3200d),("air-right",14200d)})
        {
            var profile=SpatialProfile.Universal;var engine=new SpatialEngine(profile);
            using var writer=new BinaryWriter(File.Create(Path.Combine(directory,name+".pcm")));
            using var original=new BinaryWriter(File.Create(Path.Combine(directory,name+".input.pcm")));
            var input=new short[480];var output=new short[480];
            for(int b=0;b<240;b++)
            {
                for(int i=0;i<240;i++)
                {
                    int n=b*240+i;short x=S(.38*Window(n,true)*Sin(hz,n));
                    input[i*2]=name=="bass-left"?x:(short)0;input[i*2+1]=name=="bass-left"?(short)0:x;
                }
                engine.Render(input,output);
                foreach(short sample in input)original.Write(sample);
                foreach(short sample in output)writer.Write(sample);
            }
        }
    }
    // Focused regression, independent from the route carrier centers. The
    // full report includes quiet or suppressed signals rather than requiring
    // every possible input to vibrate.
    public static void Verify()
    {
        var p=SpatialProfile.Universal;
        var prior=p with{Graph=p.Graph! with{HighDetail=false}};
        void Check(bool ok,string reason){if(!ok)throw new Exception("FullSpectrum: "+reason);}
        foreach(double hz in new[]{4100d,6900,10300,15700,19800})
        {
            var a=Render(p,n=>(0,.32*Window(n,true)*Sin(hz,n)),120,0,90,110);
            var b=Render(prior,n=>(0,.32*Window(n,true)*Sin(hz,n)),120,0,90,110);
            var weak=Render(p,n=>(0,.12*Window(n,true)*Sin(hz,n)),120,0,90,110);
            var mirror=Render(p,n=>(.32*Window(n,true)*Sin(hz,n),0),120,0,90,110);
            Check(a.R>Math.Max(10,b.R+8)&&a.L<1,"retained directional high-band detail "+hz);
            Check(weak.R<a.R&&weak.R>=0,"non-amplifying monotonic response "+hz);
            Check(Math.Abs(mirror.L-a.R)<1&&mirror.R<1,"mirror output "+hz);
            Check(a.Peak<=5600&&a.Late<1,"ceiling / release "+hz);
        }
        // Same onset, different duration. Measure the body well after the
        // short burst has ended. A louder click or a timed hold fails this.
        // Use off-grid carriers, non-hop-aligned edges and nonzero phase.
        foreach(double hz in new[]{5273d,12839,17123})
        {
            double Burst(int n,int length)
            {
                int t=n-317;
                return t<0||t>=length?0:.34*Math.Min(1,Math.Min(t/90d,(length-t)/90d))*Sin(hz,n+17);
            }
            Result Body(int length,SpatialProfile profile)=>Render(profile,n=>(0,Burst(n,length)),32,6,8,24);
            var brief=Body(455,p);
            var longPulse=Body(1720,p);
            var half=Body(1720,p with{Strength=p.Strength*.5});
            var steady=Body(9000,p);
            Check(longPulse.R>brief.R*5&&longPulse.R>longPulse.Peak*.3,"pulse duration "+hz);
            Check(longPulse.L==0&&longPulse.Late<1&&steady.Late<2,"side, release and steady veto "+hz);
            Check(Math.Abs(half.R-longPulse.R*.5)<1,"linear strength "+hz);
            Check(Body(1720,p with{Strength=0}).Peak==0,"zero strength "+hz);
            var swap=Body(1720,p with{Graph=p.Graph! with{Device=Projection.Swap}});
            Check(swap.R==0&&Math.Abs(swap.L-longPulse.R)<1,"swapped high detail "+hz);
            Console.WriteLine(FormattableString.Invariant($"Pulse {hz} Hz, 30-40 ms RMS short {brief.R:F1}, long {longPulse.R:F1}, carrier {longPulse.Carrier} Hz, sustained late {steady.Late:F2}"));
        }
        var anti=Render(p,n=>{double x=.32*Window(n,true)*Sin(11000,n);return(x,-x);},120,0,90,110);
        Check(anti.L<2&&anti.R<2,"unresolved antiphase is not directional");
        var center=Render(p,n=>{double x=.32*Window(n,true)*Sin(11000,n);return(x,x);},120,0,90,110);
        Check(center.L>10&&Math.Abs(center.L-center.R)<.1,"centered transient is retained, not treated as dialogue");
        // Continued compatibility with existing custom routes and legacy
        // profile documents which don't explicitly include HighDetail.
        var edited=p with{Graph=p.Graph! with{Routes=[..p.Graph.Routes,new(SourceBand.Air,Sound.Impact,1,.3,2,18)]}};
        Console.WriteLine(Validation.Check(edited,p));
        var manual=Profiles().Single(x=>x.Item1=="manual").Item2;
        Console.WriteLine("Manually authored profile: "+Validation.Check(manual,p));
        var legacyJson=System.Text.Json.JsonSerializer.Serialize(prior,SpatialProfile.Options).Replace(",\"HighDetail\":false","");
        Check(!SpatialProfile.Parse(legacyJson).Graph!.HighDetail,"old profile retains prior semantics");
        Console.WriteLine("PASS full-spectrum: high pulses, mirror, intensity ordering, antiphase, centered, legacy JSON, explicit routes");
        ExpiredDetailHistory();
    }
    // Two actual V2 streams have identical clocks and an identical late cue.
    // A completely decayed earlier bright cue must not change the second
    // cue by leaving a different paused detail-carrier phase behind.
    private static void ExpiredDetailHistory()
    {
        foreach(double hz in new[]{1300d,3400,6200,9000,14500,19000})
        foreach(double previous in new[]{hz,820d,3600d})
        {
            var a=new SpatialEngine(SpatialProfile.Universal);var b=new SpatialEngine(SpatialProfile.Universal);
            short[] input=new short[480],zero=new short[480],x=new short[480],y=new short[480];
            double powerA=0,powerB=0;int difference=0,peakA=0,peakB=0;
            for(int block=0;block<550;block++)
            {
                for(int i=0;i<240;i++)
                {
                    int n=block*240+i;int start=block<12?0:120000;
                    int t=n-start;double envelope=t<0||t>=2400?0:Math.Min(1,t/64d)*Math.Exp(-t/600d);
                    input[2*i]=0;input[2*i+1]=S((block<12?.28:.24)*envelope*Sin(block<12?previous:hz,n));
                }
                a.Render(input,x);b.Render(block<12?zero:input,y);
                if(block>=450&&block<500&&x.Any(v=>Math.Abs((int)v)>1))throw new Exception("FullSpectrum: prior cue did not expire");
                if(block<500)continue;
                for(int i=0;i<480;i++)
                {
                    difference=Math.Max(difference,Math.Abs(x[i]-y[i]));
                    peakA=Math.Max(peakA,Math.Abs((int)x[i]));peakB=Math.Max(peakB,Math.Abs((int)y[i]));
                    powerA+=(double)x[i]*x[i];powerB+=(double)y[i]*y[i];
                }
            }
            double ratio=Math.Sqrt(powerA/Math.Max(1,powerB));
            if(peakA==0||peakB==0||difference>1||Math.Abs(ratio-1)>.001)
                throw new Exception(FormattableString.Invariant($"FullSpectrum: expired detail cue changed later {hz} Hz, prior {previous} Hz, RMS ratio {ratio:F6}, peak {peakA}/{peakB}, PCM difference {difference}"));
        }
        Console.WriteLine("PASS full-spectrum detail clock: 18 expired-cue histories, identical later active output and quiet tail");
    }
    private static void Row(string kind,string name,double hz,double amp,string side,Result r)
        =>Console.WriteLine(FormattableString.Invariant($"{kind},{name},{hz},{amp},{side},{r.L:F3},{r.R:F3},{r.Peak},{r.Late:F3},{r.Carrier},{r.OnsetMs:F3},{r.Limit}"));
}
