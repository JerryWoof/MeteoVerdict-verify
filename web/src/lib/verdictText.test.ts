import { describe, expect, it } from "vitest";
import { TEXT, defaultLang, signed, span } from "./verdictText";

describe("verdict text", () => {
  it("picks Czech for Czech and Slovak browsers", () => {
    expect([defaultLang("cs-CZ"), defaultLang("sk"), defaultLang("en-GB"), defaultLang("csb")]).toEqual(["cs", "cs", "en", "en"]);
  });

  it("formats differences with their sign", () => {
    expect([signed(0.125), signed(-0.5), signed(-0.001)]).toEqual(["+0.13", "−0.50", "0.00"]);
    expect(span([-0.2, 0.1])).toBe("−0.20 … +0.10");
    expect(span(null)).toBe("—");
  });

  it("claims that something works only in the R7 label and its explanation", () => {
    for (const [lang, word] of [["cs", /funguje/i], ["en", /works/i]] as const) {
      const t = TEXT[lang];
      for (const [key, label] of Object.entries(t.label)) expect(word.test(label)).toBe(key === "works");
      expect(word.test(t.title + t.hypothesis.blend + t.hypothesis.public)).toBe(false);
    }
  });
});
