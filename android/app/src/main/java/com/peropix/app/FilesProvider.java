package com.peropix.app;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.graphics.Point;
import android.net.Uri;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.provider.DocumentsContract.Root;
import android.provider.DocumentsProvider;
import android.webkit.MimeTypeMap;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * 시스템 「파일」 앱·파일 고르기 창에 **PeroPix** 를 한 자리로 보인다 — 데스크톱의 탐색기 자리.
 * 앱 전용 폴더(Android/data/…)는 다른 앱이 못 보므로, 그림을 다른 앱에 붙이거나 PC 로 옮기거나
 * 밖의 그림을 들여올 길이 이것이다. 「폴더 열기」도 여기로 연다 (`Host.openDir`).
 * ★`data/`(토큰)·`plugins/`(백엔드가 실행하는 코드)는 **안 보인다** — 작업물만 연다.
 */
public class FilesProvider extends DocumentsProvider {
    static final String AUTH = "com.peropix.app.documents";
    private static final String ROOT = "peropix";
    /** 보이는 맨 위 폴더 */
    private static final List<String> OPEN = Arrays.asList("workspaces", "gallery", "logs");

    private static final String[] ROOT_COLS = {Root.COLUMN_ROOT_ID, Root.COLUMN_DOCUMENT_ID, Root.COLUMN_TITLE,
            Root.COLUMN_FLAGS, Root.COLUMN_ICON, Root.COLUMN_AVAILABLE_BYTES};
    private static final String[] DOC_COLS = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME,
            Document.COLUMN_MIME_TYPE, Document.COLUMN_LAST_MODIFIED, Document.COLUMN_SIZE, Document.COLUMN_FLAGS};

    static File base(Context c) {
        return c.getExternalFilesDir(null);
    }

    /** 파일 → 문서 id (`peropix:<상대 경로>`). 보이는 자리 밖이면 뿌리 */
    static String docIdOf(Context c, File f) {
        try {
            String b = base(c).getCanonicalPath(), p = f.getCanonicalPath();
            if (p.startsWith(b + "/")) {
                String rel = p.substring(b.length() + 1);
                if (OPEN.contains(rel.split("/", 2)[0])) return ROOT + ":" + rel;
            }
        } catch (IOException ignored) {
        }
        return ROOT + ":";
    }

    static Uri uriOf(Context c, File f) {
        return DocumentsContract.buildDocumentUri(AUTH, docIdOf(c, f));
    }

    /** id → 파일. ★★판정은 **정규화한 실제 경로**로 한다 — 글자로만 보면 `workspaces/../data/secrets.json` 이
     *  첫 칸 검사를 통과해 숨긴 `data/`(토큰)가 열린다 (보안 검토 지적). `.`·`..`·빈 칸이 든 id 는 아예 받지 않는다. */
    private File fileOf(String id) throws FileNotFoundException {
        if (!id.startsWith(ROOT + ":")) throw new FileNotFoundException(id);
        String rel = id.substring(ROOT.length() + 1);
        if (!rel.isEmpty())
            for (String seg : rel.split("/", -1))
                if (seg.isEmpty() || seg.equals(".") || seg.equals("..")) throw new FileNotFoundException(id);
        try {
            File b = base(getContext()), f = new File(b, rel);
            String fp = f.getCanonicalPath();
            if (fp.equals(b.getCanonicalPath())) return f; // 뿌리
            for (String o : OPEN) {
                String op = new File(b, o).getCanonicalPath();
                if (fp.equals(op) || fp.startsWith(op + "/")) return f;
            }
        } catch (IOException ignored) {
        }
        throw new FileNotFoundException(id);
    }

    private static String mime(File f) {
        if (f.isDirectory()) return Document.MIME_TYPE_DIR;
        String n = f.getName(), ext = n.substring(n.lastIndexOf('.') + 1).toLowerCase();
        String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        return m != null ? m : "application/octet-stream";
    }

    private void row(MatrixCursor c, String id, File f) {
        int flags = f.isDirectory() ? Document.FLAG_DIR_SUPPORTS_CREATE : Document.FLAG_SUPPORTS_WRITE;
        if (!id.equals(ROOT + ":")) flags |= Document.FLAG_SUPPORTS_DELETE;
        if (mime(f).startsWith("image/")) flags |= Document.FLAG_SUPPORTS_THUMBNAIL;
        c.newRow().add(Document.COLUMN_DOCUMENT_ID, id)
                .add(Document.COLUMN_DISPLAY_NAME, id.equals(ROOT + ":") ? "PeroPix" : f.getName())
                .add(Document.COLUMN_MIME_TYPE, mime(f))
                .add(Document.COLUMN_LAST_MODIFIED, f.lastModified())
                .add(Document.COLUMN_SIZE, f.isDirectory() ? null : f.length())
                .add(Document.COLUMN_FLAGS, flags);
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Cursor queryRoots(String[] projection) {
        MatrixCursor c = new MatrixCursor(projection != null ? projection : ROOT_COLS);
        File b = base(getContext());
        c.newRow().add(Root.COLUMN_ROOT_ID, ROOT).add(Root.COLUMN_DOCUMENT_ID, ROOT + ":")
                .add(Root.COLUMN_TITLE, "PeroPix").add(Root.COLUMN_ICON, R.mipmap.ic_launcher)
                .add(Root.COLUMN_FLAGS, Root.FLAG_SUPPORTS_CREATE | Root.FLAG_LOCAL_ONLY | Root.FLAG_SUPPORTS_IS_CHILD)
                .add(Root.COLUMN_AVAILABLE_BYTES, b == null ? null : b.getUsableSpace());
        return c;
    }

    @Override
    public Cursor queryDocument(String id, String[] projection) throws FileNotFoundException {
        MatrixCursor c = new MatrixCursor(projection != null ? projection : DOC_COLS);
        row(c, id, fileOf(id));
        return c;
    }

    @Override
    public Cursor queryChildDocuments(String parent, String[] projection, String sortOrder) throws FileNotFoundException {
        MatrixCursor c = new MatrixCursor(projection != null ? projection : DOC_COLS);
        File d = fileOf(parent);
        File[] kids = d.listFiles();
        if (kids == null) return c;
        String pre = parent.endsWith(":") ? parent : parent + "/";
        for (File k : kids) {
            if (k.getName().startsWith(".")) continue;
            if (parent.equals(ROOT + ":") && !OPEN.contains(k.getName())) continue;
            row(c, pre + k.getName(), k);
        }
        return c;
    }

    @Override
    public ParcelFileDescriptor openDocument(String id, String mode, CancellationSignal signal) throws FileNotFoundException {
        return ParcelFileDescriptor.open(fileOf(id), ParcelFileDescriptor.parseMode(mode));
    }

    @Override
    public String createDocument(String parent, String mimeType, String name) throws FileNotFoundException {
        String clean = name.replace("/", "_");
        if (clean.isEmpty() || clean.equals(".") || clean.equals("..")) throw new FileNotFoundException(name);
        File d = fileOf(parent), f = new File(d, clean);
        try {
            boolean ok = Document.MIME_TYPE_DIR.equals(mimeType) ? f.mkdir() : f.createNewFile();
            if (!ok) throw new FileNotFoundException(name);
        } catch (IOException e) {
            throw new FileNotFoundException(name);
        }
        return (parent.endsWith(":") ? parent : parent + "/") + f.getName();
    }

    @Override
    public void deleteDocument(String id) throws FileNotFoundException {
        if (!delete(fileOf(id))) throw new FileNotFoundException(id);
    }

    private static boolean delete(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) delete(k);
        return f.delete();
    }

    /** 그림 미리보기 — 원본을 그대로 준다 (「파일」 앱이 줄여 그린다) */
    @Override
    public AssetFileDescriptor openDocumentThumbnail(String id, Point sizeHint, CancellationSignal signal)
            throws FileNotFoundException {
        return new AssetFileDescriptor(openDocument(id, "r", signal), 0, AssetFileDescriptor.UNKNOWN_LENGTH);
    }

    /** 뿌리에서 그 문서까지의 id 줄 — 「파일」 앱이 그 폴더로 **바로 들어가려면** 이것을 묻는다 (`Host.openDir`).
     *  ★없으면 앱은 열리지만 기본 자리(다운로드)로 간다 (탭 실측) */
    @Override
    public DocumentsContract.Path findDocumentPath(String parent, String child) throws FileNotFoundException {
        fileOf(child); // 보이는 자리인지부터
        List<String> ids = new ArrayList<>();
        ids.add(ROOT + ":");
        String rel = child.substring(ROOT.length() + 1);
        if (!rel.isEmpty()) {
            StringBuilder sb = new StringBuilder();
            for (String seg : rel.split("/")) {
                if (sb.length() > 0) sb.append('/');
                ids.add(ROOT + ":" + sb.append(seg));
            }
        }
        if (parent == null) return new DocumentsContract.Path(ROOT, ids);
        int i = ids.indexOf(parent);
        if (i < 0) throw new FileNotFoundException(child);
        return new DocumentsContract.Path(null, ids.subList(i, ids.size()));
    }

    @Override
    public boolean isChildDocument(String parent, String id) {
        try { // 글자가 아니라 실제 경로로 (`fileOf` 의 ★★주)
            return fileOf(id).getCanonicalPath().startsWith(fileOf(parent).getCanonicalPath() + "/");
        } catch (IOException e) {
            return false;
        }
    }
}
