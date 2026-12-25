import { readFileSync } from "node:fs";
import vm from "node:vm";

const page = readFileSync(process.argv[2], "utf8");
const { stored = {}, storage = "works", steps = [] } = JSON.parse(process.argv[3]);

class Element {
  constructor(tag) {
    Object.assign(this, { tag, className: "", textContent: "", style: {}, children: [], handlers: {}, clientWidth: 600, clientHeight: 400 });
    this.classList = { add() {}, remove() {} };
  }
  append(...nodes) { this.children.push(...nodes); nodes.forEach((n) => { n.parent = this; }); }
  setAttribute(name, value) { this[name] = value; }
  addEventListener(kind, run) { (this.handlers[kind] ??= []).push(run); }
  fire(kind, event = {}) {
    for (let at = this; at; at = at.parent) (at.handlers[kind] ?? []).forEach((run) => run({ preventDefault() {}, ...event }));
  }
  setPointerCapture() {}
  click() { if (this.tag === "a") downloads.push({ name: this.download, blob: this.href }); else this.fire("click"); }
  all(test) { return [...(test(this) ? [this] : []), ...this.children.flatMap((c) => c.all(test))]; }
}

const downloads = [], box = { ...stored };
const ids = Object.fromEntries(["data", "said", "save", "main"].map((id) => [id, new Element("div")]));
ids.data.textContent = page.match(/<script id="data"[^>]*>([\s\S]*?)<\/script>/)[1];
const refuse = () => { throw new Error("storage is off"); };
const browser = {
  document: { getElementById: (id) => ids[id], createElement: (tag) => new Element(tag) },
  localStorage: storage === "off" ? { getItem: refuse, setItem: refuse }
    : { getItem: (key) => box[key] ?? null, setItem: (key, value) => { box[key] = value; } },
  URL: { createObjectURL: (blob) => blob, revokeObjectURL() {} },
  Blob,
  setTimeout() {},
};
vm.runInNewContext(page.match(/<script>([\s\S]*?)<\/script>/)[1], browser);

const frame = (n) => ids.main.all((e) => e.className === "frame")[n];
const tools = (n) => ids.main.all((e) => e.className === "tools")[n];
const act = {
  drag(n, dx, dy) {
    frame(n).fire("pointerdown", { button: 0, clientX: 100, clientY: 100, pointerId: 1 });
    frame(n).fire("pointermove", { clientX: 100 + dx, clientY: 100 + dy });
    frame(n).fire("lostpointercapture");
  },
  rightDrag(n, dx, dy) {
    frame(n).fire("pointerdown", { button: 2, clientX: 100, clientY: 100, pointerId: 1 });
    frame(n).fire("pointermove", { clientX: 100 + dx, clientY: 100 + dy });
  },
  key(n, key) { frame(n).fire("keydown", { key }); },
  slide(n, field, value) {
    const input = tools(n).all((e) => e.tag === "input" && e.id.endsWith(`-${field}`))[0];
    input.value = String(value);
    input.fire("input");
  },
  reset(n) { tools(n).all((e) => e.tag === "button")[0].click(); },
  save() { ids.save.click(); },
};
steps.forEach(([name, ...rest]) => act[name](...rest));

console.log(JSON.stringify({
  said: ids.said.textContent,
  storage: box,
  kept: Object.keys(stored).length || !Object.keys(box).length ? null : JSON.parse(Object.values(box)[0]),
  headings: ids.main.all((e) => e.tag === "h2").map((e) => e.textContent),
  resets: ids.main.all((e) => e.tag === "button").map((e) => e.textContent),
  photos: ids.main.all((e) => e.tag === "img").map((e) => e.style),
  downloads: await Promise.all(downloads.map(async (d) => ({ name: d.name, text: await d.blob.text() }))),
}));
