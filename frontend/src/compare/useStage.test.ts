import { expect, test } from "vitest";
import { settledWidth } from "./useStage";

test("a scrollbar that goes doesn't widen the field again", () => {
  expect(settledWidth(1270, { width: 1280 })).toBe(1270);
  expect(settledWidth(1280, { width: 1270 })).toBe(1270);
});

test("any other change of width counts, and so does the first width in a window", () => {
  expect(settledWidth(1600, { width: 1270 })).toBe(1600);
  expect(settledWidth(900, { width: 1270 })).toBe(900);
  expect(settledWidth(1280, null)).toBe(1280);
});
