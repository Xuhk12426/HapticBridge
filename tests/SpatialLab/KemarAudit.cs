using HapticBridge.Core.Spatial;
using System.Globalization;

// Measured binaural geometry with original broadband impulses; this is not
// listener localization or tactile fidelity, and rear/front remain ambiguous.
internal static class KemarAudit
{
    public static void Run(string directory)
    {
        var cases=File.ReadAllLines(Path.Combine(directory,"kemar.tsv"))
            .Select(line=>line.Split('\t')).Select(x=>(Path:x[0],Angle:int.Parse(x[1]),
                Pan:double.Parse(x[2],CultureInfo.InvariantCulture))).ToArray();
        if(cases.Length!=12)throw new InvalidDataException("Expected twelve measured poses (including mirrors)");
        foreach(var (name,profile) in new[]{
            ("V1",SpatialProfile.Default),
            ("V2 coarse",SpatialProfile.Universal with {Graph=ProgramGraph.Universal with {FineSteering=false}}),
            ("V2 fine",SpatialProfile.Universal)})
        {
            double error=0;int active=0,sign=0,lateral=0,ceiling=0;
            foreach(var item in cases)
            {
                var pcm=DiagnosticLab.Wave(Path.Combine(directory,item.Path));
                var engine=new SpatialEngine(profile);
                var output=new short[480];
                double l=0,r=0;
                for(int offset=0;offset+480<=pcm.Length;offset+=480)
                {
                    engine.Render(pcm.AsSpan(offset,480),output);
                    for(int i=0;i<480;i+=2)
                    {
                        double a=output[i],b=output[i+1];l+=a*a;r+=b*b;
                        if(Math.Abs(a)>5600||Math.Abs(b)>5600)throw new Exception("Strength ceiling violation");
                        if(Math.Abs(a)==5600||Math.Abs(b)==5600)ceiling++;
                    }
                }
                bool audible=l+r>1e5;
                double estimate=audible?(r-l)/(r+l):0;
                if(audible)active++;
                if(Math.Abs(item.Pan)>.1){lateral++;if(audible&&Math.Sign(estimate)==Math.Sign(item.Pan))sign++;}
                error+=Math.Abs(estimate-item.Pan);
                Console.WriteLine(FormattableString.Invariant($"KEMAR,{name},{item.Angle},{item.Pan:F3},{estimate:F3},{audible}"));
            }
            Console.WriteLine(FormattableString.Invariant($"KEMAR summary {name}: lateral MAE {error/cases.Length:F3}; correct sign {sign}/{lateral}; active {active}/{cases.Length}; ceiling {ceiling}"));
        }
    }
}
