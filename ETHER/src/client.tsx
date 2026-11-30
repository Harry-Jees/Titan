import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { useAgent } from "agents/react";
import { useAgentChat } from "@cloudflare/think/react";
import "./styles.css";

function AccessGate({ onConnect }: { onConnect: (accessKey: string) => void }) {
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function connect(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/auth/session", {
        method: "POST",
        headers: { Authorization: `Bearer ${key}` },
      });
      if (!response.ok) throw new Error("Access key was not accepted.");
      onConnect(key);
      setKey("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="gate">
    <div className="gate-mark">E<span>.</span></div>
    <p className="eyebrow">PERSONAL INTELLIGENCE</p>
    <h1>Welcome back.</h1>
    <p className="muted">Connect to your private ETHER instance.</p>
    <form onSubmit={connect} className="gate-form">
      <label htmlFor="access-key">Private access key</label>
      <input id="access-key" type="password" autoComplete="current-password" value={key}
        onChange={e => setKey(e.target.value)} placeholder="Enter your ETHER access key" required />
      {error && <p className="error">{error}</p>}
      <button disabled={busy || !key.trim()}>{busy ? "Connecting…" : "Establish connection"} <span>↗</span></button>
    </form>
    <p className="fine">Your key stays in memory only and is exchanged for short-lived session tokens when needed.</p>
  </main>;
}

