namespace HapticBridge.Core.Spatial;

// Held-out deterministic signal/event cases. This validates declared software
// behavior, not real-world recognition accuracy or physical tactile perception.
public static class RegressionCorpus
{
    public readonly record struct Score(double Left, double Right, int Peak, double Final,
        double EarlyL, double EarlyR, double LateL, double LateR);
    private static Score Measure(SpatialProfile profile, double leftHz, double rightHz, bool moving = false, bool metadata = false, int amplitudeL = 11000, int amplitudeR = 11000, double phaseR = 0, int noise = 0, int activeBlocks = 24)
    {
        var engine = new SpatialEngine(profile);
        var input = new short[480];
        var output = new short[480];
        double l = 0, r = 0, end = 0, earlyL=0, earlyR=0, lateL=0, lateR=0;
        int peak = 0;
        var random = new Random(439);
        for (int block = 0; block < 100; block++)
        {
            double pan = moving ? (block < 12 ? -1 : 1) : 1;
            for (int i = 0; i < 240; i++)
            {
                double t = (block * 240 + i) / 48000d;
                double lSignal = leftHz == 0 || moving && pan > 0 ? 0 : amplitudeL * Math.Sin(Math.Tau * leftHz * t);
                double rSignal = rightHz == 0 || moving && pan < 0 ? 0 : amplitudeR * Math.Sin(Math.Tau * rightHz * t + phaseR);
                input[i * 2] = block >= activeBlocks || metadata ? (short)0 :
                    (short)Math.Clamp(lSignal + (noise > 0 ? random.Next(-noise, noise+1) : 0), short.MinValue, short.MaxValue);
                input[i * 2 + 1] = block >= activeBlocks || metadata ? (short)0 :
                    (short)Math.Clamp(rSignal + (noise > 0 ? random.Next(-noise, noise+1) : 0), short.MinValue, short.MaxValue);
            }
            Emitter[] events = metadata && block < 24 ?
                [new("cue", 1, block == 0 ? Phase.Start : Phase.Update, block * 5, Sound.Impact, pan, 1, .4, "fixture")] : [];
            engine.Render(input, output, events, block * 5);
            for (int i = 0; i < 480; i += 2)
            {
                if (block < activeBlocks) { l += Math.Abs((int)output[i]); r += Math.Abs((int)output[i + 1]); }
                if (block is >=4 and <12) {earlyL+=Math.Abs((int)output[i]);earlyR+=Math.Abs((int)output[i+1]);}
                if (block is >=16 and <24) {lateL+=Math.Abs((int)output[i]);lateR+=Math.Abs((int)output[i+1]);}
                if (block >= 95) end += Math.Abs((int)output[i]) + Math.Abs((int)output[i + 1]);
                peak = Math.Max(peak, Math.Max(Math.Abs((int)output[i]), Math.Abs((int)output[i + 1])));
            }
        }
        return new(l, r, peak, end, earlyL, earlyR, lateL, lateR);
    }

