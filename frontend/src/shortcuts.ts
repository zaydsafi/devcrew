// Keyboard shortcut map. The App component listens for these keys and the Help page lists them.
export type Shortcut = { keys: string; action: string };

export const SHORTCUTS: Shortcut[] = [
  { keys: "Alt+1 … Alt+9", action: "Switch to the first nine tabs (Workspace, Task board, Team, Runs, Compare, Usage, Tools, Automation, Settings) — Alt+1 is Workspace, Alt+9 is Settings" },
  { keys: "Ctrl+K", action: "Open the command palette to jump to a tab or project" },
  { keys: "?", action: "Open Help" },
  { keys: "Ctrl+Shift+L", action: "Toggle dark and light mode" },
  { keys: "Esc", action: "Close the notification list or the command palette" },
];

export function isTypingTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  if (!element || !element.tagName) return false;
  const tag = element.tagName.toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || element.isContentEditable;
}
