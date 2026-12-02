# 실행: python -I android/smoke_api.py http://127.0.0.1:18770/k/<KEY> [--ui] [--no-net]
#   (탭: `adb forward tcp:18770 tcp:<탭 포트>` 뒤에. 열쇠 없이 띄운 백엔드면 /k/<KEY> 를 뗀다)
"""백엔드 API 스모크 — server.py 의 라우트마다 한 줄 (OK · FAIL · SKIP). stdlib 만 쓴다. FAIL 이 있으면 종료 코드 1.

★사용자 데이터를 안 건드린다. 워크스페이스·보관함 폴더·카드·블록·대화·캔버스 픽셀은 이번 실행 이름(`_smoke_<TAG>`)으로
  만들어 쓰고 지운다 (앱 휴지통을 거친다 — 다음 부팅에서 24시간 지난 것이 비워진다). 통째로 갈아 끼우는 공용 저장소
  (지침·와일드카드·효과음 문구)는 읽은 그대로 되써 넣고, 그럴 수 없으면 SKIP. 돈(Anlas)·업데이트·설치·계정은 안 부른다.
★남는 것: 고정 썸네일 한 장(`data/thumbs`, 늘 같은 그림이라 실행마다 같은 파일 하나)과 보관함 썸네일 캐시.
--ui      탐색기를 여는 넷(open-dir · files/reveal · keep/reveal · log/reveal)도 부른다 (기본 끔)
--no-net  인터넷만 쓰는 읽기(번역 · 플러그인 목록 · LLM 모델 목록 · NAI 구독 조회)를 뺀다 (기본 켬)
"""
import base64, json, os, socket, struct, sys, time, urllib.error, urllib.parse, urllib.request, uuid, zlib

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
if not ARGS:
    sys.exit(__doc__)
BASE = ARGS[0].rstrip("/")
UI, NET = "--ui" in sys.argv, "--no-net" not in sys.argv
TAG = time.strftime("%m%d%H%M%S") + uuid.uuid4().hex[:4]
WS, WB, WC = f"_smoke_{TAG}", f"_smoke_{TAG}_b", f"_smoke_{TAG}_c"   # 워크스페이스 둘 (B 는 C 로 이름이 바뀐다)
KF = f"_smoke_{TAG}"                                                 # 보관함 폴더
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # ★127.0.0.1 을 시스템 프록시로 보내지 않는다
N, SEEN = {"OK": 0, "FAIL": 0, "SKIP": 0}, set()
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")   # ★파이프로 받아도 한글 까닭이 안 깨지게 (윈도우 기본은 cp949)


def q(s):
    return urllib.parse.quote(str(s), safe="/")


def qs(**kv):
    return "?" + urllib.parse.urlencode(kv)


def call(m, url, body=None, raw=None, ctype="application/json", timeout=180):
    """→ (상태 코드, JSON 이면 파싱한 것 · 아니면 바이트). 연결이 안 되면 (0, 까닭)."""
    data = raw if raw is not None else None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + url, data=data, method=m, headers={"Content-Type": ctype} if data is not None else {})
    try:
        with OPEN.open(req, timeout=timeout) as r:
            st, b = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, b = e.code, e.read()
    except Exception as e:
        return 0, f"{type(e).__name__}: {e}"
    try:
        return st, json.loads(b)
    except ValueError:
        return st, b


def brief(d):
    if isinstance(d, (bytes, bytearray)):   # 그림이면 크기만, 글(403 같은 것)이면 그 글
        return f"{len(d)} bytes" if is_img(d) else d[:160].decode("utf-8", "replace")
    if isinstance(d, dict) and "detail" in d:
        d = d["detail"]
    s = d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)
    return " ".join(s.split())[:160]


def rep(kind, m, path, why=""):
    N[kind] += 1
    SEEN.add((m, path))
    print(f"{kind:4} {m:6} {path}  {why}".rstrip(), flush=True)


def skip(m, path, why):
    rep("SKIP", m, path, why)


def hit(m, path, url=None, body=None, ok=None, soft=None, skips=None, say=True, **kw):
    """라우트 하나. 2xx 이고 `ok(d)` 가 참이면 OK · `soft` 의 코드는 일부러 노린 「없음/할 일 없음」 답이라 OK ·
    `skips` 의 코드는 SKIP (모델이 없다 같은 것) · 나머지는 FAIL. `say=False` 는 실패만 적는다 (같은 라우트를 또 부를 때)."""
    st, d = call(m, url or path, body, **kw)
    good = 200 <= st < 300
    if good and ok:
        try:
            good = bool(ok(d))
        except Exception:
            good = False
    if good:
        kind, why = "OK", str(st)
    elif st in (soft or {}):
        kind, why = "OK", f"{st} {soft[st]}: {brief(d)}"
    elif st in (skips or {}):
        kind, why = "SKIP", f"{st} {skips[st]}: {brief(d)}"
    else:
        kind, why = "FAIL", f"{st} {brief(d)}"
    if say or kind == "FAIL":
        rep(kind, m, path, why)
    return d if 200 <= st < 300 else {}


