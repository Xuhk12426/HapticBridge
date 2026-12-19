package dev.hapticbridge.mobile;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.Charset;
import java.util.List;

/** Fetches the public GitHub release feed for HapticBridge without credentials. */
final class UpdateChecker {
    static final String FEED = "https://api.github.com/repos/Xuhk12426/HapticBridge/releases?per_page=30";

    private UpdateChecker() { }

    static List<UpdateRelease> check(String userAgent) throws UpdateException {
        HttpURLConnection connection = null;
        try {
            connection = (HttpURLConnection) new URL(FEED).openConnection();
            connection.setConnectTimeout(10000);
            connection.setReadTimeout(20000);
            connection.setRequestProperty("User-Agent", userAgent);
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            int status = connection.getResponseCode();
            if (status == 403 || status == 429)
                throw new UpdateException("GitHub is rate-limiting update checks from this network. Try again later.");
            if (status == 404)
                throw new UpdateException("The HapticBridge update feed was not found.");
            if (status < 200 || status >= 300)
                throw new UpdateException("GitHub returned HTTP " + status + " for the update feed.");
            return UpdateJson.releases(read(connection.getInputStream()));
        } catch (UpdateException failure) {
            throw failure;
        } catch (IOException failure) {
            throw new UpdateException("The update server could not be reached. Check the network connection.");
        } catch (RuntimeException failure) {
            throw new UpdateException("The update feed was not valid.");
        } finally {
            if (connection != null) connection.disconnect();
        }
    }

    private static String read(InputStream stream) throws IOException {
        StringBuilder text = new StringBuilder();
        BufferedReader reader = new BufferedReader(new InputStreamReader(stream, Charset.forName("UTF-8")));
        char[] buffer = new char[8192];
        int count;
        while ((count = reader.read(buffer)) >= 0) text.append(buffer, 0, count);
        return text.toString();
    }

    /** A failure whose message is already suitable to show to the user. */
    static final class UpdateException extends Exception {
        final String userMessage;

        UpdateException(String userMessage) {
            super(userMessage);
            this.userMessage = userMessage;
        }
    }
}