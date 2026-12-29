package dev.hapticbridge.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.MotionEvent;
import android.view.View;
import dev.kishilab.diagnostics.PerceptualCalibration.Location;
import dev.kishilab.diagnostics.PerceptualCalibration.Grip;
import java.util.function.Consumer;

/** Original, theme-aware landscape Kishi schematic (not CAD or a device-specific
 * actuator map). Main-page input display and calibration share the geometry.
 * The Windows DualSense art and Android virtual touchpad are independent. */
final class KishiControllerDrawing extends View {
    private static final float W=1000,H=400;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Typeface zoneTypeface=Typeface.create("sans-serif-medium",Typeface.NORMAL);
    private final RectF rect=new RectF();
    private final Path gripShape=makeGripShape(),triggerShape=makeTriggerShape(),bumperShape=makeBumperShape();
    private ControllerReports.State input=ControllerReports.UNAVAILABLE;
    private int shell=0xff354458,control=0xff202a38,ink=0xffe8edf4,accent=0xff83b5fc,screen=0xff101822;
    // Defaults for native view tests; Compose supplies the selected Material theme.
    private int zoneFill=0xff252d38,zoneOutline=0xff8b9aaf,zoneMutedOutline=0xff626870,
        zoneSelectedFill=0xff293d58,zoneSelectedInk=0xffd9e8ff;
    private float scale,ox,oy;
    private Consumer<Location> listener;
    private Consumer<Grip> gripListener;
    private enum Mode { INPUT, POINT, GRIP, ZONES }
    private Mode mode=Mode.INPUT;
    private Grip selectedGrip, zoneSide;
    private Location selection;
    private float markedX=-1,markedY=-1;

