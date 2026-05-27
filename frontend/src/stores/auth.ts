import { defineStore } from "pinia";
import { ref } from "vue";
import { API_URL } from "../config";

export const useAuthStore = defineStore("auth", () => {
  const token = ref<string | null>(localStorage.getItem("moonfall_token"));
  const username = ref<string | null>(localStorage.getItem("moonfall_user"));

  function persist(tok: string, user: string) {
    token.value = tok;
    username.value = user;
    localStorage.setItem("moonfall_token", tok);
    localStorage.setItem("moonfall_user", user);
  }

  async function register(u: string, email: string, password: string) {
    const res = await fetch(`${API_URL}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: u, email, password }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Register failed");
    persist((await res.json()).access_token, u);
  }

  async function login(u: string, password: string) {
    const res = await fetch(`${API_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: u, password }),
    });
    if (!res.ok) throw new Error((await res.json()).detail || "Login failed");
    persist((await res.json()).access_token, u);
  }

  function logout() {
    token.value = null;
    username.value = null;
    localStorage.removeItem("moonfall_token");
    localStorage.removeItem("moonfall_user");
  }

  return { token, username, register, login, logout };
});
