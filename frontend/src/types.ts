export interface Player {
  id: string;
  name: string;
  is_bot: boolean;
  is_alive: boolean;
  bot_provider: string | null;
}

export interface ChatMessage {
  player_name: string;
  text: string;
  is_system?: boolean;
}

export interface BotConfig {
  name: string;
  provider: "claude" | "openai";
  api_key: string;
  model?: string;
}

export type PhaseName = "lobby" | "night" | "day" | "vote" | "game_over";

export interface RoleReveal {
  your_role: string;
  role_key: string;
  blurb: string;
  team: string;
  shadow_allies: string[];
}