    KishiControllerDrawing(Context context){
        super(context);
        setContentDescription("Kishi controller input diagram");
    }
    void colors(int surface,int surfaceStrong,int foreground,int tint,int display){
        shell=surface;control=surfaceStrong;ink=foreground;accent=tint;screen=display;invalidate();
    }
    void zoneAppearance(int fill,int outline,int mutedOutline,int selectedFill,int selectedInk){
        zoneFill=fill;zoneOutline=outline;zoneMutedOutline=mutedOutline;
        zoneSelectedFill=selectedFill;zoneSelectedInk=selectedInk;invalidate();
    }
    void display(ControllerReports.State state){if(input!=state){input=state;invalidate();}}
    void selectLocation(Location value){
        if(selection==value)return;
        selection=value;markedX=value==null||value==Location.UNSURE||value==Location.NONE||value==Location.BOTH?-1:value.x;
        markedY=value==null?-1:value.y;
        invalidate();
    }
    void onLocation(Consumer<Location> choose){
        mode=Mode.POINT;listener=choose;
        setContentDescription("Kishi perceived vibration location map. Tap a point or use the location choices below.");
        setClickable(choose!=null);
    }
    void onGrip(Consumer<Grip> choose){
        mode=Mode.GRIP;gripListener=choose;
        setContentDescription("Select the left or right grip, or use the grip choices below.");
        setClickable(choose!=null);invalidate();
    }
    void selectGrip(Grip grip){if(selectedGrip!=grip){selectedGrip=grip;invalidate();}}
    void onZones(Consumer<Location> choose){
        mode=Mode.ZONES;listener=choose;
        setContentDescription("Select a top, center, or bottom zone on the selected grip.");
        setClickable(choose!=null);invalidate();
    }
    void selectZone(Grip side,Location zone){
        zoneSide=side;selection=zone;invalidate();
    }
    private boolean visualCalibration(){return mode==Mode.GRIP||mode==Mode.ZONES;}
    private static int gray(int color){
        int v=Math.round(.2126f*((color>>16)&255)+.7152f*((color>>8)&255)+.0722f*(color&255));
        return 0xff000000|(v<<16)|(v<<8)|v;
    }
    private static int blend(int a,int b,float amount){
        int r=Math.round(((a>>16)&255)*(1-amount)+((b>>16)&255)*amount);
        int g=Math.round(((a>>8)&255)*(1-amount)+((b>>8)&255)*amount);
        int bl=Math.round((a&255)*(1-amount)+(b&255)*amount);
        return 0xff000000|(r<<16)|(g<<8)|bl;
    }
    @Override protected void onDraw(Canvas c){
        super.onDraw(c);
        scale=Math.min(getWidth()/W,getHeight()/H)*.96f;
        if(scale<=0)return;
        ox=(getWidth()-W*scale)/2;oy=(getHeight()-H*scale)/2;
        c.save();c.translate(ox,oy);c.scale(scale,scale);
        final boolean calibration=visualCalibration();
        final int backupShell=shell,backupControl=control,backupInk=ink,backupScreen=screen;
        if(calibration){
            shell=gray(shell);control=gray(control);ink=gray(ink);screen=gray(screen);
        }
        rounded(c,210,33,790,367,26,control);rounded(c,232,51,768,349,19,screen);
        int leftShell=mode==Mode.GRIP&&(selectedGrip==Grip.LEFT||selectedGrip==Grip.BOTH)?blend(shell,accent,.72f):shell;
        int rightShell=mode==Mode.GRIP&&(selectedGrip==Grip.RIGHT||selectedGrip==Grip.BOTH)?blend(shell,accent,.72f):shell;
        int leftEdge=calibration?(mode==Mode.GRIP&&(selectedGrip==Grip.LEFT||selectedGrip==Grip.BOTH)?
            accent:blend(shell,gray(zoneOutline),.55f)):blend(shell,ink,.20f);
        int rightEdge=calibration?(mode==Mode.GRIP&&(selectedGrip==Grip.RIGHT||selectedGrip==Grip.BOTH)?
            accent:blend(shell,gray(zoneOutline),.55f)):blend(shell,ink,.20f);
        gripSurface(c,false,leftShell,leftEdge);
        gripSurface(c,true,rightShell,rightEdge);
        if(mode==Mode.ZONES){
            // Keep the schematic recognizable without competing with the target buttons.
            control=blend(shell,control,.34f);ink=blend(shell,ink,.22f);
        }
        shoulder(c,false,calibration?0:input.lt,bit(0x100),leftShell);
        shoulder(c,true,calibration?0:input.rt,bit(0x200),rightShell);
        // Left stick high and D-pad below, right face controls high and stick below,
        // matching a Kishi-style landscape controller rather than DualSense.
        stick(c,120,124,calibration?128:input.lx,calibration?128:input.ly,bit(0x4000));
        int hat=calibration?8:input.hat;
        rounded(c,95,195,145,221,7,(hat==0||hat==1||hat==7)?accent:control);
        rounded(c,95,242,145,268,7,(hat==3||hat==4||hat==5)?accent:control);
        rounded(c,76,216,105,245,7,(hat==5||hat==6||hat==7)?accent:control);
        rounded(c,135,216,164,245,7,(hat==1||hat==2||hat==3)?accent:control);
        rounded(c,103,218,137,243,6,control);
        face(c,880,88,"Y",0x80);face(c,835,128,"X",0x10);
        face(c,925,128,"B",0x40);face(c,880,168,"A",0x20);
        stick(c,880,240,calibration?128:input.rx,calibration?128:input.ry,bit(0x8000));
        rounded(c,177,293,218,320,10,bit(0x1000)?accent:control);
        rounded(c,782,293,823,320,10,bit(0x2000)?accent:control);
        if(!calibration){text(c,"·",198,307,23,ink);text(c,"≡",802,307,22,ink);}
        if(mode==Mode.ZONES){
            for(Location zone:Location.zones()){
                float x=zone.x*W,y=zone.y*H;
                boolean allowed=zoneSide==Grip.BOTH||zoneSide==zone.grip;
                boolean active=allowed&&selection==zone;
                int fill=active?zoneSelectedFill:allowed?zoneFill:blend(shell,zoneFill,.42f);
                int stroke=active?accent:allowed?zoneOutline:zoneMutedOutline;
                int label=active?zoneSelectedInk:allowed?backupInk:blend(backupInk,shell,.50f);
                // Compact Material-style outlined targets, with a clear selected stroke.
                rounded(c,x-79,y-38,x+79,y+38,18,fill);
                outline(c,x-79,y-38,x+79,y+38,18,active?4.5f:allowed?3.4f:2.6f,stroke);
                paint.setTypeface(zoneTypeface);
                text(c,zone.zoneCode(),x,y,42,label);
                paint.setTypeface(Typeface.DEFAULT);
            }
        }
        shell=backupShell;control=backupControl;ink=backupInk;screen=backupScreen;
        if(mode==Mode.POINT&&listener!=null){
            // Neutral map, never reveal which motor the test stimulated.
            if(selection==Location.BOTH){
                ring(c,75,348);ring(c,925,348);
            }else if(markedX>=0)ring(c,markedX*W,markedY*H);
        }
        c.restore();
    }
    /** Front-view Kishi grip. The shoulder paddles rise beyond the face shell,
     * like the actual controller; they are not decorative bars on its face. */
    private static Path makeGripShape(){
        Path p=new Path();p.moveTo(15,103);
        p.cubicTo(19,72,31,53,53,43);p.cubicTo(72,34,91,33,113,33);
        p.lineTo(205,33);p.cubicTo(230,33,250,47,250,73);
        p.lineTo(250,306);
        p.cubicTo(250,348,216,382,174,382);p.lineTo(91,382);
        p.cubicTo(49,382,15,348,15,306);p.close();return p;
    }
    private static Path makeTriggerShape(){
        // Exposed rear trigger lip above the grip face, rounded at the outer corner.
        Path p=new Path();p.moveTo(31,40);
        p.cubicTo(32,24,42,13,57,8);
        p.cubicTo(73,2,98,2,119,4);
        p.cubicTo(135,5,149,9,155,17);
        p.lineTo(169,23);p.quadTo(174,27,169,32);
        p.cubicTo(131,22,82,20,53,29);
        p.quadTo(39,33,31,40);p.close();return p;
    }
    private static Path makeBumperShape(){
        // A separate lower shoulder paddle follows the rim and overlaps its seam.
        Path p=new Path();p.moveTo(29,51);
        p.cubicTo(31,37,40,29,56,25);
        p.cubicTo(86,17,137,22,169,30);
        p.quadTo(177,32,175,40);p.lineTo(171,49);
        p.cubicTo(142,42,90,39,63,45);
        p.quadTo(41,49,32,57);p.quadTo(28,56,29,51);
        p.close();return p;
    }
    private void pathFill(Canvas c,Path p,int color){
        paint.setStyle(Paint.Style.FILL);paint.setColor(color);c.drawPath(p,paint);
    }
    private void pathOutline(Canvas c,Path p,int color,float width){
        paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(width);paint.setColor(color);
        c.drawPath(p,paint);paint.setStyle(Paint.Style.FILL);
    }
    private void mirrorGrip(Canvas c,boolean right){
        c.save();if(right){c.translate(W,0);c.scale(-1,1);}
    }
    private void gripSurface(Canvas c,boolean right,int fill,int edge){
        mirrorGrip(c,right);pathFill(c,gripShape,fill);pathOutline(c,gripShape,edge,2.4f);c.restore();
    }
    private void shoulder(Canvas c,boolean right,int value,boolean pressed,int gripColor){
        boolean calibration=visualCalibration();
        int triggerColor=calibration?blend(gripColor,control,mode==Mode.ZONES?.22f:.60f):control;
        int edge=calibration?blend(gripColor,gray(zoneOutline),mode==Mode.ZONES?.18f:.42f):blend(gripColor,ink,.30f);
        mirrorGrip(c,right);
        pathFill(c,triggerShape,triggerColor);
        if(value>0){
            c.save();c.clipPath(triggerShape);paint.setStyle(Paint.Style.FILL);paint.setColor(accent);
            c.drawRect(28,0,28+148*Math.min(255,value)/255f,43,paint);c.restore();
        }
        pathOutline(c,triggerShape,edge,2.2f);
        pathFill(c,bumperShape,pressed?accent:triggerColor);
        pathOutline(c,bumperShape,edge,1.8f);
        c.restore();
        if(!calibration){
            float x=right?W-99:99;
            text(c,right?"R2":"L2",x,13,16,value>127?screen:ink);
            text(c,right?"R1":"L1",x,33,15,pressed?screen:ink);
        }
    }
    private boolean bit(int mask){return !visualCalibration()&&(input.buttons&mask)!=0;}
    private void face(Canvas c,float x,float y,String label,int mask){
        circle(c,x,y,24,bit(mask)?accent:control);if(!visualCalibration())text(c,label,x,y,25,bit(mask)?screen:ink);
    }
    private void stick(Canvas c,float x,float y,int sx,int sy,boolean click){
        circle(c,x,y,46,control);circle(c,x+(sx-128)*.12f,y+(sy-128)*.12f,34,click?accent:shell);
        paint.setStyle(Paint.Style.STROKE);paint.setColor(ink);paint.setStrokeWidth(2);
        c.drawCircle(x,y,44,paint);paint.setStyle(Paint.Style.FILL);
    }
    private void rounded(Canvas c,float l,float t,float r,float b,float radius,int color){
        paint.setStyle(Paint.Style.FILL);paint.setColor(color);rect.set(l,t,r,b);c.drawRoundRect(rect,radius,radius,paint);
    }
    private void outline(Canvas c,float l,float t,float r,float b,float radius,float width,int color){
        paint.setStyle(Paint.Style.STROKE);paint.setStrokeWidth(width);paint.setColor(color);
        float inset=width*.5f;
        rect.set(l+inset,t+inset,r-inset,b-inset);
        c.drawRoundRect(rect,Math.max(0,radius-inset),Math.max(0,radius-inset),paint);
        paint.setStyle(Paint.Style.FILL);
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
        if((listener==null&&gripListener==null)||scale<=0)return false;
        if(e.getActionMasked()==MotionEvent.ACTION_DOWN)return true;
        if(e.getActionMasked()==MotionEvent.ACTION_UP){
            float x=(e.getX()-ox)/(W*scale),y=(e.getY()-oy)/(H*scale);
            if(x<0||x>1||y<0||y>1)return true;
            if(mode==Mode.GRIP){
                Grip value=x<=.25f?Grip.LEFT:x>=.75f?Grip.RIGHT:null;
                if(value!=null&&gripListener!=null){selectGrip(value);performClick();gripListener.accept(value);}
                return true;
            }
            if(mode==Mode.ZONES){
                Location value=Location.zoneAt(x,y,zoneSide);
                if(value!=null&&listener!=null){selectZone(zoneSide,value);performClick();listener.accept(value);}
                return true;
            }
            selection=Location.at(x,y);markedX=x;markedY=y;
            invalidate();performClick();listener.accept(selection);return true;
        }
        return true;
    }
    @Override public boolean performClick(){super.performClick();return true;}
}
