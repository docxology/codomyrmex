#!/usr/bin/env python3
"""Validate and deterministically render docs/manuscript/ offline (Markdown + HTML)."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

MANUSCRIPT_DIR = Path("docs/manuscript")
DEFAULT_OUTPUT_DIR = Path("output/manuscript")
_PLACEHOLDER = re.compile(r"\{\{[^{}]+\}\}|<<[A-Z][A-Z0-9_]+>>")


def _check(name: str, ok: bool, detail: str) -> dict[str, object]:
    return {"check": name, "status": "pass" if ok else "fail", "detail": detail}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(root: Path) -> list[dict[str, object]]:
    base = root / MANUSCRIPT_DIR
    checks: list[dict[str, object]] = []
    checks.append(_check("manuscript.dir", base.is_dir(), str(MANUSCRIPT_DIR)))
    checks.append(
        _check(
            "manuscript.config",
            (base / "config.yaml").is_file(),
            str(MANUSCRIPT_DIR / "config.yaml"),
        )
    )
    checks.append(
        _check(
            "manuscript.readme",
            (base / "README.md").is_file(),
            str(MANUSCRIPT_DIR / "README.md"),
        )
    )
    bib = base / "references.bib"
    checks.append(
        _check(
            "manuscript.references",
            bib.is_file() and bib.stat().st_size > 0,
            str(MANUSCRIPT_DIR / "references.bib"),
        )
    )
    config_path = base / "config.yaml"
    if not config_path.is_file():
        return checks
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise TypeError("config.yaml must contain a mapping")
    except (OSError, ValueError, TypeError, yaml.YAMLError) as error:
        checks.append(
            _check(
                "manuscript.config.parse", False, f"cannot parse config.yaml: {error}"
            )
        )
        return checks
    if not isinstance(config, dict):
        return checks
    config_typed: dict[str, Any] = config
    raw_paper = config_typed.get("paper")
    paper: dict[str, Any] = raw_paper if isinstance(raw_paper, dict) else {}
    checks.append(
        _check(
            "manuscript.title",
            isinstance(paper.get("title"), str)
            and bool(paper.get("title", "").strip()),
            repr(paper.get("title")),
        )
    )
    checks.append(
        _check(
            "manuscript.version",
            isinstance(paper.get("version"), str)
            and bool(str(paper.get("version", "")).strip()),
            repr(paper.get("version")),
        )
    )
    authors = config_typed.get("authors")
    authors_ok = (
        isinstance(authors, list)
        and len(authors) > 0
        and all(
            isinstance(a, dict)
            and (a.get("name") or a.get("family-names") or a.get("family"))
            for a in authors
        )
    )
    checks.append(
        _check(
            "manuscript.authors",
            authors_ok,
            f"{len(authors) if isinstance(authors, list) else 0} author(s)",
        )
    )
    files = config_typed.get("files")
    names: list[str] = []
    errors: list[str] = []
    if not isinstance(files, list) or not files:
        errors.append("config.yaml: files must be a non-empty list")
    else:
        base_resolved = base.resolve()
        for item in files:
            if not isinstance(item, str) or not item.strip():
                errors.append(f"invalid file entry {item!r}")
                continue
            candidate = (base_resolved / item).resolve()
            if not candidate.is_relative_to(base_resolved):
                errors.append(f"file escapes docs/manuscript/: {item}")
                continue
            names.append(item)
    checks.append(
        _check(
            "manuscript.files",
            not errors and bool(names),
            "; ".join(errors) or f"{len(names)} sections",
        )
    )
    missing: list[str] = []
    placeholders: list[str] = []
    for name in names:
        candidate = base / name
        if not candidate.is_file() or candidate.stat().st_size == 0:
            missing.append(name)
            continue
        if _PLACEHOLDER.search(candidate.read_text(encoding="utf-8", errors="replace")):
            placeholders.append(name)
    checks.append(
        _check(
            "manuscript.files.exist",
            not missing,
            ", ".join(missing) or "all present and non-empty",
        )
    )
    checks.append(
        _check(
            "manuscript.placeholders",
            not placeholders,
            ", ".join(placeholders) or "no unresolved placeholders",
        )
    )
    return checks


def _fallback_html(markdown: str, title: str) -> str:
    body: list[str] = []
    in_list = False
    for block in re.split(r"\n\s*\n", markdown.strip()):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", lines[0])
        if heading and len(lines) == 1:
            if in_list:
                body.append("</ul>")
                in_list = False
            level = len(heading.group(1))
            body.append(f"<h{level}>{html.escape(heading.group(2))}</h{level}>")
            continue
        if all(line.startswith(("- ", "* ")) for line in lines):
            if not in_list:
                body.append("<ul>")
                in_list = True
            for line in lines:
                body.append(f"<li>{html.escape(line[2:])}</li>")
            continue
        if in_list:
            body.append("</ul>")
            in_list = False
        body.append("<p>" + html.escape(" ".join(lines)) + "</p>")
    if in_list:
        body.append("</ul>")
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{html.escape(title)}</title>\n"
        "<style>body{max-width:52rem;margin:2rem auto;padding:0 1.25rem;"
        "font:16px/1.55 system-ui,sans-serif;}"
        "code,pre{font-family:ui-monospace,monospace;}</style>\n"
        "</head>\n<body>\n" + "\n".join(body) + "\n</body>\n</html>\n"
    )


def render(
    root: Path,
    output_dir: Path | None = None,
    formats: tuple[str, ...] = ("md", "html"),
) -> dict[str, object]:
    checks = validate(root)
    failures = [c for c in checks if c["status"] == "fail"]
    if failures:
        raise ValueError(
            "manuscript validation failed: "
            + "; ".join(str(c["check"]) for c in failures)
        )
    base = root / MANUSCRIPT_DIR
    raw_config = yaml.safe_load((base / "config.yaml").read_text(encoding="utf-8"))
    if not isinstance(raw_config, dict):
        raise TypeError("config.yaml must contain a mapping")
    config: dict[str, Any] = raw_config
    raw_paper = config.get("paper")
    if not isinstance(raw_paper, dict):
        raise TypeError("config.yaml paper block must be a mapping")
    paper: dict[str, Any] = raw_paper
    names = [str(name) for name in config["files"]]
    title = str(paper["title"])
    version = str(paper["version"])
    out = (output_dir or root / DEFAULT_OUTPUT_DIR).resolve()
    out.mkdir(parents=True, exist_ok=True)
    combined = (
        "\n\n".join((base / name).read_text(encoding="utf-8").strip() for name in names)
        + "\n"
    )
    (out / "_combined_manuscript.md").write_text(combined, encoding="utf-8")
    outputs: dict[str, str] = {
        "_combined_manuscript.md": _sha256(out / "_combined_manuscript.md")
    }
    renderers: dict[str, str] = {"md": "builtin-concat"}
    skipped: list[str] = []
    if "html" in formats:
        (out / "manuscript.html").write_text(
            _fallback_html(combined, title), encoding="utf-8"
        )
        outputs["manuscript.html"] = _sha256(out / "manuscript.html")
        renderers["html"] = "builtin-html"
    if "pdf" in formats:
        skipped.append("pdf (offline renderer writes Markdown and HTML)")
    manifest: dict[str, object] = {
        "schema": "docxology-manuscript-render/2",
        "title": title,
        "version": version,
        "sources": {name: _sha256(base / name) for name in names},
        "bibliography": _sha256(base / "references.bib"),
        "config": _sha256(base / "config.yaml"),
        "outputs": outputs,
        "formats": [fmt for fmt in formats if fmt != "pdf"],
        "renderers": renderers,
        "skipped": skipped,
    }
    (out / "render_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def check(root: Path, output_dir: Path | None = None) -> list[dict[str, object]]:
    checks = validate(root)
    out = (output_dir or root / DEFAULT_OUTPUT_DIR).resolve()
    manifest_path = out / "render_manifest.json"
    if not manifest_path.is_file():
        checks.append(
            _check(
                "manuscript.render.manifest",
                False,
                f"missing {manifest_path} (render first)",
            )
        )
        return checks
    try:
        raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        checks.append(
            _check("manuscript.render.manifest", False, f"invalid manifest: {error}")
        )
        return checks
    if not isinstance(raw_manifest, dict):
        checks.append(
            _check(
                "manuscript.render.manifest", False, "invalid manifest: not a mapping"
            )
        )
        return checks
    manifest: dict[str, Any] = raw_manifest
    base = root / MANUSCRIPT_DIR
    raw_sources = manifest.get("sources")
    sources: dict[str, str] = raw_sources if isinstance(raw_sources, dict) else {}
    stale = [
        name
        for name, digest in sources.items()
        if not (base / name).is_file() or _sha256(base / name) != digest
    ]
    checks.append(
        _check(
            "manuscript.render.sources",
            not stale,
            ", ".join(stale) or "sources match manifest",
        )
    )
    raw_outputs = manifest.get("outputs")
    outputs: dict[str, str] = raw_outputs if isinstance(raw_outputs, dict) else {}
    bad = [
        name
        for name, digest in outputs.items()
        if not (out / name).is_file() or _sha256(out / name) != digest
    ]
    checks.append(
        _check(
            "manuscript.render.outputs",
            not bad,
            ", ".join(bad) or "outputs match manifest",
        )
    )
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--formats", default="md,html")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.validate_only or args.check:
        checks = validate(root) if args.validate_only else check(root, args.output_dir)
        failed = 0
        for item in checks:
            ok = item["status"] == "pass"
            failed += 0 if ok else 1
            print(f"[{'PASS' if ok else 'FAIL'}] {item['check']}: {item['detail']}")
        return 1 if failed else 0
    formats = tuple(item.strip() for item in args.formats.split(",") if item.strip())
    try:
        manifest = render(root, args.output_dir, formats=formats)
    except (ValueError, RuntimeError, yaml.YAMLError) as error:
        print(f"manuscript render failed: {error}", file=sys.stderr)
        return 2
    print(
        f"rendered {manifest['title']} v{manifest['version']} -> {manifest['formats']}"
    )
    rendered_outputs = manifest["outputs"]
    if isinstance(rendered_outputs, dict):
        for name, digest in sorted(rendered_outputs.items()):
            print(f"  {name}: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
