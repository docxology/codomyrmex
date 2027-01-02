'use strict';

// html-minifier-terser is an unmaintained fork with no patched release for the
// 2026 HTML-minifier advisories. The maintained upstream package is
// html-minifier >= 5.6.4 (ESM-only), so this shim keeps the CommonJS API that
// @docusaurus/bundler and html-webpack-plugin expect while delegating the
// actual minification to html-minifier.

let implPromise;

function load() {
  implPromise ??= import('html-minifier');
  return implPromise;
}

function translateOptions(options) {
  if (!options || typeof options !== 'object') {
    return options;
  }
  const out = { ...options };

  // Renamed in html-minifier 5.x: remove default type attributes from
  // <script>/<style>/<link>.
  if (
    'removeScriptTypeAttributes' in out ||
    'removeStyleLinkTypeAttributes' in out
  ) {
    const removeDefault =
      out.removeDefaultTypeAttributes ||
      out.removeScriptTypeAttributes ||
      out.removeStyleLinkTypeAttributes;
    if (removeDefault) {
      out.removeDefaultTypeAttributes = true;
    }
    delete out.removeScriptTypeAttributes;
    delete out.removeStyleLinkTypeAttributes;
  }

  // Renamed in html-minifier 5.x.
  if ('sortClassName' in out) {
    if (!('sortClassNames' in out)) {
      out.sortClassNames = out.sortClassName;
    }
    delete out.sortClassName;
  }

  return out;
}

async function minify(value, options) {
  const { minify: minifyHtml } = await load();
  return minifyHtml(value, translateOptions(options));
}

module.exports = { minify };
