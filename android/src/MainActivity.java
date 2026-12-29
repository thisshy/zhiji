package io.github.thisshy.zhiji;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputConnectionWrapper;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashMap;
import java.util.Map;

/** Keep the interface in the APK and each computer's API on its original origin. */
public final class MainActivity extends Activity {
    private static final int SAVE_REPORT = 21;
    private static final String VPN_APP = "com.tailscale.ipn";
    private static final String POLICY = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        + "img-src 'self' data:; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'";
    private String device;
    private String origin;
    private String report;
    private boolean opened;
    private FrameLayout frame;
    private WebView page;
    private Tailnet tunnel;
    private static final Handler lifecycle = new Handler(Looper.getMainLooper());
    private static final Runnable stopTunnel = () -> new Thread(Tailnet::stop, "zhiji-stop").start();

    private static String address(String name) {
        return "laptop".equals(name) ? Computers.LAPTOP : Computers.DESKTOP;
    }

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        device = getPreferences(MODE_PRIVATE).getString("device", Computers.DEFAULT);
        if (address(device).isEmpty()) device = Computers.DEFAULT;
        origin = address(device);
        if (saved != null) report = saved.getString("report");
        if (Build.VERSION.SDK_INT >= 33) {
            setRecentsScreenshotEnabled(false);
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        }
        frame = new FrameLayout(this);
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            getWindow().setNavigationBarContrastEnforced(false);
            frame.setOnApplyWindowInsetsListener((view, window) -> {
                Insets safe = window.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        setContentView(frame);
        boolean night = (getResources().getConfiguration().uiMode
            & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        bars(night);
        open();
    }

    private void bars(boolean night) {
        int color = night ? Color.rgb(16, 28, 34) : Color.rgb(248, 248, 244);
        frame.setBackgroundColor(color);
        if (page != null) page.setBackgroundColor(color);
        getWindow().setStatusBarColor(color);
        getWindow().setNavigationBarColor(color);
        if (Build.VERSION.SDK_INT >= 30) {
            int light = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getInsetsController().setSystemBarsAppearance(night ? 0 : light, light);
        } else {
            getWindow().getDecorView().setSystemUiVisibility(night ? 0 :
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        }
    }

    // Android IMEs may send an editor action instead of a DOM Enter key.
    private final class ChatWebView extends WebView {
        ChatWebView() { super(MainActivity.this); }

        @Override public InputConnection onCreateInputConnection(EditorInfo info) {
            InputConnection input = super.onCreateInputConnection(info);
            if (input == null || (info.imeOptions & EditorInfo.IME_MASK_ACTION) != EditorInfo.IME_ACTION_SEND)
                return input;
            info.imeOptions &= ~EditorInfo.IME_FLAG_NO_ENTER_ACTION;
            return new InputConnectionWrapper(input, false) {
                @Override public boolean performEditorAction(int action) {
                    if (action != EditorInfo.IME_ACTION_SEND) return super.performEditorAction(action);
                    finishComposingText();
                    post(() -> {
                        if (page == ChatWebView.this) evaluateJavascript(
                            "document.activeElement?.dispatchEvent(new Event('zhiji-send'))", null);
                    });
                    return true;
                }
            };
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void open() {
        page = new ChatWebView();
        frame.addView(page, new FrameLayout.LayoutParams(-1, -1));
        page.setBackgroundColor(Color.TRANSPARENT);
        page.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        page.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings options = page.getSettings();
        options.setJavaScriptEnabled(true);
        options.setDomStorageEnabled(true);
        options.setAllowFileAccess(false);
        options.setAllowContentAccess(false);
        options.setGeolocationEnabled(false);
        options.setCacheMode(WebSettings.LOAD_NO_CACHE);
        options.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        options.setSupportMultipleWindows(false);
        CookieManager.getInstance().setAcceptCookie(false);
        boolean independent = !Computers.EMULATOR && getPreferences(MODE_PRIVATE).getBoolean("independent", false);
        tunnel = independent ? new Tailnet(this, getPreferences(MODE_PRIVATE), device) : null;
        if (independent) page.addJavascriptInterface(tunnel, "ZhijiBody");
        page.setWebViewClient(new Client(origin, tunnel));
        boolean dual = !Computers.DESKTOP.isEmpty() && !Computers.LAPTOP.isEmpty();
        page.loadUrl(origin + "/?device=" + device + (dual ? "&dual=1" : "")
            + (opened ? "&switched=1" : "")
            + (Computers.EMULATOR ? "" : independent ? "&link=app" : "&link=system"));
        opened = true;
    }

    private boolean vpnAvailable() {
        if (Computers.EMULATOR) return true;
        ConnectivityManager manager = getSystemService(ConnectivityManager.class);
        Network network = manager.getActiveNetwork();
        NetworkCapabilities caps = manager.getNetworkCapabilities(network);
        LinkProperties props = manager.getLinkProperties(network);
        if (caps == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) || props == null) return false;
        // An unrelated VPN (e.g. Clash) must not receive requests to the private API.
        for (android.net.LinkAddress address : props.getLinkAddresses()) {
            byte[] ip = address.getAddress().getAddress();
            if (ip.length == 4 && ip[0] == 100 && (ip[1] & 0xc0) == 0x40
                    && (Computers.PHONE.isEmpty() || Computers.PHONE.equals(address.getAddress().getHostAddress()))) {
                return true;
            }
        }
        return false;
    }

    private void changeLink(boolean independent) {
        if (Computers.EMULATOR || independent == (tunnel != null)) return;
        getPreferences(MODE_PRIVATE).edit().putBoolean("independent", independent).apply();
        removePage();
        if (!independent) stopTunnel.run();
        open();
    }

    private void signIn() {
        Uri url = tunnel == null ? null : tunnel.loginUrl();
        if (url == null) { toast("请刷新后再登录"); return; }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (android.content.ActivityNotFoundException e) {
            toast("未找到可用的浏览器");
        }
    }

    private void switchDevice() {
        String next = device.equals("desktop") ? "laptop" : "desktop";
        if (address(next).isEmpty()) return;
        getPreferences(MODE_PRIVATE).edit().putString("device", next).apply();
        device = next;
        origin = address(next);
        // Never leave the previous computer in WebView's back stack.
        removePage();
        open();
    }

    private void showVpn() {
        Intent intent = getPackageManager().getLaunchIntentForPackage(VPN_APP);
        if (intent != null) {
            try {
                startActivity(intent);
                return;
            } catch (android.content.ActivityNotFoundException ignored) { }
        }
        toast("请在手机上安装并打开 Tailscale");
    }

    private static WebResourceResponse denied(int code) {
        return new WebResourceResponse("text/plain", "UTF-8", code, code == 503 ? "VPN unavailable" : "Blocked",
            java.util.Collections.singletonMap("Cache-Control", "no-store"), new ByteArrayInputStream(new byte[0]));
    }

    private final class Client extends WebViewClient {
        private final String base;

        private final Tailnet connection;

        Client(String base, Tailnet connection) {
            this.base = base;
            this.connection = connection;
        }

        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri url = req.getUrl();
            if (!url.toString().startsWith(base + "/")) return denied(403);
            String path = url.getEncodedPath();
            if (path == null) return denied(403);
            if (path.startsWith("/api/") && !req.isForMainFrame()) {
                if (connection != null) return connection.request(req);
                return vpnAvailable() ? null : denied(503);
            }
            if (!"GET".equals(req.getMethod())) return denied(403);
            if (connection != null && path.equals("/_android/status") && !req.isForMainFrame()) {
                return connection.status();
            }
            if (path.equals("/_android/dark") || path.equals("/_android/light")) {
                view.post(() -> { if (view == page) bars(path.endsWith("dark")); });
                return new WebResourceResponse("text/plain", "UTF-8", new ByteArrayInputStream(new byte[0]));
            }
            String name = path.equals("/") ? "index.html" : path.substring(1);
            if (!name.matches("(?:assets/)?[A-Za-z0-9_-]+\\.(?:html|js|css|webp|svg|png|webmanifest)"))
                return denied(403);
            String type;
            switch (name.substring(name.lastIndexOf('.') + 1)) {
                case "html": type = "text/html"; break;
                case "js": type = "text/javascript"; break;
                case "css": type = "text/css"; break;
                case "webp": type = "image/webp"; break;
                case "svg": type = "image/svg+xml"; break;
                case "png": type = "image/png"; break;
                default: type = "application/manifest+json";
            }
            Map<String, String> headers = new HashMap<>();
            headers.put("Content-Security-Policy", POLICY);
            headers.put("Referrer-Policy", "no-referrer");
            headers.put("Cache-Control", "no-store");
            try {
                return new WebResourceResponse(type, "UTF-8", 200, "OK", headers, getAssets().open(name));
            } catch (IOException e) {
                return denied(404);
            }
        }

        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            if (view != page || !req.isForMainFrame() || !req.hasGesture()) return true;
            String target = req.getUrl().toString();
            if (target.equals("zhiji://switch")) {
                view.post(() -> { if (page == view) switchDevice(); });
            } else if (target.equals("zhiji://independent") || target.equals("zhiji://system")) {
                view.post(() -> { if (page == view) changeLink(target.equals("zhiji://independent")); });
            } else if (target.equals("zhiji://login")) {
                signIn();
            } else if (target.equals("zhiji://tailscale")) {
                showVpn();
            } else if (target.startsWith(base + "/api/export/")) {
                String period = req.getUrl().getEncodedPath().substring("/api/export/".length());
                if (period.matches("[0-9]{4}(-[0-9]{2})?")) {
                    saveReport(period, "知己-" + period + ".html");
                } else if (period.matches("weekly/[0-9a-f]{32}")) {
                    String start = req.getUrl().getQueryParameter("start");
                    if (start != null && start.matches("[0-9]{4}-[0-9]{2}-[0-9]{2}"))
                        saveReport(period, "科研周报-" + start + ".md");
                }
            } else if (isPaper(req.getUrl())) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, req.getUrl()).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (android.content.ActivityNotFoundException e) {
                    toast("没有可用的浏览器，请复制论文链接");
                }
            }
            return true;
        }

        @Override public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (view == page) {
                removePage();
                open();
            }
            return true;
        }
    }

    private static boolean isPaper(Uri uri) {
        String authority = uri.getEncodedAuthority();
        return "https".equals(uri.getScheme()) && ("arxiv.org".equals(authority)
            || "inspirehep.net".equals(authority) || "doi.org".equals(authority));
    }

    private void saveReport(String period, String filename) {
        if (tunnel == null && !vpnAvailable()) { toast("请先连接 Tailscale"); return; }
        report = period;
        Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(period.startsWith("weekly/") ? "text/markdown" : "text/html")
            .putExtra(Intent.EXTRA_TITLE, filename);
        try {
            startActivityForResult(intent, SAVE_REPORT);
        } catch (android.content.ActivityNotFoundException e) {
            report = null;
            toast("未找到文件选择器");
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != SAVE_REPORT) return;
        String period = report;
        report = null;
        if (result != RESULT_OK || data == null || data.getData() == null || period == null) return;
        String url = origin + "/api/export/" + period;
        Uri destination = data.getData();
        Tailnet connection = tunnel;
        new Thread(() -> export(url, destination, connection), "zhiji-export").start();
    }

    private void export(String address, Uri destination, Tailnet connection) {
        HttpURLConnection conn = null;
        boolean weekly = address.contains("/api/export/weekly/");
        String label = weekly ? "周报" : "回顾";
        try {
            URL url = new URL(address);
            InputStream stream;
            if (connection != null) {
                stream = connection.export(url.getPath());
            } else {
                if (!vpnAvailable()) throw new IOException();
                conn = (HttpURLConnection) url.openConnection();
                conn.setInstanceFollowRedirects(false);
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(20000);
                conn.setUseCaches(false);
                conn.setRequestProperty("X-Zhiji", "1");
                if (conn.getResponseCode() != 200 || conn.getContentType() == null
                        || !conn.getContentType().startsWith(weekly ? "text/markdown" : "text/html")) throw new IOException();
                stream = conn.getInputStream();
            }
            try (InputStream in = stream;
                 OutputStream out = getContentResolver().openOutputStream(destination, "wt")) {
                if (out == null) throw new IOException();
                byte[] chunk = new byte[16384];
                int count;
                while ((count = in.read(chunk)) != -1) out.write(chunk, 0, count);
            }
            toast(label + "已保存");
        } catch (IOException | SecurityException e) {
            toast(label + "保存失败，请检查连接后重试");
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    private void toast(String text) {
        runOnUiThread(() -> Toast.makeText(this, text, Toast.LENGTH_SHORT).show());
    }

    private void back() {
        WebView current = page;
        current.evaluateJavascript("!document.dispatchEvent(new Event('zhiji-back',{cancelable:true}))",
            handled -> {
                if (page == current && !"true".equals(handled)) moveTaskToBack(true);
            });
    }

    @Override public void onBackPressed() { back(); }

    @Override protected void onSaveInstanceState(Bundle state) {
        if (report != null) state.putString("report", report);
        super.onSaveInstanceState(state);
    }

    @Override protected void onResume() {
        super.onResume();
        lifecycle.removeCallbacks(stopTunnel);
        page.onResume();
    }

    @Override protected void onPause() {
        page.onPause();
        if (tunnel != null) lifecycle.postDelayed(stopTunnel, 120000);
        super.onPause();
    }

    private void removePage() {
        WebView previous = page;
        page = null;
        frame.removeView(previous);
        previous.destroy();
    }

    @Override protected void onDestroy() {
        removePage();
        super.onDestroy();
    }
}
