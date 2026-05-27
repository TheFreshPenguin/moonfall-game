<script setup lang="ts">
import { ref, computed, watch, nextTick } from "vue";
import { useRouter } from "vue-router";
import { useGameStore } from "../stores/game";

const game = useGameStore();
const router = useRouter();

const draft = ref("");
const selected = ref<string | null>(null);
const actionDone = ref(false);
const chatBox = ref<HTMLElement | null>(null);

const me = computed(() => game.players.find((p) => p.id === game.playerId));
const amAlive = computed(() => me.value?.is_alive ?? false);
const roleKey = computed(() => game.role?.role_key ?? "");

const nightActionType = computed(() => {
  switch (roleKey.value) {
    case "shadow_walker": return "kill";
    case "oracle": return "inspect";
    case "guardian": return "protect";
    case "alchemist": return "alchemist";
    default: return null;
  }
});

const canTargetNow = computed(() => {
  if (!amAlive.value) return false;
  if (game.phase === "vote") return true;
  if (game.phase === "night") return nightActionType.value !== null;
  if (game.marksmanPrompt) return true;
  return false;
});

const targetable = computed(() =>
  game.players.filter((p) => p.is_alive && p.id !== game.playerId)
);

function pick(id: string) {
  if (!canTargetNow.value) return;
  selected.value = id;
}

function confirmVote() {
  if (!selected.value) return;
  game.castVote(selected.value);
  actionDone.value = true;
}

function confirmNight(kind?: string) {
  if (!selected.value) return;
  const at = kind || nightActionType.value;
  if (!at) return;
  game.nightAction(at, selected.value);
  actionDone.value = true;
}

function confirmMarksman() {
  if (!selected.value) return;
  game.marksmanShot(selected.value);
  actionDone.value = false;
}

function send() {
  if (!draft.value.trim()) return;
  game.sendMessage(draft.value.trim());
  draft.value = "";
}

const canChat = computed(
  () => amAlive.value && (game.phase === "day" || game.phase === "vote")
);

// reset per-phase selection
watch(
  () => game.phase,
  () => {
    selected.value = null;
    actionDone.value = false;
  }
);

watch(
  () => game.messages.length,
  async () => {
    await nextTick();
    chatBox.value?.scrollTo({ top: chatBox.value.scrollHeight });
  }
);

function leave() {
  game.reset();
  router.push({ name: "home" });
}
</script>

