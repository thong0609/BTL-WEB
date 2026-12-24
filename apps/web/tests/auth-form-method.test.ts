import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

// A SOURCE-TEXT test (weak by design): it reads the .tsx files, it does not render them. It guards the
// two facts FE-5 relies on: every <form> under components/auth declares method="post" (a new form added
// later is picked up by the glob and must do the same), and no password-related input has a name=.
// It scans ONLY src/components/auth: the header search form (shop/search-box.tsx) is deliberately GET.
// The real check is the browser spec (tests/browser/auth-forms.spec.ts, A4).

const DIR = fileURLToPath(new URL("../src/components/auth/", import.meta.url));
const FILES = readdirSync(DIR, { recursive: true })
  .map(String)
  .filter((file) => file.endsWith(".tsx"))
  .sort();
const read = (file: string) => readFileSync(join(DIR, file), "utf8");

// Inputs that may carry a name= (none of them secret). address-book.tsx holds address fields, never a
// password; with method="post" an early submit sends them in a body, not in the URL.
const NAME_ALLOWED = new Set(["address-book.tsx"]);
const SECRET_NAME = /pass|pwd|token|secret|card|cvv|otp/i;

/** Every opening <tag ...>. `=>`, `?:` and `>` inside {...} attribute values do not end the tag. */
function openingTags(source: string, tag: string): string[] {
  const tags: string[] = [];
  const start = new RegExp(`<${tag}(?=[\\s>/])`, "g");
  for (let m = start.exec(source); m !== null; m = start.exec(source)) {
    let depth = 0;
    let quote: string | null = null;
    let i = m.index + 1;
    for (; i < source.length; i += 1) {
      const c = source[i];
      if (quote !== null) {
        if (c === quote) quote = null;
      } else if (c === '"' || c === "'") quote = c;
      else if (c === "{") depth += 1;
      else if (c === "}") depth -= 1;
      else if (c === ">" && depth === 0) break;
    }
    tags.push(source.slice(m.index, i + 1));
  }
  return tags;
}

test("the scan finds the auth files and at least the six known forms", () => {
  assert.ok(FILES.length >= 10, `files found: ${FILES.join(", ")}`);
  const total = FILES.reduce((sum, file) => sum + openingTags(read(file), "form").length, 0);
  assert.ok(total >= 6, `forms found: ${total}`);
});

test("every <form> in components/auth has method=\"post\"", () => {
  for (const file of FILES) {
    for (const tag of openingTags(read(file), "form")) {
      assert.match(tag, /\smethod\s*=\s*"post"/i, `${file}: ${tag}`);
    }
  }
});

test("the forms keep onSubmit and noValidate", () => {
  for (const file of FILES) {
    for (const tag of openingTags(read(file), "form")) {
      assert.match(tag, /\sonSubmit=\{/, file);
      assert.match(tag, /\snoValidate(\s|>|\/)/, file);
    }
  }
});

test("no <input> or <TextField> has a name=, except the allow-listed address fields", () => {
  for (const file of FILES) {
    if (NAME_ALLOWED.has(file)) continue;
    for (const tag of ["input", "TextField", "select", "textarea"]) {
      for (const found of openingTags(read(file), tag)) {
        assert.doesNotMatch(found, /\sname\s*=/i, `${file}: ${found}`);
      }
    }
  }
});

test("the allow-listed file never names a secret field nor holds a password input", () => {
  for (const file of NAME_ALLOWED) {
    for (const found of openingTags(read(file), "input")) {
      assert.doesNotMatch(found, /type\s*=\s*"password"/i, `${file}: ${found}`);
      for (const name of found.matchAll(/\sname\s*=\s*"([^"]*)"/gi)) {
        assert.doesNotMatch(name[1], SECRET_NAME, `${file}: ${found}`);
      }
    }
  }
});
