import { describe, expect, it } from "vitest";

declare global {
  interface ImportMeta {
    glob<T>(pattern: string, options: { query: string; import: string; eager: true }): Record<string, T>;
  }
}

const sources = Object.entries(import.meta.glob<string>("./*.tsx", { query: "?raw", import: "default", eager: true }));

describe("legibility on the Deck", () => {
  it("reads every panel file", () => {
    expect(sources.length).toBeGreaterThan(10);
  });
  it("uses no text smaller than 12 px", () => {
    for (const [file, text] of sources) {
      for (const m of text.matchAll(/fontSize: (\d+)/g)) {
        expect(Number(m[1]), file).toBeGreaterThanOrEqual(12);
      }
    }
  });
  it("makes buttons at least 40 px tall", () => {
    for (const [file, text] of sources) {
      for (const m of text.matchAll(/minHeight: (\d+)/g)) {
        expect(Number(m[1]), file).toBeGreaterThanOrEqual(40);
      }
    }
  });
});
