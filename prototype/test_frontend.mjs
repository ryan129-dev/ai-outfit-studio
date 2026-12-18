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
      return elements[selector] || fields[selector];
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
  inventory = structuredClone(inventory);
  const timers = new Map(), prefs = new Map(), storageKeys = new Set();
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
      case "POST /api/catalog/update": {
        const garment = inventory.items.find((item) => item.id === payload.id);
        return response(Object.assign(garment, payload));
      }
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
    localStorage: {
      getItem(key) { storageKeys.add(key); return prefs.get(key); },
      setItem(key, value) { storageKeys.add(key); prefs.set(key, value); },
    },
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
  return { ...dom, server, calls, requests, submitted, tick, storageKeys };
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

test("the desk uses the pinned person and recommended shot with a separate confirmation", async (t) => {
  const ui = await launch(t);
  await ui.click("face:person1");
  await ui.click("wear:look1");
  const params = ["自然站立", "落地窗边", "自然手机感", "全身"];
  assert.ok(ui.stage.innerHTML.includes(params.join(" · ")));
  assert.doesNotMatch(ui.stage.innerHTML, /<(?:select|textarea)\b/i);
  await ui.click("try");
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
    garmentId: "look1", personId: "person1", mode: "photo", params, extra: "",
  });
});

test("switching to a text model leaves replacement mode and still allows photos", async (t) => {
  const ui = await launch(t);
  await ui.click("mode:replace");
  await ui.click("face:person2");
  assert.ok(ui.button("mode:photo"));
  assert.ok(ui.button("mode:views"));
  assert.ok(!ui.button("mode:replace"));
  await ui.click("try");
  assert.match(ui.panel.innerHTML, /新拍写真/);
  assert.deepEqual(ui.submitted(), []);
});

test("replacement and three views are available on the desk without submitting on selection", async (t) => {
  for (const [mode, label] of [["replace", "原图换装"], ["views", "三视图"]]) {
    const ui = await launch(t);
    await ui.click("mode:" + mode);
    assert.ok(ui.button("try"));
    await ui.click("try");
    assert.ok(ui.panel.innerHTML.includes(label));
    assert.deepEqual(ui.submitted(), []);
    await ui.click("confirm");
    assert.equal(ui.submitted().length, 1);
    assert.equal(ui.submitted()[0].mode, mode);
  }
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
  await ui.click("same-outfit:look0");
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

test("the flat garment view keeps garment editing and the same three trial modes", async (t) => {
  const ui = await launch(t, { connected: false });
  await ui.click("flat");
  for (const action of ["mode:photo", "mode:replace", "mode:views", "try"])
    assert.ok(ui.button(action));
  await ui.click("manage:look0");
  assert.match(ui.panel.innerHTML, /编辑服装/);
  ui.fields["#asset-name"] = { value: "新裙子" };
  ui.fields["#asset-text"] = { value: "棉麻面料" };
  ui.fields.group = { value: "秋冬" };
  await ui.click("asset:garment:look0");
  assert.match(ui.stage.innerHTML, /新裙子/);
  assert.match(ui.stage.innerHTML, /棉麻面料/);
  assert.match(ui.stage.innerHTML, /初雪街角/);
  assert.deepEqual(ui.requests("POST /api/catalog/update"), [
    { id: "look0", name: "新裙子", text: "棉麻面料", group: "秋冬" },
  ]);
  assert.deepEqual(ui.submitted(), []);
});

test("selecting the same garment returns to the desk without copying past shot settings", async (t) => {
  const ui = await launch(t);
  await ui.click("face:person1");
  await ui.click("mode:views");
  ui.server.photos.push({
    id: "old", url: "/api/library/image/old", title: "旧作品", group: "新成片",
    garmentId: "look1", personId: "person0", mode: "photo", ext: "png",
    params: ["侧身", "街头", "棚拍", "半身"], extra: "旧要求",
  });
  await ui.click("works");
  const tabs = buttons(ui.stage.innerHTML).map((b) => b.dataset.do).filter((a) => a.startsWith("worktab:"));
  assert.deepEqual(tabs, ["worktab:全部", "worktab:新成片", "worktab:收藏", "worktab:任务"]);
  await ui.click("photo:old");
  await ui.click("same-outfit:look1");
  assert.ok(ui.button("try"));
  assert.match(ui.stage.innerHTML, /羊毛衫/);
  assert.deepEqual(ui.submitted(), []);
  await ui.click("try");
  assert.match(ui.panel.innerHTML, /新拍写真/);
  assert.match(ui.panel.innerHTML, /模特乙/);
  assert.doesNotMatch(ui.panel.innerHTML, /侧身|旧要求/);
  await ui.click("confirm");
  const [body] = ui.submitted();
  assert.equal(body.garmentId, "look1");
  assert.equal(body.personId, "person1");
  assert.equal(body.mode, "photo");
  assert.deepEqual(body.params, ["自然站立", "落地窗边", "自然手机感", "全身"]);
  assert.equal(body.extra, "");
  assert.deepEqual([...ui.storageKeys], ["yijian.studio.v3"]);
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

test("past failures stay in task history while a retry is running or complete", async (t) => {
  const ui = await launch(t);
  const item = { createdAt: new Date().toISOString(), title: "试穿单" };
  ui.server.jobs.push({ ...item, id: "second", status: "running" },
    { ...item, id: "first", status: "failed", error: "旧任务失败" });
  await ui.click("works");
  assert.match(ui.stage.innerHTML, /试穿中/);
  assert.doesNotMatch(ui.stage.innerHTML, /旧任务失败/);
  Object.assign(ui.server.jobs[0], { status: "succeeded", resultId: "image2" });
  ui.server.photos.push({ id: "image2", url: "/api/library/image/image2", group: "新成片", title: "成片" });
  await ui.tick();
  assert.ok(ui.button("photo:image2"));
  assert.doesNotMatch(ui.stage.innerHTML, /旧任务失败/);
  await ui.click("worktab:任务");
  assert.match(ui.stage.innerHTML, /旧任务失败/);
  assert.match(ui.stage.innerHTML, /已完成/);
});

test("previewing a photo preset does not change either reference or submit a job", async (t) => {
  const presets = JSON.parse(read("photo_presets.json"));
  const ui = await launch(t, { inventory: {...catalog, presets} });
  await ui.click("face:person1");
  await ui.click("presets");
  for (const shot of presets) {
    await ui.click("preview-preset:" + shot.id);
    for (const value of Object.values(shot.dimensions)) assert.ok(ui.panel.innerHTML.includes(value));
  }
  await ui.click("close");
  assert.match(ui.stage.innerHTML, /窗边随拍/);
  const chosen = presets.at(-1);
  await ui.click("presets");
  await ui.click("preview-preset:" + chosen.id);
  await ui.click("use-preset:" + chosen.id);
  await ui.click("mode:replace");
  assert.ok(!ui.button("presets"));
  await ui.click("mode:views");
  assert.ok(!ui.button("presets"));
  await ui.click("mode:photo");
  await ui.click("wear:look1");
  await ui.click("try");
  assert.ok(ui.panel.innerHTML.includes(chosen.name));
  assert.deepEqual(ui.submitted(), []);
  await ui.click("confirm");
  const [body] = ui.submitted();
  assert.equal(body.presetId, chosen.id);
  assert.equal(body.garmentId, "look1");
  assert.equal(body.personId, "person1");
  assert.deepEqual(body.params, chosen.summary.split(" · "));
});
