<script setup lang="ts">
import { RouterView } from "vue-router";
</script>

<template>
  <div class="min-h-screen">
    <header class="border-b border-white/10 px-6 py-3 flex items-center gap-3">
      <span class="text-2xl">🌙</span>
      <h1 class="text-xl font-semibold tracking-wide">Moonfall</h1>
      <span class="text-xs text-moon/50 ml-2">a social deduction game</span>
    </header>
    <main class="p-6 max-w-5xl mx-auto">
      <RouterView />
    </main>
  </div>
</template>
