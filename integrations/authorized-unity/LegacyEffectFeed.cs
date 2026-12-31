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
    public enum ProducerDropReason { GateUnavailable, QueueCapacity, TerminalMailboxCapacity, WriterAge, UnavailableRace, WriterOrphan, WriterAbandoned }
    public enum ProducerDropKind { Start, Update, Stop, Pulse, RuntimeHealth }
    public enum ProducerCallKind { Measurement, Stop, Pulse, RuntimeHealth }
    public sealed class LegacyEffectFeed : IDisposable
    {
        const long FileLimit=8000000;
        // Some Unity 2018 players use the older .NET 3.5 scripting
        // profile without BlockingCollection or Volatile. Keep the same
        // strict bounded queue and avoid waiting on the game update thread.
        readonly Queue<Record> queue=new Queue<Record>(128);
        readonly object gate=new object();
        // Terminal records are actual producer Stop requests, not synthetic
        // completion. Reserve normal queue space and an independent bounded
        // lock-free mailbox when the game update thread cannot acquire gate.
        const int StopLimit=64;
        Record pendingStops;
        int pendingStopCount;
        readonly Queue<Record> drainedStops=new Queue<Record>(StopLimit);
        readonly Thread thread;readonly FileStream file;readonly SinglePublisher single;readonly int publisherThreadId;readonly bool advertiseOwnership;readonly string adapter,runtimeSession;
        int closing,dropped,failed;long next,epoch,sequence,enqueueOrder,lastPulse=-1000,lastMeasured=-1000;
        bool measuredOwnership;long lastRuntimeHealth=-1000;
        readonly Stopwatch clock=Stopwatch.StartNew();
        public int Dropped { get { return Interlocked.CompareExchange(ref dropped,0,0); } }
        public bool Failed { get { return Interlocked.CompareExchange(ref failed,0,0)!=0; } }
        // Fixed-size diagnostics; no logging, allocation or extra locks in Add.
        readonly int[] dropCounts=new int[35];
        // Distinct accounting populations. A wrong-thread API call is not a
        // queue record (a legal-thread call may be invalid or a no-op). Add
        // attempts and admissions are not records subsequently written.
        readonly long[] wrongPublisherCalls=new long[4];
        readonly long[] attemptedRecords=new long[5],acceptedRecords=new long[5],unavailableAdmissions=new long[5];
        int queueHighWater,terminalMailboxHighWater,writerCompleted,recoveredStarts;
        public int QueueHighWater { get {return Interlocked.CompareExchange(ref queueHighWater,0,0);} }
        public int TerminalMailboxHighWater { get {return Interlocked.CompareExchange(ref terminalMailboxHighWater,0,0);} }
        public bool DropDiagnosticsFinal { get {return Interlocked.CompareExchange(ref writerCompleted,0,0)!=0;} }
        public int RecoveredStarts { get {return Interlocked.CompareExchange(ref recoveredStarts,0,0);} }
        public int GetDropCount(ProducerDropReason reason,ProducerDropKind kind)
        {
            if((int)reason<0||(int)reason>=7||(int)kind<0||(int)kind>=5)throw new ArgumentOutOfRangeException();
            return Interlocked.CompareExchange(ref dropCounts[(int)reason*5+(int)kind],0,0);
        }
        static long Total(long[] counters)
        {long total=0;for(int i=0;i<counters.Length;i++)total+=Interlocked.Read(ref counters[i]);return total;}
        public long AttemptedRecords {get{return Total(attemptedRecords);}}
        public long AcceptedRecords {get{return Total(acceptedRecords);}}
        public long UnavailableAdmissions {get{return Total(unavailableAdmissions);}}
        public long WrongPublisherCalls {get{return Total(wrongPublisherCalls);}}
        static long ReadRecordCount(long[] counts,ProducerDropKind kind)
        {if((int)kind<0||(int)kind>=5)throw new ArgumentOutOfRangeException("kind");return Interlocked.Read(ref counts[(int)kind]);}
        public long GetAttemptedRecordCount(ProducerDropKind kind){return ReadRecordCount(attemptedRecords,kind);}
        public long GetAcceptedRecordCount(ProducerDropKind kind){return ReadRecordCount(acceptedRecords,kind);}
        public long GetUnavailableAdmissionCount(ProducerDropKind kind){return ReadRecordCount(unavailableAdmissions,kind);}
        public long GetWrongPublisherCallCount(ProducerCallKind kind)
        {if((int)kind<0||(int)kind>=4)throw new ArgumentOutOfRangeException("kind");return Interlocked.Read(ref wrongPublisherCalls[(int)kind]);}
        bool RefuseUnavailable(ProducerDropKind kind){Interlocked.Increment(ref unavailableAdmissions[(int)kind]);return false;}
        bool AcceptRecord(ProducerDropKind kind){Interlocked.Increment(ref acceptedRecords[(int)kind]);return true;}
        // Never inspect Voice state or compute/allocate a Record from an
        // unauthorized publisher. Keep the API-level rejection separate.
        bool RequirePublisher(ProducerCallKind kind)
        {if(PublisherAllowed)return true;Interlocked.Increment(ref wrongPublisherCalls[(int)kind]);return false;}
        static void HighWater(ref int target,int value)
        {
            int prior=Interlocked.CompareExchange(ref target,0,0);
            // Counter range is bounded by capacities, monotonically increases.
            while(value>prior){int actual=Interlocked.CompareExchange(ref target,value,prior);if(actual==prior)return;prior=actual;}
        }
        static ProducerDropKind RecordKind(Record r)=>r.RuntimeHealth?ProducerDropKind.RuntimeHealth:r.Pulse?ProducerDropKind.Pulse:
            r.Phase=="Stop"?ProducerDropKind.Stop:r.Phase=="Start"?ProducerDropKind.Start:ProducerDropKind.Update;
        void Drop(Record r,ProducerDropReason reason)
        {
            ProducerDropKind kind=RecordKind(r);
            Interlocked.Increment(ref dropCounts[(int)reason*5+(int)kind]);Interlocked.Increment(ref dropped);
        }
        public string DropDiagnostics()
        {
            var b=new StringBuilder(160);b.Append("settled=").Append(DropDiagnosticsFinal).Append(" failed=").Append(Failed)
                .Append(" total=").Append(Dropped).Append(" queueHighWater=").Append(QueueHighWater).Append(" terminalHighWater=").Append(TerminalMailboxHighWater).Append(" recoveredStarts=").Append(RecoveredStarts)
                .Append(" attemptedRecords=").Append(AttemptedRecords).Append(" acceptedRecords=").Append(AcceptedRecords)
                .Append(" unavailableAdmissions=").Append(UnavailableAdmissions).Append(" wrongPublisherCalls=").Append(WrongPublisherCalls);
            for(int i=0;i<7;i++)for(int j=0;j<5;j++){
                int count=GetDropCount((ProducerDropReason)i,(ProducerDropKind)j);
                if(count!=0)b.Append(' ').Append((ProducerDropReason)i).Append('.').Append((ProducerDropKind)j).Append('=').Append(count);
            }
            for(int i=0;i<5;i++)
            {
                var kind=(ProducerDropKind)i;
                long attempted=GetAttemptedRecordCount(kind),accepted=GetAcceptedRecordCount(kind),unavailable=GetUnavailableAdmissionCount(kind);
                if(attempted!=0)b.Append(" Attempted.").Append(kind).Append('=').Append(attempted);
                if(accepted!=0)b.Append(" Accepted.").Append(kind).Append('=').Append(accepted);
                if(unavailable!=0)b.Append(" AdmissionUnavailable.").Append(kind).Append('=').Append(unavailable);
            }
            for(int i=0;i<4;i++)
            {
                var kind=(ProducerCallKind)i;long wrong=GetWrongPublisherCallCount(kind);
                if(wrong!=0)b.Append(" WrongPublisherThread.").Append(kind).Append('=').Append(wrong);
            }
            return b.ToString();
        }

        sealed class Record
        {
            public string Id;public long Instance,Stamp,Order;public string Phase;public PhysicalEffect Category;
            public double Level,Confidence;public double? Pan;public double[] Spectrum;public bool Pulse,PrecedeWithPulse;
            public bool RuntimeHealth;public long UtcMilliseconds;public bool Discover;public string Name,Hint;public double[] Source,Listener,Right;public Record NextStop;public Voice Origin;
        }
        // SPSC is explicitly enabled only by a caller with a verified single
        // game-thread publisher. Construction itself may occur off-thread.
        // Never automatically assume that every exporter is single-producer.
        sealed class SinglePublisher : IDisposable
        {
            const int Capacity=192;
            readonly Record[] ring=new Record[Capacity];
            readonly bool[] overflow=new bool[Capacity];
            readonly AutoResetEvent available=new AutoResetEvent(false);
            long head,tail;
            int mainCount,stopCount,admission,closeRequested;
            // admission: 0 idle; 1 publication in progress; 2 closing idle;
            // 3 closing with admitted publication still in progress.
            static long Read(ref long value){return Interlocked.CompareExchange(ref value,0,0);}
            static int Read(ref int value){return Interlocked.CompareExchange(ref value,0,0);}
            internal bool Begin()
            {
                if(Read(ref closeRequested)!=0)return false;
                return Interlocked.CompareExchange(ref admission,1,0)==0;
            }
            internal void End()
            {
                if(Interlocked.CompareExchange(ref admission,0,1)==3)
                    Interlocked.Exchange(ref admission,2);
            }
            internal void Close()
            {
                Interlocked.Exchange(ref closeRequested,1);
                int state=Read(ref admission);
                while(state<2)
                {
                    int seen=Interlocked.CompareExchange(ref admission,state+2,state);
                    if(seen==state)return;
                    state=seen;
                }
            }
            internal bool ProducerSettled {get{return Read(ref admission)==2;}}
            internal bool Settled {get{return ProducerSettled&&Read(ref head)==Read(ref tail);}}
            internal bool Publish(Record record,bool terminal,out ProducerDropReason reason,out int occupancy,out bool terminalOverflow)
            {
                occupancy=0;terminalOverflow=false;reason=ProducerDropReason.QueueCapacity;
                int main=Read(ref mainCount);
                if(main>=(terminal?128:96))
                {
                    if(!terminal)return false;
                    terminalOverflow=true;
                    reason=ProducerDropReason.TerminalMailboxCapacity;
                    if(Read(ref stopCount)>=StopLimit)return false;
                }
                long write=Read(ref tail);
                // Independently protect actual slot reuse; the consumer may
                // have decremented a logical count but not released head yet.
                if(write-Read(ref head)>=Capacity)return false;
                int slot=(int)(write%Capacity);
                ring[slot]=record;overflow[slot]=terminalOverflow;
                occupancy=terminalOverflow?Interlocked.Increment(ref stopCount):Interlocked.Increment(ref mainCount);
                Interlocked.Exchange(ref tail,write+1);
                return true;
            }
            internal void Signal(){available.Set();}
            internal int Drain(Record[] batch)
            {
                int count=0;
                while(count<batch.Length)
                {
                    long read=Read(ref head);
                    if(read==Read(ref tail))break;
                    int slot=(int)(read%Capacity);
                    batch[count++]=ring[slot];ring[slot]=null;
                    if(overflow[slot])Interlocked.Decrement(ref stopCount);
                    else Interlocked.Decrement(ref mainCount);
                    overflow[slot]=false;
                    Interlocked.Exchange(ref head,read+1);
                }
                return count;
            }
            internal int Take(Record[] batch)
            {
                int count;
                while((count=Drain(batch))==0&&!Settled)available.WaitOne(10);
                return count;
            }
            public void Dispose(){available.Close();}
        }
        bool PublisherAllowed {get{return single==null||Thread.CurrentThread.ManagedThreadId==publisherThreadId;}}
        public LegacyEffectFeed(string newPath,bool advertiseOwnership=true,string adapter="Generic",string runtimeSession=null,Func<FileStream,bool> verifyOpened=null,int singlePublisherThreadId=0)
        {
            if(adapter!="Generic"&&adapter!="FmodStudio")throw new ArgumentException("Unsupported legacy source adapter");
            if(runtimeSession!=null)
            {
                if(runtimeSession.Length!=32)throw new ArgumentException("Invalid runtime session nonce");
                foreach(char c in runtimeSession)if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))throw new ArgumentException("Invalid runtime session nonce");
                if(advertiseOwnership)throw new ArgumentException("Runtime health is not complete coverage");
            }
            if(singlePublisherThreadId<0)throw new ArgumentOutOfRangeException("singlePublisherThreadId");
            publisherThreadId=singlePublisherThreadId;
            this.runtimeSession=runtimeSession;
            this.adapter=adapter;
            this.advertiseOwnership=advertiseOwnership;
            file=new FileStream(newPath,FileMode.CreateNew,FileAccess.Write,FileShare.Read,4096);
            try
            {
                // Optional handoff client ensures a fresh granted path and
                // verifies the actual opened file handle before any writer
                // starts. Legacy explicitly configured routes are unchanged.
                if(verifyOpened!=null&&!verifyOpened(file))throw new UnauthorizedAccessException("Runtime feed path or authorization changed.");
                if(publisherThreadId!=0)single=new SinglePublisher();
                thread=new Thread(Write){IsBackground=true,Name="HapticBridge effects writer"};
                thread.Start();
            }catch{if(single!=null)single.Dispose();file.Dispose();throw;}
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
            ProducerDropKind kind=RecordKind(r);
            Interlocked.Increment(ref attemptedRecords[(int)kind]);
            if(!PublisherAllowed||Interlocked.CompareExchange(ref closing,0,0)!=0||Failed)return RefuseUnavailable(kind);
            if(single!=null)
            {
                if(!single.Begin())return RefuseUnavailable(kind);
                try
                {
                    if(Failed)return RefuseUnavailable(kind);
                    ProducerDropReason cause;int occupancy;bool overflow;
                    if(!single.Publish(r,r.Phase=="Stop",out cause,out occupancy,out overflow))
                    {Drop(r,cause);return false;}
                    if(overflow)HighWater(ref terminalMailboxHighWater,occupancy);
                    else HighWater(ref queueHighWater,occupancy);
                    single.Signal();
                    return AcceptRecord(kind);
                }finally{single.End();}
            }
            bool terminal=r.Phase=="Stop";
            r.Order=Interlocked.Increment(ref enqueueOrder);
            ProducerDropReason reason=ProducerDropReason.GateUnavailable;
            if(Monitor.TryEnter(gate))
            {
                try{
                    if(Interlocked.CompareExchange(ref closing,0,0)!=0||Failed)return RefuseUnavailable(kind);
                    // A burst of ordinary measurement updates must not
                    // consume all available terminal-record capacity.
                    if(queue.Count<(terminal?128:96)){queue.Enqueue(r);HighWater(ref queueHighWater,queue.Count);Monitor.Pulse(gate);return AcceptRecord(kind);}
                    reason=ProducerDropReason.QueueCapacity;
                }finally{Monitor.Exit(gate);}
            }
            if(terminal&&Interlocked.CompareExchange(ref closing,0,0)==0&&!Failed)
            {
                int count=Interlocked.Increment(ref pendingStopCount);
                if(count<=StopLimit)
                {
                    HighWater(ref terminalMailboxHighWater,count);
                    Record head;
                    do{
                        head=Interlocked.CompareExchange<Record>(ref pendingStops,null,null);
                        r.NextStop=head;
                    }while(Interlocked.CompareExchange<Record>(ref pendingStops,r,head)!=head);
                    return AcceptRecord(kind);
                }
                Interlocked.Decrement(ref pendingStopCount);reason=ProducerDropReason.TerminalMailboxCapacity;
            }
            else if(terminal)reason=ProducerDropReason.UnavailableRace;
            Drop(r,reason);return false;
        }
        int TakeBatch(Record[] batch)
        {
            if(single!=null)return single.Take(batch);
            lock(gate)
            {
                while(queue.Count==0&&drainedStops.Count==0&&Interlocked.CompareExchange<Record>(ref pendingStops,null,null)==null&&Interlocked.CompareExchange(ref closing,0,0)==0)
                    Monitor.Wait(gate,10);
                // Move the concurrent terminal mailbox into a private
                // FIFO, then merge by producer order. A continuously busy
                // ordinary queue cannot starve earlier terminal requests.
                Record head=Interlocked.Exchange<Record>(ref pendingStops,null),reverse=null;
                while(head!=null){Record next=head.NextStop;head.NextStop=reverse;reverse=head;head=next;}
                while(reverse!=null){Record next=reverse.NextStop;reverse.NextStop=null;drainedStops.Enqueue(reverse);reverse=next;}
                int count=0;
                while(count<batch.Length&&(queue.Count!=0||drainedStops.Count!=0))
                {
                    if(queue.Count!=0&&(drainedStops.Count==0||queue.Peek().Order<drainedStops.Peek().Order))
                        batch[count++]=queue.Dequeue();
                    else {Interlocked.Decrement(ref pendingStopCount);batch[count++]=drainedStops.Dequeue();}
                }
                return count;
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
            if(!RequirePublisher(ProducerCallKind.Pulse)||!advertiseOwnership||!measuredOwnership)return;
            long now=clock.ElapsedMilliseconds;
            if(!verifiedHealthyIdle&&now-lastMeasured>=100){measuredOwnership=false;return;}
            TryHeartbeat(now);
        }
        // Partial runtime adapter session health; not a complete-feed marker.
        // Caller invokes only after a successful live scan of its runtime. If
        // the scan is not truly idle, require recent accepted measurement;
        // the writer additionally requires a positive spectrum actually written.
        public void RuntimeHealth(bool verifiedHealthyIdle=false)
        {
            if(!RequirePublisher(ProducerCallKind.RuntimeHealth)||runtimeSession==null||!measuredOwnership)return;
            long now=clock.ElapsedMilliseconds;
            if(now-lastRuntimeHealth<250||(!verifiedHealthyIdle&&now-lastMeasured>=100))return;
            const long unixEpochTicks=621355968000000000L;
            long utcMilliseconds=(DateTime.UtcNow.Ticks-unixEpochTicks)/TimeSpan.TicksPerMillisecond;
            if(Add(new Record{RuntimeHealth=true,Stamp=now,UtcMilliseconds=utcMilliseconds}))lastRuntimeHealth=now;
        }
        public Voice CreateVoice(string id,PhysicalEffect category)
        {
            if(!ValidId(id)||!Enum.IsDefined(typeof(PhysicalEffect),category))throw new ArgumentException("Unknown physical effect");
            return new Voice(this,id,category,null,null);
        }
        public Voice CreateDiscoveredVoice(string stableId,string sourceName,string sourceHint=null)
        {
            if(!ValidId(stableId))throw new ArgumentException("Invalid stable event identity");
            return new Voice(this,stableId,PhysicalEffect.Unknown,NormalizeMetadata(sourceName),NormalizeMetadata(sourceHint));
        }
        // Runtime clip names commonly contain bracketed record IDs or clone
        // suffixes. Preserve those authored tokens instead of throwing the
        // whole observation away. Keep the existing consumer character set
        // and input bound; only known formatting separators become spaces.
        // Control characters, quotes, escapes and other unfamiliar symbols
        // still reject the field. This text is never a category or identity.
        static string NormalizeMetadata(string s)
        {
            if(string.IsNullOrEmpty(s)||s.Length>128)return null;
            bool changed=false;
            var result=new StringBuilder(s.Length);
            foreach(char original in s)
            {
                char c=original;
                if(c=='['||c==']'||c=='('||c==')'||c=='='||c==','){c=' ';changed=true;}
                if(!(char.IsLetterOrDigit(c)||c==' '||c==':'||c=='/'||c=='.'||c=='-'||c=='_'||c=='{'||c=='}'))return null;
                if(c==' '&&(result.Length==0||result[result.Length-1]==' '))continue;
                result.Append(c);
            }
            if(!changed)return s; // preserve existing valid names exactly
            if(result.Length>0&&result[result.Length-1]==' ')result.Length--;
            return result.Length==0?null:result.ToString();
        }
        static bool ValidVector(double[] v)
        {
            if(v==null||v.Length!=3)return false;
            foreach(double x in v)if(double.IsNaN(x)||double.IsInfinity(x)||Math.Abs(x)>1000000)return false;
            return true;
        }
        public sealed class Voice : IDisposable
        {
            readonly LegacyEffectFeed owner;readonly string id;readonly PhysicalEffect category;readonly string sourceName,sourceHint;
            long instance,lastStart=-1000;bool started,measured;
            // Writer-only state, tied to this existing voice (no unbounded map).
            internal long WrittenInstance;
            internal Voice(LegacyEffectFeed owner,string id,PhysicalEffect category,string sourceName,string sourceHint){this.owner=owner;this.id=id;this.category=category;this.sourceName=sourceName;this.sourceHint=sourceHint;}
            public bool Update(double level,double confidence,double? pan,double[] spectrum,bool verifiedSilence=false){return owner.RequirePublisher(ProducerCallKind.Measurement)&&Publish(level,confidence,pan,spectrum,null,null,null,verifiedSilence);}
            public bool UpdatePositioned(double level,double confidence,double[] spectrum,double[] source,double[] listener,double[] right,bool verifiedSilence=false)
            {
                if(!owner.RequirePublisher(ProducerCallKind.Measurement)||!ValidVector(source)||!ValidVector(listener)||!ValidVector(right))return false;
                double norm=right[0]*right[0]+right[1]*right[1]+right[2]*right[2];if(norm<.5||norm>1.5)return false;
                return Publish(level,confidence,null,spectrum,source,listener,right,verifiedSilence);
            }
            bool Publish(double level,double confidence,double? pan,double[] spectrum,double[] source,double[] listener,double[] right,bool verifiedSilence)
            {
                if(!owner.PublisherAllowed||!Unit(level)||!Unit(confidence)||(pan.HasValue&&!(pan.Value>=-1&&pan.Value<=1))||!ValidSpectrum(spectrum))return false;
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
                bool accepted=owner.Add(new Record{Origin=this,Id=id,Instance=instance,Stamp=now,Phase=start?"Start":"Update",Category=category,PrecedeWithPulse=pulse,
                    Level=level,Confidence=pan.HasValue||source!=null?confidence:Math.Min(.25,confidence),Pan=pan,Spectrum=spectrum==null?null:(double[])spectrum.Clone(),
                    Discover=category==PhysicalEffect.Unknown,Name=sourceName,Hint=sourceHint,Source=source,Listener=listener,Right=right});
                if(accepted){
                    started=true;if(start)lastStart=now;
                    if(validSpectrum){measured=true;owner.measuredOwnership=true;owner.lastMeasured=now;if(pulse)owner.lastPulse=now;}
                    else if(measured&&verifiedSilence&&level==0)owner.lastMeasured=now;
                }return accepted;
            }
            public void Stop()
            {
                if(!owner.RequirePublisher(ProducerCallKind.Stop))return;
                if(started)owner.Add(new Record{Origin=this,Id=id,Instance=instance,Phase="Stop",Category=category,Stamp=owner.clock.ElapsedMilliseconds,Discover=category==PhysicalEffect.Unknown,Name=sourceName,Hint=sourceHint});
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
            Record[] batch=new Record[16];
            try
            {
                using(var stream=new StreamWriter(file,new UTF8Encoding(false)))
                {
                    long written=0,runtimeSequence=0;bool runtimeMeasurementWritten=false;Action begin=()=>{stream.Flush();file.SetLength(0);file.Position=0;
                        string header="{\"HapticBridgeEpoch\":"+Int(++epoch)+"}";stream.WriteLine(header);stream.Flush();written=Encoding.UTF8.GetByteCount(header+stream.NewLine);};
                    begin();int count;
                    while((count=TakeBatch(batch))!=0)
                    {
                        for(int index=0;index<count;index++)
                        {
                            Record r=batch[index];batch[index]=null;
                            if(clock.ElapsedMilliseconds-r.Stamp>100&&r.Phase!="Stop"){Drop(r,ProducerDropReason.WriterAge);continue;}
                            // The producer accepts queue entries before their
                            // asynchronous age check. The first Start may
                            // subsequently age out. Never publish an orphan
                            // Stop or metadata Update. A fresh positive measured
                            // Update can instead explicitly establish its own
                            // same-instance Start, with original timing/data.
                            if(r.Origin!=null&&r.Origin.WrittenInstance!=r.Instance&&r.Phase!="Start")
                            {
                                if(r.Phase=="Update"&&r.Level>0&&r.Spectrum!=null)
                                {r.Phase="Start";Interlocked.Increment(ref recoveredStarts);}
                                else{Drop(r,ProducerDropReason.WriterOrphan);continue;}
                            }
                            string line;
                            if(r.RuntimeHealth)
                            {
                                if(!runtimeMeasurementWritten)continue;
                                line="{\"HapticBridgeRuntimeHealth\":1,\"Nonce\":\""+runtimeSession+"\",\"Sequence\":"+Int(++runtimeSequence)+",\"UtcMilliseconds\":"+Int(r.UtcMilliseconds)+"}";
                            }
                            else if(r.Pulse)line="{\"HapticBridgeEffectsAlive\":1}";
                            else
                            {
                                var b=new StringBuilder(512);b.Append("{\"Version\":").Append(r.Discover?3:r.Spectrum==null?1:2).Append(",\"Adapter\":\"").Append(adapter).Append("\",\"Sequence\":").Append(Int(++sequence))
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
                                    b.Append(",\"Bus\":null,\"SourceHint\":");
                                    if(r.Hint==null)b.Append("null");else b.Append('\"').Append(r.Hint).Append('\"');
                                    b.Append(",\"Spatial\":").Append(r.Source!=null?"true":"null").Append('}');
                                }
                                if(r.Spectrum!=null){b.Append(",\"Spectrum\":[");for(int i=0;i<14;i++){if(i!=0)b.Append(',');b.Append(Number(r.Spectrum[i]));}b.Append(']');}
                                line=b.Append('}').ToString();
                            }
                            if(r.PrecedeWithPulse)line="{\"HapticBridgeEffectsAlive\":1}"+stream.NewLine+line;
                            int bytes=Encoding.UTF8.GetByteCount(line+stream.NewLine);if(written+bytes>FileLimit)begin();
                            stream.WriteLine(line);written+=bytes;
                            if(r.Origin!=null)r.Origin.WrittenInstance=r.Phase=="Stop"?0:r.Instance;
                            if(!r.RuntimeHealth&&!r.Pulse&&r.Spectrum!=null&&r.Level>0)runtimeMeasurementWritten=true;
                        }
                        // Only already-queued records are batched; no wait
                        // for a future block. This avoids per-record flush
                        // and gate contention on the ordinary game path.
                        stream.Flush();
                    }
                }
            }
            catch(Exception)
            {
                Interlocked.Exchange(ref failed,1);
                if(single!=null)
                {
                    // Writer IO failed: prevent new admissions, let a
                    // publisher already admitted finish signalling before
                    // reclaiming. Only records never attempted are counted
                    // as abandoned; partial IO/flush remains uncertain.
                    single.Close();
                    while(!single.ProducerSettled)Thread.Sleep(1);
                    foreach(var r in batch)if(r!=null)Drop(r,ProducerDropReason.WriterAbandoned);
                    int count;
                    while((count=single.Drain(batch))!=0)
                        for(int i=0;i<count;i++){Drop(batch[i],ProducerDropReason.WriterAbandoned);batch[i]=null;}
                }
            }
            finally
            {
                if(single!=null)single.Dispose();
                Interlocked.Exchange(ref writerCompleted,1);
            }
        }
        public void Dispose()
        {
            if(Interlocked.Exchange(ref closing,1)!=0)return;
            if(single!=null)single.Close();
            else lock(gate){Monitor.PulseAll(gate);}
            // Do not freeze a game's shutdown if filesystem IO stalls. The
            // background writer owns and closes its file in its own finally.
            if(!thread.Join(1000))Interlocked.Exchange(ref failed,1);
        }
    }
}
