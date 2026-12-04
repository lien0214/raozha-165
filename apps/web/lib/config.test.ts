import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { parseConfig } from "./config.server";

test("reads the api port from the example file", () => {
  expect(parseConfig(readFileSync("../../config-example.yaml", "utf8"))).toEqual({ apiPort: 8000, apiUrl: "" });
});
test("comments, quotes and custom values", () => {
  expect(parseConfig('ports: # x\n  api: 9000 # y\nweb:\n  api_url: "https://a.example/"\n')).toEqual({
    apiPort: 9000,
    apiUrl: "https://a.example",
  });
});
test("bad port is rejected", () => {
  expect(() => parseConfig("ports:\n  api: abc\n")).toThrow();
});