function Chat({ accessKey, onDisconnect }: { accessKey: string; onDisconnect: () => void }) {
  const sessionName = useMemo(() => {
    let id = sessionStorage.getItem("ether-session");
    if (!id) {
      id = crypto.randomUUID();
      sessionStorage.setItem("ether-session", id);
    }
    return id;
  }, []);
  const query = useCallback(async () => {
    const response = await fetch("/auth/session", {
      method: "POST",
      headers: { Authorization: `Bearer ${accessKey}` },
    });
    if (!response.ok) throw new Error("Could not renew the ETHER session.");
    const result = await response.json() as { token: string };
    return { token: result.token };
  }, [accessKey]);
  const agent = useAgent({ agent: "EtherAgent", name: sessionName, query });
  const { messages, sendMessage, status, error } = useAgentChat({ agent });
  const [input, setInput] = useState("");
  const [stopped, setStopped] = useState(false);
  const [controlBusy, setControlBusy] = useState(false);
  const [approvals, setApprovals] = useState<Array<{ id: string; action: string; summary: string; status: string; created_at: number; expires_at: number }>>([]);
  const [approvalBusy, setApprovalBusy] = useState<string | null>(null);
  const busy = status === "submitted" || status === "streaming";

  const refreshApprovals = useCallback(async () => {
    const response = await fetch("/approvals", { headers: { Authorization: `Bearer ${accessKey}` } });
    if (!response.ok) throw new Error("Could not load approval requests.");
    const result = await response.json() as { approvals: typeof approvals };
    setApprovals(result.approvals || []);
  }, [accessKey]);

  async function decideApproval(id: string, decision: "approve" | "reject") {
    setApprovalBusy(id);
    try {
      const response = await fetch(`/approvals/${id}/${decision}`, {
        method: "POST", headers: { Authorization: `Bearer ${accessKey}` },
      });
      if (!response.ok) throw new Error("Could not record approval decision.");
      await refreshApprovals();
    } catch (err) { console.error(err); }
    finally { setApprovalBusy(null); }
  }

  useEffect(() => {
    refreshApprovals().catch(() => {});
  }, [refreshApprovals]);

  useEffect(() => {
    let active = true;
    fetch("/control/status", { method: "POST", headers: { Authorization: `Bearer ${accessKey}` } })
      .then(response => response.ok ? response.json() as Promise<{ stopped: boolean }> : null)
      .then(result => { if (active && result) setStopped(result.stopped); })
      .catch(() => {});
    return () => { active = false; };
  }, [accessKey]);

  async function toggleStop() {
    setControlBusy(true);
    try {
      const response = await fetch(stopped ? "/control/resume" : "/control/stop", {
        method: "POST",
        headers: { Authorization: `Bearer ${accessKey}` },
      });
      if (!response.ok) throw new Error("Could not update ETHER safety control.");
      const result = await response.json() as { stopped: boolean };
      setStopped(result.stopped);
    } catch (err) {
      console.error(err);
    } finally {
      setControlBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = input.trim();
    if (!text || busy || stopped) return;
    sendMessage({ text });
    setInput("");
  }

  return <div className="app-shell">
    <aside className="rail">
      <div className="brand">E<span>.</span></div>
      <div className="rail-indicator" title="Chat active">◉</div>
      <div className="rail-bottom">01</div>
    </aside>
    <section className="workspace">
      <header className="topbar">
        <div><span className="eyebrow">ETHER / CORE</span><div className="top-title">Personal intelligence</div></div>
        <div className="top-actions">
          <button className={`stop-control ${stopped ? "is-stopped" : ""}`} onClick={toggleStop} disabled={controlBusy}>
            {controlBusy ? "UPDATING…" : stopped ? "RESUME ETHER" : "EMERGENCY STOP"}
          </button>
          <div className="connection"><i /> {status === "ready" ? "CONNECTED" : status.toUpperCase()}</div>
        </div>
      </header>
      <div className="chat-area">
        {stopped && <div className="stop-banner">EMERGENCY STOP ACTIVE · TOOL EXECUTION DISABLED</div>}
        {approvals.some(item => item.status === "pending") && <section className="approval-panel">
          <div className="approval-heading"><span>AWAITING YOUR DECISION</span><button onClick={() => refreshApprovals().catch(() => {})}>REFRESH</button></div>
          {approvals.filter(item => item.status === "pending").map(item => <article className="approval-card" key={item.id}>
            <div className="approval-action">{item.action}</div><p>{item.summary}</p>
            <div className="approval-actions">
              <button disabled={approvalBusy === item.id} onClick={() => decideApproval(item.id, "approve")}>APPROVE</button>
              <button disabled={approvalBusy === item.id} onClick={() => decideApproval(item.id, "reject")}>REJECT</button>
              <span>EXPIRES {new Date(item.expires_at).toLocaleString()}</span>
            </div>
          </article>)}
          <p className="approval-footnote">Approval records consent only. No external action is executed by this control.</p>
        </section>}
        {messages.length === 0 ? <div className="welcome">
          <div className="orb"><div className="orb-core" /></div>
          <p className="eyebrow">YOUR PERSONAL AGENT</p>
          <h1>Think beyond<br/><em>the ordinary.</em></h1>
          <p className="welcome-copy">I'm ETHER. I can research the web, retain the things you ask me to remember, and help move your work forward.</p>
          <div className="suggestions">
            {["What can you do right now?","Research the latest developments in AI agents.","Help me organise my priorities."].map(item =>
              <button key={item} className="suggestion" disabled={stopped} onClick={() => { if (!stopped) sendMessage({ text: item }); }}>{item}<span>↗</span></button>
            )}
          </div>
        </div> : <div className="messages">
          {messages.map(message => <article key={message.id} className={`message ${message.role}`}>
            <div className="message-label">{message.role === "user" ? "YOU" : "ETHER"}</div>
            <div className="message-body">{message.parts.map((part, i) =>
              part.type === "text" ? <p key={i}>{part.text}</p> :
              <div key={i} className="tool-note">Processing {part.type.replace("tool-", "")}…</div>
            )}</div>
          </article>)}
          {busy && <div className="thinking"><i/><i/><i/> ETHER is thinking</div>}
          <div className="end-anchor" />
        </div>}
        {error && <div className="error chat-error">{error.message}</div>}
      </div>
      <form className="composer" onSubmit={submit}>
        <textarea value={input} onChange={e => setInput(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(e as unknown as FormEvent); } }}
          placeholder="Ask ETHER anything…" rows={1} />
        <div className="composer-footer">
          <span>SHIFT + ENTER FOR NEW LINE</span>
          <button type="submit" disabled={!input.trim() || busy || stopped} aria-label="Send message">↑</button>
        </div>
      </form>
      <footer className="foot"><span>ETHER / PRIVATE INSTANCE</span><button onClick={onDisconnect}>DISCONNECT</button></footer>
    </section>
  </div>;
}

function App() {
  const [accessKey, setAccessKey] = useState("");
  return accessKey ? <Chat accessKey={accessKey} onDisconnect={() => setAccessKey("")} /> :
    <AccessGate onConnect={setAccessKey} />;
}

createRoot(document.getElementById("root")!).render(<App />);
