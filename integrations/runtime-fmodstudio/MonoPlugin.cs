// Optional reusable plugin for an already authorized BepInEx Mono host.
// No assembly scanning by file, private reflection, injection, or setup of
// a second FMOD system; never initialize or shut down the game's runtime.
using System;
using System.IO;
using System.Reflection;
using BepInEx;

namespace HapticBridge.RuntimeFmodStudio
{
    [BepInPlugin("com.hapticbridge.fmodstudio.observer","HapticBridge FMOD Studio observer","3.0.0")]
    public sealed class MonoPlugin : BaseUnityPlugin
    {
        RuntimeObserver observer;
        PropertyInfo initialized, studio;
        string path;
        CoordinateConvention coordinates;
        bool failed;
        long nextProbe;
        readonly System.Diagnostics.Stopwatch startup=System.Diagnostics.Stopwatch.StartNew();
        void Awake()
        {
            path=Environment.GetEnvironmentVariable("HB_EVENT_FEED");
            if(string.IsNullOrEmpty(path)||!Path.IsPathRooted(path)||File.Exists(path)){failed=true;return;}
            // An explicit launch parameter, not inferred from engine names.
            string c=Environment.GetEnvironmentVariable("HB_FMOD_STUDIO_COORDINATES");
            coordinates=c=="LH"?CoordinateConvention.LeftHanded:c=="RH"?CoordinateConvention.RightHanded:CoordinateConvention.Unknown;
        }
        void LateUpdate()
        {
            if(failed)return;
            try{
                if(observer==null)
                {
                    if(studio==null)
                    {
                        long now=startup.ElapsedMilliseconds;if(now<nextProbe)return;nextProbe=now+500;
                        Type manager=null;
                        foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
                        {
                            var t=a.GetType("FMODUnity.RuntimeManager",false);
                            if(t==null)continue;
                            if(manager!=null)throw new InvalidOperationException("Ambiguous FMOD RuntimeManager identity");
                            manager=t;
                        }
                        if(manager==null)return;
                        const BindingFlags flags=BindingFlags.Static|BindingFlags.Public;
                        initialized=manager.GetProperty("IsInitialized",flags);
                        studio=manager.GetProperty("StudioSystem",flags);
                        if(initialized==null||initialized.PropertyType!=typeof(bool)||initialized.GetGetMethod()==null||
                            studio==null||studio.PropertyType!=typeof(FMOD.Studio.System)||studio.GetGetMethod()==null)
                            throw new InvalidOperationException("Unsupported public FMOD RuntimeManager ABI");
                    }
                    if(!(bool)initialized.GetValue(null,null))return;
                    observer=new RuntimeObserver((FMOD.Studio.System)studio.GetValue(null,null),path,coordinates,runtimeSession:Environment.GetEnvironmentVariable("HB_RUNTIME_FEED_SESSION"));
                    Logger.LogInfo("FMOD Studio observer started, partial coverage; no exclusive routing lease");
                }
                observer.Tick();
            }catch(Exception e){failed=true;Logger.LogWarning("FMOD Studio observation disabled: "+e.GetType().Name);OnDestroy();}
        }
        void OnDestroy()
        {
            failed=true;
            if(observer!=null){try{observer.Dispose();}catch(Exception e){Logger.LogWarning("FMOD observer shutdown: "+e.GetType().Name);}finally{observer=null;}}
        }
    }
}
