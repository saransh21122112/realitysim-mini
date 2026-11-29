// The Computer's conversation. Proposed actions sit in a card until the user confirms or discards them.
import { useEffect, useRef } from "react";
import { IoCheckmark, IoChevronDown, IoChevronUp, IoClose, IoSparkles, IoStop, IoTrashOutline } from "react-icons/io5";
import { describeAction } from "../lib/actions.js";
import { Button } from "./ui.jsx";

export default function ChatPanel({ messages, thinking, pending, catalog, scenario, open, onToggle, onConfirm, onDiscard,
  onStop, onClear }) {
  const log = useRef(null);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [messages, thinking, pending, open]);
  if (!messages.length && !thinking) return null;
  return (
    <section id="chat" className={`glass${open ? "" : " shut"}`} aria-label="Conversation with the Computer">
      <header>
        <h2><IoSparkles aria-hidden="true" /> Computer</h2>
        <div className="row">
          {open && <Button icon={IoTrashOutline} aria-label="Clear conversation" onClick={onClear} />}
          <Button icon={open ? IoChevronDown : IoChevronUp} aria-expanded={open} aria-label={open ? "Hide conversation" : "Show conversation"} onClick={onToggle} />
        </div>
      </header>
      {open && <div className="chat-log" ref={log} role="log" aria-live="polite">
        {messages.map((m, i) => <p key={i} className={`bubble ${m.role}`}><span className="who">{m.role === "user" ? "You" : "Computer"}: </span>{m.text}</p>)}
        {thinking && <div className="row"><p className="bubble computer thinking">Working on it…</p><Button icon={IoStop} onClick={onStop}>Stop</Button></div>}
      </div>}
      {/* stays visible even when the log is hidden: nothing waits for approval out of sight */}
      {pending && <div className="pending" role="group" aria-label="Waiting for your confirmation">
        <b>Waiting for your confirmation</b>
        <ul>{pending.actions.map((a, i) => <li key={i}>{describeAction(a, catalog, scenario)}</li>)}</ul>
        <div className="row">
          <Button icon={IoCheckmark} className="primary" id="confirm" onClick={onConfirm}>Confirm</Button>
          <Button icon={IoClose} id="discard" onClick={onDiscard}>Discard</Button>
          <span className="muted small">or say “confirm” or “discard”</span>
        </div>
      </div>}
    </section>
  );
}
