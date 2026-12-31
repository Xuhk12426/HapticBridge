// Explicitly opted-in research ONLY. Source content windows from already successful
// isolated AudioClip.GetData, never AudioSource/AudioListener output or a mix.
// Host owns authorization, exact launch provenance, lifecycle join and deletion.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace HapticBridge.AuthorizedUnity
{
    internal sealed class IsolatedPcmGrant
    {
        internal readonly string GameId,Build,Adapter,Fingerprint,Session,Directory,Marker,MarkerHash;
        internal readonly long ExpiresUtcMs;
        internal readonly int MaxSeconds, MarkerBytes;
        internal readonly string[] Ids;
        internal const int MaxIdentities=16,MaxMarkerBytes=8192;
        internal static long UtcMs(){return (DateTime.UtcNow.Ticks-621355968000000000L)/TimeSpan.TicksPerMillisecond;}
        internal IsolatedPcmGrant(string game,string build,string adapter,string fingerprint,string session,string directory,string marker,string hash,long expiry,string[] ids,int maxSeconds=1,int markerBytes=0)
        {MaxSeconds=maxSeconds;MarkerBytes=markerBytes;GameId=game;Build=build;Adapter=adapter;Fingerprint=fingerprint;Session=session;Directory=directory;Marker=marker;MarkerHash=hash;ExpiresUtcMs=expiry;Ids=ids;}
        static bool PlainPath(string path)
        {
            for(string p=path;!string.IsNullOrEmpty(p);p=Path.GetDirectoryName(p))
                if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)return false;
            return true;
        }
        static bool Safe(string s,int max)
        {
            if(string.IsNullOrEmpty(s)||s.Length>max)return false;
            foreach(char c in s)if(!(c>='a'&&c<='z'||c>='A'&&c<='Z'||c>='0'&&c<='9'||c=='.'||c=='_'||c=='-'||c=='+'))return false;
            return true;
        }
        static bool Hex(string s)
        {
            if(s==null||s.Length!=64)return false;
            foreach(char c in s)if(!(c>='0'&&c<='9'||c>='A'&&c<='F'))return false;
            return true;
        }
        static string Sha(byte[] b)
        {using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(b)).Replace("-","");}
        internal static string SessionFor(Guid launch)
        {
            using(var h=SHA256.Create())
            {
                var bytes=h.ComputeHash(Encoding.ASCII.GetBytes("HB-context-v1/"+launch.ToString("N")));
                var first=new byte[16];Array.Copy(bytes,first,16);
                return new Guid(first).ToString("N");
            }
        }
        static byte[] ReadBounded(string marker)
        {
            if(!PlainPath(marker))return null;
            using(var f=new FileStream(marker,FileMode.Open,FileAccess.Read,FileShare.Read))
            {
                if(f.Length<=0||f.Length>MaxMarkerBytes)return null;
                var b=new byte[(int)f.Length];int done=0;
                while(done<b.Length){int n=f.Read(b,done,b.Length-done);if(n<=0)return null;done+=n;}
                return f.ReadByte()==-1?b:null;
            }
        }
        internal static IsolatedPcmGrant Open(string feed,string expectedHash,long now)
        {
            try
            {
                if(!Hex(expectedHash)||!BitConverter.IsLittleEndian||string.IsNullOrEmpty(feed)||!Path.IsPathRooted(feed))return null;
                string path=Path.GetFullPath(feed),name=Path.GetFileNameWithoutExtension(path);
                Guid launch;
                if(Path.GetExtension(path)!=".jsonl"||!Guid.TryParseExact(name,"N",out launch)||launch==Guid.Empty||name!=launch.ToString("N"))return null;
                string directory=Path.Combine(Path.GetDirectoryName(path),"isolated-pcm"),marker=Path.Combine(directory,"grant.txt");
                if(!DirectoryExistsPlain(directory))return null;
                // A launch gets a newly allocated private directory, never
                // overwrite or adopt files from any earlier capture run.
                foreach(string entry in System.IO.Directory.EnumerateFileSystemEntries(directory))
                    if(!string.Equals(entry,marker,StringComparison.Ordinal))return null;
                byte[] bytes=ReadBounded(marker);
                if(bytes==null||Sha(bytes)!=expectedHash)return null;
                foreach(byte b in bytes)if(b>127||b==13||b==0)return null;
                string[] lines=Encoding.ASCII.GetString(bytes).Split('\n');
                int maxSeconds;
                if(lines.Length==9&&lines[0]=="HBIPCM-GRANT-1"&&lines[8]=="")maxSeconds=1;
                else if(lines.Length==10&&lines[0]=="HBIPCM-GRANT-2"&&lines[8]=="2"&&lines[9]=="")maxSeconds=2;
                else return null;
                if(!Safe(lines[1],128)||!Safe(lines[2],192)||lines[3]!="Generic"||!Hex(lines[4])||lines[5]!=SessionFor(launch))return null;
                long expiry;
                if(!long.TryParse(lines[6],NumberStyles.None,CultureInfo.InvariantCulture,out expiry)||expiry<=now||expiry-now>3600000)return null;
                var ids=lines[7].Split(',');var used=new HashSet<string>(StringComparer.Ordinal);
                if(ids.Length<1||ids.Length>MaxIdentities)return null;
                foreach(string id in ids)
                    if(!Safe(id,128)||!id.StartsWith("unity.",StringComparison.Ordinal)||id.StartsWith("unity.session.",StringComparison.Ordinal)||!used.Add(id))return null;
                return new IsolatedPcmGrant(lines[1],lines[2],lines[3],lines[4],lines[5],directory,marker,expectedHash,expiry,ids,maxSeconds,maxSeconds==2?bytes.Length:0);
            }
            catch(Exception){return null;}
        }
        static bool DirectoryExistsPlain(string directory)=>System.IO.Directory.Exists(directory)&&PlainPath(directory);
        // Worker only. Consent is not a security attestation by the sender;
        // the host must independently authorize/pin the selected launch.
        internal bool StillValid(long now)
        {
            try
            {
                if(now>=ExpiresUtcMs||!DirectoryExistsPlain(Directory))return false;
                byte[] bytes=ReadBounded(Marker);
                return bytes!=null&&Sha(bytes)==MarkerHash;
            }catch(Exception){return false;}
        }
    }

    internal enum PcmTermination { DurationCap=1,ClipEof=2,VoiceStop=3,Gap=4 }

    internal sealed class IsolatedClipPcmCapture
    {
        const int SlotCount=4,MaxSamples=192000*2,HeaderReserve=2048,CompletionReserve=4096;
        const long DiskLimit=8L*1024*1024;
        readonly IsolatedPcmGrant grant;
        readonly int thread;
        readonly Func<long> now;
        readonly Dictionary<string,Entry> sources=new Dictionary<string,Entry>(StringComparer.Ordinal);
        readonly Slot[] slots=new Slot[SlotCount];
        readonly Thread worker;
        volatile bool closing,discard,done;
        long reserved=CompletionReserve;
        int retained,unavailable,invalid;
        internal int Retained=>Interlocked.CompareExchange(ref retained,0,0);
        internal int Unavailable=>Interlocked.CompareExchange(ref unavailable,0,0);
        internal int Invalid=>Interlocked.CompareExchange(ref invalid,0,0);
        internal bool Done=>done;
        sealed class Entry
        {
            internal readonly string Id;
            internal WeakReference Clip;
            internal volatile bool Conflict;
            internal bool Attempted;
            // These are worker-only paths. No game-thread file I/O.
            internal string File;
            internal long FileBytes;
            internal Entry(string id){Id=id;}
        }
        sealed class Slot
        {
            // 0 idle; 1 filling (game thread); 2 ready; 3 worker owns.
            internal int State;
            internal readonly float[] Buffer=new float[MaxSamples];
            internal Lease Owner;
            internal Entry Entry;
            internal long Reservation;
            internal long Instance;
            internal int Rate,Channels,ClipFrames,Start=-1,Frames,Capacity,Windows,LastOffset;
            internal PcmTermination End;
            internal double FirstDsp,LastDsp;
            internal long FirstUtc,LastUtc;
            internal float Pitch,Volume,Listener,Gain;
        }
        internal sealed class Lease
        {
            readonly IsolatedClipPcmCapture parent;
            readonly Slot slot;readonly Entry entry;
            internal Lease(IsolatedClipPcmCapture parent,object slot){this.parent=parent;this.slot=(Slot)slot;entry=this.slot.Entry;}
            internal void Offer(long instance,int offset,int valid,float[] pcm,double dsp,float pitch,float volume,float listener,float gain)
            {try{parent.Offer(this,slot,instance,offset,valid,pcm,dsp,pitch,volume,listener,gain);}catch(Exception){Invalidate();}}
            internal void Finish(PcmTermination reason){parent.Finish(this,slot,reason);}
            internal void Gap(){if(parent.Owns(this,slot)&&slot.Start>=0)Finish(PcmTermination.Gap);}
            internal void Invalidate(){parent.Invalidate(this,slot,entry);}
        }
        internal IsolatedClipPcmCapture(IsolatedPcmGrant grant,int mainThread,Func<long> clock=null)
        {
            if(grant==null)throw new ArgumentNullException(nameof(grant));
            if(grant.MaxSeconds!=1&&grant.MaxSeconds!=2||grant.MarkerBytes<0||grant.MarkerBytes>IsolatedPcmGrant.MaxMarkerBytes)throw new ArgumentException("Invalid capture limit",nameof(grant));
            this.grant=grant;thread=mainThread;now=clock??IsolatedPcmGrant.UtcMs;
            reserved=CompletionReserve+grant.MarkerBytes;
            foreach(string id in grant.Ids)sources.Add(id,new Entry(id));
            for(int i=0;i<slots.Length;i++)slots[i]=new Slot();
            worker=new Thread(Write){IsBackground=true,Name="HapticBridge isolated clip research writer"};
            worker.Start();
        }
        static bool Finite(double v)=>!double.IsNaN(v)&&!double.IsInfinity(v);
        bool Authorized()=>!closing&&!discard&&now()<grant.ExpiresUtcMs&&Thread.CurrentThread.ManagedThreadId==thread;
        bool Reserve(long n)
        {
            for(int attempt=0;attempt<4;attempt++)
            {
                long old=Interlocked.Read(ref reserved);
                if(n<=0||old>DiskLimit-n)return false;
                if(Interlocked.CompareExchange(ref reserved,old+n,old)==old)return true;
            }
            return false; // no producer spin/block
        }
        internal Lease Begin(string stableId,object exactClip,int rate,int channels,int clipFrames)
        {
            // Must be the exact already successful PlayOneShot clip object,
            // not decoded feed identity alone and never an AudioSource mix.
            if(!Authorized()||exactClip==null||stableId==null||rate<8000||rate>192000||channels<1||channels>2||clipFrames<1)return null;
            Entry e;if(!sources.TryGetValue(stableId,out e)||e.Conflict)return null;
            if(e.Clip==null)e.Clip=new WeakReference(exactClip);
            else if(!ReferenceEquals(e.Clip.Target,exactClip)){e.Conflict=true;Interlocked.Increment(ref invalid);return null;}
            if(e.Attempted)return null;
            for(int i=0;i<slots.Length;i++)
            {
                Slot s=slots[i];
                if(Interlocked.CompareExchange(ref s.State,1,0)!=0)continue;
                int capacity=Math.Min(Math.Min(checked(rate*grant.MaxSeconds),clipFrames),MaxSamples/channels);
                long budget=(long)capacity*channels*sizeof(float)+HeaderReserve;
                if(!Reserve(budget)){Interlocked.Exchange(ref s.State,0);break;}
                e.Attempted=true;s.Entry=e;s.Reservation=budget;s.Rate=rate;s.Channels=channels;s.ClipFrames=clipFrames;s.Capacity=capacity;
                s.Instance=0;s.Start=-1;s.Frames=0;s.Windows=0;s.LastOffset=0;
                s.Owner=new Lease(this,s);
                return s.Owner;
            }
            Interlocked.Increment(ref unavailable);
            return null;
        }
        bool Owns(Lease lease,Slot s)=>Thread.CurrentThread.ManagedThreadId==thread&&
            Interlocked.CompareExchange(ref s.State,1,1)==1&&ReferenceEquals(s.Owner,lease);
        void Offer(Lease lease,Slot s,long instance,int offset,int valid,float[] pcm,double dsp,float pitch,float volume,float listener,float gain)
        {
            if(!Owns(lease,s))return;
            if(!Authorized()||s.Entry.Conflict){Invalidate(lease,s);return;}
            if(instance<=0||s.Instance!=0&&s.Instance!=instance||offset<0||valid<1||valid>1024||offset>s.ClipFrames-valid||pcm==null||pcm.Length<valid*s.Channels||
                !Finite(dsp)||dsp<0||!Finite(pitch)||pitch<=0||!Finite(volume)||volume<0||!Finite(listener)||listener<0||!Finite(gain)||gain<=0||
                s.Windows>0&&(dsp<s.LastDsp||offset<s.LastOffset))
            {Invalidate(lease,s);return;}
            long utc=now();
            if(s.Windows>0&&utc<s.LastUtc){Invalidate(lease,s);return;}
            if(s.Start<0){s.Instance=instance;s.Start=offset;s.FirstDsp=dsp;s.FirstUtc=utc;s.Pitch=pitch;s.Volume=volume;s.Listener=listener;s.Gain=gain;}
            int end=s.Start+s.Frames;
            if(offset>end){Finish(lease,s,PcmTermination.Gap);return;}
            int skip=end-offset;
            if(skip<0||skip>valid){Invalidate(lease,s);return;}
            int count=Math.Min(valid-skip,s.Capacity-s.Frames);
            // Reject, never clip or normalize, any invalid native samples in
            // this read. Ignore Unity-circular GetData tail beyond valid.
            for(int i=0;i<valid*s.Channels;i++)
                if(!Finite(pcm[i])||pcm[i]<-1||pcm[i]>1){Invalidate(lease,s);return;}
            if(count>0)
            {
                Array.Copy(pcm,skip*s.Channels,s.Buffer,s.Frames*s.Channels,count*s.Channels);
                s.Frames+=count;
            }
            s.LastDsp=dsp;s.LastUtc=utc;s.LastOffset=offset;
            if(s.Windows<int.MaxValue)s.Windows++;
            if(s.Start+s.Frames==s.ClipFrames)Finish(lease,s,PcmTermination.ClipEof);
            else if(s.Frames>=s.Capacity)Finish(lease,s,PcmTermination.DurationCap);
        }
        void Invalidate(Lease lease,Slot s,Entry evidence=null)
        {
            if(Thread.CurrentThread.ManagedThreadId!=thread)return;
            if(!Owns(lease,s)){if(evidence!=null&&!evidence.Conflict){evidence.Conflict=true;Interlocked.Increment(ref invalid);}return;}
            if(!s.Entry.Conflict){s.Entry.Conflict=true;Interlocked.Increment(ref invalid);}
            s.End=PcmTermination.Gap;
            Interlocked.Exchange(ref s.State,2);
        }
        void Finish(Lease lease,Slot s,PcmTermination reason)
        {
            if(!Owns(lease,s))return;
            s.End=reason;Interlocked.Exchange(ref s.State,2);
        }
        // Called by game thread on teardown. No disk or join on gameplay.
        internal void Close(bool retain)
        {
            if(Thread.CurrentThread.ManagedThreadId!=thread)return;
            if(!retain)discard=true;
            closing=true;
            foreach(Slot s in slots)
                if(Interlocked.CompareExchange(ref s.State,1,1)==1)
                    Finish(s.Owner,s,PcmTermination.VoiceStop);
        }
        static void Field(BinaryWriter w,string s)
        {var bytes=Encoding.UTF8.GetBytes(s);w.Write(bytes.Length);w.Write(bytes);}
        bool ValidForWrite(Slot s)
        =>!discard&&!s.Entry.Conflict&&s.Instance>0&&s.Start>=0&&s.Frames>0&&s.Windows>0&&grant.StillValid(now());
        void WriteOne(Slot s,byte[] scratch)
        {
            string part=null,final=null;bool committed=false,partCreated=false;
            try
            {
                if(!ValidForWrite(s))return;
                string stem=Guid.NewGuid().ToString("N");
                part=Path.Combine(grant.Directory,stem+".part");
                final=Path.Combine(grant.Directory,stem+".hbipcm");
                long length;
                using(var f=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                {
                    partCreated=true;
                    using(var w=new BinaryWriter(f))
                    {
                    w.Write(Encoding.ASCII.GetBytes(grant.MaxSeconds==2?"HBIPCM02":"HBIPCM01"));w.Write(grant.MaxSeconds);
                    if(grant.MaxSeconds==2)w.Write(grant.MaxSeconds);
                    Field(w,grant.GameId);Field(w,grant.Build);Field(w,grant.Adapter);Field(w,grant.Fingerprint);Field(w,grant.Session);Field(w,s.Entry.Id);
                    w.Write(s.Instance);w.Write(s.Rate);w.Write(s.Channels);w.Write(s.ClipFrames);w.Write(s.Start);w.Write(s.Frames);
                    w.Write((int)s.End);w.Write(s.Windows);w.Write(s.LastOffset);w.Write(1);w.Write(1);
                    w.Write(s.FirstDsp);w.Write(s.LastDsp);w.Write(s.FirstUtc);w.Write(s.LastUtc);
                    w.Write(s.Pitch);w.Write(s.Volume);w.Write(s.Listener);w.Write(s.Gain);
                    int bytes=s.Frames*s.Channels*sizeof(float);
                    Buffer.BlockCopy(s.Buffer,0,scratch,0,bytes);w.Write(scratch,0,bytes);w.Flush();
                    length=f.Length;
                    if(length>s.Reservation)throw new InvalidDataException("Isolated PCM reservation exceeded");
                    }
                }
                if(!ValidForWrite(s))return;
                File.Move(part,final);part=null;
                // Track only files created by this writing scope. A late
                // conflict/revoke removes this artifact in the same worker.
                s.Entry.File=final;s.Entry.FileBytes=length;committed=true;
                Interlocked.Add(ref reserved,length-s.Reservation);
                Interlocked.Increment(ref retained);
            }
            catch(Exception){discard=true;Interlocked.Increment(ref invalid);}
            finally
            {
                if(partCreated&&part!=null)try{File.Delete(part);}catch(Exception){}
                if(!committed)Interlocked.Add(ref reserved,-s.Reservation);
                Array.Clear(s.Buffer,0,s.Frames*s.Channels);
                s.Owner=null;s.Entry=null;s.Frames=0;s.Reservation=0;
                Interlocked.Exchange(ref s.State,0);
            }
        }
        void RemoveInvalid()
        {
            foreach(Entry e in sources.Values)
            {
                string f=e.File;
                if(f==null||!discard&&!e.Conflict)continue;
                try{File.Delete(f);e.File=null;Interlocked.Add(ref reserved,-e.FileBytes);e.FileBytes=0;Interlocked.Decrement(ref retained);}
                catch(Exception){discard=true;}
            }
        }
        // Worker-only durable settlement marker. A process exit or absence
        // of .part files cannot establish that the asynchronous writer settled.
        // No successful completion is published on discard/revocation/fault.
        void CompleteReceipt()
        {
            string part=null,final=null;bool committed=false,partCreated=false,moved=false;
            try
            {
                if(!closing||discard||!grant.StillValid(now())){discard=true;return;}
                foreach(Slot s in slots)if(Interlocked.CompareExchange(ref s.State,0,0)!=0){discard=true;return;}
                var entries=new SortedDictionary<string,long>(StringComparer.Ordinal);
                long units=CompletionReserve+grant.MarkerBytes;
                foreach(Entry e in sources.Values)
                {
                    if(e.File==null)continue;
                    if(e.Conflict||!File.Exists(e.File)||new FileInfo(e.File).Length!=e.FileBytes){discard=true;return;}
                    entries.Add(Path.GetFileName(e.File),e.FileBytes);units+=e.FileBytes;
                }
                if(entries.Count!=Retained||units!=Interlocked.Read(ref reserved)||units>DiskLimit){discard=true;return;}
                foreach(string path in Directory.EnumerateFileSystemEntries(grant.Directory))
                    if(!string.Equals(path,grant.Marker,StringComparison.Ordinal)&&!entries.ContainsKey(Path.GetFileName(path))){discard=true;return;}
                var b=new StringBuilder(2048);
                b.Append("HBIPCM-COMPLETE-1\n").Append(grant.Session).Append('\n')
                    .Append(Retained.ToString(CultureInfo.InvariantCulture)).Append('\n')
                    .Append(Invalid.ToString(CultureInfo.InvariantCulture)).Append('\n')
                    .Append(Unavailable.ToString(CultureInfo.InvariantCulture)).Append("\nsettled=1\nnormal=1\n");
                foreach(var pair in entries)b.Append(pair.Key).Append(' ').Append(pair.Value.ToString(CultureInfo.InvariantCulture)).Append('\n');
                byte[] bytes=Encoding.ASCII.GetBytes(b.ToString());
                if(bytes.Length>CompletionReserve)throw new InvalidDataException("Completion reservation exceeded");
                part=Path.Combine(grant.Directory,"completion.part");final=Path.Combine(grant.Directory,"completion.txt");
                using(var f=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None)){partCreated=true;f.Write(bytes,0,bytes.Length);f.Flush();}
                if(discard||!grant.StillValid(now())){discard=true;return;}
                File.Move(part,final);part=null;moved=true;
                if(discard||!grant.StillValid(now())){discard=true;return;}
                committed=true;
            }
            catch(Exception){discard=true;Interlocked.Increment(ref invalid);}
            finally
            {
                if(partCreated&&part!=null)try{File.Delete(part);}catch(Exception){}
                if(moved&&!committed&&final!=null)try{File.Delete(final);}catch(Exception){}
            }
        }
        void Write()
        {
            byte[] scratch=new byte[MaxSamples*sizeof(float)];
            long checkedAt=long.MinValue;
            try
            {
                while(true)
                {
                    long t=now();
                    if(checkedAt==long.MinValue||t<checkedAt||t-checkedAt>=250){checkedAt=t;if(!grant.StillValid(t))discard=true;}
                    bool busy=false;
                    foreach(Slot s in slots)if(Interlocked.CompareExchange(ref s.State,3,2)==2){WriteOne(s,scratch);busy=true;}
                    RemoveInvalid();
                    if(closing)
                    {
                        bool pending=false;
                        foreach(Slot s in slots)if(Interlocked.CompareExchange(ref s.State,0,0)!=0){pending=true;break;}
                        if(!pending)break;
                    }
                    if(!busy)Thread.Sleep(10);
                }
            }
            catch(Exception){discard=true;Interlocked.Increment(ref invalid);RemoveInvalid();}
            finally
            {
                Array.Clear(scratch,0,scratch.Length);RemoveInvalid();
                CompleteReceipt();RemoveInvalid();done=true;
            }
        }
    }
}
