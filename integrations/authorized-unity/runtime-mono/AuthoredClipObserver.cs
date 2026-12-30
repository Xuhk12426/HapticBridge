using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;

namespace HapticBridge.AuthorizedUnity
{
    // Explicitly opt-in research observer for authorized, unprotected Unity Mono
    // titles. Only already-loaded game assemblies and exact supported signatures
    // are inspected; the game calls the loader normally, never us.
    internal sealed class AuthoredClipObserver : IDisposable
    {
        const string HarmonyId="org.hapticbridge.mono.observer.authored-metadata";
        const int MaxTypes=16384,MaxMethods=131072,MaxRelations=32,MaxValues=4096,MaxClips=4096;
        static volatile AuthoredClipObserver current;
        readonly Harmony harmony=new Harmony(HarmonyId);
        readonly Dictionary<MethodBase,Dictionary<int,string>> keys=new Dictionary<MethodBase,Dictionary<int,string>>();
        readonly AuthoredClipClaims<AudioClip> clips=new AuthoredClipClaims<AudioClip>(MaxClips,clip=>clip!=null);
        readonly Func<bool> authorized;
        readonly ManualLogSource log;
        readonly int thread;
        volatile bool disposed;
        int diagnosticCount;
        Module pinnedModule;
        AuthoredCallsiteSampling callsites;
        bool inCallsiteDiagnostic;
        int reentrantCallsiteSkipped;
        readonly HashSet<int> playbackLogged=new HashSet<int>();
        const int MaxDiagnostics=8192;
        AuthoredClipObserver(Func<bool> authorized,ManualLogSource log,int thread)
        {this.authorized=authorized;this.log=log;this.thread=thread;}

