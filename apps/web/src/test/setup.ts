import "@testing-library/jest-dom/vitest";

if (typeof globalThis.DOMMatrix === "undefined") {
  class DOMMatrixStub {
    a = 1;
    b = 0;
    c = 0;
    d = 1;
    e = 0;
    f = 0;
  }
  Object.defineProperty(globalThis, "DOMMatrix", {
    value: DOMMatrixStub,
    configurable: true,
    writable: true,
  });
}
