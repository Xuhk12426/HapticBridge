using HapticBridge.Core.Spatial;
using System.Runtime.InteropServices;

// Continuous research bridge: no artificial 500 ms reset, required for
// 126-frame causal N3 history. Uses untouched renderer and exact profile.
if (args is [var command, var inPath, var outPath, var profilePath] &&
    command is "--continuous-observe" or "--continuous-render")
{
    if (!BitConverter.IsLittleEndian) throw new PlatformNotSupportedException();
    var continuousProfile = SpatialProfile.Parse(File.ReadAllText(profilePath));
    var basis = SpatialProfile.Universal;
    var settings = basis with { Strength = continuousProfile.Strength,
        Graph = basis.Graph! with { Device = continuousProfile.Graph!.Device } };
    var engine = new SpatialEngine(settings);
    var inputBytes = File.ReadAllBytes(inPath);
    if (inputBytes.Length == 0) throw new InvalidDataException("Empty N3 research stream");
    byte[] result;
    if (command == "--continuous-observe")
    {
        if (inputBytes.Length % 960 != 0) throw new InvalidDataException("Incomplete PCM hop");
        var pcm = MemoryMarshal.Cast<byte,short>(inputBytes);
        var ev = new double[pcm.Length/480*TactileEvidence.Length];
        for (int i=0;i<pcm.Length;i+=480)
            engine.ObserveTactile(pcm.Slice(i,480),ev.AsSpan(i/480*TactileEvidence.Length,TactileEvidence.Length));
        if (Enumerable.Range(0,ev.Length/TactileEvidence.Length).Any(i=>!TactileEvidence.Valid(ev.AsSpan(i*TactileEvidence.Length,TactileEvidence.Length))))
            throw new InvalidDataException("Observed evidence invalid");
        result = MemoryMarshal.AsBytes(ev.AsSpan()).ToArray();
    }
    else
    {
        if (inputBytes.Length % (sizeof(double)*TactileEvidence.Length) != 0) throw new InvalidDataException("Incomplete evidence hop");
        var ev = MemoryMarshal.Cast<byte,double>(inputBytes);
        var pcm = new short[ev.Length/TactileEvidence.Length*480];
        for (int i=0;i<ev.Length/TactileEvidence.Length;i++)
        {
            var v=ev.Slice(i*TactileEvidence.Length,TactileEvidence.Length);
            if (!TactileEvidence.Valid(v)) throw new InvalidDataException("Invalid predicted evidence");
            engine.RenderTactile(v,pcm.AsSpan(i*480,480),default,i*5L);
        }
        result = MemoryMarshal.AsBytes(pcm.AsSpan()).ToArray();
    }
    using var stream = new FileStream(outPath,FileMode.CreateNew,FileAccess.Write);
    stream.Write(result);
    return;
}

// Real-recording oracle falsifier: aligned private PCM is a privileged
// engineering reference, never a runtime/inference target.
if (args is ["--aligned-oracle-guard", var inputFile, var targetFile, var outputFile])
{
    var inputBytes = File.ReadAllBytes(inputFile);
    var targetBytes = File.ReadAllBytes(targetFile);
    if (inputBytes.Length == 0 || inputBytes.Length != targetBytes.Length || inputBytes.Length % 960 != 0)
        throw new InvalidDataException("Expected aligned nonempty complete PCM hops");
    var input = MemoryMarshal.Cast<byte,short>(inputBytes).ToArray();
    var target = MemoryMarshal.Cast<byte,short>(targetBytes).ToArray();
    if (File.Exists(outputFile)) throw new IOException("New output required");
    var actual = new SpatialEngine(SpatialProfile.Universal);
    var reference = new SpatialEngine(SpatialProfile.Universal);
    var renderer = new SpatialEngine(SpatialProfile.Universal);
    var observedFrame = new double[TactileEvidence.Length];
    var proposed = new double[TactileEvidence.Length];
    var bounded = new double[TactileEvidence.Length];
    var output = new short[input.Length];
    for (int i=0;i<input.Length;i+=480)
    {
        actual.ObserveTactile(input.AsSpan(i,480),observedFrame);
        reference.ObserveTactile(target.AsSpan(i,480),proposed);
        SeparatedEvidenceGuard.Apply(proposed,observedFrame,bounded);
        renderer.RenderTactile(bounded,output.AsSpan(i,480),default,i/480*5L);
    }
    using var outputStream = new FileStream(outputFile,FileMode.CreateNew,FileAccess.Write);
    outputStream.Write(MemoryMarshal.AsBytes(output.AsSpan()));
    return;
}
if (args.Length != 0) throw new ArgumentException("Unsupported N3 research command");


