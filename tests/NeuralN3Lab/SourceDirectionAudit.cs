using HapticBridge.Core.Spatial;

// Clean source IDs/weights exist ONLY in this controlled evaluator. The
// candidate receives the observed mixture once per hop, not these identities.
internal static class SourceDirectionAudit
{
    private const int Hop = 480, Hops = 160;
    private record Stem(string Id, short[] Pcm, Func<int,double> TargetGain);
    private static void Check(bool ok, string why)
    { if (!ok) throw new InvalidDataException(why); }
    private static short[] Signal(Func<int,double> envelope, Func<int,double> left,
        Func<int,double> right, params (double Hz,double Gain)[] bands)
    {
        var pcm = new short[Hops*Hop];
        for (int b=0;b<Hops;b++)
        for (int i=0;i<Hop/2;i++)
        {
            double t=(b*Hop/2+i)/48000d;
            double s=envelope(b)*bands.Sum(x=>x.Gain*Math.Sin(Math.Tau*x.Hz*t));
            pcm[b*Hop+i*2]=(short)Math.Round(s*left(b));
            pcm[b*Hop+i*2+1]=(short)Math.Round(s*right(b));
        }
        return pcm;
    }
    private static short[] Mix(Stem[] stems, bool target, string? omit=null)
    {
        var pcm = new short[Hops*Hop];
        for (int i=0;i<pcm.Length;i++)
        {
            double v=stems.Where(s=>s.Id!=omit).Sum(s=>s.Pcm[i]*(target?s.TargetGain(i/Hop):1));
            Check(v>=short.MinValue&&v<=short.MaxValue,"fixture mix clipped");
            pcm[i]=(short)Math.Round(v);
        }
        return pcm;
    }
    private static short[] Render(short[] pcm, Func<double[],double[]>? predict=null, short[]? privilegedTarget=null)
    {
        var engine = new SpatialEngine(SpatialProfile.Universal);
        var observer = new SpatialEngine(SpatialProfile.Universal);
        var oracle = new SpatialEngine(SpatialProfile.Universal);
        var result=new short[pcm.Length];
        for (int b=0;b<Hops;b++)
        {
            var hop=pcm.AsSpan(b*Hop,Hop);
            var output=result.AsSpan(b*Hop,Hop);
            if(predict==null && privilegedTarget==null) engine.Render(hop,output,default,b*5L);
            else
            {
                var evidence=new double[TactileEvidence.Length];
                observer.ObserveTactile(hop,evidence);
                var bounded=new double[TactileEvidence.Length];
                double[] proposed;
                if(privilegedTarget!=null)
                {
                    proposed=new double[TactileEvidence.Length];
                    oracle.ObserveTactile(privilegedTarget.AsSpan(b*Hop,Hop),proposed);
                }
                else proposed=predict!(evidence);
                SeparatedEvidenceGuard.Apply(proposed,evidence,bounded);
                engine.RenderTactile(bounded,output,default,b*5L);
            }
        }
        return result;
    }
    private static double[] DropLow(double[] observed)
    {
        var proposed=observed.ToArray();
        proposed[0]*=.1; proposed[1]*=.1;
        return proposed;
    }
    private static (double L,double R) Power(short[] pcm,int start,int end, short[]? omit=null)
    {
        // Difference of paired independent nonlinear renders is a conditional
        // influence measurement, NOT an additive or isolated output stem.
        double l=0,r=0;
        for(int i=start*Hop;i<end*Hop;i+=2)
        {
            double a=pcm[i]-(omit?[i]??0), b=pcm[i+1]-(omit?[i+1]??0);
            l+=a*a;r+=b*b;
        }
        return(l,r);
    }
    private static double Pan((double L,double R) e)=>(e.R-e.L)/(e.L+e.R+1e-12);
    private static double Total((double L,double R) e)=>e.L+e.R;
    // This fixture-reporting cutoff is not an acceptance or perceptual
    // threshold. Pan of <1% target power is not informative of retention.
    private static string Direction((double L,double R) e,double referencePower)=>
        Total(e)<Math.Max(1,referencePower*.01)?"N/A":Pan(e).ToString("F6",System.Globalization.CultureInfo.InvariantCulture);
    private static void Report(string caseId, Stem[] stems, int start,int end)
    {
        var input=Mix(stems,false);
        var refInput=Mix(stems,true);
        var original=Render(input);
        var guard=Render(input,DropLow);
        var identity=Render(input,e=>e.ToArray());
        var reference=Render(refInput);
        var oracleGuard=Render(input,privilegedTarget:refInput);
        var oi=Power(original,start,end);
        var gi=Power(guard,start,end);
        var ti=Power(reference,start,end);
        var ii=Power(identity,start,end);
        var oraclePower=Power(oracleGuard,start,end);
        Console.WriteLine($"N3 source audit {caseId} hops={start}:{end}; baselinePan={Direction(oi,Total(ti))}; guardPan={Direction(gi,Total(ti))}; identityGuardPan={Direction(ii,Total(oi))}; identityGuardBaselinePowerRatio={Total(ii)/Math.Max(Total(oi),1):F6}; targetPan={Direction(ti,Total(ti))}; guardTargetPowerRatio={Total(gi)/Math.Max(Total(ti),1):F6}; privilegedTargetBoundPan={Direction(oraclePower,Total(ti))}; privilegedTargetBoundPowerRatio={Total(oraclePower)/Math.Max(Total(ti),1):F6}");
        foreach(var s in stems)
        {
            var isolated=Render(Mix([s],true));
            var targetConditional=Power(reference,start,end,Render(Mix(stems,true,s.Id)));
            var baselineConditional=Power(original,start,end,Render(Mix(stems,false,s.Id)));
            var guardConditional=Power(guard,start,end,Render(Mix(stems,false,s.Id),DropLow));
            var isolatedPower=Power(isolated,start,end);
            Console.WriteLine($"  {s.Id}: isolatedTargetPower={Total(isolatedPower):F0}; targetInfluence={Total(targetConditional):F0}; baselineInfluence={Total(baselineConditional):F0}; guardInfluence={Total(guardConditional):F0}; isolatedTargetPan={Direction(isolatedPower,Total(isolatedPower))}; targetInfluencePan={Direction(targetConditional,Total(targetConditional))}; guardInfluencePan={Direction(guardConditional,Total(targetConditional))}");
        }
        Check(input.SequenceEqual(Mix(stems,false)),"candidate changed listening input");
    }
    public static void Run()
    {
        Func<int,double> steady=b=>b>=10&&b<140?1:0;
        var left=new Stem("left-relevant",Signal(steady,_=>1,_=>.15,(82,15000)),_=>1);
        var right=new Stem("right-relevant",Signal(steady,_=>.15,_=>1,(260,10500)),_=>1);
        var allowed=left with {TargetGain=_=>.1}; // predeclared deliberate attenuation, oracle only
        Report("opposing-cross-band-retain-both",[left,right],25,125);
        Report("opposing-cross-band-justified-left-reduction",[allowed,right],25,125);
        var mix=Mix([left,right],false);
        Check(mix.SequenceEqual(Mix([allowed,right],false)),"indistinguishable input control failed");
        Check(Render(mix,DropLow).SequenceEqual(Render(Mix([allowed,right],false),DropLow)),
            "candidate used privileged source role");
        var retainPan=Pan(Power(Render(Mix([left,right],true)),25,125));
        var reducePan=Pan(Power(Render(Mix([allowed,right],true)),25,125));
        Check(retainPan<-.05&&reducePan>.05,"predeclared target reversal control did not discriminate");
        var sameBandRight=right with {Pcm=Signal(steady,_=>.15,_=>1,(92,10500))};
        Report("opposing-same-band-retain-both",[left,sameBandRight],25,125);
        var cross=new Stem("single-cross-band-effect",Signal(steady,_=>1,_=>.18,(82,9000),(260,7000)),_=>1);
        Report("single-cross-band",[cross],25,125);
        var quiet=right with {Id="quiet-transient", Pcm=Signal(b=>b>=50&&b<62?Math.Exp(-(b-50)/5d):0,_=>.15,_=>1,(260,1800))};
        Report("quiet-transient-under-left",[left,quiet],50,65);
        Report("quiet-before-window",[left,quiet],35,50);
        var qSource=Render(Mix([quiet],true));
        Check(Total(Power(qSource,35,50))==0 && Total(Power(qSource,50,65))>0,
            "quiet target has no distinct transient or leaks before onset");
        var qBoth=Render(Mix([left,quiet],true));
        var qOmit=Render(Mix([left,quiet],true,quiet.Id));
        var gBoth=Render(Mix([left,quiet],false),DropLow);
        var gOmit=Render(Mix([left,quiet],false,quiet.Id),DropLow);
        Check(Total(Power(qBoth,50,65,qOmit))>0,
            "quiet target has no digitized marginal response in mixture");
        Check(Total(Power(gBoth,0,50,gOmit))==0,
            "causal candidate differs because of future quiet event");
        var threshold=Enumerable.Range(50,30).Max(b=>Total(Power(qBoth,b,b+1,qOmit)))*.01;
        int targetOnset=Enumerable.Range(0,Hops).FirstOrDefault(b=>Total(Power(qBoth,b,b+1,qOmit))>=threshold,-1);
        int candidateOnset=Enumerable.Range(0,Hops).FirstOrDefault(b=>Total(Power(gBoth,b,b+1,gOmit))>=threshold,-1);
        Check(targetOnset>=50,"quiet target onset was acausal or absent");
        Console.WriteLine($"quiet marginal onset target={targetOnset*5}ms; candidate={(candidateOnset<0?"not detected":$"{candidateOnset*5}ms")}; reference-derived diagnostic power cutoff={threshold:F0}; pre-onset candidate influence=0");
        var motion=new Stem("moving-cross-band",Signal(steady,b=>1-.8*Math.Clamp((b-30)/80d,0,1),
            b=>.2+.8*Math.Clamp((b-30)/80d,0,1),(82,9000),(260,7000)),_=>1);
        Report("moving-early",[motion],15,30);
        Report("moving-late",[motion],115,135);
        var dominanceLeft=left with {Pcm=Signal(b=>steady(b)*(1-.85*Math.Clamp((b-45)/60d,0,1)),_=>1,_=>.15,(82,15000))};
        Report("dominance-early",[dominanceLeft,right],20,40);
        Report("dominance-late",[dominanceLeft,right],115,135);
        Console.WriteLine("PASS source/time audit discriminator and observation ambiguity; no runtime source identity claim");
    }
}
