package dev.hapticbridge.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.view.MotionEvent;
import android.view.View;
import dev.kishilab.diagnostics.PerceptualCalibration.Location;
import java.util.function.Consumer;

/** Original, theme-aware landscape Kishi schematic (not CAD or a device-specific
 * actuator map). Main-page input display and calibration share the geometry.
 * The Windows DualSense art and Android virtual touchpad are independent. */
final class KishiControllerDrawing extends View {
    private static final float W=1000,H=400;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect=new RectF();
    private ControllerReports.State input=ControllerReports.UNAVAILABLE;
    private int shell=0xff354458,control=0xff202a38,ink=0xffe8edf4,accent=0xff83b5fc,screen=0xff101822;
    private float scale,ox,oy;
    private Consumer<Location> listener;
    private Location selection;
    private float markedX=-1,markedY=-1;

    KishiControllerDrawing(Context context){
        super(context);
        setContentDescription("Kishi controller input diagram");
    }
    void colors(int surface,int surfaceStrong,int foreground,int tint,int display){
        shell=surface;control=surfaceStrong;ink=foreground;accent=tint;screen=display;invalidate();
    }
    void display(ControllerReports.State state){if(input!=state){input=state;invalidate();}}
    void selectLocation(Location value){
        if(selection==value)return;
        selection=value;markedX=value==null||value==Location.UNSURE||value==Location.NONE||value==Location.BOTH?-1:value.x;
        markedY=value==null?-1:value.y;
        invalidate();
    }
    void onLocation(Consumer<Location> choose){
        listener=choose;
        setContentDescription("Kishi perceived vibration location map. Tap a point or use the location choices below.");
        setClickable(choose!=null);
    }
    @Override protected void onDraw(Canvas c){
        super.onDraw(c);
        scale=Math.min(getWidth()/W,getHeight()/H)*.96f;
        if(scale<=0)return;
        ox=(getWidth()-W*scale)/2;oy=(getHeight()-H*scale)/2;
        c.save();c.translate(ox,oy);c.scale(scale,scale);
        rounded(c,210,33,790,367,26,control);rounded(c,232,51,768,349,19,screen);
        rounded(c,15,23,250,382,76,shell);rounded(c,750,23,985,382,76,shell);
        trigger(c,37,12,201,43,input.lt,"L2");
        trigger(c,799,12,963,43,input.rt,"R2");
        rounded(c,48,46,192,64,8,bit(0x100)?accent:control);
        rounded(c,808,46,952,64,8,bit(0x200)?accent:control);
        text(c,"L1",120,55,16,bit(0x100)?screen:ink);
        text(c,"R1",880,55,16,bit(0x200)?screen:ink);
        // Left stick high and D-pad below, right face controls high and stick below,
        // matching a Kishi-style landscape controller rather than DualSense.
        stick(c,120,124,input.lx,input.ly,bit(0x4000));
        int hat=input.hat;
        rounded(c,95,195,145,221,7,(hat==0||hat==1||hat==7)?accent:control);
        rounded(c,95,242,145,268,7,(hat==3||hat==4||hat==5)?accent:control);
        rounded(c,76,216,105,245,7,(hat==5||hat==6||hat==7)?accent:control);
        rounded(c,135,216,164,245,7,(hat==1||hat==2||hat==3)?accent:control);
        rounded(c,103,218,137,243,6,control);
        face(c,880,88,"Y",0x80);face(c,835,128,"X",0x10);
        face(c,925,128,"B",0x40);face(c,880,168,"A",0x20);
        stick(c,880,240,input.rx,input.ry,bit(0x8000));
        rounded(c,177,293,218,320,10,bit(0x1000)?accent:control);
        rounded(c,782,293,823,320,10,bit(0x2000)?accent:control);
        text(c,"·",198,307,23,ink);text(c,"≡",802,307,22,ink);
        if(listener!=null){
            // Neutral map, never reveal which motor the test stimulated.
            if(selection==Location.BOTH){
                ring(c,75,348);ring(c,925,348);
            }else if(markedX>=0)ring(c,markedX*W,markedY*H);
        }
        c.restore();
    }
    private void trigger(Canvas c,float l,float t,float r,float b,int value,String label){
        rounded(c,l,t,r,b,12,control);
        if(value>0)rounded(c,l,t,l+(r-l)*Math.min(255,value)/255f,b,12,accent);
        text(c,label,(l+r)*.5f,(t+b)*.5f,19,value>127?screen:ink);
    }
    private boolean bit(int mask){return (input.buttons&mask)!=0;}
    private void face(Canvas c,float x,float y,String label,int mask){
        circle(c,x,y,24,bit(mask)?accent:control);text(c,label,x,y,25,bit(mask)?screen:ink);
    }
    private void stick(Canvas c,float x,float y,int sx,int sy,boolean click){
        circle(c,x,y,46,control);circle(c,x+(sx-128)*.12f,y+(sy-128)*.12f,34,click?accent:shell);
        paint.setStyle(Paint.Style.STROKE);paint.setColor(ink);paint.setStrokeWidth(2);
        c.drawCircle(x,y,44,paint);paint.setStyle(Paint.Style.FILL);
    }
    private void rounded(Canvas c,float l,float t,float r,float b,float radius,int color){
        paint.setStyle(Paint.Style.FILL);paint.setColor(color);rect.set(l,t,r,b);c.drawRoundRect(rect,radius,radius,paint);
    }
    private void circle(Canvas c,float x,float y,float radius,int color){
        paint.setStyle(Paint.Style.FILL);paint.setColor(color);c.drawCircle(x,y,radius,paint);
    }
    private void ring(Canvas c,float x,float y){
        circle(c,x,y,12,accent);paint.setStyle(Paint.Style.STROKE);paint.setColor(ink);paint.setStrokeWidth(3);
        c.drawCircle(x,y,17,paint);paint.setStyle(Paint.Style.FILL);
    }
    private void text(Canvas c,String s,float x,float y,float size,int color){
        paint.setStyle(Paint.Style.FILL);paint.setColor(color);paint.setTextSize(size);paint.setTextAlign(Paint.Align.CENTER);
        c.drawText(s,x,y-(paint.ascent()+paint.descent())*.5f,paint);
    }
    @Override public boolean onTouchEvent(MotionEvent e){
        if(listener==null||scale<=0)return false;
        if(e.getActionMasked()==MotionEvent.ACTION_DOWN)return true;
        if(e.getActionMasked()==MotionEvent.ACTION_UP){
            float x=(e.getX()-ox)/(W*scale),y=(e.getY()-oy)/(H*scale);
            if(x<0||x>1||y<0||y>1)return true;
            selection=Location.at(x,y);markedX=x;markedY=y;
            invalidate();performClick();listener.accept(selection);return true;
        }
        return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
