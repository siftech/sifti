// sifti.js's date range sliders, in a fake page (no browser needed): the
// label function, and the released holder written once a drag, a click, or
// the arrow keys are let go, only when the range changed. Run by
// tests/test_date_slider.py under Node; prints "ok" or throws.
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

// A few elements: attributes, children, closest(), querySelectorAll() for
// the selectors sifti.js's slider code uses.
class Element {
  constructor(tag, attributes = {}, children = []) {
    this.tagName = tag.toUpperCase();
    this.attributes = { ...attributes };
    this.children = children;
    this.parent = null;
    children.forEach((child) => (child.parent = this));
  }
  getAttribute(name) {
    return name in this.attributes ? this.attributes[name] : null;
  }
  get value() {
    return this.attributes.value;
  }
  matches(selector) {
    const attribute = selector.match(/^(\w*)\[([\w-]+)(?:="([^"]*)")?\]$/);
    if (!attribute) return false;
    const [, tag, name, wanted] = attribute;
    if (tag && this.tagName !== tag.toUpperCase()) return false;
    if (!(name in this.attributes)) return false;
    return wanted === undefined || this.attributes[name] === wanted;
  }
  closest(selector) {
    for (let node = this; node; node = node.parent) {
      if (node.matches(selector)) return node;
    }
    return null;
  }
  querySelectorAll(selector) {
    const found = [];
    const walk = (node) =>
      node.children.forEach((child) => {
        if (child.matches(selector)) found.push(child);
        walk(child);
      });
    walk(this);
    return found;
  }
}

const listeners = {};
const written = [];
// As plain data: objects made inside the page's context have its prototypes.
const said = (entries) => JSON.parse(JSON.stringify(entries));
const timers = [];
const document = {
  readyState: "loading", // sifti.js waits for DOMContentLoaded: never sent
  body: new Element("body"),
  documentElement: new Element("html"),
  addEventListener(type, listener) {
    (listeners[type] = listeners[type] || []).push(listener);
  },
  querySelectorAll: () => [],
  querySelector: () => null,
  getElementById: () => null,
};
const window = {
  document,
  dash_clientside: {
    no_update: {},
    set_props: (id, props) => written.push([id, props]),
  },
  sessionStorage: { getItem: () => null, setItem: () => {} },
  requestAnimationFrame: (run) => run(),
};
const context = {
  window,
  document,
  MutationObserver: class {
    observe() {}
  },
  setTimeout: (run) => timers.push(run),
  console,
  JSON,
  Number,
  String,
  Array,
  Object,
  isFinite,
  Date,
};
vm.createContext(context);
vm.runInContext(
  fs.readFileSync(path.join(__dirname, "..", "..", "src", "sifti", "sifti.js"), "utf8"),
  context,
);

function send(type, target, extra = {}) {
  (listeners[type] || []).forEach((listener) => listener({ target, ...extra }));
}
function settle() {
  while (timers.length) timers.shift()();
}

// The label: seconds since 1970 as a UTC date.
assert.strictEqual(
  window.dashMantineFunctions.siftiEpochDate(1700000000),
  "2023-11-14",
);

// A slider: its box (with its released holder's id), Mantine's hidden
// input, and two thumbs; and something else on the page.
const holder = { type: "sifti-date-slider-released", name: "drift" };
const hidden = new Element("input", { type: "hidden", value: "100,200" });
const low = new Element("div", { role: "slider", "aria-valuenow": "100" });
const high = new Element("div", { role: "slider", "aria-valuenow": "200" });
const track = new Element("div", { class: "track" }, [low, high]);
const box = new Element(
  "div",
  { "data-sifti-date-slider": JSON.stringify(holder) },
  [track, hidden],
);
const elsewhere = new Element("button");

// Dragged: nothing written until let go, then the new range, once.
send("pointerdown", high);
hidden.attributes.value = "100,150";
settle();
assert.deepStrictEqual(said(written), []);
send("pointerup", high);
settle();
assert.deepStrictEqual(said(written), [[holder, { title: "[100,150]" }]]);

// Clicked and let go unmoved: nothing.
send("pointerdown", track);
send("pointerup", track);
settle();
assert.strictEqual(written.length, 1);

// The server setting its range, then a click elsewhere: nothing.
hidden.attributes.value = "120,180";
send("pointerdown", elsewhere);
send("pointerup", elsewhere);
settle();
assert.strictEqual(written.length, 1);

// The arrow keys on a thumb: written as the key is let go.
send("keydown", low, { key: "ArrowRight" });
hidden.attributes.value = "121,180";
send("keyup", low, { key: "ArrowRight" });
settle();
assert.deepStrictEqual(said(written[1]), [holder, { title: "[121,180]" }]);
// Other keys: nothing.
send("keydown", low, { key: "a" });
hidden.attributes.value = "122,180";
send("keyup", low, { key: "a" });
settle();
assert.strictEqual(written.length, 2);

// Without hidden inputs, the thumbs' values (in order).
box.children = [track];
send("pointerdown", low);
low.attributes["aria-valuenow"] = "300";
send("pointercancel", low);
settle();
assert.deepStrictEqual(said(written[2]), [holder, { title: "[200,300]" }]);

console.log("ok");
