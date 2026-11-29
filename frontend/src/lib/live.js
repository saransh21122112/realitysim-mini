import { socketUrl } from "./api.js";

// WebSocket client for the authoritative server-side session.
export class LiveLink {
  constructor(handlers) {
    this.handlers = handlers;
    this.request = null;   // last load request, replayed after a reconnect
    this.changes = [];
    this.t = 0;
    this.connect();
  }

  connect() {
    this.socket = new WebSocket(socketUrl("/ws/live"));
    this.socket.onopen = () => {
      this.handlers.onLink(true);
      if (this.request) {
        this.send({ cmd: "load", ...this.request, events: this.changes });
        if (this.t) this.send({ cmd: "seek", t: this.t });
      }
    };
    this.socket.onmessage = (message) => {
      const data = JSON.parse(message.data);
      if (data.type === "world") this.changes = data.changes;
      if (data.type === "state") this.t = data.t;
      this.handlers[{ world: "onWorld", state: "onState", error: "onError" }[data.type]]?.(data);
    };
    this.socket.onclose = () => { if (this.closed) return; this.handlers.onLink(false); setTimeout(() => this.connect(), 1500); };
  }

  close() {
    this.closed = true;
    this.socket.close();
  }

  send(command) {
    if (this.socket.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(command));
  }

  load(request) {
    this.request = { ...request, events: undefined };
    this.changes = request.events ?? [];
    this.t = 0;
    this.send({ cmd: "load", ...request });
  }
}