    public static string Check(SpatialProfile candidate, SpatialProfile baseline)
    {
        var current = candidate with { Strength = .35 };
        var old = baseline with { Strength = .35 };
        var cases = new[] {
            ("left 65Hz", 65d, 0d, false, false, -1),
            ("right 117Hz", 0d, 117d, false, false, 1),
            ("left 230Hz", 230d, 0d, false, false, -1),
            ("right 410Hz", 0d, 410d, false, false, 1),
            ("overlap 65/117Hz", 65d, 117d, false, false, 0),
            ("moving acoustic", 90d, 90d, true, false, 0),
            ("moving cue", 0d, 0d, true, true, 0),
            ("overlap 35/145Hz", 35d, 145d, false, false, 0),
            ("overlap 90/310Hz", 90d, 310d, false, false, 0),
            ("right 24Hz", 0d, 24d, false, false, 1),
            ("left 900Hz", 900d, 0d, false, false, -1)
        };
        foreach (var (name, left, right, moving, metadata, direction) in cases)
        {
            var b = Measure(old, left, right, moving, metadata);
            var a = Measure(current, left, right, moving, metadata);
            if (a.Peak > 5600) throw new InvalidDataException("Clipping in " + name);
            // Protect previously meaningful outputs. Quiet baselines never force
            // a candidate to create vibrations in an ambiguous signal.
            double oldTotal = b.Left + b.Right, newTotal = a.Left + a.Right;
            if (oldTotal > 120000 && newTotal < oldTotal * .55)
                throw new InvalidDataException("Lost previously working effect: " + name);
            if (direction != 0 && oldTotal > 120000)
            {
                double wanted = direction < 0 ? a.Left : a.Right, unwanted = direction < 0 ? a.Right : a.Left;
                double previousWanted = direction < 0 ? b.Left : b.Right, previousUnwanted = direction < 0 ? b.Right : b.Left;
                if (previousUnwanted < previousWanted * .35 && unwanted > wanted * .55)
                    throw new InvalidDataException("Directional leakage in " + name);
            }
            // Total energy alone can hide a lost source or a movement lag.
            // When the old profile had independently meaningful output in
            // both channels, require each channel to survive.
            if (!moving && direction == 0 && b.Left > 120000 && b.Right > 120000 &&
                (a.Left < b.Left * .45 || a.Right < b.Right * .45))
                throw new InvalidDataException("Lost an independent overlapping effect: " + name);
            if (moving)
            {
                PreserveDirection(b.EarlyL,b.EarlyR,a.EarlyL,a.EarlyR,name+" first segment");
                PreserveDirection(b.LateR,b.LateL,a.LateR,a.LateL,name+" second segment");
            }
            if (a.Final > Math.Max(1500, b.Final * 1.5 + 250))
                throw new InvalidDataException("Excess release tail in " + name);
        }
        // Independently seeded off-center frequencies, amplitude imbalance,
        // phase, diffuse noise and longer envelopes. The build identity comes
        // from the baseline, not the proposed candidate or its tool arguments.
        int seed = baseline.Build == null ? 61803 : System.Buffers.Binary.BinaryPrimitives.ReadInt32LittleEndian(
            System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(baseline.Build)));
        const int randomCases=12;
        CheckRandomized(current,old,seed,randomCases);
        // Explicit quiet/ambiguous controls prevent a candidate from
        // increasing vibrations merely to score better on active cues.
        string[] controls = ["silence","antiphase","diffuse","bright-harmonics","clipped"];
        foreach(string kind in controls)
        {
            var b=Control(old,kind);var a=Control(current,kind);
            if(a.Peak>5600)throw new InvalidDataException("Limiter exceeded on "+kind);
            if(kind=="silence" && a.Peak!=0)throw new InvalidDataException("Non-silent idle");
            if((kind is "antiphase" or "diffuse" or "bright-harmonics") &&
                a.Final > Math.Max(25000,b.Final*1.6+10000))
                throw new InvalidDataException("Increased ambiguous sustained output: "+kind);
        }
        CheckHighBand(current,old,seed);
        return $"{cases.Length + controls.Length + randomCases + 4} held-out directional, overlap, moving, high-detail, quiet, ambiguous and clipped-input cases";
    }

    // Only the trusted profile manager invokes this separately seeded
    // activation gate. The seed is bound to evidence before any tool edit,
    // never supplied by the model or derived from the proposed candidate.
    public const int ActivationHoldoutCases=28;
    public static void CheckActivationHoldout(SpatialProfile candidate,SpatialProfile baseline,int evidenceSeed)
    {
        var current=candidate with {Strength=.35};var old=baseline with {Strength=.35};
        CheckRandomized(current,old,evidenceSeed,ActivationHoldoutCases-4);
        CheckHighBand(current,old,evidenceSeed);
    }

    // Independent, off-center short high-frequency bursts. Preserve an
    // established useful digital cue; do not demand a vibration if the
    // baseline did not have intentional high detail. Seed belongs to the
    // trusted activation process, not to the optimizing worker.
    private static void CheckHighBand(SpatialProfile current,SpatialProfile old,int seed)
    {
        var rng=new Random(seed^0x29ab47);
        for(int n=0;n<4;n++)
        {
            double hz=3500*Math.Pow(19500d/3500,(n+rng.NextDouble())/4);
            int side=n%2,amp=rng.Next(8500,15000);
            (double wanted,double unwanted,int peak) Score(SpatialProfile p)
            {
                var e=new SpatialEngine(p);short[] x=new short[480],y=new short[480];
                double a=0,b=0;int peak=0;
                for(int block=0;block<72;block++)
                {
                    for(int i=0;i<240;i++)
                    {
                        int t=block*240+i,phase=t%3840;
                        double env=block<52&&phase<960?Math.Min(1,Math.Min(phase/120d,(960-phase)/120d)):0;
                        x[2*i+side]=(short)(amp*env*Math.Sin(Math.Tau*hz*t/48000));
                    }
                    e.Render(x,y);
                    for(int i=0;i<480;i+=2){a+=(double)y[i+side]*y[i+side];b+=(double)y[i+1-side]*y[i+1-side];peak=Math.Max(peak,Math.Max(Math.Abs((int)y[i]),Math.Abs((int)y[i+1])));}
                }
                return(Math.Sqrt(a/(72*240)),Math.Sqrt(b/(72*240)),peak);
            }
            var before=Score(old);var after=Score(current);
            if(after.peak>5600)throw new InvalidDataException("High-detail strength ceiling exceeded.");
            if(before.wanted>12&&(after.wanted<before.wanted*.35||
                before.unwanted<before.wanted*.2&&after.unwanted>after.wanted*.35))
                throw new InvalidDataException("Lost established high-frequency transient detail or direction.");
        }
    }

    private static void CheckRandomized(SpatialProfile current,SpatialProfile old,int seed,int count)
    {
        var random = new Random(seed);
        for (int n = 0; n < count; n++)
        {
            double hz = 22 * Math.Pow(1400d / 22, random.NextDouble());
            double other = hz * (.8 + .8 * random.NextDouble());
            bool leftOnly = n % 4 == 0, rightOnly = n % 4 == 1;
            double lHz = rightOnly ? 0 : hz, rHz = leftOnly ? 0 : other;
            int ampL = random.Next(2500, 17000), ampR = random.Next(2500, 17000);
            double phase = random.NextDouble() * Math.Tau;
            int noise = n % 3 == 0 ? 0 : random.Next(100, 1000);
            int duration = random.Next(20, 56);
            var b = Measure(old,lHz,rHz,amplitudeL:ampL,amplitudeR:ampR,phaseR:phase,noise:noise,activeBlocks:duration);
            var a = Measure(current,lHz,rHz,amplitudeL:ampL,amplitudeR:ampR,phaseR:phase,noise:noise,activeBlocks:duration);
            if (a.Peak > 5600) throw new InvalidDataException("Limiter exceeded on randomized case " + n);
            double total = b.Left + b.Right;
            if (total > 200000 && a.Left+a.Right < total*.45)
                throw new InvalidDataException("Lost established off-center effect " + n);
            if (leftOnly) PreserveDirection(b.Left,b.Right,a.Left,a.Right,"random left "+n);
            if (rightOnly) PreserveDirection(b.Right,b.Left,a.Right,a.Left,"random right "+n);
            if (lHz > 0 && rHz > 0 && b.Left > 200000 && b.Right > 200000 && (a.Left < b.Left*.35 || a.Right < b.Right*.35))
                throw new InvalidDataException("Lost independent randomized channel " + n);
            if (a.Final > Math.Max(2500,b.Final*2+500))
                throw new InvalidDataException("Excess randomized release "+n);
        }
    }

    private static void PreserveDirection(double beforeWanted,double beforeOther,double afterWanted,double afterOther,string name)
    {
        if(beforeWanted>120000 && beforeOther<beforeWanted*.35 &&
            (afterWanted<beforeWanted*.45 || afterOther>afterWanted*.65))
            throw new InvalidDataException("Lost movement direction: "+name);
    }
    private static (int Peak,double Final) Control(SpatialProfile profile,string kind)
    {
        var engine=new SpatialEngine(profile);var samples=new short[480];var output=new short[480];
        var random=new Random(717);int peak=0;double final=0;
        for(int b=0;b<90;b++)
        {
            for(int i=0;i<240;i++)
            {
                double t=(b*240+i)/48000d;
                short a=kind switch {
                    "antiphase" => (short)(11000*Math.Sin(Math.Tau*97*t)),
                    "diffuse" => (short)random.Next(-8000,8001),
                    "bright-harmonics" => (short)(3000*(Math.Sin(Math.Tau*680*t)+Math.Sin(Math.Tau*1360*t)+Math.Sin(Math.Tau*2720*t))),
                    "clipped" => Math.Sin(Math.Tau*81*t)>0 ? short.MaxValue : short.MinValue,
                    _ => 0
                };
                samples[2*i]=a;
                samples[2*i+1]=kind=="antiphase"?(short)-a:kind=="diffuse"?(short)random.Next(-8000,8001):a;
            }
            engine.Render(samples,output,[],b*5);
            foreach(short v in output){peak=Math.Max(peak,Math.Abs((int)v));if(b>=70)final+=Math.Abs((int)v);}
        }
        return(peak,final);
    }
}
