// Where each input of an AI-designed model came from. "cited" means the page was retrieved, not that it was verified.
import { IoCreateOutline, IoHelpCircleOutline, IoLinkOutline } from "react-icons/io5";

const BASIS = { cited: [IoLinkOutline, "Cited, not verified"], estimate: [IoHelpCircleOutline, "AI estimate"], user: [IoCreateOutline, "Your value"] };

export function Basis({ value }) {
  const [Icon, text] = BASIS[value] ?? BASIS.estimate;
  return <span className={`basis ${value}`}><Icon aria-hidden="true" />{text}</span>;
}

export function SourceNote({ input }) {
  const { source, rationale } = input;
  return <small className="source-note">
    {source && <a href={source.url} target="_blank" rel="noreferrer noopener">{source.title || new URL(source.url).hostname}</a>}
    {source?.note && ` : ${source.note}`}{rationale && <> {rationale}</>}
  </small>;
}

export default function SourceList({ inputs }) {
  return <ul className="list">{inputs.map((p) => <li key={p.key}>
    <b>{p.label}</b>: {p.value} {p.unit} <Basis value={p.basis} /><SourceNote input={p} /></li>)}</ul>;
}