static void Require(bool condition, string message)
{
    if (!condition) throw new InvalidDataException(message);
}

static bool Near(double a, double b, double e = 1e-12) => Math.Abs(a-b) <= e;

static double[] Frame(int band=0, double l=.1, double r=.02, double pan=-.9,
    double correlation=.8, double leftRise=.03, double rightRise=.006, double rise=.03)
{
    var result = new double[TactileEvidence.Length];
    double[] fields = [l,r,leftRise,rightRise,pan,correlation,rise];
    fields.CopyTo(result,band*TactileEvidence.Fields);
    return result;
}

static double[] Guard(double[] prediction, double[] observed)
{
    var output = new double[TactileEvidence.Length];
    SeparatedEvidenceGuard.Apply(prediction,observed,output);
    Require(TactileEvidence.Valid(output),"guard emitted invalid evidence");
    for (int b=0;b<TactileEvidence.Bands;b++)
    {
        int o=b*TactileEvidence.Fields;
        for(int side=0;side<2;side++)
        {
            Require(output[o+side]<=observed[o+side]+1e-15,"energy exceeds observation");
            Require(output[o+side]<=prediction[o+side]+1e-15,"energy exceeds prediction");
            Require(output[o+2+side]<=observed[o+2+side]+1e-15,"invented transient");
            Require(output[o+2+side]<=prediction[o+2+side]+1e-15,"exceeded proposed transient");
            Require(output[o+2+side]<=output[o+side]+1e-15,"rise exceeds retained level");
        }
        Require(output[o+6]<=observed[o+6]+1e-15 && output[o+6]<=prediction[o+6]+1e-15,
            "aggregate rise exceeds measurement or prediction");
        if (output[o]>0 && output[o+1]>0)
        {
            Require(Near(output[o]/observed[o],output[o+1]/observed[o+1]),"changed physical grip ratio");
            Require(output[o+4]==observed[o+4] && output[o+5]==observed[o+5],
                "invented pan or correlation");
        }
    }
    return output;
}

static (double L,double R) Energy(short[] pcm)
{
    double l=0,r=0;
    for(int i=0;i<pcm.Length;i+=2)
    {
        l+=(double)pcm[i]*pcm[i];
        r+=(double)pcm[i+1]*pcm[i+1];
    }
    return (l,r);
}

static short[] Render(SpatialProfile profile, IReadOnlyList<double[]> frames)
{
    var engine=new SpatialEngine(profile);
    var result=new short[480*frames.Count];
    for (int i=0;i<frames.Count;i++)
        engine.RenderTactile(frames[i],result.AsSpan(i*480,480),default,i*5L);
    return result;
}

static double Pan((double L,double R) e) => (e.R-e.L)/(e.L+e.R+1e-12);

static void Print(string label, short[] pcm)
{
    var e=Energy(pcm);
    Console.WriteLine($"{label}: left_energy={e.L:R}; right_energy={e.R:R}; digital_power_pan={Pan(e):R}");
}

var profile = SpatialProfile.Universal;
// 1. Reproduce the reported falsifier directly, then render the actual
// same evidence through three independent shared engines.
var measured = Frame();
var inverted = measured.ToArray();
inverted[4] = .9;
inverted[5] = 1;
var old = new double[TactileEvidence.Length];
TactileEvidence.Bound(inverted,measured,old);
Require(old[0]==.1 && old[1]==.02 && old[4]==.9,"existing Bound falsifier changed");
var guarded = Guard(inverted,measured);
Require(guarded[4]==measured[4] && guarded[5]==measured[5],
    "N3 boundary accepted invented directional confidence");
