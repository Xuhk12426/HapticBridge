// Source-only producer for game-owned managed engines using older .NET APIs.
// Compiles without HapticBridge.Core, vendor code or System.Text.Json. Call
// from an authorized game update thread, never its audio mixer callback.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;

namespace HapticBridge.AuthorizedLegacy
{
    public enum PhysicalEffect { Impact, Engine, Bright, Dig, Unknown, Ambient, Dialogue, Music, Ui }
    public sealed class LegacyEffectFeed : IDisposable
    {
        const long FileLimit=8000000;
        // Some Unity 2018 players use the older .NET 3.5 scripting
        // profile without BlockingCollection or Volatile. Keep the same
        // strict bounded queue and avoid waiting on the game update thread.
        readonly Queue<Record> queue=new Queue<Record>(128);
        readonly object gate=new object();
        readonly Thread thread;readonly FileStream file;readonly bool advertiseOwnership;
        int closing,dropped,failed;long next,epoch,sequence,lastPulse=-1000,lastMeasured=-1000;
        bool measuredOwnership;
        readonly Stopwatch clock=Stopwatch.StartNew();
        public int Dropped { get { return Interlocked.CompareExchange(ref dropped,0,0); } }
        public bool Failed { get { return Interlocked.CompareExchange(ref failed,0,0)!=0; } }
        sealed class Record
        {
            public string Id;public long Instance,Stamp;public string Phase;public PhysicalEffect Category;
            public double Level,Confidence;public double? Pan;public double[] Spectrum;public bool Pulse,PrecedeWithPulse;
            public bool Discover;public string Name;public double[] Source,Listener,Right;
        }
        public LegacyEffectFeed(string newPath,bool advertiseOwnership=true)
        {
            this.advertiseOwnership=advertiseOwnership;
            file=new FileStream(newPath,FileMode.CreateNew,FileAccess.Write,FileShare.Read,4096);
            thread=new Thread(Write){IsBackground=true,Name="HapticBridge effects writer"};
            try{thread.Start();}catch{file.Dispose();throw;}
        }
        static bool ValidId(string id)
        {
            if(string.IsNullOrEmpty(id)||id.Length>64)return false;
            foreach(char c in id)if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;
            return true;
        }
        static bool Unit(double x){return x>=0&&x<=1;}
        static bool ValidSpectrum(double[] values)
        {
            if(values==null)return true;if(values.Length!=14)return false;double total=0;
            foreach(double d in values){if(!Unit(d))return false;total+=d;}return Math.Abs(total-1)<.001;
        }
        bool Add(Record r)
        {
            if(Interlocked.CompareExchange(ref closing,0,0)!=0||Failed)return false;
            if(Monitor.TryEnter(gate))
            {
                try{
                    if(Interlocked.CompareExchange(ref closing,0,0)!=0||Failed)return false;
                    if(queue.Count<128){queue.Enqueue(r);Monitor.Pulse(gate);return true;}
                }finally{Monitor.Exit(gate);}
            }
            Interlocked.Increment(ref dropped);return false;
        }
        Record Take()
        {
            lock(gate)
            {
                while(queue.Count==0&&Interlocked.CompareExchange(ref closing,0,0)==0)Monitor.Wait(gate);
                return queue.Count==0?null:queue.Dequeue();
            }
        }
        bool TryHeartbeat(long now)
        {
            if(now-lastPulse<200)return true;
            if(!Add(new Record{Pulse=true,Stamp=now}))return false;
            lastPulse=now;return true;
        }
        // A bare owner update / authored gain is not proof of source audio.
        // Require a valid isolated spectrum first. A caller may explicitly
        // prove healthy idle only after that; otherwise measurement expiry
        // stops renewals and the shared decoder can recover stereo fallback.
        public void Pulse(bool verifiedHealthyIdle=false)
        {
            if(!advertiseOwnership||!measuredOwnership)return;
            long now=clock.ElapsedMilliseconds;
            if(!verifiedHealthyIdle&&now-lastMeasured>=100){measuredOwnership=false;return;}
            TryHeartbeat(now);
        }
        public Voice CreateVoice(string id,PhysicalEffect category)
        {
            if(!ValidId(id)||!Enum.IsDefined(typeof(PhysicalEffect),category))throw new ArgumentException("Unknown physical effect");
            return new Voice(this,id,category,null);
        }
        public Voice CreateDiscoveredVoice(string stableId,string sourceName)
        {
            if(!ValidId(stableId))throw new ArgumentException("Invalid stable event identity");
            if(!ValidMetadata(sourceName))sourceName=null;
            return new Voice(this,stableId,PhysicalEffect.Unknown,sourceName);
        }
        static bool ValidMetadata(string s)
        {
            if(s==null)return true;if(s.Length==0||s.Length>128)return false;
            foreach(char c in s)if(!(char.IsLetterOrDigit(c)||c==' '||c==':'||c=='/'||c=='.'||c=='-'||c=='_'||c=='{'||c=='}'))return false;
            return true;
        }
        static bool ValidVector(double[] v)
        {
            if(v==null||v.Length!=3)return false;
            foreach(double x in v)if(double.IsNaN(x)||double.IsInfinity(x)||Math.Abs(x)>1000000)return false;
            return true;
        }
        public sealed class Voice : IDisposable
        {
            readonly LegacyEffectFeed owner;readonly string id;readonly PhysicalEffect category;readonly string sourceName;
            long instance,lastStart=-1000;bool started,measured;
            internal Voice(LegacyEffectFeed owner,string id,PhysicalEffect category,string sourceName){this.owner=owner;this.id=id;this.category=category;this.sourceName=sourceName;}
            public bool Update(double level,double confidence,double? pan,double[] spectrum,bool verifiedSilence=false){return Publish(level,confidence,pan,spectrum,null,null,null,verifiedSilence);}
            public bool UpdatePositioned(double level,double confidence,double[] spectrum,double[] source,double[] listener,double[] right,bool verifiedSilence=false)
            {
                if(!ValidVector(source)||!ValidVector(listener)||!ValidVector(right))return false;
                double norm=right[0]*right[0]+right[1]*right[1]+right[2]*right[2];if(norm<.5||norm>1.5)return false;
                return Publish(level,confidence,null,spectrum,source,listener,right,verifiedSilence);
            }
            bool Publish(double level,double confidence,double? pan,double[] spectrum,double[] source,double[] listener,double[] right,bool verifiedSilence)
            {
                if(!Unit(level)||!Unit(confidence)||(pan.HasValue&&!(pan.Value>=-1&&pan.Value<=1))||!ValidSpectrum(spectrum))return false;
                if(instance==0)instance=Interlocked.Increment(ref owner.next);
                long now=owner.clock.ElapsedMilliseconds;
                bool validSpectrum=spectrum!=null&&level>0;
                // A metadata-only/zero Start may precede first measured PCM.
                // Ownership changes reset the consumer's old voices, so
                // the first valid measured record must explicitly Start.
                bool start=!started||now-lastStart>=80||(validSpectrum&&(!measured||!owner.measuredOwnership));
                // Queue the ownership marker and source as one record: a
                // full mailbox or stale record must not grant ownership
                // without its qualifying measurement.
                bool pulse=owner.advertiseOwnership&&validSpectrum&&(!owner.measuredOwnership||now-owner.lastPulse>=200);
                bool accepted=owner.Add(new Record{Id=id,Instance=instance,Stamp=now,Phase=start?"Start":"Update",Category=category,PrecedeWithPulse=pulse,
                    Level=level,Confidence=pan.HasValue||source!=null?confidence:Math.Min(.25,confidence),Pan=pan,Spectrum=spectrum==null?null:(double[])spectrum.Clone(),
                    Discover=category==PhysicalEffect.Unknown,Name=sourceName,Source=source,Listener=listener,Right=right});
                if(accepted){
                    started=true;if(start)lastStart=now;
                    if(validSpectrum){measured=true;owner.measuredOwnership=true;owner.lastMeasured=now;if(pulse)owner.lastPulse=now;}
                    else if(measured&&verifiedSilence&&level==0)owner.lastMeasured=now;
                }return accepted;
            }
            public void Stop()
            {
                if(started)owner.Add(new Record{Id=id,Instance=instance,Phase="Stop",Category=category,Stamp=owner.clock.ElapsedMilliseconds,Discover=category==PhysicalEffect.Unknown,Name=sourceName});
                started=false;measured=false;instance=0;
            }
            public void Dispose(){Stop();}
        }
        static string Number(double n){return n.ToString("G9",CultureInfo.InvariantCulture);}
        static string Int(long n){return n.ToString(CultureInfo.InvariantCulture);}
        static void AppendVector(StringBuilder b,string key,double[] v)
        {b.Append(",\"").Append(key).Append("\":[").Append(Number(v[0])).Append(',').Append(Number(v[1])).Append(',').Append(Number(v[2])).Append(']');}
        void Write()
        {
            try
            {
                using(var stream=new StreamWriter(file,new UTF8Encoding(false)))
                {
                    long written=0;Action begin=()=>{stream.Flush();file.SetLength(0);file.Position=0;
                        string header="{\"HapticBridgeEpoch\":"+Int(++epoch)+"}";stream.WriteLine(header);stream.Flush();written=Encoding.UTF8.GetByteCount(header+stream.NewLine);};
                    begin();Record r;while((r=Take())!=null)
                    {
                        if(clock.ElapsedMilliseconds-r.Stamp>100&&r.Phase!="Stop"){Interlocked.Increment(ref dropped);continue;}
                        string line;
                        if(r.Pulse)line="{\"HapticBridgeEffectsAlive\":1}";
                        else
                        {
                            var b=new StringBuilder(512);b.Append("{\"Version\":").Append(r.Discover?3:r.Spectrum==null?1:2).Append(",\"Adapter\":\"Generic\",\"Sequence\":").Append(Int(++sequence))
                                .Append(",\"Id\":\"").Append(r.Id).Append("\",\"Instance\":").Append(Int(r.Instance)).Append(",\"Phase\":\"").Append(r.Phase)
                                .Append("\",\"Category\":\"").Append(r.Category).Append("\",\"Level\":").Append(Number(r.Level)).Append(",\"Confidence\":").Append(Number(r.Confidence));
                            if(r.Pan.HasValue)b.Append(",\"Pan\":").Append(Number(r.Pan.Value));
                            if(r.Source!=null)
                            {
                                AppendVector(b,"Source",r.Source);AppendVector(b,"Listener",r.Listener);AppendVector(b,"ListenerRight",r.Right);
                            }
                            if(r.Discover)
                            {
                                b.Append(",\"Discovery\":{\"Name\":");
                                if(r.Name==null)b.Append("null");else b.Append('\"').Append(r.Name).Append('\"');
                                b.Append(",\"Bus\":null,\"SourceHint\":null,\"Spatial\":").Append(r.Source!=null?"true":"null").Append('}');
                            }
                            if(r.Spectrum!=null){b.Append(",\"Spectrum\":[");for(int i=0;i<14;i++){if(i!=0)b.Append(',');b.Append(Number(r.Spectrum[i]));}b.Append(']');}
                            line=b.Append('}').ToString();
                        }
                        if(r.PrecedeWithPulse)line="{\"HapticBridgeEffectsAlive\":1}"+stream.NewLine+line;
                        int bytes=Encoding.UTF8.GetByteCount(line+stream.NewLine);if(written+bytes>FileLimit)begin();
                        stream.WriteLine(line);stream.Flush();written+=bytes;
                    }
                }
            }
            catch(Exception){Interlocked.Exchange(ref failed,1);}
        }
        public void Dispose()
        {
            if(Interlocked.Exchange(ref closing,1)!=0)return;
            lock(gate){Monitor.PulseAll(gate);}
            // Do not freeze a game's shutdown if filesystem IO stalls. The
            // background writer owns and closes its file in its own finally.
            if(!thread.Join(1000))Interlocked.Exchange(ref failed,1);
        }
    }
}
