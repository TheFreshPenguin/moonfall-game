import { io, type Socket } from "socket.io-client";
import { API_URL } from "./config";

let socket: Socket | null = null;

export function connectSocket(token: string): Socket {
  if (socket) socket.disconnect();
  socket = io(API_URL, {
    auth: { token },
    transports: ["websocket"],
    autoConnect: true,
  });
  return socket;
}

export function getSocket(): Socket {
  if (!socket) throw new Error("Socket not connected");
  return socket;
}

export function disconnectSocket() {
  socket?.disconnect();
  socket = null;
}
