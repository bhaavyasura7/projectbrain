import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import postcss from "postcss";
import { preference, resolveTheme } from "../services/theme.ts";
const css = postcss.parse(fs.readFileSync("app/style.css", "utf8"));
function colors(dark) {
  const vars = {};
  css.walkRules((rule) => {
    if (
      rule.selector === ":root" ||
      (dark && rule.selector === ':root[data-theme="dark"]')
    )
      rule.walkDecls((d) => {
        if (d.prop.startsWith("--")) vars[d.prop.slice(2)] = d.value;
      });
  });
  return vars;
}
function luminance(hex) {
  if (hex.length === 4)
    hex = "#" + [...hex.slice(1)].map((x) => x + x).join("");
  const [r, g, b] = hex
    .slice(1)
    .match(/../g)
    .map((x) => parseInt(x, 16) / 255)
    .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
for (const dark of [false, true]) {
  test("initial appearance and saved override, system dark = " + dark, () => {
    for (const stored of ["system", "dark", "light", null, "invalid"]) {
      const document = { documentElement: { dataset: {} } };
      vm.runInNewContext(fs.readFileSync("public/appearance.js", "utf8"), {
        document,
        localStorage: { getItem: () => stored },
        matchMedia: () => ({ matches: dark }),
      });
      assert.equal(
        document.documentElement.dataset.theme,
        resolveTheme(preference(stored), dark),
      );
      if (stored === "dark" || stored === "light")
        assert.equal(document.documentElement.dataset.theme, stored);
      else
        assert.equal(
          document.documentElement.dataset.theme,
          dark ? "dark" : "light",
        );
    }
  });
  test("contrast on solid surfaces, dark = " + dark, () => {
    const c = colors(dark);
    for (const [fg, bg] of [
      ["ink", "surface"],
      ["copy", "surface"],
      ["muted", "surface"],
      ["ink", "paper"],
      ["copy", "paper"],
      ["ink", "field"],
      ["muted", "field"],
      ["blue", "selected"],
      ["info", "selected"],
      ["purple", "lilac"],
      ["orange", "peach"],
      ["green", "mint"],
      ["hover-ink", "hover"],
      ["danger", "surface"],
      ["copy", "inset"],
      ["ink", "inset"],
    ]) {
      const a = luminance(c[fg]),
        b = luminance(c[bg]);
      assert.ok(
        (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) >= 4.5,
        fg + " / " + bg,
      );
    }
  });
}
test("no missing or self-referencing theme variables", () => {
  const c = colors(false);
  css.walkDecls((d) => {
    for (const match of d.value.matchAll(/var\(--([\w-]+)/g)) {
      assert.ok(c[match[1]], match[1]);
      assert.notEqual(d.prop, "--" + match[1]);
    }
  });
});
