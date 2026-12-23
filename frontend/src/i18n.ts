// Small translation table for the main navigation and header.
// English and Spanish are included. Missing keys fall back to English.
export type Lang = "en" | "es";

const DICT: Record<Lang, Record<string, string>> = {
  en: {
    "tab.overview": "Overview",
    "tab.workspace": "Workspace",
    "tab.chat": "Chat",
    "tab.board": "Task board",
    "tab.team": "Team",
    "tab.runs": "Runs",
    "tab.compare": "Compare",
    "tab.usage": "Usage",
    "tab.tools": "Tools",
    "tab.automation": "Automation",
    "tab.settings": "Settings",
    "tab.help": "Help",
    "action.stopAll": "Stop all",
    "action.light": "Light mode",
    "action.dark": "Dark mode",
    "action.signOut": "Sign out",
    "action.notifications": "Notifications",
    "action.markAllRead": "Mark all read",
    "action.noNotifications": "No new notifications",
    "help.title": "Help",
  },
  es: {
    "tab.overview": "Resumen",
    "tab.workspace": "Espacio de trabajo",
    "tab.chat": "Chat",
    "tab.board": "Tareas",
    "tab.team": "Equipo",
    "tab.runs": "Ejecuciones",
    "tab.compare": "Comparar",
    "tab.usage": "Uso",
    "tab.tools": "Herramientas",
    "tab.automation": "Automatización",
    "tab.settings": "Ajustes",
    "tab.help": "Ayuda",
    "action.stopAll": "Detener todo",
    "action.light": "Modo claro",
    "action.dark": "Modo oscuro",
    "action.signOut": "Cerrar sesión",
    "action.notifications": "Notificaciones",
    "action.markAllRead": "Marcar todo como leído",
    "action.noNotifications": "No hay notificaciones nuevas",
    "help.title": "Ayuda",
  },
};

export const LANGUAGES: { id: Lang; label: string }[] = [
  { id: "en", label: "English" },
  { id: "es", label: "Español" },
];

export function t(lang: string | undefined, key: string, fallback?: string): string {
  const table = DICT[(lang === "es" ? "es" : "en") as Lang];
  return table[key] || DICT.en[key] || fallback || key;
}