var baselinePcm=Render(profile,Enumerable.Repeat(measured,80).ToArray());
var oldPcm=Render(profile,Enumerable.Repeat(old,80).ToArray());
var safePcm=Render(profile,Enumerable.Repeat(guarded,80).ToArray());
Require(Pan(Energy(baselinePcm)) < -.1,"observed evidence should render left dominant");
Require(Pan(Energy(oldPcm)) > .1,"old Bound did not reproduce an actual rightward reversal");
Require(Pan(Energy(safePcm)) < -.1,"guard did not correct actual digital reversal");
Require(safePcm.SequenceEqual(baselinePcm),"guard should preserve unchanged measured case");
Print("manual observed baseline",baselinePcm);
Print("manual old opposite pan",oldPcm);
Print("manual guarded",safePcm);

var asymmetric=inverted.ToArray();
asymmetric[0]=.03;
var reduced=Guard(asymmetric,measured);
Require(Near(reduced[0],.03) && Near(reduced[1],.006),"common gain lost measured ratio or exceeded allowed level");
Require(reduced[4]==measured[4],"asymmetric attenuation invented direction");
var reducedPcm=Render(profile,Enumerable.Repeat(reduced,80).ToArray());
Require(Pan(Energy(reducedPcm))<0,"asymmetric guard rendered opposite side");
var baselineEnergy=Energy(baselinePcm);
var reducedEnergy=Energy(reducedPcm);
Require(reducedEnergy.L+reducedEnergy.R <= baselineEnergy.L+baselineEnergy.R,
    "attenuation fixture raised digital energy");
Print("asymmetric conservative attenuation",reducedPcm);
Console.WriteLine($"asymmetric requested L/R=.03/.02 accepted={reduced[0]:R}/{reduced[1]:R}");

// Adversarial global-direction counterexample: per-band directional safety
// does NOT imply global grip dominance is preserved after changing band
// weights. The observer has a stronger leftward Low cue and a rightward
// Body cue; selectively suppressing Low can change the aggregate direction.
// Do not "fix" this by flattening or undoing a legitimate relative-band
// reduction; the future enhancement acceptance must explicitly test it.
var crossBand=Frame(l:.14,r:.02,pan:-.95,correlation:.9);
var body=Frame(band:1,l:.02,r:.09,pan:.9,correlation:.9,
    leftRise:.006,rightRise:.03,rise:.03);
for(int i=0;i<crossBand.Length;i++)crossBand[i]+=body[i];
var crossPrediction=crossBand.ToArray();
crossPrediction[0]*=.1; crossPrediction[1]*=.1;
var crossGuarded=Guard(crossPrediction,crossBand);
Require(crossGuarded[4]==crossBand[4] && crossGuarded[11]==crossBand[11],
    "cross-band guard invented a local direction");
var crossBasePcm=Render(profile,Enumerable.Repeat(crossBand,80).ToArray());
var crossSafePcm=Render(profile,Enumerable.Repeat(crossGuarded,80).ToArray());
Print("cross-band observed baseline",crossBasePcm);
Print("cross-band guarded selective attenuation",crossSafePcm);
Require(Pan(Energy(crossBasePcm))<-.1 && Pan(Energy(crossSafePcm))>.1,
    "aggregate cross-band direction counterexample did not reproduce");
Console.WriteLine("KNOWN LIMITATION: aggregate direction may change with selective band attenuation despite preserved per-band direction");

