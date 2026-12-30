import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { buildSync } from "esbuild";
import { createRequire } from "node:module";
const result = buildSync({
  entryPoints: ["features/landing.tsx"],
  bundle: true,
  platform: "node",
  packages: "external",
  jsx: "automatic",
  format: "cjs",
  write: false,
});
const mod = { exports: {} };
new Function("module", "require", result.outputFiles[0].text)(
  mod,
  createRequire(import.meta.url),
);
const render = (props) =>
  renderToStaticMarkup(React.createElement(mod.exports.Landing, props));
test("landing page exposes navigation, workflow and workspace links", () => {
  const html = render({});
  for (const id of ["features", "workflow", "faq"]) {
    assert.ok(html.includes('href="#' + id + '"'));
    assert.ok(html.includes('id="' + id + '"'));
  }
  assert.equal(html.match(/href="\/workspace"/g).length, 3);
  assert.match(html, /Open workspace/);
  assert.doesNotMatch(html, /Atlas Mobile|PB-101|Try the demo|Sample project|Switch example/);
});
test("feature art has isolated paint references and accessible card titles", () => {
  const html = render({});
  const ids = Array.from(
    html.matchAll(/<linearGradient id="([^"]+)"/g),
    (m) => m[1],
  );
  assert.equal(new Set(ids).size, 9);
  for (const [, name] of html.matchAll(/url\(#([^)]+)\)/g))
    assert.ok(ids.includes(name));
  for (const feature of ["memory", "capacity", "release"])
    assert.match(
      html,
      new RegExp('data-feature="' + feature + '"[^>]*aria-hidden="true"'),
    );
  for (const title of ["Project memory", "Team capacity", "Release checks"])
    assert.ok(html.includes("<h3>" + title + "</h3>"));
});
test("interface glyphs inherit color and leave the action name to their control", () => {
  const icons = render({}).match(/<svg class="pb-icon[^>]*>/g);
  assert.ok(icons.length > 10);
  for (const svg of icons) {
    assert.match(svg, /stroke="currentColor"/);
    assert.match(svg, /aria-hidden="true"/);
  }
});
test("appearance trigger exposes a collapsed menu before hydration", () => {
  const html = render({});
  assert.match(
    html,
    /aria-label="Appearance, System"[^>]*aria-haspopup="menu"[^>]*aria-expanded="false"/,
  );
  assert.doesNotMatch(html, /<select|role="menuitemradio"/);
});
