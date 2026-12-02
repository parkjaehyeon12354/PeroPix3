import { useEffect, useState } from "react";
import { api } from "../lib/backend";
import { useCli } from "../store/cli";
import { btn } from "./Settings";

type Status = { loggedIn: boolean; email: string; method: string };
type Install = { installed: boolean; bundled: boolean; version: string; busy: boolean; done: number; total: number; error: string };

const mb = (n: number) => `${Math.round(n / 1048576)}MB`;

/** 안드로이드 전용 — 기기 안의 Claude Code 로그인 (`android/app/src/main/python/claude_cli.py`).
 *
 *  ★데스크톱은 터미널에서 `claude` 로 로그인해 두면 되지만 탭에는 터미널이 없다.
 *    `claude auth login` 을 백엔드가 띄우고, 주소는 브라우저로, 받은 코드는 여기 칸으로 넣는다.
 *  ★브라우저가 기기 안의 CLI 로 바로 돌아오면 코드 없이 끝난다 — 그래서 기다리는 동안 상태를 묻는다.
 *  ★★Claude Code 는 Anthropic 독점이라 공개 배포판에 없다 — 「받기」를 누르면 기기가 Anthropic 의 공식 npm
 *    패키지를 직접 받는다. 받기 전에는 로그인 줄 대신 받기 줄만 보인다. */
export function ClaudeLogin() {
  const [inst, setInst] = useState<Install | null>(null);
  useEffect(() => {
    let live = true;
    const poll = async () => {
      const r = await api<Install>("/api/android/claude/install").catch(() => null);
      if (!live) return;
      setInst(r);
      if (r?.busy) setTimeout(() => void poll(), 1000);
    };
    void poll();
    return () => { live = false; };
  }, [inst?.busy]); // eslint-disable-line react-hooks/exhaustive-deps

  const fetchCli = async () => {
    setInst(await api<Install>("/api/android/claude/install", { method: "POST" }));
  };

  if (!inst) return null;
  if (!inst.installed || inst.busy)
    return (
      <div data-claude-install style={{ display: "flex", flexDirection: "column", gap: "var(--sp-2)", padding: "var(--sp-3)", border: "1px solid var(--line)", borderRadius: "var(--r-2)", fontSize: "var(--text-2xs)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "var(--sp-2)" }}>
          <span style={{ flex: 1, color: "var(--ink-soft)" }}>
            {inst.busy
              ? `Claude Code 받는 중… ${mb(inst.done)}${inst.total ? ` / ${mb(inst.total)}` : ""}`
              : "Claude Code 가 아직 없습니다"}
          </span>
          <button data-claude-fetch onClick={() => void fetchCli()} disabled={inst.busy} style={btn}>
            받기
          </button>
        </div>
        <span style={{ color: "var(--ink-faint)" }}>
          Anthropic 의 공식 배포처(npm)에서 기기로 직접 받습니다 (설치 뒤 약 390MB). Claude Code 이용은 Anthropic 의 약관을 따릅니다.
        </span>
        {inst.error && <span style={{ color: "var(--warn, #d97706)", whiteSpace: "pre-wrap" }}>{inst.error}</span>}
      </div>
    );
  return <Login inst={inst} onRefetch={() => void fetchCli()} />;
}

function Login({ inst, onRefetch }: { inst: Install; onRefetch: () => void }) {
  const detect = useCli((s) => s.detect);
  useEffect(() => void detect(), []); // eslint-disable-line react-hooks/exhaustive-deps — 받은 직후 「설치 안 됨」을 걷는다
  const [st, setSt] = useState<Status | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const refresh = async () => {
    const s = await api<Status>("/api/android/claude/status").catch(() => null);
    setSt(s);
    if (s?.loggedIn) {
      setWaiting(false);
      void detect(); // 로그인 뒤에야 모델 목록이 온다
    }
  };
  useEffect(() => void refresh(), []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!waiting) return;
    const id = setInterval(() => void refresh(), 3000);
    return () => clearInterval(id);
  }, [waiting]); // eslint-disable-line react-hooks/exhaustive-deps

  const start = async () => {
    setBusy(true);
    setMsg("");
    try {
      const r = await api<{ url: string }>("/api/android/claude/login", { method: "POST" });
      setWaiting(true);
      window.open(r.url, "_blank"); // 껍데기가 바깥 주소를 브라우저로 넘긴다
    } catch (e) {
      setMsg(String((e as Error).message ?? e));
    } finally {
      setBusy(false);
    }
  };

  const send = async () => {
    setBusy(true);
    try {
      const r = await api<{ done: boolean; out: string }>("/api/android/claude/code", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      });
      setCode("");
      await refresh();
      if (!r.done) setMsg("아직 끝나지 않았습니다 — 코드를 다시 확인해 주세요");
    } catch (e) {
      setMsg(String((e as Error).message ?? e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      data-claude-login
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "var(--sp-2)",
        padding: "var(--sp-3)",
        border: "1px solid var(--line)",
        borderRadius: "var(--r-2)",
        fontSize: "var(--text-2xs)",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: "var(--sp-2)" }}>
        <span style={{ flex: 1, color: "var(--ink-soft)" }}>
          Claude Code 로그인 ·{" "}
          {st === null ? "확인 중…" : st.loggedIn ? `됨${st.email ? ` (${st.email})` : ""}` : "안 됨"}
        </span>
        <button onClick={() => void start()} disabled={busy} style={btn}>
          {st?.loggedIn ? "다시 로그인" : "로그인"}
        </button>
      </div>
      {waiting && (
        <>
          <span style={{ color: "var(--ink-faint)" }}>
            브라우저에서 로그인하세요. 코드가 보이면 아래에 붙여 넣습니다.
          </span>
          <div style={{ display: "flex", gap: "var(--sp-2)" }}>
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="코드"
              autoComplete="off"
              style={{ flex: 1, minWidth: 0, background: "var(--panel)", border: "1px solid var(--line)", borderRadius: "var(--r-2)", padding: "4px var(--sp-3)" }}
            />
            <button onClick={() => void send()} disabled={busy || !code.trim()} style={btn}>
              확인
            </button>
          </div>
        </>
      )}
      {msg && <span style={{ color: "var(--warn, #d97706)", whiteSpace: "pre-wrap" }}>{msg}</span>}
      {/* 받아 쓴 것은 앱이 스스로 업데이트하지 않는다 (`DISABLE_AUTOUPDATER`) — 여기서 새 판으로 바꾼다 */}
      {!inst.bundled && (
        <span style={{ display: "flex", alignItems: "center", gap: "var(--sp-2)", color: "var(--ink-faint)" }}>
          <span style={{ flex: 1 }}>Claude Code {inst.version}</span>
          <button data-claude-refetch onClick={onRefetch} style={btn}>새 판 받기</button>
        </span>
      )}
    </div>
  );
}
