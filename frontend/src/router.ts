import { createRouter, createWebHistory } from "vue-router";
import { useAuthStore } from "./stores/auth";
import HomeView from "./views/HomeView.vue";
import LobbyView from "./views/LobbyView.vue";
import GameView from "./views/GameView.vue";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "home", component: HomeView },
    { path: "/lobby", name: "lobby", component: LobbyView, meta: { auth: true } },
    { path: "/game", name: "game", component: GameView, meta: { auth: true } },
  ],
});

router.beforeEach((to) => {
  const auth = useAuthStore();
  if (to.meta.auth && !auth.token) return { name: "home" };
});

export default router;
