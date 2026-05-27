import { defineStore } from "pinia";
import { ref } from "vue";
import type { Socket } from "socket.io-client";
import { connectSocket, getSocket } from "../socket";
import type {
  BotConfig,
  ChatMessage,
  PhaseName,
  Player,
  RoleReveal,
} from "../types";

export const useGameStore = defineStore("game", () => {
  const connected = ref(false);
  const sessionCode = ref<string | null>(null);
  const sessionId = ref<string | null>(null);
  const playerId = ref<string | null>(null);
  const players = ref<Player[]>([]);
  const messages = ref<ChatMessage[]>([]);
  const phase = ref<PhaseName>("lobby");
  const dayNumber = ref(0);
  const timer = ref(0);
  const role = ref<RoleReveal | null>(null);
  const winner = ref<string | null>(null);
  const winReason = ref<string>("");
  const oracleResults = ref<{ target_name: string; alignment: string }[]>([]);
  const errorMsg = ref<string>("");
  const marksmanPrompt = ref(false);
  const isHost = ref(false);

  let socket: Socket | null = null;
  let timerHandle: number | null = null;

  function startTimer(seconds: number) {
    timer.value = seconds;
    if (timerHandle) clearInterval(timerHandle);
    timerHandle = window.setInterval(() => {
      timer.value = Math.max(0, timer.value - 1);
      if (timer.value === 0 && timerHandle) clearInterval(timerHandle);
    }, 1000);
  }

  function bind(token: string) {
    socket = connectSocket(token);

    socket.on("connect", () => (connected.value = true));
    socket.on("disconnect", () => (connected.value = false));
    socket.on("error", (d: { message: string }) => (errorMsg.value = d.message));

    socket.on("session_created", (d: any) => {
      sessionCode.value = d.session_code;
      sessionId.value = d.session_id;
      playerId.value = d.player_id;
      players.value = d.players;
      isHost.value = true;
    });

    socket.on("session_joined", (d: any) => {
      sessionCode.value = d.session_code;
      sessionId.value = d.session_id;
      playerId.value = d.player_id;
      players.value = d.players;
    });

    socket.on("player_joined", (d: any) => (players.value = d.players));

    socket.on("game_started", (d: RoleReveal) => {
      role.value = d;
    });

    socket.on("phase_changed", (d: any) => {
      phase.value = d.phase;
      dayNumber.value = d.day_number;
      startTimer(d.timer_seconds);
    });

    socket.on("message", (d: ChatMessage) => messages.value.push(d));

    socket.on("vote_cast", (d: any) =>
      messages.value.push({
        player_name: "Vote",
        text: `${d.voter_name} votes for ${d.target_name}`,
        is_system: true,
      })
    );

    socket.on("elimination", (d: any) => {
      const p = players.value.find((x) => x.name === d.player_name);
      if (p) p.is_alive = false;
    });

    socket.on("oracle_result", (d: any) => oracleResults.value.push(d));

    socket.on("marksman_prompt", () => (marksmanPrompt.value = true));

    socket.on("state_replay", (d: any) => {
      phase.value = d.phase;
      dayNumber.value = d.day_number;
      players.value = d.players;
      messages.value = d.chat.map((m: any) => ({
        player_name: m.name,
        text: m.text,
      }));
    });

    socket.on("game_over", (d: any) => {
      phase.value = "game_over";
      winner.value = d.winner;
      winReason.value = d.reason;
    });
  }

  function createSession(maxPlayers: number, bots: BotConfig[]) {
    getSocket().emit("create_session", { max_players: maxPlayers, bots });
  }

  function joinSession(code: string) {
    getSocket().emit("join_session", { session_code: code });
  }

  function startGame() {
    getSocket().emit("start_game", {});
  }

  function sendMessage(text: string) {
    getSocket().emit("send_message", { text });
  }

  function castVote(targetId: string) {
    getSocket().emit("cast_vote", { target_id: targetId });
  }

  function nightAction(actionType: string, targetId: string) {
    getSocket().emit("night_action", {
      action_type: actionType,
      target_id: targetId,
    });
  }

  function marksmanShot(targetId: string) {
    getSocket().emit("marksman_shot", { target_id: targetId });
    marksmanPrompt.value = false;
  }

  function reset() {
    sessionCode.value = null;
    players.value = [];
    messages.value = [];
    phase.value = "lobby";
    role.value = null;
    winner.value = null;
    oracleResults.value = [];
    isHost.value = false;
  }

  return {
    connected, sessionCode, sessionId, playerId, players, messages,
    phase, dayNumber, timer, role, winner, winReason, oracleResults,
    errorMsg, marksmanPrompt, isHost,
    bind, createSession, joinSession, startGame, sendMessage,
    castVote, nightAction, marksmanShot, reset,
  };
});
