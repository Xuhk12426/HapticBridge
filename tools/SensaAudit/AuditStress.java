package dev.kishilab.diagnostics;

import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.io.*;
import java.util.*;

/** Independent host audit. Captures the actual writer bytes for each finite playback slot. */
public final class AuditStress {
    static final class Clock implements PcmPlayback.Clock {
        long now;
        public long now() { return now; }
        public void waitUntil(long deadline, PcmPlayback.Stop stop) { now = deadline; }
    }
    static final class Capture {
        final byte[][] reports;
        int slot = -1;
        Capture(int n) { reports = new byte[n][]; }
        int write(byte[] bytes) {
            if (slot >= 0 && slot < reports.length && reports[slot] == null)
                reports[slot] = bytes.clone();
            return bytes.length;
        }
    }
    static double[] targets(String name, int side, double t) {
        switch (name) {
            case "tone_137": return side == 0 ? new double[]{137} : new double[0];
            case "off_grid": return new double[]{side == 0 ? 287.3 : 83.6};
            case "close_7": return side == 0 ? new double[]{173.2,180.2} : new double[0];
            case "close_18": return side == 0 ? new double[]{192.6,210.6} : new double[0];
            case "wide": return side == 0 ? new double[]{62.3,343.8} : new double[0];
            case "fast_chirp": return side == 0 ? new double[]{55+2700*(t%.12)} : new double[0];
            case "steps": return side == 0 ? new double[]{new int[]{91,327,146,266}[(int)(t/.075)%4]} : new double[0];
            case "am_mod": return side == 0 ? new double[]{185.4} : new double[0];
            case "ramp": return side == 0 ? new double[]{242.1} : new double[0];
            case "mixed": return side == 0 ? new double[]{105,277} : new double[]{193};
            case "stereo": return new double[]{side == 0 ? 119.7 : 311.2};
            case "held_pair": return side == 0 ? new double[]{148.4,163.8} : new double[0];
            case "held_chord": return side == 0 ? new double[]{74.2,229.7} : new double[]{310.4};
            case "held_stereo": return new double[]{side == 0 ? 201.3 : 204.7};
            case "switching":
                int part = (int)(t/.055)%4;
                if (part == 0 && side == 0) return new double[]{96};
                if (part == 1 && side == 1) return new double[]{296};
                return new double[0];
            default: return new double[0];
        }
    }
    // Fit phase only, retaining each encoded amplitude. The proxy omits transient primitives.
    static double[] toneError(short[] pcm, int start, int count, int side, SensaExtendedReport.Grip grip, boolean joint) {
        double[] residual = new double[count];
        for (int i=0;i<count;i++) residual[i]=pcm[2*(start+i)+side]/32768.0;
        double[] original = residual.clone();
        double[][] waves = new double[grip.bandCount][count];
        if (joint && grip.bandCount > 1) {
            int terms=2*grip.bandCount;
            double[][] basis=new double[terms][count], matrix=new double[terms][terms+1];
            for (int b=0;b<grip.bandCount;b++) for (int i=0;i<count;i++) {
                int p=Math.min(3,4*i/count);
                double a=grip.bands[b].amplitudes[p]/63.0;
                double angle=2*Math.PI*(30+370.0*grip.bands[b].frequencies[p]/127)*i/4000;
                basis[2*b][i]=a*Math.cos(angle); basis[2*b+1][i]=a*Math.sin(angle);
            }
            for (int a=0;a<terms;a++) {
                for (int b=0;b<terms;b++) for (int i=0;i<count;i++) matrix[a][b]+=basis[a][i]*basis[b][i];
                for (int i=0;i<count;i++) matrix[a][terms]+=basis[a][i]*original[i];
                matrix[a][a]+=1e-8;
            }
            for (int a=0;a<terms;a++) {
                int pivot=a;
                for (int b=a+1;b<terms;b++) if (Math.abs(matrix[b][a])>Math.abs(matrix[pivot][a])) pivot=b;
                double[] tmp=matrix[a];matrix[a]=matrix[pivot];matrix[pivot]=tmp;
                for (int b=a+1;b<terms;b++) {
                    double r=matrix[b][a]/matrix[a][a];
                    for (int c=a+1;c<=terms;c++) matrix[b][c]-=r*matrix[a][c];
                }
            }
            double[] solution=new double[terms];
            for (int a=terms-1;a>=0;a--) {
                double value=matrix[a][terms];
                for (int b=a+1;b<terms;b++) value-=matrix[a][b]*solution[b];
                solution[a]=value/matrix[a][a];
            }
            for (int b=0;b<grip.bandCount;b++) {
                double norm=Math.hypot(solution[2*b],solution[2*b+1]);
                double x=norm>0?solution[2*b]/norm:1, y=norm>0?solution[2*b+1]/norm:0;
                for (int i=0;i<count;i++) {
                    waves[b][i]=x*basis[2*b][i]+y*basis[2*b+1][i];
                    residual[i]-=waves[b][i];
                }
            }
        }
        for (int pass=0;pass<(joint?16:3);pass++) for (int b=0;b<grip.bandCount;b++) {
            SensaExtendedReport.Band band=grip.bands[b];
            for (int i=0;i<count;i++) residual[i]+=waves[b][i];
            double cc=0,ss=0,cs=0,xc=0,xs=0;
            double[] c=new double[count], s=new double[count];
            for (int i=0;i<count;i++) {
                int p=Math.min(3,4*i/count);
                double a=band.amplitudes[p]/63.0;
                double angle=2*Math.PI*(30+370.0*band.frequencies[p]/127)*i/4000;
                c[i]=a*Math.cos(angle); s[i]=a*Math.sin(angle);
                cc+=c[i]*c[i]; ss+=s[i]*s[i]; cs+=c[i]*s[i];
                xc+=residual[i]*c[i]; xs+=residual[i]*s[i];
            }
            double det=cc*ss-cs*cs, u=1,v=0;
            if (det>1e-12) {u=(xc*ss-xs*cs)/det; v=(xs*cc-xc*cs)/det;}
            double norm=Math.hypot(u,v);
            if (norm>0) {u/=norm;v/=norm;}
            for (int i=0;i<count;i++) {waves[b][i]=u*c[i]+v*s[i];residual[i]-=waves[b][i];}
        }
        double error=0,energy=0,output=0;
        for (int i=0;i<count;i++) {
            error+=residual[i]*residual[i]; energy+=original[i]*original[i];
            double y=original[i]-residual[i]; output+=y*y;
        }
        return new double[]{error,energy,output};
    }
    static String hex(byte[] bytes) {
        if (bytes==null) return "";
        StringBuilder s=new StringBuilder();
        for (byte b:bytes) s.append(String.format(Locale.ROOT,"%02x",b&255));
        return s.toString();
    }
    static void run(Path wav, Path out, String version, PrintWriter csv, PrintWriter wire) throws Exception {
        LocalHapticSource input;
        try(InputStream stream=Files.newInputStream(wav)) { input=LocalHapticSource.read(stream); }
        if(input.sampleRate()!=4000) throw new IllegalArgumentException("Expected 4 kHz fixture");
        short[] pcm=input.samples;
        String name=wav.getFileName().toString().replace(".wav","");
        for(SensaHdProtocol.Route route:SensaHdProtocol.Route.values()) {
            for(SensaHdProtocol.Mode mode:route.modes()) for(boolean universal:new boolean[]{false,true}) {
                SensaHdCapabilities cap=SensaHdCapabilities.forApprovedRoute(route);
                if(universal && mode!=cap.mode) continue;
                int n=(pcm.length/2)/mode.pairs();
                Capture capWire=new Capture(n);
                SensaHdPlayback.Source source=(stereo,frame)->{
                    capWire.slot=frame;
                    System.arraycopy(pcm,frame*stereo.length,stereo,0,stereo.length);
                };
                PcmPlayback.Result result=universal ?
                    SensaHdPlayback.playUniversal(cap,source,n,new Clock(),capWire::write,new PcmPlayback.Stop(),(a,b,c)->{}) :
                    SensaHdPlayback.play(mode,source,n,new Clock(),capWire::write,new PcmPlayback.Stop(),(a,b,c)->{});
                if(result.error!=null) throw new AssertionError(result.error);
                double err=0,jointErr=0,in=0,outEnergy=0,ferr=0;
                int events=0,maxEvent=0,quietOut=0,maxCode=0,targets=0,hits=0,missing=0;
                for(int frame=0;frame<n;frame++) {
                    byte[] bytes=capWire.reports[frame];
                    SensaExtendedReport.Frame decoded=bytes==null ? new SensaExtendedReport.Frame(mode.duration) : SensaExtendedReport.decode(bytes);
                    wire.printf(Locale.ROOT,"%s\t%s\t%s\t%s\t%d\t%s%n",version,name,route,mode+(universal?"/G":"/F"),frame,hex(bytes));
                    for(int side=0;side<2;side++) {
                        SensaExtendedReport.Grip grip=decoded.grips[side];
                        int start=frame*mode.pairs(),count=mode.pairs();
                        double[] score=toneError(pcm,start,count,side,grip,false);
                        jointErr+=toneError(pcm,start,count,side,grip,true)[0];
                        err+=score[0];in+=score[1];outEnergy+=score[2];
                        boolean active=grip.transientCount>0;
                        for(int b=0;b<grip.bandCount;b++) for(int a:grip.bands[b].amplitudes) {
                            maxCode=Math.max(maxCode,a); if(a>0) active=true;
                        }
                        for(int j=0;j<grip.transientCount;j++) {
                            events++;maxEvent=Math.max(maxEvent,grip.transients[j].amplitude);
                        }
                        if(score[1]==0 && active) quietOut++;
                        double t=(start+count/2.0)/4000;
                        for(double target:targets(name,side,t)) {
                            targets++;double best=Double.POSITIVE_INFINITY;
                            for(int b=0;b<grip.bandCount;b++) {
                                SensaExtendedReport.Band band=grip.bands[b];
                                if(Arrays.stream(band.amplitudes).max().orElse(0)==0) continue;
                                double hz=30+370.0*band.frequencies[0]/127;
                                best=Math.min(best,Math.abs(target-hz));
                            }
                            if(Double.isInfinite(best)) {missing++;continue;}
                            ferr+=best;if(best<=5)hits++;
                        }
                    }
                }
                csv.printf(Locale.ROOT,"%s,%s,%s,%s,%s,%d,%.6f,%.6f,%.6f,%.4f,%d,%d,%d,%d,%d,%d,%d,%d%n",
                    version,name,route,mode,universal?"G":"F",n,in==0?0:Math.sqrt(err/in),
                    in==0?0:Math.sqrt(outEnergy/in),in==0?0:Math.sqrt(jointErr/in),targets==missing?0:ferr/(targets-missing),
                    targets,hits,missing,events,maxEvent,quietOut,maxCode,result.completed);
            }
        }
    }
    public static void main(String[] args) throws Exception {
        Path fixtures=Paths.get(args[0]), out=Paths.get(args[1]); String version=args[2];
        try(PrintWriter csv=new PrintWriter(Files.newBufferedWriter(out.resolve(version+"-stress.csv"),StandardCharsets.UTF_8));
            PrintWriter wire=new PrintWriter(Files.newBufferedWriter(out.resolve(version+"-wire.tsv"),StandardCharsets.UTF_8))) {
            csv.println("version,signal,route,mode,profile,slots,tone_nrmse,tone_rms_ratio,joint_nrmse,frequency_mae_hz,targets,within_5hz,missing,events,max_event,zero_input_active,max_band_code,writes");
            wire.println("version\tsignal\troute\tmode_profile\tslot\tusb_hex");
            try(java.util.stream.Stream<Path> files=Files.list(fixtures)) {
                for(Path p:(Iterable<Path>)files.filter(f->f.toString().endsWith(".wav")).sorted()::iterator)
                    run(p,out,version,csv,wire);
            }
        }
    }
}
