package com.peropix.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.webkit.MimeTypeMap;
import android.widget.EditText;
import android.widget.Toast;

import java.io.File;
import java.util.Arrays;
import java.util.Comparator;
import java.util.concurrent.CountDownLatch;

/**
 * 데스크톱이 OS 에 맡기던 일의 안드로이드 판 — 파이썬(`python/android_host.py`)과 화면(`MainActivity.Bridge`)이 부른다.
 *   탐색기에서 파일 보기 → 공유 시트 · 폴더 열기 → 「파일」 앱의 PeroPix (`FilesProvider`)
 *   폴더 찾기 창 → 폴더 고르기 대화창 · 창 제목 알림 → 알림 · 백엔드 다시 띄우기 → 앱 다시 켜기
 */
public final class Host {
    /** 지금 떠 있는 화면 — 대화창·공유는 화면이 있어야 띄운다 */
    static volatile MainActivity act;

    private static String mime(String name) {
        String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(name.substring(name.lastIndexOf('.') + 1).toLowerCase());
        return m != null ? m : "application/octet-stream";
    }

    /** 파일 하나를 공유 시트로 (데스크톱: 탐색기에서 그 파일을 고른 채로 열기) */
    public static void share(String path) {
        MainActivity a = act;
        if (a == null) return;
        File f = new File(path);
        Uri u = FilesProvider.uriOf(a, f);
        Intent s = new Intent(Intent.ACTION_SEND).setType(mime(f.getName())).putExtra(Intent.EXTRA_STREAM, u)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        s.setClipData(ClipData.newRawUri(f.getName(), u)); // 받는 앱에 읽기 권한이 건너가게
        a.runOnUiThread(() -> a.startActivity(Intent.createChooser(s, f.getName())));
    }

    /** 폴더를 「파일」 앱의 PeroPix 로 연다. 그 폴더로 못 들어가면 PeroPix 뿌리로 */
    public static void openDir(String path) {
        MainActivity a = act;
        if (a == null) return;
        Intent dir = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(FilesProvider.uriOf(a, new File(path)), DocumentsContract.Document.MIME_TYPE_DIR)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        Intent root = new Intent(Intent.ACTION_VIEW)
                .setDataAndType(DocumentsContract.buildRootUri(FilesProvider.AUTH, "peropix"), "vnd.android.document/root");
        a.runOnUiThread(() -> {
            try {
                a.startActivity(dir);
            } catch (ActivityNotFoundException e) {
                try {
                    a.startActivity(root);
                } catch (ActivityNotFoundException e2) {
                    Toast.makeText(a, "「파일」 앱에서 PeroPix 를 열어 주세요", Toast.LENGTH_LONG).show();
                }
            }
        });
    }

    /** 폴더 고르기 — 고르거나 취소할 때까지 **부른 스레드가 기다린다** (데스크톱의 폴더 찾기 창과 같다). 취소면 null */
    public static String pickDir(String root, String start) throws InterruptedException {
        MainActivity a = act;
        if (a == null) return null;
        File r = new File(root), s = start.isEmpty() ? r : new File(start);
        if (!s.isDirectory() || !s.getAbsolutePath().startsWith(r.getAbsolutePath())) s = r;
        String[] out = {null};
        CountDownLatch done = new CountDownLatch(1);
        File first = s;
        a.runOnUiThread(() -> showDir(a, r, first, out, done));
        done.await();
        return out[0];
    }

    private static void showDir(Activity a, File root, File cur, String[] out, CountDownLatch done) {
        boolean top = cur.equals(root);
        File[] kids = cur.listFiles(f -> f.isDirectory() && !f.getName().startsWith(".")
                && (!top || f.getName().equals("workspaces") || f.getName().equals("gallery")));
        if (kids == null) kids = new File[0];
        Arrays.sort(kids, Comparator.comparing(f -> f.getName().toLowerCase()));
        File[] list = kids;
        String[] items = new String[list.length + (top ? 0 : 1)];
        if (!top) items[0] = "↑ 위로";
        for (int i = 0; i < list.length; i++) items[i + (top ? 0 : 1)] = list[i].getName();
        String rel = top ? "" : cur.getAbsolutePath().substring(root.getAbsolutePath().length());
        new AlertDialog.Builder(a)
                .setTitle("PeroPix" + rel)
                .setItems(items, (d, w) -> showDir(a, root, top || w > 0 ? list[w - (top ? 0 : 1)] : cur.getParentFile(), out, done))
                .setPositiveButton("이 폴더", (d, w) -> {
                    out[0] = cur.getAbsolutePath();
                    done.countDown();
                })
                .setNeutralButton("새 폴더", (d, w) -> {
                    EditText name = new EditText(a);
                    new AlertDialog.Builder(a).setTitle("새 폴더").setView(name)
                            .setPositiveButton("만들기", (d2, w2) -> {
                                File n = new File(cur, name.getText().toString().trim().replace("/", "_"));
                                showDir(a, root, n.mkdirs() || n.isDirectory() ? n : cur, out, done);
                            })
                            .setOnCancelListener(d2 -> showDir(a, root, cur, out, done))
                            .setNegativeButton("취소", (d2, w2) -> showDir(a, root, cur, out, done))
                            .show();
                })
                .setNegativeButton("취소", (d, w) -> done.countDown())
                .setOnCancelListener(d -> done.countDown())
                .show();
    }

    /** 큐가 끝났다 같은 알림 (데스크톱: 창 제목) */
    public static void notify(String text) {
        MainActivity a = act;
        if (a == null) return;
        NotificationManager nm = a.getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("done", "작업 끝 알림", NotificationManager.IMPORTANCE_DEFAULT));
        PendingIntent open = PendingIntent.getActivity(a, 2, new Intent(a, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        nm.notify(2, new Notification.Builder(a, "done").setSmallIcon(android.R.drawable.ic_menu_gallery)
                .setContentTitle("PeroPix").setContentText(text).setContentIntent(open).setAutoCancel(true).build());
    }

    /** 앱을 다시 켠다 (데스크톱: 백엔드만 다시 띄우기 — 플러그인을 붙일 때). 파이썬은 프로세스째라 통째로 */
    public static void restart() {
        MainActivity a = act;
        if (a == null) return;
        a.startActivity(Intent.makeRestartActivityTask(new ComponentName(a, MainActivity.class)));
        Runtime.getRuntime().exit(0);
    }
}
