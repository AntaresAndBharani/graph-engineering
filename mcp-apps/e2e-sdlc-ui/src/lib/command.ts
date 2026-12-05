import type { LauncherConfig } from "../types";

export const MAX_PROMPT_TEXT_LENGTH = 1500;
export const MAX_PROMPT_FILE_LENGTH = 512;

/**
 * Normalize LauncherConfig according to /e2e-sdlc CLI semantics:
 * when mode === "no_optionals", boost and council are cleared.
 */
export function normalizeLauncherConfig(config: LauncherConfig): LauncherConfig {
  const mode = config.mode === "no_optionals" ? "no_optionals" : "full";
  const isNoOptionals = mode === "no_optionals";
  return {
    mode,
    swarm: Boolean(config.swarm),
    council: isNoOptionals ? false : Boolean(config.council),
    boost: isNoOptionals ? false : Boolean(config.boost),
    auto_approve: Boolean(config.auto_approve),
    no_visuals: Boolean(config.no_visuals),
    watch_ci: Boolean(config.watch_ci),
    prompt_mode: config.prompt_mode === "file" ? "file" : "inline",
    prompt_text: (config.prompt_text ?? "").replace(/\x00/g, ""),
    prompt_file: (config.prompt_file ?? "").replace(/\x00/g, ""),
  };
}

/**
 * Format an inline prompt string safely for double-quoted CLI argument usage.
 * Collapses CR/LF to spaces, strips surrounding whitespace, and escapes \, ", and `.
 */
export function formatInlinePrompt(promptText: string): string {
  const collapsed = promptText.replace(/\r\n|\r|\n/g, " ").trim();
  if (!collapsed) {
    return "";
  }
  const escaped = collapsed
    .replace(/\\/g, "\\\\")
    .replace(/"/g, '\\"')
    .replace(/`/g, "\\`");
  return `"${escaped}"`;
}

/**
 * Format a prompt file path argument: quotes paths containing whitespace or quotes,
 * leaves simple paths unquoted to match golden command vectors byte-for-byte.
 */
export function formatFilePrompt(promptFile: string): string {
  const trimmed = promptFile.trim();
  if (!trimmed) {
    return "";
  }
  if (/[\s"]/.test(trimmed)) {
    return `"${trimmed.replace(/"/g, '\\"')}"`;
  }
  return trimmed;
}

/**
 * Build the canonical /e2e-sdlc command string matching sdlc_mcp/command_builder.py.
 */
export function buildE2eSdlcCommand(config: LauncherConfig): string {
  const norm = normalizeLauncherConfig(config);
  const parts: string[] = [
    "/e2e-sdlc",
    norm.mode === "no_optionals" ? "--no-optionals" : "--full",
  ];

  if (norm.swarm) parts.push("--swarm");
  if (norm.council) parts.push("--council");
  if (norm.boost) parts.push("--boost");
  if (norm.auto_approve) parts.push("--auto-approve");
  if (norm.no_visuals) parts.push("--no-visuals");
  if (norm.watch_ci) parts.push("--watch-ci");

  const promptArg =
    norm.prompt_mode === "file"
      ? formatFilePrompt(norm.prompt_file)
      : formatInlinePrompt(norm.prompt_text);

  if (promptArg) {
    parts.push("--prompt", promptArg);
  }

  return parts.join(" ");
}

/**
 * Compute non-blocking informational warnings for flag/prompt combinations.
 */
export function getLauncherWarnings(config: LauncherConfig): string[] {
  const norm = normalizeLauncherConfig(config);
  const warnings: string[] = [];

  if (norm.auto_approve && norm.no_visuals) {
    warnings.push(
      "--auto-approve has no effect when --no-visuals skips Phase 5.5.",
    );
  }

  const promptValue =
    norm.prompt_mode === "file" ? norm.prompt_file.trim() : norm.prompt_text.trim();
  if (!promptValue) {
    warnings.push(
      "--prompt is empty (recommended to describe feature or point to a prompt file).",
    );
  }

  if (norm.prompt_mode === "file" && hasControlChars(norm.prompt_file)) {
    warnings.push("Prompt file path contains invalid control characters.");
  }

  return warnings;
}

export function hasControlChars(value: string): boolean {
  return /[\x00-\x1f]/.test(value);
}

export function isExternalOrTraversalPath(promptFile: string): boolean {
  const pf = promptFile.trim();
  if (!pf) return false;
  const isAbs = /^[A-Za-z]:[\\/]/.test(pf) || pf.startsWith("/") || pf.startsWith("\\\\");
  const hasTraversal = pf === ".." || pf.startsWith("../") || pf.startsWith("..\\") || pf.includes("/../") || pf.includes("\\..\\");
  return isAbs || hasTraversal;
}
