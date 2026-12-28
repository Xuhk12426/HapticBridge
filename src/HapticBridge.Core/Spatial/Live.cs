using System.Threading.Channels;
using System.Text;

namespace HapticBridge.Core.Spatial;

public sealed class LiveDig
{
    private readonly Channel<Emitter> queue=Channel.CreateBounded<Emitter>(new BoundedChannelOptions(16)
        {FullMode=BoundedChannelFullMode.DropOldest, SingleWriter=true});
    private readonly Emitter[] batch=new Emitter[16];
    public ReadOnlySpan<Emitter> Drain()
    {
        int n=0;
        while(n<batch.Length && queue.Reader.TryRead(out var item)) batch[n++]=item;
        return batch.AsSpan(0,n);
    }

    // Follow new lines only. Never send other game log content to the model or profile.
    public async Task Follow(string path,CancellationToken stop)
    {
        using var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete);
        file.Seek(0,SeekOrigin.End);
        var buf=new byte[4096];
        var line=new StringBuilder(512);
        long sequence=0;
        while(true)
        {
            await Task.Delay(10,stop);
            if(file.Length<file.Position){file.Position=0;line.Clear();}
            if(file.Length-file.Position>65536){file.Position=file.Length;line.Clear();}
            int count=await file.ReadAsync(buf,stop);
            for(int i=0;i<count;i++)
            {
                if(buf[i]!=10){if(line.Length<512)line.Append((char)buf[i]);continue;}
                string text=line.ToString().TrimEnd();line.Clear();
                int start=text.IndexOf("HB_DIG_V1 ",StringComparison.Ordinal);
                if(start<0 || !text.Contains("ACTION[Server]",StringComparison.OrdinalIgnoreCase))continue;
                try
                {
                    double pan=DigAdapter.Parse(text[start..]);
                    queue.Writer.TryWrite(new("dig",++sequence,Phase.Start,Environment.TickCount64,Sound.Dig,pan,1,.16,"HB_DIG_V1"));
                }
                catch(InvalidDataException){}
            }
        }
    }
}

public sealed class NativePriority
{
    private long until=long.MinValue;
    public bool Active(long now) => now<until;
    public bool Observe(ReadOnlySpan<short> samples,long now)
    {
        foreach(short sample in samples)
            if(sample>8 || sample< -8){until=now+300;break;}
        return Active(now);
    }
}
