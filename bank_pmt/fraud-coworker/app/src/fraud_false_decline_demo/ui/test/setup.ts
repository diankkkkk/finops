import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// findBy/waitFor default to 1s, which a loaded machine misses (5s missed at load 28); testTimeout (20s) still bounds each test.
configure({ asyncUtilTimeout: 10000 });

afterEach(() => {
  cleanup();
});