<template>
  <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
    <!-- Left: role + players -->
    <div class="space-y-4">
      <div v-if="game.role" class="bg-dusk rounded-xl p-4 border border-white/10">
        <p class="text-xs text-moon/50 uppercase">Your role</p>
        <p class="text-xl font-bold text-shadow">{{ game.role.your_role }}</p>
        <p class="text-sm text-moon/70 mt-1">{{ game.role.blurb }}</p>
        <p v-if="game.role.shadow_allies.length" class="text-xs mt-2 text-blood">
          Fellow Shadows: {{ game.role.shadow_allies.join(", ") }}
        </p>
      </div>

      <div class="bg-dusk rounded-xl p-4 border border-white/10">
        <p class="text-xs text-moon/50 uppercase mb-2">Players</p>
        <ul class="space-y-1">
          <li
            v-for="p in game.players"
            :key="p.id"
            class="flex items-center gap-2 px-2 py-1.5 rounded-lg cursor-pointer"
            :class="[
              p.is_alive ? '' : 'opacity-40 line-through',
              selected === p.id ? 'bg-shadow/40 ring-1 ring-shadow' : 'hover:bg-white/5',
              !canTargetNow || !p.is_alive || p.id === game.playerId ? 'cursor-default' : '',
            ]"
            @click="pick(p.id)"
          >
            <span>{{ p.is_bot ? "🤖" : "🧑" }}</span>
            <span class="flex-1">{{ p.name }}</span>
            <span v-if="p.id === game.playerId" class="text-xs text-moon/40">you</span>
          </li>
        </ul>
      </div>

      <div v-if="game.oracleResults.length" class="bg-dusk rounded-xl p-4 border border-white/10">
        <p class="text-xs text-moon/50 uppercase mb-1">Oracle visions</p>
        <p v-for="(r, i) in game.oracleResults" :key="i" class="text-sm">
          {{ r.target_name }} —
          <b :class="r.alignment === 'shadow' ? 'text-blood' : 'text-green-400'">{{ r.alignment }}</b>
        </p>
      </div>
    </div>

    <!-- Center: chat -->
    <div class="md:col-span-2 flex flex-col bg-dusk rounded-xl border border-white/10 h-[70vh]">
      <div class="px-4 py-3 border-b border-white/10 flex items-center justify-between">
        <div>
          <span class="font-semibold capitalize">{{ game.phase }}</span>
          <span class="text-moon/50 text-sm ml-2">Day {{ game.dayNumber }}</span>
        </div>
        <span v-if="game.timer > 0" class="text-sm tabular-nums text-moon/60">⏳ {{ game.timer }}s</span>
      </div>

      <div ref="chatBox" class="flex-1 overflow-y-auto px-4 py-3 space-y-2">
        <div v-for="(m, i) in game.messages" :key="i" class="text-sm">
          <template v-if="m.is_system">
            <p class="text-moon/50 italic text-center">{{ m.text }}</p>
          </template>
          <template v-else>
            <span class="font-semibold text-shadow">{{ m.player_name }}:</span>
            <span class="ml-1">{{ m.text }}</span>
          </template>
        </div>
      </div>

      <!-- Action bar -->
      <div class="border-t border-white/10 p-3 space-y-2">
        <!-- Night action -->
        <div v-if="game.phase === 'night' && nightActionType && !actionDone && amAlive" class="flex gap-2">
          <template v-if="nightActionType === 'alchemist'">
            <button class="flex-1 py-2 rounded-lg bg-green-700 disabled:opacity-40" :disabled="!selected"
              @click="confirmNight('heal')">Heal selected</button>
            <button class="flex-1 py-2 rounded-lg bg-blood disabled:opacity-40" :disabled="!selected"
              @click="confirmNight('poison')">Poison selected</button>
          </template>
          <button v-else class="flex-1 py-2 rounded-lg bg-shadow disabled:opacity-40" :disabled="!selected"
            @click="confirmNight()">
            Confirm {{ nightActionType }} on selected
          </button>
        </div>
        <p v-else-if="game.phase === 'night'" class="text-center text-moon/40 text-sm">
          {{ actionDone ? "Action submitted. Waiting for dawn…" : "The night is quiet for you…" }}
        </p>

        <!-- Vote -->
        <div v-if="game.phase === 'vote' && amAlive" class="flex gap-2">
          <button class="flex-1 py-2 rounded-lg bg-blood disabled:opacity-40"
            :disabled="!selected || actionDone" @click="confirmVote">
            {{ actionDone ? "Vote cast" : "Vote to banish selected" }}
          </button>
        </div>

        <!-- Chat input -->
        <form v-if="canChat" @submit.prevent="send" class="flex gap-2">
          <input v-model="draft" placeholder="Say something…"
            class="flex-1 px-3 py-2 rounded-lg bg-night border border-white/10" />
          <button class="px-4 py-2 rounded-lg bg-shadow">Send</button>
        </form>
        <p v-else-if="!amAlive" class="text-center text-moon/40 text-sm">
          You have been eliminated. Watching as a spectator.
        </p>
      </div>
    </div>

    <!-- Marksman modal -->
    <div v-if="game.marksmanPrompt" class="fixed inset-0 bg-black/70 flex items-center justify-center">
      <div class="bg-dusk p-6 rounded-xl border border-blood max-w-sm w-full space-y-3">
        <h3 class="font-bold text-blood">Your dying shot</h3>
        <p class="text-sm text-moon/70">Select a player to take down with you.</p>
        <ul class="space-y-1">
          <li v-for="p in targetable" :key="p.id"
            class="px-3 py-2 rounded-lg cursor-pointer"
            :class="selected === p.id ? 'bg-blood/40' : 'bg-night hover:bg-white/5'"
            @click="selected = p.id">{{ p.name }}</li>
        </ul>
        <button class="w-full py-2 rounded-lg bg-blood disabled:opacity-40" :disabled="!selected"
          @click="confirmMarksman">Fire</button>
      </div>
    </div>

    <!-- Game over -->
    <div v-if="game.phase === 'game_over'" class="fixed inset-0 bg-black/80 flex items-center justify-center">
      <div class="bg-dusk p-8 rounded-xl border border-white/10 text-center max-w-md space-y-3">
        <p class="text-5xl">{{ game.winner === 'shadows' ? '🐺' : game.winner === 'fool' ? '🃏' : '🏘️' }}</p>
        <h2 class="text-2xl font-bold capitalize text-shadow">{{ game.winner }} win!</h2>
        <p class="text-moon/70">{{ game.winReason }}</p>
        <button class="px-6 py-2 rounded-lg bg-shadow" @click="leave">Back to home</button>
      </div>
    </div>
  </div>
</template>
