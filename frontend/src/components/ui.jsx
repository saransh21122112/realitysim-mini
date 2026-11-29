import { useEffect, useRef } from "react";
import { IoAlertCircleOutline, IoCheckmarkCircle, IoCloseCircleOutline, IoClose, IoHourglassOutline, IoStopCircleOutline,
  IoTimeOutline, IoWarning } from "react-icons/io5";
import { draw, purge } from "../lib/charts.js";

export function Button({ icon: Icon, children, className = "", ...props }) {
  return (
    <button type="button" className={`${className}${children ? "" : " round"}`} {...props}>
      {Icon && <Icon aria-hidden="true" />}{children && <span>{children}</span>}
    </button>
  );
}

/** iOS-style segmented control. */
export const Segmented = ({ value, options, onChange, label }) => (
  <div className="segmented" role="group" aria-label={label}>
    {options.map(([id, text]) => <button type="button" key={id} aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>)}
  </div>
);

/** Slide-in drawer. Stays mounted so inputs keep their values; inert while closed. */
export const Sheet = ({ id, side, title, open, onClose, children }) => (
  <aside id={id} className={`sheet glass ${side}${open ? " open" : ""}`} aria-label={title} inert={!open}>
    <header><h2>{title}</h2><Button icon={IoClose} aria-label={`Close ${title}`} onClick={onClose} /></header>
    <div className="sheet-body">{children}</div>
  </aside>
);

export function Chart({ spec }) {
  const element = useRef(null);
  useEffect(() => { draw(element.current, spec); }, [spec]);
  useEffect(() => { const node = element.current; return () => purge(node); }, []);
  return <div className="chart" ref={element} />;
}

// status is always icon + words, never colour alone
const STATUS = { converged: IoCheckmarkCircle, not_converged: IoWarning, failed: IoCloseCircleOutline,
  cancelled: IoStopCircleOutline, interrupted: IoAlertCircleOutline, running: IoHourglassOutline, queued: IoTimeOutline };
export function Status({ value }) {
  const Icon = STATUS[value] ?? IoAlertCircleOutline;
  return <span className={`status ${value}`}><Icon aria-hidden="true" />{value.replace("_", " ")}</span>;
}

export const Stat = ({ label, value, note }) => (
  <div className="stat"><span>{label}</span><b>{value}</b>{note && <small>{note}</small>}</div>
);

export const Table = ({ head, rows }) => (
  <div className="scroll"><table>
    <thead><tr>{head.map((c, i) => <th scope="col" key={i}>{c}</th>)}</tr></thead>
    <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) =>
      <td key={j} className={cell?.best ? "best" : undefined}>{cell?.best === undefined ? cell : cell.content}</td>)}</tr>)}</tbody>
  </table></div>
);

export const Readout = ({ rows }) => (
  <dl className="readout">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
);

export const Decision = ({ entry }) => (
  <li><time>{entry.elapsed_s.toFixed(1)} s</time><b>{entry.action.replace("_", " ")}: </b>{entry.reason}</li>
);
