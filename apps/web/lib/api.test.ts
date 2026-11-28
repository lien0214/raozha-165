import { describe, expect, it } from "vitest";
import { hhmmss, money } from "./api";

describe("格式", () => {
  it("金額加千分位", () => {
    expect(money(800000)).toBe("NT$ 800,000");
    expect(money(1234.6)).toBe("NT$ 1,235");
  });
  it("時間 hh:mm:ss（本地時區）", () => {
    const t = new Date(2026, 10, 28, 9, 5, 7).getTime() / 1000;
    expect(hhmmss(t)).toBe("09:05:07");
  });
});
