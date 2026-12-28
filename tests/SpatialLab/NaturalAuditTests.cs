using HapticBridge.Core.Spatial;
using System.Security.Cryptography;

// ESC-10 CC BY subset, original environmental recordings supplied in a
// separate temporary directory. The digital pan is authored by the fixture,
// not a claimed location in the original mono recording. No audio distributed.
internal static class NaturalAuditTests
{
    private sealed record Clip(string Category,string Name,short[] Samples);
    private readonly record struct Score(double L,double R,double Coverage,int Limited);
    public static void Run(string directory,bool matrix=false)
    {
        var root=Path.GetFullPath(directory);
        var clips=new List<Clip>();
        foreach(string line in File.ReadLines(Path.Combine(root,"clips.tsv")))
        {
            var fields=line.Split('\t');
            if(fields.Length!=5||Path.GetFileName(fields[1])!=fields[1])throw new InvalidDataException("Invalid natural fixture manifest");
            var path=Path.Combine(root,fields[1]);
            using(var file=Files.OpenScopedRead(root,path))
                if(Convert.ToHexString(SHA256.HashData(file))!=fields[4].ToUpperInvariant())throw new InvalidDataException("Fixture hash changed");
            clips.Add(new(fields[0],fields[1],DiagnosticLab.Wave(path)));
        }
        if(clips.Count<4)throw new InvalidDataException("Missing independent natural fixtures");
        if(matrix){Matrix(clips);return;}
        foreach(var (name,profile) in new[]{
            ("V1",SpatialProfile.Default),("coarse V2",SpatialProfile.Universal with {Graph=ProgramGraph.Universal with {FineSteering=false}}),
            ("fine V2",SpatialProfile.Universal)})
        {
            foreach(var group in clips.GroupBy(c=>c.Category))
            {
                double rms=0,leak=0,coverage=0;int count=0,limited=0;
                foreach(var clip in group)
                {
                    bool right=count%2==1;
                    var panned=Pan(clip.Samples,right);
                    var result=Measure(profile,panned);
                    rms+=(right?result.R:result.L);leak+=(right?result.L:result.R)/Math.Max(.0001,result.L+result.R);
                    coverage+=result.Coverage;limited+=result.Limited;count++;
                }
                Console.WriteLine($"{name} {group.Key}: {count} clips, desired digital RMS {rms/count:F1}, opposite leakage {leak/count:F4}, active coverage {coverage/count:P1}, ceiling samples {limited}");
            }
            foreach(var (left,rightClip) in new[]{
                (clips.First(c=>c.Category=="helicopter"),clips.First(c=>c.Category=="clock_tick")),
                (clips.First(c=>c.Category=="chainsaw"),clips.First(c=>c.Category=="clock_tick")),
                (clips.Last(c=>c.Category=="rain"),clips.First(c=>c.Category=="helicopter"))})
            {
                var isolatedL=Pan(left.Samples,false);var isolatedR=Pan(rightClip.Samples,true);
                int length=Math.Min(isolatedL.Length,isolatedR.Length);
                var mix=new short[length];
                for(int i=0;i<length;i++)mix[i]=(short)((int)isolatedL[i]+isolatedR[i]); // separate channels, identical isolated input
                var a=Measure(profile,isolatedL[..length]);var b=Measure(profile,isolatedR[..length]);var c=Measure(profile,mix);
                Console.WriteLine($"{name} independent natural overlap {left.Category}+{rightClip.Category}: isolated {a.L:F1}/{b.R:F1}, simultaneous {c.L:F1}/{c.R:F1}");
            }
        }
    }
    // Additional independent audit: every ordered pairing, not only the
    // two clock examples used to select the DSP candidate. Isolated digital
    // output is a controlled reference, not ground truth for tactile meaning.
    private static void Matrix(List<Clip> clips)
    {
        int length=clips.Min(c=>c.Samples.Length)/480*480;
        var left=clips.Select(c=>Pan(c.Samples[..length],false)).ToArray();
        var right=clips.Select(c=>Pan(c.Samples[..length],true)).ToArray();
        foreach(var (name,profile) in new[]{
            ("V1",SpatialProfile.Default),("coarse",SpatialProfile.Universal with {Graph=ProgramGraph.Universal with {FineSteering=false}}),
            ("fine",SpatialProfile.Universal)})
        {
            var isolatedLeft=left.Select(x=>Measure(profile,x).L).ToArray();
            var isolatedRight=right.Select(x=>Measure(profile,x).R).ToArray();
            double error2=0,reference2=0;int comparisons=0,quietInflated=0,limited=0;
            var retention=new List<double>();var deviations=new List<double>();
            var mixed=new short[length];
            for(int a=0;a<clips.Count;a++)
                for(int b=0;b<clips.Count;b++)
                {
                    if(a==b)continue;
                    for(int k=0;k<length;k++)mixed[k]=(short)(left[a][k]+right[b][k]);
                    var result=Measure(profile,mixed);
                    limited+=result.Limited;
                    double x=isolatedLeft[a],y=isolatedRight[b];
                    Check(x,result.L);Check(y,result.R);
                    Console.WriteLine(System.FormattableString.Invariant($"PAIR,{name},{a},{b},{clips[a].Category},{clips[b].Category},{x:F3},{y:F3},{result.L:F3},{result.R:F3}"));
                }
            retention.Sort();deviations.Sort();
            Console.WriteLine(System.FormattableString.Invariant(
                $"MATRIX,{name},pairs={comparisons/2},rms_error={Math.Sqrt(error2/Math.Max(1,reference2)):F4},median_retention={retention[retention.Count/2]:F4},median_deviation={deviations[deviations.Count/2]:F4},quiet_inflated={quietInflated},ceiling={limited}"));
            void Check(double solo,double combined)
            {
                error2+=(combined-solo)*(combined-solo);reference2+=solo*solo;comparisons++;
                if(solo>=20){retention.Add(combined/solo);deviations.Add(Math.Abs(combined/solo-1));}
                if(solo<10&&combined>50)quietInflated++;
            }
        }
    }
    private static short[] Pan(short[] mono,bool right)
    {
        var result=new short[mono.Length];
        for(int i=0;i<mono.Length;i+=2)result[i+(right?1:0)]=(short)(mono[i]/2);
        return result;
    }
    private static Score Measure(SpatialProfile profile,short[] input)
    {
        var engine=new SpatialEngine(profile);
        var output=new short[480];double l=0,r=0;int frames=0,active=0,writes=0,limited=0;
        for(int offset=0;offset+480<=input.Length;offset+=480)
        {
            var block=input.AsSpan(offset,480);
            engine.Render(block,output);
            var source=DiagnosticLab.Peaks(block);var rendered=DiagnosticLab.Peaks(output);
            if(Math.Max(source.Left,source.Right)>650){active++;if(Math.Max(rendered.Left,rendered.Right)>50)writes++;}
            for(int i=0;i<480;i+=2)
            {
                double x=output[i],y=output[i+1];l+=x*x;r+=y*y;
                if(Math.Max(Math.Abs(x),Math.Abs(y))>5600)throw new InvalidDataException("Strength ceiling violation");
                if(Math.Max(Math.Abs(x),Math.Abs(y))==5600)limited++;
                frames++;
            }
        }
        return new(Math.Sqrt(l/Math.Max(1,frames)),Math.Sqrt(r/Math.Max(1,frames)),writes/(double)Math.Max(1,active),limited);
    }
}