def png(w=64, h=48):
    """작은 RGB PNG (그라데이션 + 프롬프트 한 줄짜리 Comment) — zlib/struct 로 짓는다."""
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in (x * 4 & 255, y * 5 & 255, 160)) for y in range(h))
    ck = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))  # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + ck(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + ck(b"tEXt", b"Comment\0" + json.dumps({"prompt": "smoke test"}).encode())
            + ck(b"IDAT", zlib.compress(rows)) + ck(b"IEND", b""))


IMG = png()
B64 = base64.b64encode(IMG).decode()
is_img = lambda d: isinstance(d, bytes) and d[:4] in (b"\x89PNG", b"RIFF")  # noqa: E731
NF = "bogus id -> handled not-found"


def spec(wid, tabs, groups):
    """화면의 `newSpec` 과 같은 뼈대 — 서버가 읽는 것(tabs · sceneGroups · cards[].cells[].id)만."""
    return {"id": wid, "tabs": [{"id": i, "name": n} for i, n in tabs],
            "sceneGroups": [{"id": i, "kind": "sceneGroup", "name": n, "tabId": t, "idOnly": True,
                             "cards": [{"id": f"card_{i}", "cells": [{"id": f"cell_{i}"}]}]} for i, n, t in groups],
            "activeTab": tabs[0][0], "activeSceneGroup": groups[0][0]}


