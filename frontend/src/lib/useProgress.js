import { useEffect, useState } from "react";
import { api, socketUrl } from "./api.js";

/** Follows one background experiment over its WebSocket, then reports the stored result once. */
export function useProgress(id, onDone) {
  const [state, setState] = useState(null);
  useEffect(() => {
    setState(null);
    if (!id) return undefined;
    let live = true, socket, retry;
    const connect = () => {
      socket = new WebSocket(socketUrl(`/ws/experiments/${id}`));
      socket.onmessage = async (message) => {
        const next = JSON.parse(message.data);
        if (next.phase === "finished") setState(next); // keeps the last checkpoints for the Experiment Lab after the run ends
        if (next.status === "unknown" || next.phase === "finished") {
          live = false;
          socket.close();
          onDone(await api(`/api/experiments/${id}`));
        } else setState(next);
      };
      socket.onclose = () => { if (live) retry = setTimeout(connect, 1200); };
    };
    connect();
    return () => { live = false; clearTimeout(retry); socket?.close(); };
  }, [id, onDone]);
  return state;
}
