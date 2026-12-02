package com.peropix.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * 껍데기 — 데스크톱의 Tauri(`src-tauri`)가 하던 일을 한다.
 * 파이썬 백엔드(Chaquopy)를 띄우고, 화면(`dist/` → assets/ui)을 웹뷰에 같은 오리진(127.0.0.1)으로 내준다.
 * ★화면 파일은 웹뷰가 자산에서 바로 읽는다(`shouldInterceptRequest`). `/k/<열쇠>/…` 만 진짜 서버로 간다.
 */
public class MainActivity extends Activity {
    private static final String TAG = "PeroPix";
    private static final int REQ_FILE = 1;
    private static final int BG = 0xFF16161A;

    /** 프로세스에 하나 — 화면이 다시 만들어져도(렌더러 죽음·뒤로 가기) 백엔드는 그대로다 */
    static volatile String origin, api, error;
    static volatile boolean started;

    private WebView web;
    private TextView splash;
    private final Set<String> ui = new HashSet<>();
    private ValueCallback<Uri[]> fileCb;
    private boolean askingStorage;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setDecorFitsSystemWindows(false);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BG);
        root.setOnApplyWindowInsetsListener((v, in) -> {
            Insets i = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime()
                    | WindowInsets.Type.displayCutout());
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return WindowInsets.CONSUMED;
        });
        web = new WebView(this);
        splash = new TextView(this);
        splash.setTextColor(0xFFB0B0B8);
        splash.setGravity(Gravity.CENTER);
        splash.setPadding(48, 48, 48, 48);
        splash.setText("PeroPix 시작 중…");
        splash.setBackgroundColor(BG);
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        root.addView(splash, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);

        indexUi("ui");
        setupWeb();
        if (Build.VERSION.SDK_INT >= 33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, () -> moveTaskToBack(true));
        if (prefs().getString("data", null) != null) boot();
        else askStorage();
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true); // ★끄지 않는다 — 큐가 돌고 있을 수 있다. 끄려면 알림의 「종료」
    }

    // ── 저장 위치 ─────────────────────────────────────────────
    private SharedPreferences prefs() {
        return getSharedPreferences("peropix", MODE_PRIVATE);
    }

    private static File publicDir() {
        return new File(Environment.getExternalStorageDirectory(), "PeroPix");
    }

    private void useDir(File d) {
        prefs().edit().putString("data", d.getAbsolutePath()).apply();
        boot();
    }

    /** 처음 한 번 — 내장 메모리 `/PeroPix` (갤러리·내 파일에서 보인다) 또는 앱 전용 폴더 */
    private void askStorage() {
        if (Environment.isExternalStorageManager()) {
            useDir(publicDir());
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("저장 위치")
                .setMessage("그림과 작업물을 내장 메모리의 PeroPix 폴더에 두면 갤러리·내 파일에서 바로 보입니다.\n"
                        + "그러려면 '모든 파일 접근' 권한이 필요합니다.")
                .setCancelable(false)
                .setPositiveButton("권한 주기", (d, w) -> {
                    askingStorage = true;
                    startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            Uri.parse("package:" + getPackageName())));
                })
                .setNegativeButton("앱 안에만 저장", (d, w) -> useDir(getExternalFilesDir(null)))
                .show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (askingStorage) {
            askingStorage = false;
            askStorage();
        }
    }

    // ── 백엔드 ───────────────────────────────────────────────
    private void boot() {
        startForegroundService(new Intent(this, BackendService.class));
        new Thread(() -> {
            try {
                if (!started) {
                    started = true;
                    String data = prefs().getString("data", null);
                    new File(data, "data").mkdirs();
                    new File(data, "data/.nomedia").createNewFile(); // 썸네일·캐시가 갤러리에 안 뜨게
                    File inner = new File(getFilesDir(), "inner");
                    extract(inner);
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
                    PyObject m = Python.getInstance().getModule("android_main");
                    byte[] k = new byte[24];
                    new SecureRandom().nextBytes(k);
                    StringBuilder key = new StringBuilder();
                    for (byte b : k) key.append(String.format("%02x", b));
                    int port = m.callAttr("prepare", inner.getAbsolutePath(), data, key.toString()).toInt();
                    origin = "http://127.0.0.1:" + port;
                    api = origin + "/k/" + key;
                    new Thread(null, () -> {
                        try {
                            m.callAttr("serve");
                            error = "백엔드가 멈췄습니다";
                        } catch (Throwable e) {
                            error = String.valueOf(e);
                            Log.e(TAG, "serve", e);
                        }
                    }, "peropix-backend", 16 << 20).start();
                }
                waitHealth();
                runOnUiThread(() -> web.loadUrl(origin + "/index.html"));
            } catch (Throwable e) {
                Log.e(TAG, "boot", e);
                String msg = "백엔드를 띄우지 못했습니다\n\n" + e + "\n\n로그: "
                        + prefs().getString("data", "") + "/logs/peropix.log";
                runOnUiThread(() -> {
                    splash.setVisibility(View.VISIBLE);
                    splash.setText(msg);
                });
            }
        }, "peropix-boot").start();
    }

    private void waitHealth() throws Exception {
        long end = System.currentTimeMillis() + 180_000; // 첫 실행은 파이썬을 풀고 컴파일하느라 오래 걸린다
        while (System.currentTimeMillis() < end) {
            if (error != null) throw new IllegalStateException(error);
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(api + "/api/health").openConnection();
                c.setConnectTimeout(1000);
                c.setReadTimeout(5000);
                int code = c.getResponseCode();
                c.disconnect();
                if (code == 200) return;
            } catch (IOException ignored) {
            }
            Thread.sleep(300);
        }
        throw new IllegalStateException("백엔드가 3분 안에 응답하지 않았습니다");
    }

    /** assets/inner(backend·public·shared·models·plug-app)를 파일로 — APK 가 바뀌었을 때만 */
    private void extract(File inner) throws Exception {
        String stamp = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
        File mark = new File(inner, ".stamp");
        if (mark.exists() && new String(Files.readAllBytes(mark.toPath()), StandardCharsets.UTF_8).equals(stamp))
            return;
        deleteTree(inner);
        copyAsset("inner", inner);
        Files.write(mark.toPath(), stamp.getBytes(StandardCharsets.UTF_8));
    }

    private void copyAsset(String path, File dst) throws IOException {
        String[] kids = getAssets().list(path);
        if (kids == null || kids.length == 0) {
            dst.getParentFile().mkdirs();
            try (InputStream in = getAssets().open(path); OutputStream out = new FileOutputStream(dst)) {
                byte[] buf = new byte[1 << 16];
                for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
            }
            return;
        }
        for (String k : kids) copyAsset(path + "/" + k, new File(dst, k));
    }

    private static void deleteTree(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteTree(k);
        f.delete();
    }

    // ── 화면 ─────────────────────────────────────────────────
    private void indexUi(String path) {
        try {
            String[] kids = getAssets().list(path);
            if (kids == null || kids.length == 0) ui.add(path.substring(2)); // "ui/x" → "/x"
            else for (String k : kids) indexUi(path + "/" + k);
        } catch (IOException ignored) {
        }
    }

    private static String mime(String p) {
        String ext = p.substring(p.lastIndexOf('.') + 1).toLowerCase();
        switch (ext) {
            case "html": return "text/html";
            case "js": case "mjs": return "text/javascript";
            case "css": return "text/css";
            case "json": return "application/json";
            case "svg": return "image/svg+xml";
            case "wasm": return "application/wasm";
            case "woff2": return "font/woff2";
            case "wav": return "audio/wav";
        }
        String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        return m != null ? m : "application/octet-stream";
    }

    public final class Bridge {
        /** 백엔드 주소(열쇠 포함) — `src/lib/backend.ts` */
        @JavascriptInterface
        public String api() {
            return api;
        }

        /** 지금 창의 폭(dp) — `public/boot.js` 의 `__peroFit` */
        @JavascriptInterface
        public int widthDp() {
            return getResources().getConfiguration().screenWidthDp;
        }
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        web.evaluateJavascript("window.__peroFit && __peroFit(" + c.screenWidthDp + ")", null);
    }

    private void setupWeb() {
        WebView.setWebContentsDebuggingEnabled(true); // PC 크롬 chrome://inspect 로 들여다볼 수 있게
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setSupportZoom(false);
        s.setTextZoom(100); // 시스템 글자 크기가 레이아웃을 깨지 않게
        s.setAllowFileAccess(false);
        web.setBackgroundColor(BG);
        web.addJavascriptInterface(new Bridge(), "PeroAndroid");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String p = u.getPath();
                if (!"127.0.0.1".equals(u.getHost()) || p == null || p.startsWith("/k/")) return null;
                if (p.equals("/")) p = "/index.html";
                if (!ui.contains(p)) return null;
                try {
                    String m = mime(p);
                    boolean text = m.startsWith("text/") || m.equals("application/json");
                    return new WebResourceResponse(m, text ? "utf-8" : null, getAssets().open("ui" + p));
                } catch (IOException e) {
                    return null;
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if ("127.0.0.1".equals(u.getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u)); // 바깥 주소는 브라우저로
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                splash.setVisibility(View.GONE);
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                // ★웹뷰만 죽은 것 — 백엔드(큐)는 살아 있다. 화면만 다시 세운다
                ((ViewGroup) v.getParent()).removeView(v);
                v.destroy();
                recreate();
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = p.createIntent();
                if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE)
                    i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try {
                    startActivityForResult(i, REQ_FILE);
                    return true;
                } catch (Exception e) {
                    fileCb = null;
                    return false;
                }
            }

            @Override
            public boolean onConsoleMessage(ConsoleMessage m) {
                Log.d(TAG, "js: " + m.message() + " @" + m.sourceId() + ":" + m.lineNumber());
                return true;
            }
        });
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_FILE || fileCb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK && data != null) {
            ClipData clip = data.getClipData();
            if (clip != null) {
                out = new Uri[clip.getItemCount()];
                for (int i = 0; i < out.length; i++) out[i] = clip.getItemAt(i).getUri();
            } else if (data.getData() != null) {
                out = new Uri[]{data.getData()};
            }
        }
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    // ── 갤러리 ───────────────────────────────────────────────
    /** 화면을 떠날 때 새 그림을 미디어 저장소에 알린다 — 그래야 갤러리 앱에 뜬다 (`/PeroPix` 를 쓸 때만) */
    @Override
    protected void onStop() {
        super.onStop();
        String d = prefs().getString("data", null);
        if (d == null || !d.equals(publicDir().getAbsolutePath())) return;
        long since = prefs().getLong("scanned", 0);
        prefs().edit().putLong("scanned", System.currentTimeMillis()).apply();
        new Thread(() -> {
            List<String> paths = new ArrayList<>();
            collect(new File(d, "workspaces"), since, paths, false);
            collect(new File(d, "gallery"), since, paths, true);
            if (!paths.isEmpty())
                MediaScannerConnection.scanFile(getApplicationContext(), paths.toArray(new String[0]), null, null);
        }, "peropix-scan").start();
    }

    /** 생성물(`output/`)과 골라 둔 그림(`gallery/`)만 — 작업 중간물·숨은 폴더는 뺀다 */
    private static void collect(File dir, long since, List<String> out, boolean take) {
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            String n = f.getName();
            if (n.startsWith(".")) continue;
            if (f.isDirectory()) collect(f, since, out, take || n.equals("output"));
            else if (take && f.lastModified() > since && n.matches("(?i).+\\.(png|jpe?g|webp)$"))
                out.add(f.getAbsolutePath());
        }
    }
}
