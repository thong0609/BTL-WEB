import assert from "node:assert/strict";
import { test } from "node:test";
import { POLICIES, POLICY_SLUGS, POLICY_VERSION, isPolicySlug } from "../src/i18n/messages/policies";

test("every policy exists in both languages with the same sections", () => {
  for (const slug of POLICY_SLUGS) {
    const vi = POLICIES.vi[slug];
    const en = POLICIES.en[slug];
    assert.ok(vi.title && en.title && vi.title !== en.title, slug);
    assert.equal(vi.sections.length, en.sections.length, slug);
    vi.sections.forEach((section, i) => {
      assert.equal(section.body.length, en.sections[i].body.length, `${slug} section ${i}`);
      assert.ok(section.body.every((p) => p.length > 20));
    });
  }
});

test("the version is a date Identity accepts, and only known slugs are policies", () => {
  assert.match(POLICY_VERSION, /^20[0-9]{2}-[01][0-9]-[0-3][0-9]$/);
  assert.ok(!Number.isNaN(Date.parse(POLICY_VERSION)));
  assert.equal(isPolicySlug("privacy"), true);
  assert.equal(isPolicySlug("constructor"), false);
  assert.equal(isPolicySlug("../etc"), false);
});
