using System;
using FMOD.Studio;
using HapticBridge.RuntimeFmodStudio;

// Invalid-handle and old-version probes deliberately never call native
// functions. This fixture is not evidence of actual 2.03 runtime success.
var status=PublicEventHostBridge.TryGetInitializedSystem(default(EventInstance),out var studio);
#if HB_FMOD_203_PLUS
if(status!=PublicEventHostStatus.InvalidEvent)throw new Exception("modern invalid host event was not rejected");
#else
if(status!=PublicEventHostStatus.UnsupportedVersion)throw new Exception("legacy ABI was not rejected");
#endif
if(studio.hasHandle())throw new Exception("uninitialized host bridge returned native handle");
Console.WriteLine("PASS public FMOD event-host bridge fail-closed; binding "+FMOD.VERSION.number.ToString("x")+" status "+status);
#if HB_FMOD_MODEL
void Check(bool ok,string message){if(!ok)throw new Exception(message);}
var live=new EventInstance{handle=(IntPtr)1};
FMOD.Model.Reset();
FMOD.Model.LoadedVersion=0x00020218;
Check(PublicEventHostBridge.TryGetInitializedSystem(live,out studio)==PublicEventHostStatus.BindingMismatch&&
    FMOD.Model.GetterCalls==0&&!studio.hasHandle(),"older native API was invoked");
FMOD.Model.Reset();FMOD.Model.GroupReady=false;
Check(PublicEventHostBridge.TryGetInitializedSystem(live,out studio)==PublicEventHostStatus.UnavailableSystem&&
    FMOD.Model.GetterCalls==0&&!studio.hasHandle(),"unready group incorrectly promoted");
FMOD.Model.Reset();FMOD.Model.DifferentCore=true;
Check(PublicEventHostBridge.TryGetInitializedSystem(live,out studio)==PublicEventHostStatus.BindingMismatch&&
    FMOD.Model.GetterCalls==1&&!studio.hasHandle(),"different Core identity accepted");
FMOD.Model.Reset();FMOD.Model.MissingGetter=true;
Check(PublicEventHostBridge.TryGetInitializedSystem(live,out studio)==PublicEventHostStatus.BindingMismatch&&!studio.hasHandle(),"missing API accepted");
FMOD.Model.Reset();
Check(PublicEventHostBridge.TryGetInitializedSystem(live,out studio)==PublicEventHostStatus.Ready&&
    FMOD.Model.GetterCalls==1&&studio.hasHandle(),"matching public host system rejected");
Console.WriteLine("PASS behavioral model: version before modern getter, unavailable group, Core identity, missing API, valid status; not actual native runtime evidence");
#endif
