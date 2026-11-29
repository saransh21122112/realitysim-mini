// Browser speech recognition and spoken replies. Off until the user turns the microphone on.
// Note: some browsers (including Chrome) send audio to their vendor's servers to transcribe it.
import { useCallback, useEffect, useRef, useState } from "react";

const Recognition = globalThis.SpeechRecognition ?? globalThis.webkitSpeechRecognition;
const ERRORS = {
  "not-allowed": "Microphone access was blocked. Allow it in your browser, then try again.",
  "service-not-allowed": "This browser does not allow speech recognition here.",
  "audio-capture": "No microphone was found.",
  network: "Speech recognition needs a network connection in this browser.",
};

export function useVoice(onSentence, onError) {
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const [spoken, setSpoken] = useState(true);
  const wanted = useRef(false), recogniser = useRef(null), speaking = useRef(false);
  const handler = useRef(onSentence);
  handler.current = onSentence; // always the latest app state

  const stop = useCallback(() => {
    wanted.current = false;
    recogniser.current?.stop();
    setListening(false);
    setHeard("");
  }, []);

  const start = useCallback(() => {
    if (!Recognition) return onError("Voice control is not available in this browser. Try Chrome, Edge or Safari.");
    const r = new Recognition();
    Object.assign(r, { continuous: true, interimResults: true, lang: "en-US" });
    r.onresult = (event) => {
      if (speaking.current) return; // do not obey our own spoken reply
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const text = event.results[i][0].transcript.trim();
        setHeard(text);
        if (event.results[i].isFinal && text) handler.current(text);
      }
    };
    r.onerror = (e) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      onError(ERRORS[e.error] ?? `Voice error: ${e.error}`);
      stop();
    };
    r.onend = () => { if (wanted.current && recogniser.current === r) { try { r.start(); } catch { stop(); } } };
    recogniser.current = r;
    wanted.current = true;
    try { r.start(); setListening(true); } catch (error) { onError(error.message); }
    return undefined;
  }, [onError, stop]);

  const say = useCallback((text) => {
    if (!spoken || !wanted.current || !globalThis.speechSynthesis) return;
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = 1.08;
    speaking.current = true;
    utterance.onend = utterance.onerror = () => { speaking.current = false; };
    speechSynthesis.speak(utterance);
  }, [spoken]);

  useEffect(() => stop, [stop]);
  return { supported: Boolean(Recognition), listening, heard, spoken, setSpoken, start, stop, say };
}
