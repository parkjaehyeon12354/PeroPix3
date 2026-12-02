package com.peropix.app;

import android.app.Activity;
import android.content.ClipData;
import android.content.pm.PackageManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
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
import org.json.JSONArray;

/**
 * 껍데기 — 데스크톱의 Tauri(`src-tauri`)가 하던 일을 한다.
 * 파이썬 백엔드(Chaquopy)를 띄우고, 화면(`dist/` → assets/ui)을 웹뷰에 같은 오리진(127.0.0.1)으로 내준다.
 * ★화면 파일은 웹뷰가 자산에서 바로 읽는다(`shouldInterceptRequest`). `/k/<열쇠>/…` 만 진짜 서버로 간다.
 * ★★데이터는 **앱 전용 폴더**에만 둔다 — 토큰(`data/secrets.json`)과 백엔드가 실행하는 플러그인(`plugins/`)이
 *   그 안에 있다. 공용 저장소에 두면 다른 앱이 읽거나 코드를 심을 수 있다. 갤러리에는 사본만 내보낸다.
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
    private File data;
    private final Set<String> ui = new HashSet<>();
    private ValueCallback<Uri[]> fileCb;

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

        // Android/data/com.peropix.app/files — 다른 앱은 못 읽고, PC 에 USB 로 꽂으면 보인다
        data = getExternalFilesDir(null);
        indexUi("ui");
        setupWeb();
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, () -> moveTaskToBack(true));
            // 큐 끝 알림·실행 중 알림 (`Host.notify`, `BackendService`) — 한 번만 묻는다
            if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 3);
        }
        Host.act = this;
        if (!started) deleteTree(new File(getCacheDir(), "shared")); // 지난 실행에 공유로 받은 사본
        boot();
        takeIntent(getIntent());
    }

    @Override
    protected void onDestroy() {
        if (Host.act == this) Host.act = null;
        super.onDestroy();
    }

    // ── 다른 앱에서 「공유 → PeroPix」 (데스크톱: 창에 파일 끌어다 놓기) ──
    private final List<String> shared = new ArrayList<>();

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        takeIntent(i);
    }

    /** 받은 그림을 앱 캐시에 파일로 옮겨 두고 화면에 알린다 — 화면은 끌어다 놓은 경로처럼 받는다 (`lib/dropImages`) */
    private void takeIntent(Intent i) {
        if (i == null || !(Intent.ACTION_SEND.equals(i.getAction()) || Intent.ACTION_SEND_MULTIPLE.equals(i.getAction())))
            return;
        List<Uri> uris = new ArrayList<>();
        ClipData clip = i.getClipData();
        if (clip != null) for (int k = 0; k < clip.getItemCount(); k++) uris.add(clip.getItemAt(k).getUri());
        else if (i.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class) != null)
            uris.add(i.getParcelableExtra(Intent.EXTRA_STREAM, Uri.class));
        setIntent(new Intent(this, MainActivity.class)); // 다시 만들어져도 두 번 받지 않게
        new Thread(() -> {
            List<String> got = new ArrayList<>();
            for (Uri u : uris) {
                if (u == null) continue;
                // 한 장마다 제 폴더 — 이름은 원래대로 둔다 (화면이 이름을 보이고, 같은 이름이 겹쳐도 안 덮인다)
                File dir = new File(getCacheDir(), "shared/" + System.nanoTime());
                dir.mkdirs();
                String name = nameOf(u);
                if (!name.contains(".")) { // 확장자가 없으면 형식으로 — 화면은 확장자로 그림인지 가른다
                    String ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(getContentResolver().getType(u));
                    if (ext != null) name += "." + ext;
                }
                File f = new File(dir, name);
                try (InputStream in = getContentResolver().openInputStream(u); OutputStream out = new FileOutputStream(f)) {
                    byte[] buf = new byte[1 << 16];
                    for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
                    got.add(f.getAbsolutePath());
                } catch (Exception e) {
                    Log.w(TAG, "shared " + u, e);
                }
            }
            synchronized (shared) {
                shared.addAll(got);
            }
            runOnUiThread(() -> web.evaluateJavascript("window.dispatchEvent(new Event('peropix-share'))", null));
        }, "peropix-share").start();
    }

    private String nameOf(Uri u) {
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) return c.getString(0).replace("/", "_");
        } catch (Exception ignored) {
        }
        String last = u.getLastPathSegment();
        return last == null ? "shared.png" : last.replace("/", "_");
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true); // ★끄지 않는다 — 큐가 돌고 있을 수 있다. 끄려면 알림의 「종료」
    }

    private SharedPreferences prefs() {
        return getSharedPreferences("peropix", MODE_PRIVATE);
    }

    // ── 백엔드 ───────────────────────────────────────────────
    private void boot() {
        startForegroundService(new Intent(this, BackendService.class));
        new Thread(() -> {
            try {
                if (!started) {
                    started = true;
                    File inner = new File(getFilesDir(), "inner");
                    extract(inner);
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
                    PyObject m = Python.getInstance().getModule("android_main");
                    byte[] k = new byte[24];
                    new SecureRandom().nextBytes(k);
                    StringBuilder key = new StringBuilder();
                    for (byte b : k) key.append(String.format("%02x", b));
                    // home = 앱 내부 저장소 — Claude Code 로그인(~/.claude)이 산다. 외부 앱 폴더보다 더 닫혀 있다
                    File home = new File(getFilesDir(), "home");
                    home.mkdirs();
                    int port = m.callAttr("prepare", inner.getAbsolutePath(), data.getAbsolutePath(),
                            key.toString(), getApplicationInfo().nativeLibraryDir, home.getAbsolutePath()).toInt();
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
                String msg = "백엔드를 띄우지 못했습니다\n\n" + e + "\n\n로그: " + data + "/logs/peropix.log";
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

        /** 공유로 받은 그림 경로들(JSON) — 가져가면 비운다 (`lib/dropImages`) */
        @JavascriptInterface
        public String takeShared() {
            synchronized (shared) {
                JSONArray a = new JSONArray(shared);
                shared.clear();
                return a.toString();
            }
        }

        /** 큐 끝 알림 (`lib/titleNotify`) */
        @JavascriptInterface
        public void notify(String text) {
            Host.notify(text);
        }

        /** 앱 다시 켜기 — 플러그인을 붙일 때 (`panels/Plugins`, `App` 의 다시 붙이기) */
        @JavascriptInterface
        public void restart() {
            Host.restart();
        }
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        web.evaluateJavascript("window.__peroFit && __peroFit(" + c.screenWidthDp + ")", null);
    }

    private void setupWeb() {
        // PC 크롬 chrome://inspect 는 디버그 빌드에서만 — 붙으면 열쇠·토큰이 다 보인다
        if ((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0)
            WebView.setWebContentsDebuggingEnabled(true);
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
                // 화면이 뜨기 전에 공유로 받은 것이 있으면 — 화면은 붙을 때도 한 번 묻는다
                v.evaluateJavascript("window.dispatchEvent(new Event('peropix-share'))", null);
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
    protected void onActivityResult(int req, int res, Intent result) {
        super.onActivityResult(req, res, result);
        if (req != REQ_FILE || fileCb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK && result != null) {
            ClipData clip = result.getClipData();
            if (clip != null) {
                out = new Uri[clip.getItemCount()];
                for (int i = 0; i < out.length; i++) out[i] = clip.getItemAt(i).getUri();
            } else if (result.getData() != null) {
                out = new Uri[]{result.getData()};
            }
        }
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    // ── 갤러리 ───────────────────────────────────────────────
    /** 화면을 떠날 때 앱에서 **골라 둔 그림**(`gallery/`)의 사본을 사진/PeroPix 로 — 기기 갤러리에 뜬다.
     *  ★생성물 전부가 아니라 고른 것만이다: 전부 내보내면 용량이 두 배가 되고 버린 그림까지 갤러리에 쌓인다.
     *  ★보관할 때 mtime 을 「지금」으로 찍는다 (`keep.py`) — 그래서 지난번 이후의 것만 고르면 된다. */
    @Override
    protected void onStop() {
        super.onStop();
        long since = prefs().getLong("exported", 0);
        prefs().edit().putLong("exported", System.currentTimeMillis()).apply();
        new Thread(() -> {
            List<File> files = new ArrayList<>();
            collect(new File(data, "gallery"), since, files);
            for (File f : files) export(f);
        }, "peropix-export").start();
    }

    private static void collect(File dir, long since, List<File> out) {
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            if (f.getName().startsWith(".")) continue;
            if (f.isDirectory()) collect(f, since, out);
            else if (f.lastModified() > since && f.getName().matches("(?i).+\\.(png|jpe?g|webp)$")) out.add(f);
        }
    }

    private void export(File f) {
        ContentResolver cr = getContentResolver();
        ContentValues v = new ContentValues();
        v.put(MediaStore.Images.Media.DISPLAY_NAME, f.getName());
        v.put(MediaStore.Images.Media.MIME_TYPE, mime(f.getName()));
        v.put(MediaStore.Images.Media.RELATIVE_PATH, Environment.DIRECTORY_PICTURES + "/PeroPix");
        v.put(MediaStore.Images.Media.IS_PENDING, 1);
        Uri u = cr.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v);
        if (u == null) return;
        try (OutputStream out = cr.openOutputStream(u)) {
            Files.copy(f.toPath(), out);
            v.clear();
            v.put(MediaStore.Images.Media.IS_PENDING, 0);
            cr.update(u, v, null, null);
        } catch (IOException e) {
            Log.w(TAG, "export " + f, e);
            cr.delete(u, null, null);
        }
    }
}
