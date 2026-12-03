package dev.hapticbridge.mobile;

import java.io.BufferedReader;
import java.nio.file.Files;
import java.nio.file.Paths;

/** Replays a local AndroidRuntime MotionCapture CSV through the production stationary estimator. */
public final class MotionReplay {
    public static void main(String[] args) throws Exception {
        String capture = args[0];
        for (int i = 1; i < args.length; i++) {
            long offset = Math.round(Double.parseDouble(args[i]) * 1e9);
            StationaryMotion calibration = new StationaryMotion(true, true);
            long first = 0;
            boolean converged = false;
            try (BufferedReader reader = Files.newBufferedReader(Paths.get(capture))) {
                reader.readLine();
                for (String line; (line = reader.readLine()) != null;) {
                    String[] columns = line.split(",");
                    long at = Long.parseLong(columns[0]);
                    if (first == 0) first = at;
                    long elapsed = at - first - offset;
                    if (elapsed < 0 || elapsed >= 3_500_000_000L) continue;
                    float[] values = {Float.parseFloat(columns[2]), Float.parseFloat(columns[3]),
                            Float.parseFloat(columns[4])};
                    boolean accepted;
                    switch (columns[1]) {
                        case "1": accepted = calibration.acceleration(values, at); break;
                        case "4": accepted = calibration.gyroscope(values, at); break;
                        default: continue;
                    }
                    if (accepted) {
                        float[] bias = new float[3];
                        calibration.applyBias(bias);
                        System.out.println("Accepted window " + args[i] + " s at +" + elapsed / 1_000_000 +
                                " ms. " + calibration.summary(bias));
                        converged = true;
                        break;
                    }
                }
            }
            if (!converged)
                throw new AssertionError("Calibration did not converge: " + calibration.summary(new float[3]));
        }
    }
}
