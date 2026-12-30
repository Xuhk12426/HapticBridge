using System.Buffers.Binary;
using HapticBridge.Integrations.Apollo;

namespace HapticBridge.Integrations.VIIPER;

/// <summary>VIIPER 0.1.9-rc4.6.6's documented 20-byte xbox360 TCP input state.
/// This is not a USB report. Normal XInput gamepad mapping; no haptic audio endpoint.</summary>
internal static class ViiperXboxInputFrame
{
    internal const int Bytes=20;
    internal const int FeedbackBytes=2;
    internal static void Write(Ds4ReportEx state, Span<byte> frame)
    {
        if(frame.Length!=Bytes)throw new ArgumentException("Xbox input state must be 20 bytes.");
        if((state.Buttons&0xf)>8)throw new ArgumentException("Reserved d-pad value.");
        frame.Clear();
        uint buttons=(state.Buttons&0xf) switch{0=>1u,1=>9u,2=>8u,3=>10u,4=>2u,5=>6u,6=>4u,7=>5u,_=>0u};
        if((state.Buttons&0x10)!=0)buttons|=0x4000; // Square / X
        if((state.Buttons&0x20)!=0)buttons|=0x1000; // Cross / A
        if((state.Buttons&0x40)!=0)buttons|=0x2000; // Circle / B
        if((state.Buttons&0x80)!=0)buttons|=0x8000; // Triangle / Y
        if((state.Buttons&0x100)!=0)buttons|=0x100;
        if((state.Buttons&0x200)!=0)buttons|=0x200;
        if((state.Buttons&0x1000)!=0)buttons|=0x20; // Back
        if((state.Buttons&0x2000)!=0)buttons|=0x10; // Start
        if((state.Buttons&0x4000)!=0)buttons|=0x40;
        if((state.Buttons&0x8000)!=0)buttons|=0x80;
        if((state.SpecialButtons&1)!=0)buttons|=0x400;
        BinaryPrimitives.WriteUInt32LittleEndian(frame,buttons);
        frame[4]=state.TriggerL;frame[5]=state.TriggerR;
        BinaryPrimitives.WriteInt16LittleEndian(frame[6..],Axis(state.ThumbLX,false));
        BinaryPrimitives.WriteInt16LittleEndian(frame[8..],Axis(state.ThumbLY,true));
        BinaryPrimitives.WriteInt16LittleEndian(frame[10..],Axis(state.ThumbRX,false));
        BinaryPrimitives.WriteInt16LittleEndian(frame[12..],Axis(state.ThumbRY,true));
    }
    private static short Axis(byte value,bool invert)
    {
        int centered=value-128;
        if(!invert)return (short)(centered<0?centered*256:(centered*32767+63)/127);
        return (short)(centered<0?(-centered*32767+64)/128:-(centered*32768+63)/127);
    }
}
