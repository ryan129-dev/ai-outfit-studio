/** Run the real client against an in-memory DOM and a local API double. */
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import test from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import vm from "node:vm";

const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
const html = read("index.html");
const script = new vm.Script(read("studio.js"), { filename: "studio.js" });

const catalog = {
  items: ["连衣裙", "羊毛衫"].map((name, i) => ({
    id: "look" + i, name, group: "日常", kind: "garment", tones: [], samples: [],
    src: "/api/catalog/image/look" + i, text: "服装描述",
  })),
  people: ["模特甲", "模特乙", "文字人物"].map((name, i) => ({
    id: "person" + i, name, src: "/api/catalog/image/person" + i, textOnly: i === 2,
  })),
  styles: ["自然手机感", "自然随拍"],
};

// Only expose buttons actually rendered in the current page or modal.
function buttons(markup) {
  return Array.from(markup.matchAll(/<button\b[^>]*\bdata-do=["']([^"']+)["'][^>]*>/gi),
    ([tag, action]) => ({
      dataset: { do: action }, disabled: /\sdisabled\b/i.test(tag),
      setAttribute() {}, removeAttribute() {},
      closest() { return this; },
    }));
}

function makeDOM() {
  const header = buttons(html);
  const stage = {};
  const panel = {
    open: false, addEventListener() {},
    showModal() { this.open = true; },
    close() { this.open = false; },
  };
  const message = { hidden: true };
  const error = {};
  const fields = {};
  const elements = {
    "#yi-stage": stage, "#panel": panel, "#yi-msg": message, "#dialog-error": error,
    "#account-label": {}, ".acc": { classList: { toggle() {} } },
    '[data-do="works"]': header.find((b) => b.dataset.do === "works"),
  };
  const root = {
    querySelectorAll: () => header,
    querySelector(selector) {
      const name = selector.match(/^\[name=["'](\w+)["']\]$/)?.[1];
      if (name) return fields[name];
      return elements[selector];
    },
    addEventListener(type, handler) { this[type] = handler; },
  };
  const document = {
    getElementById: (id) => id === "yi-local" ? root : null,
    addEventListener() {},
  };
  function button(action) {
    const visible = panel.open ? buttons(panel.innerHTML) : [...header, ...buttons(stage.innerHTML)];
    return visible.find((b) => b.dataset.do === action && !b.disabled);
  }
  async function click(action) {
    const target = button(action);
    assert.ok(target, `expected a visible button for ${action}`);
    await root.click({ target });
    assert.ok(!error.textContent, error.textContent);
  }
  return { document, stage, panel, message, fields, button, click };
}

async function launch(t, { connected = true, submit, inventory = catalog } = {}) {
  const dom = makeDOM();
  const calls = [], unexpected = [];
  const timers = new Map(), prefs = new Map();
  const server = {
    account: { installed: true, connected, loginPending: false, version: "0.172.0" },
    jobs: [], photos: [],
  };
  const requests = (name) => calls.filter((c) => c.name === name).map((c) => c.body);
  const submitted = () => requests("POST /api/jobs");
  const response = (data, status = 200) => ({
    status, ok: status < 400, json: async () => structuredClone(data),
  });
  const fetch = async (url, { method = "GET", body } = {}) => {
    const name = method + " " + url;
    const payload = body ? JSON.parse(body) : null;
    calls.push({ name, body: payload });
    switch (name) {
      case "GET /api/catalog": return response(inventory);
      case "GET /api/library": return response({ items: server.photos });
      case "GET /api/jobs": return response({ items: server.jobs });
      case "GET /api/account/status": return response(server.account);
      case "POST /api/account/login":
        server.account.loginPending = true;
        return response(server.account);
      case "POST /api/account/logout":
        server.account.connected = false;
        return response(server.account);
      case "POST /api/jobs": {
        const job = { ...payload, id: payload.requestId, status: "running",
          createdAt: new Date().toISOString(), title: "试穿单 " + payload.garmentId };
        if (submit) return submit({ job, server, response });
        server.jobs.unshift(job);
        return response(job);
      }
    }
    if (method === "GET" && url.startsWith("/api/jobs/")) {
      const job = server.jobs.find((j) => url === "/api/jobs/" + j.id);
      return job ? response(job) : response({ error: "查无记录" }, 404);
    }
    unexpected.push(name);
    throw new Error("unexpected route");
  };
  t.after(() => assert.deepEqual(unexpected, []));
  const context = {
    document: dom.document, window: { scrollTo() {} }, location: { hash: "" },
    crypto: { randomUUID }, fetch, URLSearchParams,
    localStorage: { getItem: (key) => prefs.get(key), setItem: (k, v) => prefs.set(k, v) },
    setTimeout(fn) {
      const id = Symbol();
      timers.set(id, fn);
      return id;
    },
    clearTimeout(id) { timers.delete(id); },
  };
  async function tick() {
    for (const [id, fn] of [...timers]) if (timers.delete(id)) await fn();
    await settle();
  }
  script.runInNewContext(context);
  await settle();
  const initialAction = !inventory.items.length ? "upload:garment" : !inventory.people.length ? "upload:model" : "try";
  assert.ok(dom.button(initialAction), "the local catalog should load without authentication");
  assert.deepEqual(calls.filter((c) => c.name.startsWith("POST ")), []);
  return { ...dom, server, calls, requests, submitted, tick };
}

test("the standalone page loads the local JS and CSS", () => {
  assert.match(html, /<script\b[^>]*\bsrc=["']\/studio\.js["']/i);
  assert.match(html, /<link\b[^>]*\bhref=["']\/studio\.css["']/i);
  assert.ok(read("studio.css").trim());
  assert.doesNotMatch(html, /\b(?:src|href)=["'](?:https?:)?\/\//i);
});

test("trying on while signed out neither starts login nor submits a job", async (t) => {
  const ui = await launch(t, { connected: false });
  await ui.click("try");
  assert.ok(ui.button("login"));
  assert.deepEqual(ui.requests("POST /api/account/login"), []);
  await ui.click("login");
  assert.deepEqual(ui.requests("POST /api/account/login"), [{}]);
  assert.ok(!ui.button("login"));
  Object.assign(ui.server.account, { connected: true, loginPending: false });
  await ui.tick();
  await ui.click("logout");
  assert.deepEqual(ui.requests("POST /api/account/logout"), []);
  await ui.click("signout");
  assert.deepEqual(ui.requests("POST /api/account/logout"), [{}]);
  assert.ok(ui.button("login"));
  assert.deepEqual(ui.submitted(), []);
});

test("confirmation uses the pinned person and edited settings, cancel sends nothing", async (t) => {
  const ui = await launch(t);
  await ui.click("face:person1");
  await ui.click("wear:look1");
  await ui.click("edit");
  const params = ["慢步向前", "城市街头", "自然随拍", "大半身"];
  for (const [i, value] of params.entries()) ui.fields["p" + i] = { value };
  ui.fields.extra = { value: "  保持配饰  " };
  await ui.click("start");
  assert.ok(ui.panel.open);
  assert.match(ui.panel.innerHTML, /羊毛衫/);
  assert.match(ui.panel.innerHTML, /模特乙/);
  await ui.click("close");
  await ui.click("try");
  assert.deepEqual(ui.submitted(), []);
  await ui.click("confirm");
  assert.equal(ui.submitted().length, 1);
  const { requestId, ...body } = ui.submitted()[0];
  assert.match(requestId, /^[a-f\d-]{36}$/i);
  assert.deepEqual(body, {
    garmentId: "look1", personId: "person1", mode: "photo", params, extra: "保持配饰",
  });
});

test("original-photo replacement requires a person with a reference image", async (t) => {
  const ui = await launch(t);
  await ui.click("edit");
  assert.ok(ui.button("mode:replace"));
  await ui.click("desk");
  await ui.click("face:person2");
  await ui.click("edit");
  assert.ok(ui.button("mode:photo"));
  assert.ok(!ui.button("mode:replace"));
  assert.deepEqual(ui.submitted(), []);
});

test("double confirmation submits once and polling surfaces the finished photo", async (t) => {
  const gate = Promise.withResolvers();
  const ui = await launch(t, {
    async submit({ job, server, response }) {
      await gate.promise;
      server.jobs.push(job);
      return response(job);
    },
  });
  await ui.click("try");
  const first = ui.click("confirm");
  await ui.click("confirm");
  assert.equal(ui.submitted().length, 1);
  gate.resolve();
  await first;
  assert.match(ui.stage.innerHTML, /试穿单 look0/);
  Object.assign(ui.server.jobs[0], { status: "succeeded", resultId: "image1" });
  ui.server.photos.push({
    id: "image1", url: "/api/library/image/image1", title: "成片", group: "新成片",
    garmentId: "look0", personId: "person0", ext: "png", prompt: "领口 <重点>",
  });
  await ui.tick();
  await ui.click("photo:image1");
  assert.match(ui.stage.innerHTML, /\/api\/library\/image\/image1/);
  assert.match(ui.stage.innerHTML, /&lt;重点&gt;/);
  await ui.click("reuse");
  assert.ok(ui.button("try"));
  assert.equal(ui.submitted().length, 1);
});

async function prepareBatch(ui) {
  await ui.click("multi");
  await ui.click("wear:look0");
  await ui.click("wear:look1");
  await ui.click("try");
  assert.ok(ui.panel.open);
  assert.match(ui.panel.innerHTML, /连衣裙/);
  assert.match(ui.panel.innerHTML, /羊毛衫/);
  assert.deepEqual(ui.submitted(), []);
}

test("one batch confirmation sends one distinct request per selected outfit", async (t) => {
  const ui = await launch(t);
  await prepareBatch(ui);
  await ui.click("confirm");
  assert.deepEqual(ui.submitted().map((job) => job.garmentId), ["look0", "look1"]);
  assert.equal(new Set(ui.submitted().map((job) => job.requestId)).size, 2);
});

function assertRecoveryLookup(ui) {
  assert.equal(ui.submitted().length, 1);
  const index = ui.calls.findIndex((call) => call.name === "POST /api/jobs");
  const expected = "GET /api/jobs/" + ui.submitted()[0].requestId;
  assert.equal(ui.calls[index + 1]?.name, expected);
  assert.equal(ui.requests(expected).length, 1);
}

test("a lost receipt is recovered by the same request ID, without resubmitting", async (t) => {
  const ui = await launch(t, {
    submit({ job, server }) {
      server.jobs.push(job);
      throw new TypeError("lost receipt");
    },
  });
  await ui.click("try");
  await ui.click("confirm");
  assertRecoveryLookup(ui);
  assert.match(ui.stage.innerHTML, /试穿单 look0/);
  await ui.tick();
  assert.equal(ui.submitted().length, 1);
});

test("an unresolved receipt stops the batch and warns before any more spending", async (t) => {
  const ui = await launch(t, {
    submit: ({ response }) => response({ error: "断线", outcome: "unknown" }, 503),
  });
  await prepareBatch(ui);
  await ui.click("confirm");
  assertRecoveryLookup(ui);
  assert.ok(ui.panel.open || !ui.message.hidden);
  assert.ok(!ui.button("confirm"));
  await ui.tick();
  assert.equal(ui.submitted().length, 1);
});

test("expired authorization stops a batch and requires sign-in before the next attempt", async (t) => {
  const ui = await launch(t, {
    submit: ({ response }) => response({ error: "授权已失效", outcome: "failed" }, 401),
  });
  await prepareBatch(ui);
  await ui.click("confirm");
  if (ui.panel.open) await ui.click("close");
  await ui.click("desk");
  await ui.click("try");
  assert.ok(ui.button("login"));
  assert.equal(ui.submitted().length, 1);
  assert.deepEqual(ui.requests("POST /api/account/login"), []);
});

test("an offline draft restores its look, person and shot without logging in or generating", async (t) => {
  const ui = await launch(t, { connected: false });
  await ui.click("wear:look1");
  await ui.click("face:person1");
  await ui.click("edit");
  const params = ["自然站立", "初雪街角", "柔光写真", "全身"];
  params.forEach((value, i) => { ui.fields["p" + i] = { value }; });
  ui.fields.extra = { value: "浅色鞋" };
  await ui.click("save");
  await ui.click("wear:look0");
  await ui.click("face:person0");
  await ui.click("works");
  await ui.click("worktab:搭配");
  assert.match(ui.stage.innerHTML, /羊毛衫 × 模特乙/);
  await ui.click("load:0");
  await ui.click("edit");
  assert.match(ui.stage.innerHTML, /浅色鞋/);
  assert.match(ui.stage.innerHTML, /初雪街角[^>]+selected/);
  await ui.click("works");
  await ui.click("worktab:搭配");
  await ui.click("unsave:0");
  assert.ok(!ui.button("load:0"));
  assert.deepEqual(ui.calls.filter(c => c.name.startsWith("POST ")), []);
});

test("a fresh install guides import without fetching artwork or logging in", async (t) => {
  for (const items of [[], catalog.items]) {
    const ui = await launch(t, { connected: false, inventory: { ...catalog, items, people: [] } });
    assert.ok(ui.button(items.length ? "upload:model" : "upload:garment"));
    assert.ok(!ui.button("try"));
    assert.doesNotMatch(ui.stage.innerHTML, /<img\b/);
  }
});

test("a text model without a photo can be used in the studio without a broken image", async (t) => {
  const model = { ...catalog.people[2], src: "", text: "成年模特" };
  const ui = await launch(t, { inventory: { ...catalog, people: [model] } });
  assert.doesNotMatch(ui.stage.innerHTML, /src="(?:undefined|)"/);
  assert.ok(ui.button("try"));
  await ui.click("try");
  assert.match(ui.panel.innerHTML, /文字人物/);
  assert.deepEqual(ui.submitted(), []);
});
