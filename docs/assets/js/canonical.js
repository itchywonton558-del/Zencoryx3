/* Canonical JSON identical to pipeline/core/canonical.py.
   Rules: keys sorted, separators "," and ":", no whitespace, integral floats as integers
   (JSON.parse cannot distinguish 2 from 2.0, so both sides print 2).
   tests/test_canonical_js.py runs node against this file to prove the two encoders agree. */
(function (root) {
  "use strict";

  function canonical(value) {
    if (value === null) return "null";
    const t = typeof value;
    if (t === "number") {
      if (!isFinite(value)) throw new Error("non-finite number in payload");
      return Number.isInteger(value) ? String(value) : String(value);
    }
    if (t === "boolean") return value ? "true" : "false";
    if (t === "string") return JSON.stringify(value);
    if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
    if (t === "object") {
      const keys = Object.keys(value).sort();
      return "{" + keys.map((k) => JSON.stringify(String(k)) + ":" + canonical(value[k])).join(",") + "}";
    }
    throw new Error("unsupported type: " + t);
  }

  async function sha256Hex(str) {
    const subtle = (root.crypto || {}).subtle;
    if (!subtle) throw new Error("crypto.subtle unavailable (serve over https)");
    const buf = new TextEncoder().encode(str);
    const digest = await subtle.digest("SHA-256", buf);
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }

  const api = { canonical, sha256Hex };
  root.ZCanonical = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
