using System;
using System.Collections.Generic;

namespace HapticBridge.AuthorizedUnity
{
    // Strict release-IL relation, shared by runtime reflection and the independent
    // offline metadata reader. No virtual calls, arithmetic, fields, branches to
    // alternate loaders or argument transformations are accepted.
    internal static class AuthoredClipRelation
    {
        // Count all raw metadata constants before filtering names, so even
        // an alias with an unsupported name invalidates the numerical slot.
        internal static Dictionary<int,string> UniqueSlots(IEnumerable<KeyValuePair<int,string>> constants,int maximum)
        {
            var names=new Dictionary<int,string>();var observed=new HashSet<int>();var aliases=new HashSet<int>();
            int count=0;foreach(var p in constants)
            {
                if(++count>maximum)return null;
                if(!observed.Add(p.Key)){aliases.Add(p.Key);continue;}
                if(p.Value!=null)names[p.Key]=p.Value;
            }
            foreach(int value in aliases)names.Remove(value);
            return names.Count==0?null:names;
        }
        // This exact callback gate is shared by loader and playback research
        // diagnostics. Off-thread/closed/revoked calls reject before invoking
        // authorization or touching Unity objects. Throwing authorization fails
        // closed as diagnostics must never perturb the original audio API.
        internal static bool CanObserve(bool closed,int authorizedThread,Func<bool> authorized)
        {
            if(closed||System.Threading.Thread.CurrentThread.ManagedThreadId!=authorizedThread||authorized==null)return false;
            try{return authorized();}catch(Exception){return false;}
        }
        static int Token(byte[] b,int i)
        {
            return b[i]|b[i+1]<<8|b[i+2]<<16|b[i+3]<<24;
        }
        static bool MethodDef(int value) { return (value&unchecked((int)0xff000000))==0x06000000&&(value&0xffffff)!=0; }
        internal static bool TryRead(byte[] il,out int loader,out int guard)
        {
            loader=guard=0;
            if(il==null)return false;
            // return this.Load((int)value);
            if(il.Length==8&&il[0]==0x02&&il[1]==0x03&&il[2]==0x28&&il[7]==0x2a)
                loader=Token(il,3);
            // if (!this.Ready()) return null; return this.Load((int)value);
            else if(il.Length==18&&il[0]==0x02&&il[1]==0x28&&il[6]==0x2d&&il[7]==0x02&&
                il[8]==0x14&&il[9]==0x2a&&il[10]==0x02&&il[11]==0x03&&il[12]==0x28&&il[17]==0x2a)
            { guard=Token(il,2);loader=Token(il,13);if(!MethodDef(guard))return false; }
            return MethodDef(loader)&&loader!=guard;
        }
    }
}
