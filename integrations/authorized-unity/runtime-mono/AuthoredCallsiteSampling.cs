using System;
using System.Diagnostics;
using System.Reflection;

namespace HapticBridge.AuthorizedUnity
{
    // Advisory diagnostics only. A frame proves a currently observed managed
    // stack context, not the logical origin of an async or inlined game event.
    internal enum CallsiteState { Unknown, ObservedPinnedFrame }
    internal struct CallsiteFrame
    {
        internal bool Pinned;
        internal int Token,IlOffset;
        internal CallsiteFrame(bool pinned,int token,int ilOffset){Pinned=pinned;Token=token;IlOffset=ilOffset;}
    }
    internal struct CallsiteEvidence
    {
        internal CallsiteState State;
        internal int Token,IlOffset;
        internal CallsiteEvidence(CallsiteState state,int token,int ilOffset){State=state;Token=token;IlOffset=ilOffset;}
    }
    internal sealed class AuthoredCallsiteSampling
    {
        // Capturing a managed StackTrace may itself walk deeper than this cap
        // under the runtime implementation. Inspect at most sixteen frames,
        // only one capture per admitted observation, and at most 128/session.
        internal const int FrameLimit=16,SampleLimit=128;
        readonly long[] durationTicks=new long[SampleLimit];
        readonly long[] diagnosticTicks=new long[SampleLimit];
        int samples,skipped,observed,diagnosticRecorded;
        internal int Samples {get{return samples;}}
        internal int Skipped {get{return skipped;}}
        internal int Observed {get{return observed;}}
        internal static CallsiteEvidence Unknown {get{return new CallsiteEvidence(CallsiteState.Unknown,0,-1);}}
        internal static CallsiteEvidence Nearest(int frameCount,Func<int,CallsiteFrame> read)
        {
            if(frameCount<=0||read==null)return Unknown;
            for(int i=0;i<Math.Min(frameCount,FrameLimit);i++)
            {
                var frame=read(i);
                if(!frame.Pinned)continue;
                // Do not skip an invalid nearest pinned frame to a more distant
                // plausible candidate. MethodDef only; no labels or arguments.
                if((frame.Token&unchecked((int)0xff000000))!=0x06000000||(frame.Token&0xffffff)==0)return Unknown;
                return new CallsiteEvidence(CallsiteState.ObservedPinnedFrame,frame.Token,frame.IlOffset>=0?frame.IlOffset:-1);
            }
            return Unknown;
        }
        static CallsiteFrame Read(StackTrace stack,int index,Module pinned)
        {
            var frame=stack.GetFrame(index);
            if(frame==null)return new CallsiteFrame(false,0,-1);
            var method=frame.GetMethod();
            if(method==null||method.Module!=pinned)return new CallsiteFrame(false,0,-1);
            try
            {
                if(method.DeclaringType==null||method.ContainsGenericParameters||method.IsGenericMethod)return new CallsiteFrame(true,0,-1);
                int offset=frame.GetILOffset();
                if(offset>=0)
                {
                    try{var body=method.GetMethodBody();var il=body==null?null:body.GetILAsByteArray();if(il==null||offset>=il.Length)offset=-1;}
                    catch(Exception){offset=-1;}
                }
                return new CallsiteFrame(true,method.MetadataToken,offset);
            }
            catch(Exception){return new CallsiteFrame(true,0,-1);}
        }
        internal bool TrySample(Module pinned,out CallsiteEvidence evidence,out long samplingTicks)
        {
            evidence=Unknown;samplingTicks=0;
            if(samples>=SampleLimit){if(skipped<int.MaxValue)skipped++;return false;}
            long begin=Stopwatch.GetTimestamp();
            try
            {
                if(pinned!=null)
                {
                    // No file names, local variables, argument values, source
                    // code lookup, invocation, or symbol server. No stack text.
                    var trace=new StackTrace(1,false);
                    evidence=Nearest(trace.FrameCount,i=>Read(trace,i,pinned));
                }
            }
            catch(Exception){evidence=Unknown;}
            samplingTicks=Math.Max(0,Stopwatch.GetTimestamp()-begin);
            durationTicks[samples++]=samplingTicks;
            if(evidence.State==CallsiteState.ObservedPinnedFrame)observed++;
            return true;
        }
        internal void RecordDiagnosticTicks(long elapsed)
        {
            // Sampled diagnostic work only (capture + numeric identity/logging),
            // not the whole PlayOneShot callback or its audio/render work.
            if(diagnosticRecorded>=samples)return;
            diagnosticTicks[diagnosticRecorded++]=Math.Max(0,elapsed);
        }
        static string Percentiles(long[] ticks,int count,string prefix)
        {
            if(count==0)return " "+prefix+"Recorded=0";
            var sorted=new long[count];Array.Copy(ticks,sorted,count);Array.Sort(sorted);
            return " "+prefix+"Recorded="+count+" "+prefix+"P50Ticks="+sorted[(count-1)/2]+
                " "+prefix+"P95Ticks="+sorted[(int)Math.Ceiling(count*.95)-1]+" "+prefix+"MaxTicks="+sorted[count-1];
        }
        internal string Summary()
        {
            if(samples==0)return "samples=0 skipped="+skipped+" observed=0";
            return "samples="+samples+" skipped="+skipped+" observed="+observed+" unknown="+(samples-observed)+
                " cap="+SampleLimit+" inspectedFrameCap="+FrameLimit+" timerFrequency="+Stopwatch.Frequency+
                Percentiles(durationTicks,samples,"capture")+Percentiles(diagnosticTicks,diagnosticRecorded,"diagnostic");
        }
    }
}
