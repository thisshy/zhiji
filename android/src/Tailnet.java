package io.github.thisshy.zhiji;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/** Only the bundled interface can use this client. No localhost listener or VPN service. */
final class Tailnet {
    private final String name;
    private final String device;
    private final File dir;
    private volatile Uri login;
    private final Map<String, String> uploads = new LinkedHashMap<>();
    private static final int PREFIX = 3;
    private static volatile boolean loaded;
    private static native byte[] call(byte[] request);

    private static synchronized void load() {
        if (loaded) return;
        System.loadLibrary("zhiji");
        loaded = true;
    }

    Tailnet(Context context, SharedPreferences prefs, String device) {
        String saved = prefs.getString("node", null);
        if (saved == null) {
            saved = "zhiji-android-" + UUID.randomUUID().toString().substring(0, 8);
            prefs.edit().putString("node", saved).apply();
        }
        name = saved;
        this.device = device;
        dir = new File(context.getNoBackupFilesDir(), "tailnet");
    }

    // WebResourceRequest omits POST bodies. Keep them in memory for one request
    // from this page, and expose no other methods to JavaScript.
    @JavascriptInterface public synchronized String prepare(String body) {
        if (body == null || body.isEmpty() || body.length() > 150000) return "";
        if (uploads.size() >= 16) uploads.remove(uploads.keySet().iterator().next());
        String id = UUID.randomUUID().toString();
        uploads.put(id, body);
        return id;
    }

    private synchronized String takeBody(WebResourceRequest request) {
        for (Map.Entry<String, String> header : request.getRequestHeaders().entrySet()) {
            if (header.getKey().equalsIgnoreCase("X-Zhiji-Request")) return uploads.remove(header.getValue());
        }
        return null;
    }

    private byte[] send(String action, String path, String body) throws JSONException, IOException {
        load();
        JSONObject data = new JSONObject().put("action", action).put("device", device);
        if (action.equals("state")) {
            data.put("name", name).put("dir", dir.getAbsolutePath())
                .put("desktop", Computers.DESKTOP).put("laptop", Computers.LAPTOP);
        } else {
            data.put("path", path).put("body", body);
        }
        byte[] reply = call(data.toString().getBytes(StandardCharsets.UTF_8));
        if (reply == null || reply.length < PREFIX) throw new IOException();
        return reply;
    }

    private static int code(byte[] reply) {
        return (reply[0] - '0') * 100 + (reply[1] - '0') * 10 + reply[2] - '0';
    }

    private static WebResourceResponse response(int code, byte[] bytes, int offset) {
        return new WebResourceResponse("application/json", "UTF-8", code, code == 200 ? "OK" : "Link error",
            Collections.singletonMap("Cache-Control", "no-store"),
            new ByteArrayInputStream(bytes, offset, bytes.length - offset));
    }

    WebResourceResponse status() {
        try {
            byte[] reply = send("state", "", "");
            if (code(reply) != 200) throw new IOException();
            JSONObject state = new JSONObject(new String(reply, PREFIX, reply.length - PREFIX, StandardCharsets.UTF_8));
            Uri url = Uri.parse(state.optString("login"));
            // Authentication is always handled by the system browser, never by the WebView.
            login = "https".equals(url.getScheme()) && "login.tailscale.com".equals(url.getHost())
                && url.getUserInfo() == null && url.getPort() == -1 ? url : null;
            String stage = state.getString("state");
            if (stage.equals("login") && login == null) stage = "failed";
            JSONObject page = new JSONObject().put("state", stage).put("name", name);
            return response(200, page.toString().getBytes(StandardCharsets.UTF_8), 0);
        } catch (JSONException | IOException | LinkageError e) {
            return response(503, new byte[0], 0);
        }
    }

    Uri loginUrl() { return login; }

    WebResourceResponse request(WebResourceRequest req) {
        String body = "";
        if ("POST".equals(req.getMethod())) body = takeBody(req);
        else if (!"GET".equals(req.getMethod())) body = null;
        if (body == null) return response(400, new byte[0], 0);
        Uri url = req.getUrl();
        String query = url.getEncodedQuery();
        try {
            byte[] reply = send("api", url.getEncodedPath() + (query == null ? "" : "?" + query), body);
            return response(code(reply), reply, PREFIX);
        } catch (JSONException | IOException | LinkageError e) {
            return response(502, new byte[0], 0);
        }
    }

    InputStream export(String path) throws IOException {
        try {
            byte[] reply = send("api", path, "");
            if (code(reply) != 200) throw new IOException();
            return new ByteArrayInputStream(reply, PREFIX, reply.length - PREFIX);
        } catch (JSONException | LinkageError e) {
            throw new IOException(e);
        }
    }

    static void stop() {
        if (loaded) call("{\"action\":\"stop\"}".getBytes(StandardCharsets.UTF_8));
    }
}