// 2. Quiet, silence, ambiguity, cancellation, transient, and timing checks.
var muted=Guard(inverted,new double[TactileEvidence.Length]);
Require(muted.All(x=>x==0),"silent separation generated evidence");
Require(Render(profile,[muted]).All(x=>x==0),"fresh silence produced haptics");
var quiet=Frame(l:1e-5,r:3e-6,pan:-.8,correlation:.6,leftRise:2e-6,rightRise:1e-6,rise:2.3e-6);
var arbitrary=Frame(l:1,r:1,pan:1,correlation:1,leftRise:1,rightRise:1,rise:1);
var quietResult=Guard(arbitrary,quiet);
Require(quietResult[0]==quiet[0] && quietResult[1]==quiet[1],"quiet levels spuriously boosted or lost");
Require(quietResult[2]<=quiet[2] && quietResult[6]<=quiet[6],"quiet transient spuriously boosted");
var ambiguous=Frame(l:.1,r:.1,pan:0,correlation:0);
var fabricated=Frame(l:.1,r:.1,pan:1,correlation:1);
var ambiguousResult=Guard(fabricated,ambiguous);
Require(ambiguousResult[4]==0 && ambiguousResult[5]==0,"diffuse evidence acquired false confidence");
var oneSide=fabricated.ToArray(); oneSide[1]=0;
Require(Guard(oneSide,ambiguous).Take(7).All(x=>x==0),"common gain invented unilateral source");
var subnormal=Frame(l:.1,r:double.Epsilon,pan:-1,correlation:0,rightRise:0);
var underflow=subnormal.ToArray(); underflow[0]=.01;
Require(Guard(underflow,subnormal).All(x=>x==0),"subnormal attenuation invented unilateral source");
var cancelled=Frame(l:.1,r:.1,pan:0,correlation:-.99);
Require(Guard(fabricated,cancelled).All(x=>x==0),"anti-phase veto broken");
var leftOnly=Frame(l:.1,r:0,pan:-1,correlation:0,rightRise:0);
leftOnly[^2]=7; leftOnly[^1]=.9;
var unilateral=Guard(fabricated,leftOnly);
Require(unilateral[0]==.1 && unilateral[1]==0 && unilateral[4]==-1 && unilateral[5]==0,
    "unilateral side invented or discarded");
Require(unilateral[^2]==0 && unilateral[^1]==0,"unilateral evidence asserted bilateral timing");
var timed=measured.ToArray(); timed[^2]=7; timed[^1]=.7;
var propose=timed.ToArray(); propose[^2]=-7; propose[^1]=1;
Require(Guard(propose,timed)[^2]==0 && Guard(propose,timed)[^1]==0,"unsupported lag accepted");
propose[^2]=7;
var supported=Guard(propose,timed);
Require(supported[^2]==7 && supported[^1]==.7,"measured timing not bounded");
var untrusted=propose.ToArray(); untrusted[^1]=.2;
Require(Guard(untrusted,timed)[^1]==0,"subthreshold timing not cleared");
var alias=measured.ToArray();
try { SeparatedEvidenceGuard.Apply(alias, measured, alias); throw new Exception("aliased prediction"); }
catch(ArgumentException) {}
foreach(double invalid in new[]{double.NaN,double.PositiveInfinity,double.NegativeInfinity,2.01,-.01})
{
    var invalidFrame=measured.ToArray(); invalidFrame[0]=invalid;
    foreach(bool invalidObservation in new[]{false,true})
    {
        var sentinel=Enumerable.Repeat(.123,TactileEvidence.Length).ToArray();
        try
        {
            SeparatedEvidenceGuard.Apply(invalidObservation?measured:invalidFrame,
                invalidObservation?invalidFrame:measured,sentinel);
            throw new Exception("invalid evidence accepted");
        }
        catch(ArgumentException) {}
        Require(sentinel.All(x=>x==.123),"invalid input modified output");
    }
}
Console.WriteLine("PASS silence/quiet/ambiguity/cancellation/unilateral/timing/transient/alias/invalid range and nonfinite bounds");

