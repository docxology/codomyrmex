const { existsSync, readdirSync, readFileSync, statSync } = require('node:fs');
const path = require('node:path');

const github = 'https://github.com/docxology/codomyrmex/blob/main/';
const referenceReadmes = new Set([
  'README.md',
  'docs/README.md',
  'src/README.md',
  'src/codomyrmex/README.md',
  'src/codomyrmex/documentation/README.md',
]);

function createReadmeLinkResolver(siteRoot) {
  const repoRoot = path.resolve(siteRoot, '../../..');
  const docsRoot = path.join(siteRoot, 'docs');
  const originsPath = path.join(docsRoot, 'source-origins.tsv');
  const copiedFiles = new Map();
  const copiedDirectories = [];

  if (existsSync(originsPath)) {
    for (const row of readFileSync(originsPath, 'utf8').trim().split('\n')) {
      const [destination, source] = row.split('\t');
      if (!source) continue;
      const target = path.resolve(siteRoot, destination);
      const origin = path.resolve(siteRoot, source);
      if (destination.endsWith('/')) {
        copiedDirectories.push([target, origin]);
      } else {
        copiedFiles.set(target, origin);
      }
    }
  }

  function sourceOf(file) {
    const copiedFile = copiedFiles.get(file);
    if (copiedFile) return copiedFile;
    for (const [destination, origin] of copiedDirectories) {
      const relative = path.relative(destination, file);
      if (!relative || relative.split(path.sep)[0] === '..' || path.isAbsolute(relative)) {
        continue;
      }
      const original = path.join(origin, relative);
      if (statSync(original, {throwIfNoEntry: false})?.isFile()) return original;
    }
    return file;
  }

  return ({url, sourceFilePath}) => {
    const match = /^(\.\.?\/(?:[^?#/]+\/)*)README\.md([?#].*)?$/.exec(url);
    const renderedFile = path.resolve(sourceFilePath);
    const docsRelative = path.relative(docsRoot, renderedFile);
    if (match && docsRelative.split(path.sep)[0] !== '..' && !path.isAbsolute(docsRelative)) {
      const source = sourceOf(renderedFile);
      const destination = path.resolve(path.dirname(source), match[1], 'README.md');
      const relative = path.relative(repoRoot, destination).split(path.sep).join('/');
      if (referenceReadmes.has(relative) && statSync(destination, {throwIfNoEntry: false})?.isFile()) {
        // The renderer can use either document when filenames differ only by case.
        const filename = path.basename(renderedFile);
        const folded = filename.toLowerCase();
        const caseCollision = readdirSync(path.dirname(renderedFile))
          .some((name) => name !== filename && name.toLowerCase() === folded);
        if (!caseCollision) {
          return github + relative + (match[2] ?? '');
        }
        console.warn(`Markdown link ${JSON.stringify(url)} in ${sourceFilePath} has a case-colliding document path.`);
        return undefined;
      }
    } else if (!match && !url.startsWith('/') && !/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(url)) {
      // Relative links to canonical repository files outside the rendered docs
      // tree (for example docs/modules/.../SPEC.md) are not served by the site.
      // Point them at their GitHub source instead of leaving a broken local path.
      const suffixIndex = url.search(/[?#]/);
      const suffix = suffixIndex === -1 ? '' : url.slice(suffixIndex);
      const target = suffixIndex === -1 ? url : url.slice(0, suffixIndex);
      if (target) {
        const source = sourceOf(renderedFile);
        const baseDirectories = [path.dirname(source)];
        const renderedDirectory = path.dirname(renderedFile);
        if (renderedDirectory !== baseDirectories[0]) {
          baseDirectories.push(renderedDirectory);
        }
        for (const baseDirectory of baseDirectories) {
          const destination = path.resolve(baseDirectory, target);
          const relative = path.relative(repoRoot, destination);
          if (
            !relative ||
            relative === '..' ||
            relative.startsWith(`..${path.sep}`) ||
            path.isAbsolute(relative)
          ) {
            continue;
          }
          const destinationInDocs = path.relative(docsRoot, destination);
          const outsideDocs =
            destinationInDocs === '..' ||
            destinationInDocs.startsWith(`..${path.sep}`) ||
            path.isAbsolute(destinationInDocs);
          if (!outsideDocs) {
            continue;
          }
          if (statSync(destination, {throwIfNoEntry: false})?.isFile()) {
            return github + relative.split(path.sep).join('/') + suffix;
          }
        }
      }
    }

    console.warn(`Markdown link ${JSON.stringify(url)} in ${sourceFilePath} could not be resolved.`);
    return undefined;
  };
}

module.exports = createReadmeLinkResolver;
