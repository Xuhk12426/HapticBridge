using HapticBridge.Integrations;
using System.Runtime.InteropServices;

// No native calls; prove older/newer SDK GUID interop layouts lead to
// the same previously shipped opaque four-word identifier.
byte[] bytes=[0x44,0x33,0x22,0x11,0x88,0x77,0x66,0x55,0xcc,0xbb,0xaa,0x99,0x00,0xff,0xee,0xdd];
string expected="fmod.112233445566778899AABBCCDDEEFF00";
if(FmodStudioFeed.StableGuid(new Guid(bytes))!=expected)throw new Exception("System.Guid identity changed");
#if !HB_FMOD_SYSTEM_GUID
var sdk=new FMOD.GUID {Data1=0x11223344,Data2=0x55667788,Data3=unchecked((int)0x99aabbcc),Data4=unchecked((int)0xddeeff00)};
if(FmodStudioFeed.StableGuid(sdk)!=expected)throw new Exception("FMOD.GUID identity changed");
#endif
if(FmodStudioFeed.StableGuid(0)!=null)throw new Exception("Invalid size accepted");
// Construct the actual version-specific marshalled metering structure
// with known independent samples. No native runtime is loaded.
int size=Marshal.SizeOf<FMOD.DSP_METERING_INFO>();
IntPtr buffer=Marshal.AllocHGlobal(size);
try
{
    Marshal.Copy(new byte[size],0,buffer,size);
    Marshal.WriteInt32(buffer,(int)Marshal.OffsetOf<FMOD.DSP_METERING_INFO>("numsamples"),1024);
    Marshal.WriteInt16(buffer,(int)Marshal.OffsetOf<FMOD.DSP_METERING_INFO>("numchannels"),2);
    int offset=(int)Marshal.OffsetOf<FMOD.DSP_METERING_INFO>("rmslevel");
    Marshal.WriteInt32(buffer,offset,BitConverter.SingleToInt32Bits(.3f));
    Marshal.WriteInt32(buffer,offset+4,BitConverter.SingleToInt32Bits(.4f));
    var meter=Marshal.PtrToStructure<FMOD.DSP_METERING_INFO>(buffer);
    if(!FmodStudioFeed.MeterLevel(meter,out var level)||Math.Abs(level-.5)>1e-6)
        throw new Exception("Version-specific meter power mismatch");
    meter.numchannels=33;
    if(FmodStudioFeed.MeterLevel(meter,out _))throw new Exception("Invalid meter channels accepted");
}
finally {Marshal.FreeHGlobal(buffer);}
Console.WriteLine($"PASS exact FMOD managed binding {FMOD.VERSION.number:X8}: stable opaque GUID and independent meter level, no vendor runtime executed");