        static bool PlainPath(string path)
        {
            for(string p=path;!string.IsNullOrEmpty(p);p=Path.GetDirectoryName(p))
                if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)return false;
            return true;
        }
        static Assembly PinnedAssembly(string managed)
        {
            string name=Environment.GetEnvironmentVariable("HB_UNITY_AUTHORED_ASSEMBLY");
            string hash=Environment.GetEnvironmentVariable("HB_UNITY_AUTHORED_SHA256");
            string mvid=Environment.GetEnvironmentVariable("HB_UNITY_AUTHORED_MVID");
            Guid expectedMvid;
            if((name!="Assembly-CSharp"&&name!="Assembly-CSharp-firstpass")||hash==null||hash.Length!=64||
                !Guid.TryParse(mvid,out expectedMvid)||expectedMvid==Guid.Empty)return null;
            string expected=Path.Combine(managed,name+".dll");
            if(!PlainPath(expected))return null;
            Assembly selected=null;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                if(a.GetName().Name!=name)continue;
                if(selected!=null||a.IsDynamic||string.IsNullOrEmpty(a.Location)||
                    !string.Equals(Path.GetFullPath(a.Location),expected,Environment.OSVersion.Platform==PlatformID.Win32NT?StringComparison.OrdinalIgnoreCase:StringComparison.Ordinal))return null;
                var modules=a.GetModules();
                if(modules.Length!=1||modules[0]!=a.ManifestModule||modules[0].ModuleVersionId!=expectedMvid)return null;
                selected=a;
            }
            if(selected==null)return null;
            // Disk hash plus loaded MVID is a qualification pin, not proof that
            // hostile in-memory modifications are absent. Protected processes
            // and untrusted/modded games are outside this experiment.
            using(var f=File.OpenRead(expected))
            {
                if(f.Length<=0||f.Length>64L*1024*1024)return null;
                using(var sha=SHA256.Create())
                    if(!string.Equals(BitConverter.ToString(sha.ComputeHash(f)).Replace("-",""),hash,StringComparison.OrdinalIgnoreCase))return null;
            }
            return selected;
        }
        static bool Signature(MethodInfo m,Type owner,Type argument)
        {
            if(m==null||owner==null||owner.ContainsGenericParameters||!m.IsPublic||m.IsStatic||m.IsAbstract||m.IsGenericMethod||m.ContainsGenericParameters||
                m.DeclaringType!=owner||m.ReturnType!=typeof(AudioClip)||(m.CallingConvention&CallingConventions.VarArgs)!=0||
                (m.GetMethodImplementationFlags()&MethodImplAttributes.CodeTypeMask)!=MethodImplAttributes.IL||
                (m.Attributes&MethodAttributes.PinvokeImpl)!=0)return false;
            var p=m.GetParameters();return p.Length==1&&p[0].ParameterType==argument&&!p[0].IsOut;
        }
        static MethodInfo Resolve(MethodInfo wrapper,int token)
        { return wrapper.Module.ResolveMethod(token) as MethodInfo; }
        static bool TryRelation(MethodInfo wrapper,out MethodInfo loader,out Type domain)
        {
            loader=null;domain=null;
            var p=wrapper.GetParameters();if(p.Length!=1)return false;
            domain=p[0].ParameterType;
            if(!domain.IsEnum||Enum.GetUnderlyingType(domain)!=typeof(int)||domain.Assembly!=wrapper.DeclaringType.Assembly||!Signature(wrapper,wrapper.DeclaringType,domain))return false;
            var body=wrapper.GetMethodBody();
            if(body==null||body.LocalVariables.Count!=0||body.ExceptionHandlingClauses.Count!=0)return false;
            int token,guard;
            if(!AuthoredClipRelation.TryRead(body.GetILAsByteArray(),out token,out guard))return false;
            loader=Resolve(wrapper,token);
            if(!Signature(loader,wrapper.DeclaringType,typeof(int))||loader.Name!=wrapper.Name||loader.GetMethodBody()==null)return false;
            if(guard!=0)
            {
                var g=Resolve(wrapper,guard);
                if(g==null||g.DeclaringType!=wrapper.DeclaringType||g.IsStatic||g.IsGenericMethod||g.ContainsGenericParameters||(g.CallingConvention&CallingConventions.VarArgs)!=0||g.ReturnType!=typeof(bool)||g.GetParameters().Length!=0)return false;
            }
            return true;
        }
        static Dictionary<int,string> Names(Type domain)
        {
            var all=domain.GetFields(BindingFlags.Static|BindingFlags.Public);
            if(all.Length>MaxValues)return null;
            var constants=new List<KeyValuePair<int,string>>(all.Length);
            // Constants are metadata; avoid Enum.ToString where aliased values
            // might pick arbitrary member names. Omit every ambiguous value.
            foreach(var field in all)
            {
                if(!field.IsLiteral||field.FieldType!=domain)continue;
                object raw=field.GetRawConstantValue();if(!(raw is int))continue;
                int value=(int)raw;
                string label="Authored clip slot "+domain.Name+"."+field.Name;
                constants.Add(new KeyValuePair<int,string>(value,label.Length>112||!Safe(label)?null:label));
            }
            return AuthoredClipRelation.UniqueSlots(constants,MaxValues);
        }
        static bool Safe(string s)
        {
            foreach(char c in s)if(!char.IsLetterOrDigit(c)&&c!=' '&&c!='.'&&c!='_'&&c!='-')return false;
            return true;
        }
        internal static AuthoredClipObserver Start(Func<bool> authorized,ManualLogSource log,int thread)
        {
            // No silent activation; caller only constructs from an explicit
            // direct-feed environment opt-in, not next-launch handoff.
            if(current!=null)return null;
            var observer=new AuthoredClipObserver(authorized,log,thread);
            try
            {
                if(!AuthoredClipRelation.CanObserve(false,thread,authorized))return null;
                string managed=Path.GetFullPath(Path.Combine(Application.dataPath,"Managed"));
                var relations=new Dictionary<MethodInfo,Type>();var rejected=new HashSet<MethodInfo>();
                int types=0,methods=0;
                var a=PinnedAssembly(managed);
                if(a==null)return null;
                observer.pinnedModule=a.ManifestModule;
                if(Environment.GetEnvironmentVariable("HB_UNITY_AUTHORED_CALLSITE")=="1")observer.callsites=new AuthoredCallsiteSampling();
                {
                    foreach(var t in a.GetTypes())
                    {
                        if(++types>MaxTypes)throw new InvalidOperationException("Authored metadata type bound");
                        foreach(var m in t.GetMethods(BindingFlags.Instance|BindingFlags.Public|BindingFlags.DeclaredOnly))
                        {
                            if(++methods>MaxMethods)throw new InvalidOperationException("Authored metadata method bound");
                            if(t.ContainsGenericParameters||m.IsGenericMethod||m.ContainsGenericParameters||m.ReturnType!=typeof(AudioClip))continue;
                            MethodInfo loader;Type domain;
                            if(!TryRelation(m,out loader,out domain)||loader.Module!=a.ManifestModule||m.Module!=a.ManifestModule)continue;
                            Type existing;
                            if(relations.TryGetValue(loader,out existing)&&existing!=domain)rejected.Add(loader);
                            else relations[loader]=domain;
                            if(relations.Count>MaxRelations)throw new InvalidOperationException("Authored metadata relation bound");
                        }
                    }
                }
                foreach(var relation in relations)
                {
                    if(rejected.Contains(relation.Key))continue;
                    var names=Names(relation.Value);if(names==null)continue;
                    observer.keys.Add(relation.Key,names);
                }
                if(observer.keys.Count==0&&observer.callsites==null)return null;
                current=observer;
                foreach(var key in observer.keys.Keys)
                    observer.harmony.Patch(key,postfix:new HarmonyMethod(typeof(AuthoredClipObserver),"ReturnedClip"));
                log.LogInfo("Research-only authored numeric argument diagnostics: "+observer.keys.Count+" exact loader relation(s); not semantic evidence");
                if(observer.callsites!=null)log.LogInfo("Research-only managed callsite sampling enabled; no semantic evidence");
                return observer;
            }
            catch(Exception e){observer.Dispose();log.LogWarning("Authored metadata unavailable: "+e.GetType().Name);return null;}
        }
        void Diagnostic(string kind,int id,AuthoredSlotClaim claim)
        {
            if(claim==null||diagnosticCount>=MaxDiagnostics)return;
            if(++diagnosticCount==MaxDiagnostics){log.LogWarning("Authored diagnostics cap reached; all observations advisory/incomplete");return;}
            var method=claim.Loader as MethodBase;
            log.LogInfo("AuthoredDiagnostic "+kind+" id="+id+" revision="+claim.Revision+" state="+claim.State+
                (method==null?"":" module="+method.Module.ModuleVersionId+" loader="+method.MetadataToken+" argument="+claim.Value+" candidate="+(claim.Label??"unknown")));
        }
        static void ReturnedClip(MethodBase __originalMethod,object __instance,int __0,AudioClip __result)
        {
            try
            {
                var o=current;
                if(o==null||!AuthoredClipRelation.CanObserve(o.disposed,o.thread,o.authorized)||__result==null)return;
                Dictionary<int,string> domain;string label;
                if(!o.keys.TryGetValue(__originalMethod,out domain))return;
                domain.TryGetValue(__0,out label);
                int id=__result.GetInstanceID();
                var change=o.clips.Offer(id,__result,__originalMethod,__0,label,__instance);
                if(change!=null){o.playbackLogged.Remove(id);o.Diagnostic("LoaderReturn",id,change);}
            }
            catch(Exception){ /* metadata unavailable never alters audio call */ }
        }
        internal void ObservePlayback(AudioClip clip)
        {
            try
            {
                if(!AuthoredClipRelation.CanObserve(disposed,thread,authorized)||clip==null)return;
                int id=clip.GetInstanceID();
                var claim=clips.Lookup(id,clip);
                if(claim==null||playbackLogged.Count>=MaxClips||!playbackLogged.Add(id))return;
                Diagnostic("PlaybackCandidate",id,claim);
            }
            catch(Exception){}
        }
        internal void ObserveCallsite(AudioSource source,AudioClip clip,string stableId,long queuedInstance)
        {
            try
            {
                if(callsites==null||!AuthoredClipRelation.CanObserve(disposed,thread,authorized)||source==null||clip==null)return;
                if(inCallsiteDiagnostic){if(reentrantCallsiteSkipped<int.MaxValue)reentrantCallsiteSkipped++;return;}
                inCallsiteDiagnostic=true;
                CallsiteEvidence evidence;long samplingTicks;long begin=Stopwatch.GetTimestamp();
                bool sampled=false;
                try
                {
                    if(!callsites.TrySample(pinnedModule,out evidence,out samplingTicks))return;
                    sampled=true;
                    // This is a diagnostic observation of the actual current call,
                    // not an authoritative source identity or semantic role. The
                    // producer instance may still be dropped/coalesced on writer.
                    log.LogInfo("AuthoredCallsite sourceInstance="+source.GetInstanceID()+" clipInstance="+clip.GetInstanceID()+
                        " stableId="+stableId+" queuedInstance="+queuedInstance+" state="+evidence.State+
                        (evidence.State==CallsiteState.ObservedPinnedFrame?" module="+pinnedModule.ModuleVersionId+" methodToken="+evidence.Token+" ilOffset="+evidence.IlOffset:"")+
                        " sampleTicks="+samplingTicks);
                }
                finally{if(sampled)callsites.RecordDiagnosticTicks(Stopwatch.GetTimestamp()-begin);inCallsiteDiagnostic=false;}
            }
            catch(Exception){}
        }
        public void Dispose()
        {
            if(disposed)return;disposed=true;if(current==this)current=null;
            try{harmony.UnpatchSelf();}catch(Exception e){log.LogWarning("Authored metadata unpatch: "+e.GetType().Name);}
            if(callsites!=null)log.LogInfo("AuthoredCallsiteSummary "+callsites.Summary()+" reentrantSkipped="+reentrantCallsiteSkipped);
            clips.Clear();keys.Clear();playbackLogged.Clear();
        }
    }
}
