using HapticBridge.Core.Spatial;

internal static class StemAudit
{
    internal static void Run(string root)
    {
        var names=new[]{"speech","music","engine","impact","bed","mix"};
        var stems=names.ToDictionary(name=>name,name=>DiagnosticLab.Wave(Path.Combine(root,name+".wav")));
        Console.WriteLine("renderer,stem,left_rms,right_rms,peak,ceiling,impact_window_right_rms");
        foreach(var (name,profile) in FullSpectrumAudit.Profiles())
        {
            var output=new Dictionary<string,short[]>();
            foreach(var stem in names)
            {
                var pcm=stems[stem];var data=new short[pcm.Length];var engine=new SpatialEngine(profile);
                double l=0,r=0,window=0;int peak=0,ceiling=0,frames=0,hitFrames=0;
                for(int i=0;i+480<=pcm.Length;i+=480)
                {
                    engine.Render(pcm.AsSpan(i,480),data.AsSpan(i,480));
                    for(int j=i;j<i+480;j+=2)
                    {
                        double a=data[j],b=data[j+1];l+=a*a;r+=b*b;frames++;
                        peak=Math.Max(peak,(int)Math.Max(Math.Abs(a),Math.Abs(b)));if(Math.Max(Math.Abs(a),Math.Abs(b))>=5600)ceiling++;
                        if(InHit(j/96000d)){window+=b*b;hitFrames++;}
                    }
                }
                output[stem]=data;
                Console.WriteLine(FormattableString.Invariant($"{name},{stem},{Math.Sqrt(l/frames):F3},{Math.Sqrt(r/frames):F3},{peak},{ceiling},{Math.Sqrt(window/hitFrames):F3}"));
            }
            double delta=0,reference=0;int count=0;
            for(int i=1;i<output["mix"].Length;i+=2)
            {
                if(!InHit(i/96000d))continue;
                double a=output["mix"][i]-output["bed"][i],b=output["impact"][i];
                delta+=a*a;reference+=b*b;count++;
            }
            // This is response to adding a known stem, not a guarantee that
            // every residual is that sound (a nonlinear renderer changes bed).
            Console.WriteLine(FormattableString.Invariant($"{name},paired-delta,0,{Math.Sqrt(delta/count):F3},0,0,{Math.Sqrt(delta/Math.Max(1,reference)):F4}"));
        }
    }
    private static bool InHit(double t)=>(t>=1.6&&t<1.85)||(t>=3.2&&t<3.45)||(t>=4.4&&t<4.65);
}
