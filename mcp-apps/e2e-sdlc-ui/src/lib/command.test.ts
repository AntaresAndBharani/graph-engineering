import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import type { LauncherConfig } from "../types";
import {
  buildE2eSdlcCommand,
  getLauncherWarnings,
  hasControlChars,
  isExternalOrTraversalPath,
  normalizeLauncherConfig,
} from "./command";

interface CommandVector {
  name: string;
  config: LauncherConfig;
  expected_normalized: LauncherConfig;
  expected_command: string;
}

interface CommandVectorsFile {
  version: string;
  description: string;
  vectors: CommandVector[];
}

function loadGoldenVectors(): CommandVectorsFile {
  const vectorsPath = path.resolve(
    __dirname,
    "..",
    "..",
    "..",
    "..",
    "specs",
    "001-e2e-sdlc-mcp-app",
    "contracts",
    "command-vectors.json",
  );
  const raw = fs.readFileSync(vectorsPath, "utf-8");
  return JSON.parse(raw) as CommandVectorsFile;
}

describe("command.ts golden vectors & normalization", () => {
  const fixture = loadGoldenVectors();

  it("loads all 5 canonical command vectors", () => {
    expect(fixture.vectors).toHaveLength(5);
  });

  it.each(fixture.vectors)(
    "matches golden vector '$name' byte-for-byte",
    (vector) => {
      const normalized = normalizeLauncherConfig(vector.config);
      expect(normalized).toEqual(vector.expected_normalized);

      const command = buildE2eSdlcCommand(vector.config);
      expect(command).toBe(vector.expected_command);
    },
  );

  it("emits redundancy warning when --auto-approve and --no-visuals are combined", () => {
    const warnings = getLauncherWarnings({
      mode: "full",
      swarm: false,
      council: false,
      boost: false,
      auto_approve: true,
      no_visuals: true,
      watch_ci: false,
      prompt_mode: "inline",
      prompt_text: "Demo",
      prompt_file: "",
    });
    expect(warnings).toContain(
      "--auto-approve has no effect when --no-visuals skips Phase 5.5.",
    );
  });

  it("detects control characters and external/traversal prompt file paths", () => {
    expect(hasControlChars("docs/spec.md\n")).toBe(true);
    expect(hasControlChars("docs/spec.md")).toBe(false);
    expect(isExternalOrTraversalPath("../secret.md")).toBe(true);
    expect(isExternalOrTraversalPath("/etc/passwd")).toBe(true);
    expect(isExternalOrTraversalPath("C:\\Windows\\win.ini")).toBe(true);
    expect(isExternalOrTraversalPath("specs/001/spec.md")).toBe(false);
  });
});
