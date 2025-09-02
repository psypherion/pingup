export type WSHandler = (msg: unknown) => void;

let sock: WebSocket | null = null;

export function connectWS(
  room: string,
  onMsg: WSHandler,
  onOpen?: () => void,
  onClose?: () => void,
) {
  sock = new WebSocket(`ws://localhost:8000/ws/${room}`);
  sock.onopen = () => onOpen?.();
  sock.onclose = () => onClose?.();
  sock.onmessage = (e) => onMsg(JSON.parse(e.data));
}

export function sendWS(payload: unknown) {
  if (sock?.readyState === WebSocket.OPEN) {
    sock.send(JSON.stringify(payload));
  }
}
