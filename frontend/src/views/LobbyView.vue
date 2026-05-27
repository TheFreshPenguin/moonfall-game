<script setup lang="ts">
import { ref, computed, onMounted, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useGameStore } from "../stores/game";
import type { BotConfig } from "../types";

const game = useGameStore();
const route = useRoute();
const router = useRouter();

const maxPlayers = ref(8);
const bots = ref<BotConfig[]>([]);
const created = ref(false);

const isCreateMode = computed(() => route.query.create === "1");

function addBot() {
  bots.value.push({
    name: `Bot ${bots.value.length + 1}`,
    provider: "claude",
    api_key: "",
  });
}

function removeBot(i: number) {
  bots.value.splice(i, 1);
}

function create() {
  game.createSession(maxPlayers.value, bots.value.filter((b) => b.api_key));
  created.value = true;
}

function start() {
  game.startGame();
}

// When the game starts, the role reveal arrives → go to the game board.
watch(
  () => game.role,
  (r) => {
    if (r) router.push({ name: "game" });
  }
);

onMounted(() => {
  if (isCreateMode.value && !game.sessionCode) {
    // wait for socket then create
    const tryCreate = () => {
      if (game.connected) create();
      else setTimeout(tryCreate, 300);
    };
    tryCreate();
  }
});
</script>

<template>
  <div class="max-w-2xl mx-auto space-y-6">
    <div v-if="game.errorMsg" class="bg-blood/20 border border-blood rounded-lg p-3 text-sm">
      {{ game.errorMsg }}
    </div>

    <!-- Host config (only before created) -->
    <div v-if="isCreateMode && !game.sessionCode" class="bg-dusk rounded-xl p-6 border border-white/10 space-y-4">
      <h2 class="text-lg font-semibold">Configure your game</h2>
      <label class="block">
        <span class="text-sm text-moon/70">Max players (incl. bots)</span>
        <input v-model.number="maxPlayers" type="number" min="3" max="16"
          class="mt-1 w-24 px-3 py-2 rounded-lg bg-night border border-white/10" />
      </label>

      <div>
        <div class="flex items-center justify-between mb-2">
          <span class="text-sm text-moon/70">LLM bots</span>
          <button class="text-sm px-3 py-1 rounded bg-white/10" @click="addBot">+ Add bot</button>
        </div>
        <div v-for="(b, i) in bots" :key="i" class="flex gap-2 mb-2 items-center">
          <input v-model="b.name" placeholder="Name"
            class="w-28 px-2 py-1 rounded bg-night border border-white/10" />
          <select v-model="b.provider" class="px-2 py-1 rounded bg-night border border-white/10">
            <option value="claude">Claude</option>
            <option value="openai">OpenAI</option>
          </select>
          <input v-model="b.api_key" type="password" placeholder="API key"
            class="flex-1 px-2 py-1 rounded bg-night border border-white/10" />
          <button class="text-blood px-2" @click="removeBot(i)">✕</button>
        </div>
      </div>

      <button class="w-full py-2 rounded-lg bg-shadow font-semibold" @click="create">
        Create session
      </button>
    </div>

    <!-- Waiting room -->
    <div v-if="game.sessionCode" class="bg-dusk rounded-xl p-6 border border-white/10 space-y-4">
      <div class="text-center">
        <p class="text-sm text-moon/60">Share this code</p>
        <p class="text-4xl font-bold tracking-[0.3em] text-shadow">{{ game.sessionCode }}</p>
      </div>

      <div>
        <h3 class="text-sm text-moon/70 mb-2">Players ({{ game.players.length }})</h3>
        <ul class="space-y-1">
          <li v-for="p in game.players" :key="p.id"
            class="flex items-center gap-2 px-3 py-2 rounded-lg bg-night">
            <span>{{ p.is_bot ? "🤖" : "🧑" }}</span>
            <span>{{ p.name }}</span>
            <span v-if="p.bot_provider" class="text-xs text-moon/40">{{ p.bot_provider }}</span>
          </li>
        </ul>
      </div>

      <button v-if="game.isHost" class="w-full py-2 rounded-lg bg-shadow font-semibold disabled:opacity-50"
        :disabled="game.players.length < 3" @click="start">
        Start game ({{ game.players.length }}/3 min)
      </button>
      <p v-else class="text-center text-moon/50 text-sm">Waiting for the host to start…</p>
    </div>
  </div>
</template>
