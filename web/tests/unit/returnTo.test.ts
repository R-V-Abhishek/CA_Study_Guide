import { describe, expect, test } from "vitest";
import { loginHref, safeReturnTo } from "../../src/shell/returnTo";

describe("safeReturnTo", () => {
  test("keeps local paths with query and hash", () => {
    expect(safeReturnTo("/settings")).toBe("/settings");
    expect(safeReturnTo("/library/12?tab=text#q3")).toBe("/library/12?tab=text#q3");
  });

  test.each([
    null,
    "",
    "settings",
    "//evil.example",
    "/\\evil.example",
    "https://evil.example/",
    "/%2Fevil.example",
    "/%252F%252Fevil",
    "/api/me",
    "/api",
    "/sign-in?return_to=%2F",
    "/a\nb",
  ])("falls back to / for %j", (raw) => {
    expect(safeReturnTo(raw)).toBe("/");
  });

  test("encodes the destination into the login link", () => {
    expect(loginHref("/settings?x=1")).toBe("/api/auth/login?return_to=%2Fsettings%3Fx%3D1");
  });
});