def ws_check():
    """`/ws` — 날 소켓으로 업그레이드 핸드셰이크가 101 인지만 보고 닫는다.
    ★clientId 를 이번 실행 것으로 — 같은 id 로 붙으면 서버가 화면의 소켓을 닫는다 (`ws_endpoint`)."""
    u = urllib.parse.urlsplit(BASE)
    key = base64.b64encode(os.urandom(16)).decode()
    try:
        with socket.create_connection((u.hostname, u.port or 80), timeout=15) as s:
            s.sendall((f"GET {u.path}/ws?clientId=smoke-{TAG} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\n"
                       f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
            head = s.recv(4096).split(b"\r\n", 1)[0].decode("latin-1")
            s.sendall(b"\x88\x80" + os.urandom(4))   # 닫기 프레임 (클라이언트 프레임은 가려서 보낸다)
    except OSError as e:
        head = f"{type(e).__name__}: {e}"
    rep("OK" if head.split(" ")[1:2] == ["101"] else "FAIL", "WS", "/ws", head)


#: 부르지 않는 것 — 돈 · 업데이트 · 설치 · 계정 · 설정을 바꾸는 것 · 막히는 창
NEVER = [
    ("POST", "/api/generate/queue", "spends Anlas (NovelAI generation)"),
    ("POST", "/api/upscale", "spends Anlas (NovelAI upscale)"),
    ("GET", "/api/update/check", "update endpoints are excluded"),
    ("POST", "/api/update/stage", "downloads and stages an app update"),
    ("POST", "/api/update/cancel", "update endpoints are excluded"),
    ("POST", "/api/accounts", "adds a NAI account (secrets + NovelAI call)"),
    ("PUT", "/api/accounts/{account_id}", "edits a NAI account"),
    ("DELETE", "/api/accounts/{account_id}", "deletes a NAI account"),
    ("POST", "/api/llm/config", "overwrites LLM provider/key settings"),
    ("POST", "/api/llm/chat", "paid LLM call"),
    ("POST", "/api/llm/verify", "paid LLM call"),
    ("POST", "/api/cli/run", "starts an assistant CLI turn"),
    ("POST", "/api/plugins/install", "installs a plugin"),
    ("DELETE", "/api/plugins/{pid}", "removes a plugin"),
    ("POST", "/api/plugins/{pid}/enabled", "toggles a plugin in config"),
    ("POST", "/api/tagger/download", "starts a 1.26 GB model download"),
    ("POST", "/api/comic-fonts/ensure", "starts a font download"),
    ("POST", "/api/files/pick-dir", "opens a blocking folder-picker dialog"),
    ("GET", "/api/mcp/config", "creates a persistent MCP access key on first call"),
    ("POST", "/api/agent/workspace", "repoints the assistant's current workspace (in-memory, can't be read back)"),
]
UI_ONLY = [("POST", "/api/files/open-dir"), ("POST", "/api/files/reveal"), ("POST", "/api/log/reveal")]
NET_ONLY = [("POST", "/api/translate"), ("GET", "/api/plugins/registry"), ("GET", "/api/llm/models"), ("GET", "/api/subscription")]


def run():
    R = {}
    hit("POST", "/api/log", body={"line": f"smoke_api {TAG} start", "level": "info"}, ok=lambda d: d["ok"])
    for p in ("/api/queue", "/api/accounts", "/api/llm/config", "/api/workspaces", "/api/cards", "/api/blocks", "/api/chats",
              "/api/vibe-cache", "/api/previews", "/api/keep/folders", "/api/keep/stars", "/api/keep/images",
              "/api/keep/tags/status", "/api/keep/tags/data", "/api/files/tree", "/api/tagger/status", "/api/comic-fonts",
              "/api/censor/models", "/api/plugins", "/api/edit/sfx-phrases", "/api/edit/state"):
        R[p] = hit("GET", p, ok=lambda d: isinstance(d, dict))
    hit("POST", "/api/keep/tags/index", ok=lambda d: "running" in d)   # 곁파일(파생 캐시)을 갱신하는 뒤 작업 — 화면도 부른다
    hit("GET", "/api/agent/system", "/api/agent/system?lang=en", ok=lambda d: d["system"])
    hit("GET", "/api/agent/tools", ok=lambda d: d["tools"])
    hit("POST", "/api/agent/call", body={"name": "list_workspaces", "input": {}}, ok=lambda d: "items" in d)
    cli = hit("GET", "/api/cli/detect", ok=lambda d: "items" in d)
    hit("GET", "/api/cli/session/{sid}", f"/api/cli/session/smoke-{TAG}", ok=lambda d: "exists" in d)
    if cli.get("busy", True):
        skip("POST", "/api/cli/stop", "assistant turn running (or detect failed) — would interrupt it")
    else:
        hit("POST", "/api/cli/stop", ok=lambda d: d["stopped"] is False)

    # ── 통째로 갈아 끼우는 공용 저장소 — 읽은 그대로 되쓴다 ──
    g = R["guide"] = hit("GET", "/api/guide", ok=lambda d: "text" in d)
    if "text" in g:
        hit("PUT", "/api/guide", body={"text": g["text"]}, ok=lambda d: d.get("unchanged"))
    else:
        skip("PUT", "/api/guide", "GET failed — not writing blind")
    w = hit("GET", "/api/wildcards", ok=lambda d: "content" in d)
    if w.get("content"):
        hit("POST", "/api/wildcards", body={"content": w["content"]}, ok=lambda d: d["ok"])
    else:
        skip("POST", "/api/wildcards", "doc empty/unreadable — not writing it back")
    items = R["/api/edit/sfx-phrases"].get("items")
    norm = lambda xs: [{"text": str(x.get("text", ""))[:60]} for x in xs if str(x.get("text", "")).strip()][:500]  # noqa: E731
    if isinstance(items, list) and all(isinstance(x, dict) for x in items) and norm(items) == items and len(items) < 500:
        mine = {"text": f"smoke {TAG}"}
        hit("PUT", "/api/edit/sfx-phrases", body={"items": items + [mine]}, ok=lambda d: d["items"][-1] == mine)
        hit("PUT", "/api/edit/sfx-phrases", body={"items": items}, say=False, ok=lambda d: d["items"] == items)
    else:
        skip("PUT", "/api/edit/sfx-phrases", "stored list isn't in PUT's normalized form — writing it back would change it")

    # ── 워크스페이스 둘 + 그림 한 장 ──
    W = "/api/workspaces/{ws}"
    A = spec(f"smoke-{TAG}", [("ch_s1", "T1"), ("ch_s2", "T2")],
             [("tab_s1", "G1", "ch_s1"), ("tab_s2", "G2", "ch_s1"), ("tab_s3", "G3", "ch_s2")])
    B = spec(f"smoke-{TAG}-b", [("ch_b1", "B1")], [("tab_b1", "BG", "ch_b1")])
    hit("PUT", W, f"/api/workspaces/{WS}", {"spec": A}, ok=lambda d: d["spec"]["id"] == A["id"])
    hit("PUT", W, f"/api/workspaces/{WB}", {"spec": B}, say=False, ok=lambda d: d["spec"]["id"] == B["id"])
    hit("GET", W, f"/api/workspaces/{WS}", ok=lambda d: d["spec"]["id"] == A["id"])
    r = hit("POST", "/api/save-preview", body={
        "workspace": WS, "b64": B64, "fmt": "png", "tab": "T1", "scene_group": "G1", "scene_group_id": "tab_s1",
        "cell": "smoke", "cell_id": "cell_tab_s1", "cell_no": 1, "seed": 7, "env": {"smoke": TAG}}, ok=lambda d: d["file"])
    rel = r.get("file") or "output/T1/G1/missing.png"
    hit("GET", "/api/file/{ws}/{rel}", f"/api/file/{WS}/{q(rel)}", ok=lambda d: d == IMG)
    hit("HEAD", "/api/file/{ws}/{rel}", f"/api/file/{WS}/{q(rel)}")
    hit("GET", "/api/thumb/{ws}/{rel}", f"/api/thumb/{WS}/{q(rel)}", ok=is_img)
    hit("GET", "/api/gallery/{ws}/meta", f"/api/gallery/{WS}/meta" + qs(file=rel), ok=lambda d: d["file"] == rel)
    hit("GET", W + "/env", f"/api/workspaces/{WS}/env" + qs(file=rel), ok=lambda d: d["env"] == {"smoke": TAG})
    hit("GET", W + "/base", f"/api/workspaces/{WS}/base" + qs(file=rel), ok=lambda d: "image" in d)
    hit("GET", W + "/rebuild", f"/api/workspaces/{WS}/rebuild", ok=lambda d: isinstance(d, dict))
    hit("POST", W + "/rebuild", f"/api/workspaces/{WS}/rebuild", soft={400: "spec is readable, nothing to rebuild (expected)"})
    r = hit("POST", W + "/renumber", f"/api/workspaces/{WS}/renumber", {"items": [{"file": rel, "cell_no": 2, "cell": "smoke"}]},
            ok=lambda d: d["pairs"][0]["to"].rsplit("/", 1)[-1].startswith("002_smoke"))
    rel = ((r.get("pairs") or [{}])[0]).get("to") or rel
    hit("POST", W + "/copy", f"/api/workspaces/{WS}/copy", {"file": rel, "scene_group": "G2", "scene_group_id": "tab_s2",
        "cell": "copy", "cell_id": "cell_tab_s2", "cell_no": 1, "tab": "T1"}, ok=lambda d: d["file"])
    # 복제본(G2) 을 따라 옮긴다: 세트를 T2 로 → 탭·세트 이름 바꾸기 → 탭째로 워크스페이스 B 로
    hit("POST", W + "/scene-groups/{group_id}/move", f"/api/workspaces/{WS}/scene-groups/tab_s2/move", {"to_tab": "ch_s2"},
        ok=lambda d: d["moved"] == 1)
    hit("POST", W + "/tabs/{tab_id}/rename", f"/api/workspaces/{WS}/tabs/ch_s2/rename", {"name": "T2r"}, ok=lambda d: d["moved"] == 1)
    hit("POST", W + "/scene-groups/{group_id}/rename", f"/api/workspaces/{WS}/scene-groups/tab_s2/rename", {"name": "G2r"},
        ok=lambda d: d["moved"] == 1)
    hit("POST", W + "/tabs/{tab_id}/move", f"/api/workspaces/{WS}/tabs/ch_s2/move", {"to": WB}, ok=lambda d: d["moved"] == 1)
    r = hit("POST", W + "/trash", f"/api/workspaces/{WS}/trash", {"files": [rel]}, ok=lambda d: d["moved"])
    hit("POST", W + "/restore", f"/api/workspaces/{WS}/restore", {"entries": r.get("moved", [])}, ok=lambda d: d["restored"] == [rel])

    # ── 고정 썸네일 · 미저장 사본 · 카드 · 블록 · 대화 ──
    tid = hit("POST", "/api/pin", body={"workspace": WS, "data": B64}, ok=lambda d: d["tid"]).get("tid", "t" + "0" * 16)
    hit("GET", "/api/pin/{tid}", f"/api/pin/{tid}", ok=is_img)
    pk = f"smoke-{TAG}"
    hit("POST", "/api/previews/sync", body={"put": [{"file": pk, "preview": "", "workspace": WS}]}, ok=lambda d: d["ok"])
    hit("GET", "/api/previews", say=False, ok=lambda d: any(i.get("file") == pk for i in d["items"]))
    hit("POST", "/api/previews/sync", body={"drop": [pk]}, say=False, ok=lambda d: d["ok"])
    hit("GET", "/api/previews/inputs", "/api/previews/inputs" + qs(key=pk), soft={404: NF})
    cid = f"smoke_{TAG}"
    hit("PUT", "/api/cards/{kind}", "/api/cards/styles", {"card": {"id": cid, "name": f"smoke {TAG}"}}, ok=lambda d: d["card"]["id"] == cid)
    hit("POST", "/api/cards/thumb/{kind}/{cid}", f"/api/cards/thumb/styles/{cid}", {"tid": tid, "view": {"zoom": 1}},
        ok=lambda d: d["card"]["thumb"]["tid"] == tid)
    r = hit("DELETE", "/api/cards/{kind}/{cid}", f"/api/cards/styles/{cid}", ok=lambda d: d["trashed"])
    hit("POST", "/api/cards/restore", body={"entries": r.get("trashed", [])}, ok=lambda d: d["restored"])
    hit("DELETE", "/api/cards/{kind}/{cid}", f"/api/cards/styles/{cid}", say=False, ok=lambda d: d["trashed"])
    bid = f"blk_smoke_{TAG}"
    hit("PUT", "/api/blocks", body={"item": {"id": bid, "cat": "smoke", "label": f"smoke {TAG}", "tags": [{"t": "smoke", "w": 1}]}},
        ok=lambda d: d["item"]["id"] == bid)
    ids = [x["id"] for x in hit("GET", "/api/blocks", say=False, ok=lambda d: "items" in d).get("items", [])]
    # ★지금 차례 그대로 넘긴다 — 바뀌는 것이 없다
    hit("POST", "/api/blocks/order", body={"ids": ids}, ok=lambda d: [x["id"] for x in d["items"]] == ids)
    hit("DELETE", "/api/blocks/{bid}", f"/api/blocks/{bid}", ok=lambda d: d["ok"])
    chats = R["/api/chats"].get("items")
    if isinstance(chats, list) and len(chats) < 50:   # ★50 개를 넘으면 저장이 가장 오래된 대화를 지운다 (`chats._trim`)
        hit("PUT", "/api/chats/{cid}", f"/api/chats/{cid}", {"wire": [{"role": "user", "content": "smoke"}], "title": f"smoke {TAG}",
            "workspace": WS}, ok=lambda d: d["id"] == cid)
        hit("GET", "/api/chats/{cid}", f"/api/chats/{cid}", ok=lambda d: d["id"] == cid)
        r = hit("DELETE", "/api/chats/{cid}", f"/api/chats/{cid}", ok=lambda d: d["trashed"])
        hit("POST", "/api/chats/restore", body={"entries": r.get("trashed", [])}, ok=lambda d: d["restored"])
        hit("DELETE", "/api/chats/{cid}", f"/api/chats/{cid}", say=False, ok=lambda d: d["trashed"])
    else:
        skip("PUT", "/api/chats/{cid}", "50 chats already (or list failed) — one more would trim the user's oldest chat")
        hit("GET", "/api/chats/{cid}", f"/api/chats/{cid}", soft={404: NF})
        hit("DELETE", "/api/chats/{cid}", f"/api/chats/{cid}", ok=lambda d: d["deleted"] == [])
        hit("POST", "/api/chats/restore", body={"entries": []}, ok=lambda d: d["restored"] == [])

    # ── 바이브 캐시 · 큐 — 진짜 항목은 읽기만 ──
    vc = ((R["/api/vibe-cache"].get("items") or [{}])[0]).get("file")
    nf = None if vc else {404: "vibe cache empty, bogus name -> handled not-found"}
    vc = vc or f"smoke-{TAG}.png"
    hit("GET", "/api/vibe-cache/{name}", f"/api/vibe-cache/{q(vc)}", ok=is_img, soft=nf)
    hit("GET", "/api/vibe-cache/{name}/data", f"/api/vibe-cache/{q(vc)}/data", ok=lambda d: d["image"], soft=nf)
    hit("DELETE", "/api/vibe-cache/{name}", f"/api/vibe-cache/smoke-{TAG}.png", soft={404: NF + " (real entries are never deleted)"})
    hit("POST", "/api/vibe-cache/restore", body={"entries": [], "keys": []}, ok=lambda d: d["restored"] == [])
    hit("POST", "/api/vibe-cache/check", body={"model": "nai-diffusion-4-5-full", "items": [{"image": B64, "info_extracted": 1}]},
        ok=lambda d: len(d["items"]) == 1)
    hit("POST", "/api/cancel-queue", "/api/cancel-queue" + qs(account=f"smoke-{TAG}"),
        ok=lambda d: d["cleared_jobs"] == 0)   # ★없는 계정만 — 계정 없이 부르면 사용자의 큐를 전부 끊는다

    # ── 보관함 (gallery) — 이번 실행의 폴더 안에서만 ──
    hit("POST", "/api/keep/folder", body={"name": KF}, ok=lambda d: d["path"] == KF)
    hit("POST", "/api/keep/folder", body={"name": KF + "_mv"}, say=False, ok=lambda d: d["path"] == KF + "_mv")
    k1 = hit("POST", "/api/keep/import", body={"data": B64, "name": "smoke.png", "folder": KF}, ok=lambda d: d["file"]).get("file", KF + "/none.png")
    k2 = hit("POST", "/api/keep/save", body={"workspace": WS, "file": rel, "folder": KF}, ok=lambda d: d["file"]).get("file", KF + "/none2.png")
    hit("GET", "/api/keep/images", "/api/keep/images" + qs(folder=KF), say=False, ok=lambda d: d["total"] == 2)
    hit("GET", "/api/keep/thumb/{rel}", f"/api/keep/thumb/{q(k1)}", ok=is_img)
    hit("GET", "/api/keep/file/{rel}", f"/api/keep/file/{q(k1)}", ok=lambda d: d == IMG)
    hit("GET", "/api/keep/meta", "/api/keep/meta" + qs(file=k1), ok=lambda d: "meta" in d)
    hit("GET", "/api/keep/origin", "/api/keep/origin" + qs(file=k2), ok=lambda d: d["origin"] == {"workspace": WS, "file": rel})
    hit("POST", "/api/keep/path", body={"path": k1}, ok=lambda d: d["path"].replace("\\", "/").endswith(k1))
    hit("POST", "/api/keep/star", body={"files": [k1], "on": True}, ok=lambda d: k1 in d["starred"])
    hit("POST", "/api/keep/star", body={"files": [k1], "on": False}, say=False, ok=lambda d: k1 not in d["starred"])
    k1 = hit("POST", "/api/keep/rename", body={"file": k1, "name": f"renamed_{TAG}.png"},
             ok=lambda d: d["file"].endswith(f"renamed_{TAG}.png")).get("file", k1)
    k1 = (hit("POST", "/api/keep/move", body={"files": [k1], "dest": KF + "_mv"}, ok=lambda d: len(d["moved"]) == 1).get("moved") or [k1])[0]
    hit("POST", "/api/keep/folder/rename", body={"name": KF + "_mv", "new": KF + "_mv2"}, ok=lambda d: d["path"] == KF + "_mv2")
    hit("POST", "/api/keep/folder/move", body={"name": KF + "_mv2", "dest": KF}, ok=lambda d: d["path"] == f"{KF}/{KF}_mv2")
    k1 = f"{KF}/{KF}_mv2/{k1.rsplit('/', 1)[-1]}"
    if UI:
        hit("POST", "/api/keep/reveal", body={"path": k1}, ok=lambda d: d["ok"])
    else:
        skip("POST", "/api/keep/reveal", "opens the OS file manager — pass --ui")
    r = hit("POST", "/api/keep/delete", body={"files": [k1, k2]}, ok=lambda d: len(d["deleted"]) == 2)
    hit("POST", "/api/keep/restore", body={"entries": r.get("trashed", []), "starred": r.get("starred", []),
        "sources": r.get("sources", {})}, ok=lambda d: len(d["restored"]) == 2)
    hit("POST", "/api/keep/delete", body={"files": [k1, k2]}, say=False, ok=lambda d: len(d["deleted"]) == 2)
    hit("POST", "/api/keep/folder/delete", body={"name": f"{KF}/{KF}_mv2"}, ok=lambda d: d["path"])
    hit("POST", "/api/keep/folder/delete", body={"name": KF}, say=False, ok=lambda d: d["path"] == KF)

    # ── 보조 도구 · 검열 · 태거 — 워크스페이스 그림으로 ──
    it = {"rel": f"{WS}/{rel}", "name": "conv.png"}
    gdir = f"{WS}/{rel.rsplit('/', 1)[0]}"
    r = hit("POST", "/api/tools/convert", body={"items": [it], "fmt": "webp", "mode": "sub"}, ok=lambda d: d["ok"] == 1)
    res = (r.get("results") or [{}])[0]
    conv_abs, conv_rel = f"{res.get('dir', '')}/{res.get('saved', '')}", f"{gdir}/output/{res.get('saved', 'conv.webp')}"
    hit("POST", "/api/tools/convert-dest", body={"items": [it], "mode": "sub"},
        ok=lambda d: d["dir"].replace("\\", "/").endswith(f"{gdir}/output"))
    hit("POST", "/api/tools/probe", body={"items": [it]}, ok=lambda d: d["items"][0]["width"] == 64)
    hit("POST", "/api/tools/read", body={"path": conv_abs}, ok=lambda d: base64.b64decode(d["data"])[:4] == b"RIFF")
    hit("POST", "/api/tools/meta", body=it, ok=lambda d: d["meta"]["width"] == 64)
    bd = uuid.uuid4().hex
    mp = (f'--{bd}\r\nContent-Disposition: form-data; name="file"; filename="smoke.png"\r\nContent-Type: image/png\r\n\r\n'.encode()
          + IMG + f"\r\n--{bd}--\r\n".encode())
    hit("POST", "/api/tools/meta-upload", raw=mp, ctype=f"multipart/form-data; boundary={bd}", ok=lambda d: "meta" in d)
    src = {"workspace": WS, "file": rel}
    hit("POST", "/api/censor/detect", body=src, ok=lambda d: "detections" in d, skips={503: "censor model not installed"})
    hit("POST", "/api/censor/segment", body={**src, "boxes": [[0, 0, 32, 32]]}, ok=lambda d: d["mask"],
        skips={404: "SAM model not installed"})
    hit("POST", "/api/censor/image", body={**src, "max_side": 32}, ok=lambda d: d["image"].startswith("data:image/webp"))
    hit("POST", "/api/censor/apply", body={**src, "image": B64}, ok=lambda d: d["name"].endswith("_censored.png"))
    hit("POST", "/api/tagger/run", body=src, ok=lambda d: "tags" in d, skips={409: "tagger model not downloaded"})
    if R["/api/tagger/status"].get("downloading", True):
        skip("POST", "/api/tagger/cancel", "tagger download in progress (or status failed) — would cancel it")
    else:
        hit("POST", "/api/tagger/cancel", ok=lambda d: d["downloading"] is False)

    # ── 이미지 편집 ──
    hit("POST", "/api/edit/save", body={"image": B64, "name": "smoke.png", "fmt": "png", "mode": "sub", "dest": f"{WS}/edit"},
        ok=lambda d: d["file"] == f"{WS}/edit/smoke_edit.png")
    hit("POST", "/api/edit/export-pages", body={"images": [B64, B64], "base": "page", "fmt": "png", "dest": f"{WS}/pages"},
        ok=lambda d: len(d["files"]) == 2)
    doc = f"smoke_{TAG}"
    hit("PUT", "/api/edit/px/{doc}/{key}", f"/api/edit/px/{doc}/k1", raw=IMG, ctype="image/png", ok=lambda d: d["ok"])
    hit("GET", "/api/edit/px/{doc}/{key}", f"/api/edit/px/{doc}/k1", ok=lambda d: d == IMG)
    est = R["/api/edit/state"]
    if est.get("docs") == []:   # ★열린 캔버스가 없을 때만 — 이 PUT 은 `keep` 에 없는 픽셀을 지우는데 그 목록은 API 로 못 읽는다
        hit("PUT", "/api/edit/state", body={"docs": [], "cur": est.get("cur"), "keep": {}}, ok=lambda d: d["ok"])
    else:
        skip("PUT", "/api/edit/state", f"editor has open canvases — not rewriting them (left data/editor/{doc} for the app to sweep)")

    # ── 파일 관리 (아웃풋 트리) ──
    hit("GET", "/api/files/list", "/api/files/list" + qs(folder=gdir), ok=lambda d: any(i["file"] == f"{WS}/{rel}" for i in d["items"]))
    hit("POST", "/api/files/mkdir", body={"path": WS, "name": "fdir"}, ok=lambda d: d["path"] == f"{WS}/fdir")
    hit("POST", "/api/files/rename", body={"path": f"{WS}/fdir", "name": "fdir2"}, ok=lambda d: d["path"] == f"{WS}/fdir2")
    mv = (hit("POST", "/api/files/move", body={"files": [conv_rel], "dest": f"{WS}/fdir2"}, ok=lambda d: len(d["moved"]) == 1).get("moved")
          or [conv_rel])[0]
    hit("GET", "/api/files/img/{rel}", f"/api/files/img/{q(mv)}", ok=is_img)
    hit("GET", "/api/files/thumb/{rel}", f"/api/files/thumb/{q(mv)}", ok=is_img)
    r = hit("POST", "/api/files/delete", body={"files": [f"{WS}/fdir2"]}, ok=lambda d: d["deleted"] == [f"{WS}/fdir2"])
    hit("POST", "/api/files/restore", body={"entries": r.get("trashed", [])}, ok=lambda d: d["restored"] == [f"{WS}/fdir2"])
    fonts = R["/api/comic-fonts"].get("fonts") or []
    hit("GET", "/api/comic-fonts/file/{rel}", f"/api/comic-fonts/file/{q(fonts[0]['file'] if fonts else f'smoke-{TAG}.otf')}",
        ok=lambda d: isinstance(d, bytes) and len(d) > 100, soft=None if fonts else {404: "no comic fonts downloaded, " + NF})

    if NET:
        hit("POST", "/api/translate", body={"text": "smile", "sl": "en", "tl": "ko"}, ok=lambda d: d["text"])
        hit("GET", "/api/plugins/registry", ok=lambda d: isinstance(d, dict))
        hit("GET", "/api/llm/models", ok=lambda d: "models" in d)
        hit("GET", "/api/subscription", ok=lambda d: "anlas" in d, skips={400: "no NAI token set"})   # 읽기만 — Anlas 안 든다
    else:
        for m, p in NET_ONLY:
            skip(m, p, "--no-net")
    if UI:
        hit("POST", "/api/files/open-dir", body={"path": res.get("dir", "")}, ok=lambda d: d["ok"])
        hit("POST", "/api/files/reveal", body={"path": f"{WS}/{rel}"}, ok=lambda d: d["ok"])
        hit("POST", "/api/log/reveal", ok=lambda d: d["ok"])
    else:
        for m, p in UI_ONLY:
            skip(m, p, "opens the OS file manager — pass --ui")

    # ── 워크스페이스 이름 바꾸기 · 지우기 · 되살리기 · 치우기 ──
    hit("POST", W + "/rename", f"/api/workspaces/{WB}/rename", {"name": WC}, ok=lambda d: d["name"] == WC)
    r = hit("DELETE", W, f"/api/workspaces/{WC}", ok=lambda d: d["trashed"] and not d["left"])
    hit("POST", "/api/workspaces/restore", body={"entries": r.get("trashed", [])}, ok=lambda d: d["restored"] == [WC])
    hit("GET", "/api/workspaces", say=False, ok=lambda d: {WS, WC} <= {i["name"] for i in d["items"]})
    ws_check()
    for m, p, why in NEVER:
        skip(m, p, why)
    for w in (WS, WC):
        hit("DELETE", W, f"/api/workspaces/{w}", say=False, ok=lambda d: d["trashed"] and not d["left"])


def cleanup():
    """중간에 멈췄어도 남기지 않는다 — 조용히 한 번 더 치운다 (이미 치웠으면 아무 일도 없다)."""
    for w in (WS, WB, WC):
        call("DELETE", f"/api/workspaces/{w}")
    for f in (KF + "_mv", KF + "_mv2", f"{KF}/{KF}_mv2", KF):
        st, d = call("GET", "/api/keep/images" + qs(folder=f, limit=0))
        files = [i["file"] for i in d.get("images", [])] if st == 200 else []
        if files:
            call("POST", "/api/keep/delete", {"files": files})
        call("POST", "/api/keep/folder/delete", {"name": f})
    for u in (f"/api/cards/styles/smoke_{TAG}", f"/api/chats/smoke_{TAG}", f"/api/blocks/blk_smoke_{TAG}"):
        call("DELETE", u)
    call("POST", "/api/previews/sync", {"drop": [f"smoke-{TAG}"]})


h = hit("GET", "/api/health", ok=lambda d: d["ok"])
if not h:
    sys.exit("health check failed — wrong base URL or key? (stopped before touching anything)")
if (h.get("records") or {}).get("busy"):
    sys.exit("backend is still migrating records at boot (everything answers 503) — rerun in a minute")
try:
    run()
finally:
    cleanup()
# ★빠진 라우트가 없나 — 서버가 아는 라우트(openapi)와 위에서 다룬 것을 맞춰 본다 (/ws 는 openapi 에 없다)
st, api = call("GET", "/openapi.json")
paths = api.get("paths", {}) if st == 200 else {}
# 안드로이드판에만 있는 것 (`android/app/src/main/python/claude_cli.py`) — 데스크톱 백엔드에는 없다
if "/mcp" in paths:
    hit("POST", "/mcp", body={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        ok=lambda d: len(d["result"]["tools"]) > 0)
    hit("GET", "/mcp", soft={405: "no server-initiated stream (by design)"})
if "/api/android/claude/status" in paths:
    hit("GET", "/api/android/claude/status", ok=lambda d: "loggedIn" in d)
    skip("POST", "/api/android/claude/login", "interactive OAuth login (the user does it)")
    skip("POST", "/api/android/claude/code", "interactive OAuth login (the user does it)")
for p, ops in paths.items():
    for m in ops:
        if (m.upper(), p) in SEEN:
            continue
        if p.startswith("/plug/"):
            # 플러그인 창구 — 경로 인자 없는 GET 만 두드린다 (쓰는 것은 플러그인 화면에서 본다)
            if m == "get" and "{" not in p:
                hit("GET", p, skips={422: "needs query parameters"})
            else:
                skip(m.upper(), p, "plugin write / path-param route — check in the plugin UI")
            continue
        rep("FAIL", m.upper(), p, "route not covered by smoke_api.py")
if st != 200:
    print(f"(route coverage not checked: /openapi.json {st} {brief(api)})")
print(f"\n{N['OK']} OK · {N['FAIL']} FAIL · {N['SKIP']} SKIP   (tag {TAG}, {len(SEEN)} routes)")
sys.exit(1 if N["FAIL"] else 0)
