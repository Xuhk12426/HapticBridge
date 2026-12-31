using System.Buffers.Binary;
using System.Text;


// Deterministic offline semantic copy only. Never applied to the renderer.
// Hann-windowed lowpass sinc, 16k mono PCM16, no RMS/peak normalization;
// a single common scale is used only when interpolation exceeds PCM range.
// Real input proof identifies the exact original offset/shape.
internal static class ResearchSemanticWave
{
    public static byte[] Convert(byte[] raw,ResearchCaptureProof p)
    {
        if(p.NativeEncoding!="f32le"||p.NativeRate is <8000 or >192000||p.NativeChannels is not (1 or 2)||
            p.NativeFrames<=0||p.NativeFrames>(long)p.NativeRate*30||p.NativeOffset<0||
            (long)p.NativeOffset+(long)p.NativeFrames*p.NativeChannels*4!=raw.LongLength)
            throw new InvalidDataException("Unsupported native source shape for reproducible semantic conversion");
        var input=new double[p.NativeFrames];double leftPower=0,rightPower=0,monoPower=0;
        float Read(int i,int c)
        {
            float x=BitConverter.Int32BitsToSingle(BinaryPrimitives.ReadInt32LittleEndian(raw.AsSpan(p.NativeOffset+(i*p.NativeChannels+c)*4,4)));
            if(!float.IsFinite(x))throw new InvalidDataException("Nonfinite original native sample");
            return x;
        }
        for(int i=0;i<input.Length;i++)
        {
            double left=Read(i,0),right=p.NativeChannels==2?Read(i,1):left;
            leftPower+=left*left;rightPower+=right*right;input[i]=(left+right)/2;monoPower+=input[i]*input[i];
        }
        // Prefer an actual stronger channel only if averaging nearly cancels.
        if(p.NativeChannels==2&&monoPower<.05*Math.Max(leftPower,rightPower))
            for(int i=0;i<input.Length;i++)input[i]=Read(i,leftPower>=rightPower?0:1);
        int frames=(int)((long)p.NativeFrames*16000/p.NativeRate);
        if(frames<=0||frames>480000)throw new InvalidDataException("Invalid semantic frame count");
        var output=new double[frames];double max=0;
        const int radius=32;
        double cutoff=.94*Math.Min(1,16000.0/p.NativeRate);
        var phases=new Dictionary<int,double[]>();
        for(int i=0;i<frames;i++)
        {
            long numerator=(long)i*p.NativeRate;int center=(int)(numerator/16000),phase=(int)(numerator%16000);
            if(p.NativeRate==16000)output[i]=input[i];
            else
            {
                if(!phases.TryGetValue(phase,out var coefficients))
                {
                    coefficients=new double[2*radius];double fractional=phase/16000.0;
                    for(int offset=-radius+1;offset<=radius;offset++)
                    {
                        double d=fractional-offset;if(Math.Abs(d)>=radius)continue;
                        double a=Math.PI*d*cutoff;
                        coefficients[offset+radius-1]=cutoff*(Math.Abs(a)<1e-12?1:Math.Sin(a)/a)*(.5+.5*Math.Cos(Math.PI*d/radius));
                    }
                    phases.Add(phase,coefficients);
                }
                double sum=0,weight=0;
                for(int j=Math.Max(0,center-radius+1);j<=Math.Min(input.Length-1,center+radius);j++)
                {double w=coefficients[j-center+radius-1];sum+=input[j]*w;weight+=w;}
                output[i]=Math.Abs(weight)>1e-12?sum/weight:0;
            }
            max=Math.Max(max,Math.Abs(output[i]));
        }
        double scale=max>32767/32768.0?32767/32768.0/max:1;
        using var stream=new MemoryStream();using var writer=new BinaryWriter(stream,Encoding.ASCII,true);
        writer.Write("RIFF"u8);writer.Write(36+frames*2);writer.Write("WAVEfmt "u8);writer.Write(16);writer.Write((short)1);writer.Write((short)1);
        writer.Write(16000);writer.Write(32000);writer.Write((short)2);writer.Write((short)16);writer.Write("data"u8);writer.Write(frames*2);
        foreach(double value in output)writer.Write((short)Math.Clamp(Math.Round(value*scale*32768),short.MinValue,short.MaxValue));
        return stream.ToArray();
    }
}