// 3. Real observer, raw deterministic nonmusical damped mechanical pulses,
// same actual renderer, no profile or listening PCM differences.
var observer=new SpatialEngine(profile);
var direct=new SpatialEngine(profile);
var observedFrames=new List<double[]>();
var oldFrames=new List<double[]>();
var guardedFrames=new List<double[]>();
var directPcm=new short[120*480];
int activeObserved=0, exactMatches=0;
for(int block=0;block<120;block++)
{
    var pcm=new short[480];
    for(int i=0;i<240;i++)
    {
        double t=(block*240+i)/48000d;
        double envelope=(block%20)<12?Math.Exp(-(block%20)/4d):0;
        // Signed low-frequency damped oscillation and small harmonic, not
        // a melody/song. Shared waveform, independent fixed gain per side.
        var sample=(short)Math.Round(16000*envelope*(.8*Math.Sin(Math.Tau*82*t)+.2*Math.Sin(Math.Tau*164*t)));
        pcm[2*i]=sample;
        pcm[2*i+1]=(short)Math.Round(sample*.2);
    }
    var inputCopy=pcm.ToArray();
    direct.Render(pcm,directPcm.AsSpan(block*480,480),default,block*5L);
    var m=new double[TactileEvidence.Length];
    observer.ObserveTactile(pcm,m);
    Require(pcm.SequenceEqual(inputCopy),"research path changed source/listening PCM");
    if(m[0]>.01) { Require(m[4]<0,"actual low-band observer lost known leftward direction"); activeObserved++; }
    var p=m.ToArray();
    for(int b=0;b<TactileEvidence.Bands;b++)p[b*TactileEvidence.Fields+4]=-m[b*TactileEvidence.Fields+4];
    var previous=new double[TactileEvidence.Length];
    TactileEvidence.Bound(p,m,previous);
    var next=Guard(p,m);
    if(next.SequenceEqual(m))exactMatches++;
    observedFrames.Add(m); oldFrames.Add(previous); guardedFrames.Add(next);
}
Require(activeObserved>10,"actual observed fixture insufficiently active");
var observedPcm=Render(profile,observedFrames);
var reversedPcm=Render(profile,oldFrames);
var correctedPcm=Render(profile,guardedFrames);
Require(observedPcm.Zip(directPcm).All(p=>Math.Abs((int)p.First-p.Second)<=1),
    "ordinary observation/replay parity regressed");
Require(Pan(Energy(observedPcm))<-.1 && Pan(Energy(reversedPcm))>.1 && Pan(Energy(correctedPcm))<-.1,
    "actual observation reversal or correction not established");
Require(correctedPcm.SequenceEqual(Render(profile,guardedFrames)),"deterministic rendering repeat differed");
Require(observedPcm.Zip(correctedPcm).All(p=>Math.Abs((int)p.First-p.Second)<=1),
    "guard altered comparable left-only observed playback");
Print("actual observed PCM baseline",observedPcm);
Print("actual observed PCM old inverted",reversedPcm);
Print("actual observed PCM guarded",correctedPcm);
Console.WriteLine($"actual observer active_hops={activeObserved}; exact evidence identity hops={exactMatches}");

// 4. Moving source: the witness is measured covariance, not a model's
// inferred location. Test continuity and genuine direction at each end.
var movingObserver=new SpatialEngine(profile);
var moveFrames=new List<double[]>();
for(int b=0;b<100;b++)
{
    var input=new short[480];
    double x=Math.Clamp((b-20)/60d,0,1);
    for(int i=0;i<240;i++)
    {
        double signal=12000*Math.Sin(Math.Tau*82*(b*240+i)/48000d);
        input[2*i]=(short)Math.Round(signal*(1-.8*x));
        input[2*i+1]=(short)Math.Round(signal*(.2+.8*x));
    }
    var m=new double[TactileEvidence.Length]; movingObserver.ObserveTactile(input,m);
    var p=m.ToArray();
    for(int k=0;k<TactileEvidence.Bands;k++)
    {
        int o=k*TactileEvidence.Fields; p[o+4]=-m[o+4]; p[o+5]=1;
    }
    moveFrames.Add(Guard(p,m));
}
var movePcm=Render(profile,moveFrames);
var early=movePcm[..(20*480)]; var late=movePcm[(80*480)..];
Require(Pan(Energy(early))<-.1 && Pan(Energy(late))>.1,
    "moving evidence failed to preserve known initial/end direction");
var resetEngine=new SpatialEngine(profile);
resetEngine.RenderTactile(moveFrames[^1],new short[480]);
resetEngine.Discontinuity();
var afterReset=new short[480];
resetEngine.RenderTactile(new double[TactileEvidence.Length],afterReset);
Require(afterReset.All(x=>x==0),"discontinuity retained unintended output");
Print("moving early",early); Print("moving late",late);
Console.WriteLine("PASS actual renderer direction/repeatability/movement/reset; digital only, no ML or physical claims");

SourceDirectionAudit.Run();
