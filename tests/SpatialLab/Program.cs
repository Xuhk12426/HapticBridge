using System.Diagnostics;
using HapticBridge.Core.Spatial;

static void Check(bool condition, string message) { if (!condition) throw new Exception(message); }
static short[] Tone(double hz, double leftGain, double rightGain, int offset = 0) {
    var x = new short[480];
    for (int i=0;i<240;i++) { double t=(offset+i)/48000d; x[2*i]=(short)(Math.Sin(2*Math.PI*hz*t)*leftGain*24000); x[2*i+1]=(short)(Math.Sin(2*Math.PI*hz*t)*rightGain*24000); }
    return x;
}
static SpatialEvent Run(SpatialEngine e, short[] x, short[] y) => e.Render(x,y);
var output = new short[480];
var silence = new SpatialEngine(SpatialProfile.Default);
var ev = Run(silence, new short[480], output);
Check(ev.Kind == Texture.Silence && ev.Confidence == 0, "silence classification");
Check(output.All(v=>v==0), "silence output");

var bass = new SpatialEngine(SpatialProfile.Default);
ev = Run(bass, Tone(70, .9, .08), output);
for(int n=1;n<24;n++) ev=Run(bass,Tone(70,.9,.08,n*240),output);
Check(ev.Pan < -.5, $"bass left pan {ev.Pan}");
Check(ev.Confidence > .1, "bass confidence");

var treble = new SpatialEngine(SpatialProfile.Default);
ev = Run(treble, Tone(1800,.05,.95), output);
Check(ev.Kind == Texture.MidHigh, $"treble classification {ev.Kind}");

var limiter = new SpatialEngine(new SpatialProfile(1,1,[new(Texture.Sustained,1,1,125)]));
for(int n=0;n<100;n++) { ev=Run(limiter,Tone(75,1,1,n*240),output); Check(output.All(v=>v>=-16000 && v<=16000),"output limiter"); }

var bench = new SpatialEngine(SpatialProfile.Default);
var input = Tone(90,.65,.4); var warm = new short[480];
for(int i=0;i<500;i++) bench.Render(input,warm);
long before=GC.GetAllocatedBytesForCurrentThread(); var sw=Stopwatch.StartNew();
for(int i=0;i<10000;i++) bench.Render(input,warm);
sw.Stop(); long allocated=GC.GetAllocatedBytesForCurrentThread()-before;
Console.WriteLine($"PASS assertions: silence, bass localization, treble classification, output bounds");
Console.WriteLine($"Benchmark 10,000 blocks: {sw.Elapsed.TotalMilliseconds:F2} ms, {sw.Elapsed.TotalMicroseconds/10000:F2} us/block, {allocated} allocated bytes");
Console.WriteLine($"Equivalent realtime budget: 5,000 us/block; utilization {sw.Elapsed.TotalMicroseconds/10000/5000*100:F3}%");

LibraryTests.Run();
var mix = new SpatialEngine(SpatialProfile.Default);
double baseline = 0;
for (int n = 0; n < 20; n++)
{
    var block = Tone(80, .45, 0, n * 240);
    var bright = Tone(2600, 0, .9, n * 240);
    for (int i = 1; i < block.Length; i += 2) block[i] = bright[i];
    baseline += block.Select((x,i) => (i%2 == 0 ? -1d : 1d)*x*x).Sum();
    ev = mix.Render(block, output);
}
Console.WriteLine($"Competing treble: broadband balance sign {Math.Sign(baseline)}, bass pan {ev.Pan:F3}");
Check(baseline > 0 && ev.Pan < -.6, "bass against treble");
