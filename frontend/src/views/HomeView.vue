<script setup lang="ts">
import { ref, computed } from "vue";
import { useRouter } from "vue-router";
import { useAuthStore } from "../stores/auth";
import { useGameStore } from "../stores/game";

const auth = useAuthStore();
const game = useGameStore();
const router = useRouter();

const mode = ref<"login" | "register">("login");
const username = ref("");
const email = ref("");
const password = ref("");
const joinCode = ref("");
const error = ref("");
const busy = ref(false);

const loggedIn = computed(() => !!auth.token);

async function submitAuth() {
  error.value = "";
  busy.value = true;
  try {
    if (mode.value === "register") {
      await auth.register(username.value, email.value, password.value);
    } else {
      await auth.login(username.value, password.value);
    }
    game.bind(auth.token!);
  } catch (e: any) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}

function goCreate() {
  if (!game.connected) game.bind(auth.token!);
  router.push({ name: "lobby", query: { create: "1" } });
}

function goJoin() {
  if (!joinCode.value) return;
  if (!game.connected) game.bind(auth.token!);
  const tryJoin = () => game.joinSession(joinCode.value.trim().toUpperCase());
  if (game.connected) tryJoin();
  else setTimeout(tryJoin, 400);
  router.push({ name: "lobby" });
}

function logout() {
  auth.logout();
  game.reset();
}
</script>

<template>
  <div class="max-w-md mx-auto mt-10">
    <!-- Auth -->
    <div v-if="!loggedIn" class="bg-dusk rounded-xl p-6 border border-white/10">
      <div class="flex gap-2 mb-5">
        <button
          class="flex-1 py-2 rounded-lg"
          :class="mode === 'login' ? 'bg-shadow' : 'bg-white/5'"
          @click="mode = 'login'"
        >Log in</button>
        <button
          class="flex-1 py-2 rounded-lg"
          :class="mode === 'register' ? 'bg-shadow' : 'bg-white/5'"
          @click="mode = 'register'"
        >Register</button>
      </div>

      <form @submit.prevent="submitAuth" class="space-y-3">
        <input v-model="username" placeholder="Username" class="w-full px-3 py-2 rounded-lg bg-night border border-white/10" />
        <input v-if="mode === 'register'" v-model="email" type="email" placeholder="Email" class="w-full px-3 py-2 rounded-lg bg-night border border-white/10" />
        <input v-model="password" type="password" placeholder="Password" class="w-full px-3 py-2 rounded-lg bg-night border border-white/10" />
        <button :disabled="busy" class="w-full py-2 rounded-lg bg-shadow font-semibold disabled:opacity-50">
          {{ busy ? "..." : mode === "login" ? "Log in" : "Create account" }}
        </button>
      </form>
      <p v-if="error" class="text-blood text-sm mt-3">{{ error }}</p>
    </div>

    <!-- Create / Join -->
    <div v-else class="space-y-6">
      <div class="flex items-center justify-between">
        <p class="text-moon/70">Signed in as <b>{{ auth.username }}</b></p>
        <button class="text-sm text-moon/50 hover:text-moon" @click="logout">Log out</button>
      </div>

      <div class="bg-dusk rounded-xl p-6 border border-white/10">
        <h2 class="font-semibold mb-3">Host a new game</h2>
        <button class="w-full py-2 rounded-lg bg-shadow font-semibold" @click="goCreate">
          Create session
        </button>
      </div>

      <div class="bg-dusk rounded-xl p-6 border border-white/10">
        <h2 class="font-semibold mb-3">Join with a code</h2>
        <div class="flex gap-2">
          <input
            v-model="joinCode"
            placeholder="ABC123"
            class="flex-1 px-3 py-2 rounded-lg bg-night border border-white/10 uppercase tracking-widest"
          />
          <button class="px-5 py-2 rounded-lg bg-white/10" @click="goJoin">Join</button>
        </div>
      </div>
    </div>
  </div>
</template>
