import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ApiError } from "../src/lib/api-client";
import { addAddress, addressErrors, addressOf, deleteAddress, listAddresses, normalizeAddress, parseAddress, recipientOf, serverAddressErrors, updateAddress } from "../src/lib/addresses";
import { bareName, filterWards, findPlace, fullAddress, loadDivisions, parseDivisions } from "../src/lib/divisions";
import type { OrderRequester } from "../src/lib/orders";

const raw = JSON.parse(readFileSync(new URL("../public/data/vn-divisions.json", import.meta.url), "utf8"));
const units = parseDivisions(raw);

test("the unit list has the 34 provinces and 3,321 wards since 1 July 2025", () => {
  assert.equal(units.provinces.length, 34);
  assert.equal(units.provinces.reduce((n, p) => n + p.wards.length, 0), 3321);
  const hcm = units.byCode.get("79");
  assert.equal(hcm?.name, "Thành phố Hồ Chí Minh");
  // Ordered by the name without "Phường"/"Xã": "An…" comes before "Bến Thành".
  const names = hcm!.wards.map((w) => bareName(w.name));
  assert.deepEqual(names, [...names].sort((a, b) => a.localeCompare(b, "vi")));
  assert.equal(bareName("Đặc khu Côn Đảo"), "Côn Đảo");
});

test("bad unit data is refused", () => {
  for (const bad of [null, {}, { provinces: [] }, { provinces: [{ code: "7", name: "X", wards: [] }] }, { provinces: [{ code: "79", name: "X", wards: [["123", "Y"]] }] }]) {
    assert.throws(() => parseDivisions(bad), /INVALID_DIVISIONS/);
  }
});

test("wards are found by typing without accents", () => {
  const hcm = units.byCode.get("79")!.wards;
  assert.deepEqual(filterWards(hcm, "ben thanh").map((w) => w.code), ["26743"]);
  assert.deepEqual(filterWards(hcm, "  BẾN   thành "), filterWards(hcm, "ben thanh"));
  assert.equal(filterWards(hcm, "").length, hcm.length);
  assert.deepEqual(filterWards(hcm, "khong co phuong nay"), []);
});

test("a ward belongs to one province; the full address reads street, ward, province", () => {
  const place = findPlace(units, "79", "26743");
  assert.ok(place);
  assert.equal(fullAddress("12 Nguyễn Trãi", place), "12 Nguyễn Trãi, Phường Bến Thành, Thành phố Hồ Chí Minh");
  assert.equal(findPlace(units, "01", "26743"), null);
  assert.equal(findPlace(units, "99", "26743"), null);
});

test("the list is fetched once, and again after a failed load", async () => {
  let calls = 0;
  const failing = (async () => { calls++; return new Response("", { status: 503 }); }) as typeof fetch;
  await assert.rejects(loadDivisions(failing), /DIVISIONS_UNAVAILABLE/);
  const working = (async () => { calls++; return new Response(JSON.stringify(raw)); }) as typeof fetch;
  const first = await loadDivisions(working);
  assert.equal(await loadDivisions(working), first);
  assert.equal(calls, 2);
});

const saved = { id: "20000000-0000-4000-8000-000000000001", label: "Nhà", recipientName: "Tô Huy", phone: "0900000001", provinceCode: "79", provinceName: "Thành phố Hồ Chí Minh", wardCode: "26743", wardName: "Phường Bến Thành", streetAddress: "12 Nguyễn Trãi", fullAddress: "12 Nguyễn Trãi, Phường Bến Thành, Thành phố Hồ Chí Minh", isDefault: true, current: true, createdAt: "2026-12-15T02:00:00Z", updatedAt: "2026-12-15T02:00:00Z" };

test("an address from Identity is checked, and gives the order recipient", () => {
  const address = parseAddress(saved);
  assert.deepEqual(recipientOf(address), { name: "Tô Huy", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi" });
  assert.deepEqual(addressOf(recipientOf(address), "Nhà"), { label: "Nhà", recipientName: "Tô Huy", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi" });
  // A ward that left the list: no names, current false.
  assert.equal(parseAddress({ ...saved, provinceName: null, wardName: null, fullAddress: null, current: false }).current, false);
  for (const bad of [{ ...saved, id: "x" }, { ...saved, current: "yes" }, { ...saved, label: 3 }]) assert.throws(() => parseAddress(bad));
});

test("an address is normalized and checked like an order recipient, plus its label", () => {
  const typed = { label: "  ", recipientName: " Tô Huy ", phone: "090 000-0001", provinceCode: "79", wardCode: "26743", streetAddress: " 12 Nguyễn Trãi ", isDefault: true };
  assert.deepEqual(normalizeAddress(typed), { label: null, recipientName: "Tô Huy", phone: "0900000001", provinceCode: "79", wardCode: "26743", streetAddress: "12 Nguyễn Trãi", isDefault: true });
  assert.deepEqual(addressErrors(normalizeAddress(typed)), {});
  const isWard = (p: string, w: string) => findPlace(units, p, w) !== null;
  assert.deepEqual(Object.keys(addressErrors({ ...normalizeAddress(typed), provinceCode: "01" }, isWard)), ["wardCode"]);
  assert.deepEqual(Object.keys(addressErrors({ label: "x".repeat(41), recipientName: "", phone: "1", provinceCode: "", wardCode: "", streetAddress: "" })).sort(), ["label", "phone", "provinceCode", "recipientName", "streetAddress"]);
});

test("Identity's validation errors mark the address fields", () => {
  const error = new ApiError("bad", "VALIDATION_ERROR", 400, "req", { fields: [{ field: "body.phone", type: "value_error" }, { field: "body", type: "value_error" }, { field: "query.x", type: "x" }] });
  assert.deepEqual(serverAddressErrors(error), { phone: true, wardCode: true });
  assert.deepEqual(serverAddressErrors(new ApiError("full", "ADDRESS_LIMIT_REACHED", 409)), {});
});

test("address calls use the user's session and refuse an id that is not a UUID", async () => {
  const calls: { path: string; init?: RequestInit }[] = [];
  const send = (async (path: string, init?: RequestInit) => { calls.push({ path, init }); return path.endsWith("/addresses") && !init?.method ? { items: [saved], limit: 10 } : init?.method === "DELETE" ? null : saved; }) as OrderRequester;
  assert.equal((await listAddresses(send)).length, 1);
  await addAddress(send, addressOf(recipientOf(parseAddress(saved))));
  await updateAddress(send, saved.id, { isDefault: true });
  await deleteAddress(send, saved.id);
  assert.deepEqual(calls.map((c) => `${c.init?.method ?? "GET"} ${c.path}`), ["GET /users/me/addresses", "POST /users/me/addresses", `PATCH /users/me/addresses/${saved.id}`, `DELETE /users/me/addresses/${saved.id}`]);
  assert.equal(calls[2].init?.body, JSON.stringify({ isDefault: true }));
  await assert.rejects(updateAddress(send, "../users", { isDefault: true }), /Invalid address/);
  await assert.rejects(deleteAddress(send, "1"), /Invalid address/);
});
