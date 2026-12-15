"""Measure public ordinary navigation on the actual Pages mount."""

import argparse
import hashlib
import json
import os
import posixpath
import re
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

SITE = "https://docxology.github.io"
MOUNT = "/codomyrmex/"
MODULES = {
    "audio",
    "autograd",
    "cache",
    "compression",
    "concurrency",
    "cost_management",
    "data_curation",
    "data_lineage",
    "data_visualization",
    "database_management",
    "dependency_injection",
    "distillation",
    "distributed_training",
    "docs_gen",
    "documents",
    "dpo",
    "environment_setup",
    "eval_harness",
    "events",
    "exceptions",
    "feature_flags",
    "feature_store",
    "file_system",
    "finance",
    "formal_verification",
    "fpf",
    "git_analysis",
    "image",
    "interpretability",
    "languages",
    "logging_monitoring",
    "logit_processor",
    "lora",
    "manuscript",
    "market",
    "matmul_kernel",
    "meme",
    "ml_pipeline",
    "model_merger",
    "model_ops",
    "module_template",
    "multimodal",
    "nas",
    "neural",
    "peft",
    "performance",
    "quantization",
    "quantum",
    "relations",
    "rlhf",
    "search",
    "semantic_router",
    "serialization",
    "simulation",
    "slm",
    "softmax_opt",
    "spatial",
    "ssm",
    "synthetic_data",
    "templating",
    "testing",
    "text_to_sql",
    "tokenizer",
    "tree_sitter",
    "utils",
    "validation",
    "vector_store",
    "video",
    "vision",
    "website",
}
MODULE_DOCUMENTS = {
    "agents",
    "readme",
    "spec",
    "api_specification",
    "usage_examples",
    "changelog",
    "index",
}
ORDINARY_ROUTES = {
    "",
    "readme",
    "spec",
    "intro",
    "technical_overview",
    "development",
    "development/agents",
    "development/documentationmaintenance",
    "development/documentation-pipeline",
    "development/environment-setup",
    "development/readme",
    "development/spec",
    "development/testing_strategy",
    "modules",
    "modules/agents",
    "modules/readme",
    "modules/spec",
    "project",
    "project/agents",
    "project/architecture",
    "project/code-of-conduct",
    "project/contributing",
    "project/contributing_to_documentation",
    "project/error_handling_logging",
    "project/license",
    "project/readme",
    "project/spec",
    "project/testing_strategy",
    "tutorials",
    "tutorials/agents",
    "tutorials/readme",
    "tutorials/spec",
}
RESTRICTED_NAME = re.compile(
    r"(?:^|[/_-])(?:mcp|security|exploit|defense|offensive|malware|pai|penetration)(?:$|[/_.-])",
    re.IGNORECASE,
)


def member_route(name):
    if name == "index.html":
        return MOUNT
    if name.endswith("/index.html"):
        return MOUNT + name.removesuffix("index.html")
    return MOUNT + name


def eligible(route):
    rel = route.removeprefix(MOUNT).strip("/")
    if RESTRICTED_NAME.search(rel):
        return False
    parts = rel.lower().split("/")
    if len(parts) in {2, 3} and parts[0] == "modules" and parts[1] in MODULES:
        return len(parts) == 2 or parts[2] in MODULE_DOCUMENTS
    return rel.lower() in ORDINARY_ROUTES


class Links(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.article = False
        self.links = []
        self.scripts = []
        self.feed(raw.decode())
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article = True
        if tag == "a" and attrs.get("href"):
            self.links.append(
                ("article" if self.article else "site-navigation", attrs["href"])
            )
        if tag in {"img", "script", "source"} and attrs.get("src"):
            self.links.append(("asset", attrs["src"]))
        if tag == "script" and attrs.get("src"):
            self.scripts.append(attrs["src"])
        if (
            tag == "link"
            and attrs.get("href")
            and attrs.get("rel") in {"stylesheet", "icon", "preload"}
        ):
            self.links.append(("asset", attrs["href"]))

    def handle_endtag(self, tag):
        if tag == "article":
            self.article = False


def local_destination(route, href):
    if href.startswith("#"):
        return None
    try:
        address = urlsplit(urljoin(SITE + route, href))
    except ValueError:
        return None
    if (
        address.scheme not in {"http", "https"}
        or address.hostname != "docxology.github.io"
    ):
        return None
    decoded = unquote(address.path)
    path = "/" + posixpath.normpath(decoded).lstrip("/")
    if decoded.endswith("/") and not path.endswith("/"):
        path += "/"
    return path


class MountedArchive:
    def __init__(self, archive):
        self.members = {}
        self.archive = archive
        self.directories = set()
        self.pages = {}
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename
            path = PurePosixPath(name)
            assert (
                not path.is_absolute()
                and ".." not in path.parts
                and name not in self.members
            )
            self.members[name] = info
            self.directories.update(parent.as_posix() for parent in path.parents)
            if name.endswith(".html"):
                self.pages[member_route(name)] = name
        assert "index.html" in self.members

    def status(self, request_path):
        if request_path == MOUNT.rstrip("/"):
            return 301, MOUNT
        if not request_path.startswith(MOUNT):
            return 404, None
        member = request_path.removeprefix(MOUNT)
        directory = member.rstrip("/") or "."
        if directory in self.directories:
            target = "index.html" if directory == "." else f"{directory}/index.html"
            if not request_path.endswith("/"):
                return 301, request_path + "/"
            return (200, None) if target in self.members else (404, None)
        if member in self.members:
            return 200, None
        return 404, None

    def read_ordinary_page(self, route):
        assert eligible(route), route
        member = self.members[self.pages[route]]
        assert member.file_size < 2 * 1024 * 1024
        return self.archive.read(member)


def check_http(site, targets):
    class HeadRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if urlsplit(newurl).netloc != urlsplit(req.full_url).netloc:
                raise ValueError("Documentation redirect changed the local origin")
            redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
            if redirected is not None:
                redirected.method = "HEAD"
            return redirected

    class Preview(BaseHTTPRequestHandler):
        def do_HEAD(self):
            raw_path = unquote(urlsplit(self.path).path)
            status, redirect = site.status(raw_path)
            self.send_response(status)
            if redirect:
                self.send_header("Location", quote(redirect, safe="/"))
            self.end_headers()

        def log_message(self, format, *args):
            pass

    def request(path):
        opener = build_opener(ProxyHandler({}), HeadRedirect())
        address = f"http://127.0.0.1:{server.server_port}" + quote(path, safe="/")
        message = Request(address, method="HEAD")
        try:
            with opener.open(message, timeout=12) as receipt:
                return receipt.status
        except HTTPError as error:
            if error.code != 404:
                raise
            return error.code

    with ThreadingHTTPServer(("127.0.0.1", 0), Preview) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with ThreadPoolExecutor(max_workers=12) as pool:
                statuses = dict(zip(targets, pool.map(request, targets), strict=True))
        finally:
            server.shutdown()
            thread.join()
    return statuses


class DirectoryContents:
    """Present the downloaded artifact using the same file-only API as the ZIP."""

    def __init__(self, root):
        self.root = root.resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("The rendered documentation artifact is not a directory")

    def infolist(self):
        items = []
        for path in sorted(self.root.rglob("*")):
            if path.is_symlink():
                raise ValueError(
                    "The rendered documentation artifact contains a symbolic link"
                )
            if path.is_file():
                name = path.relative_to(self.root).as_posix()
                info = zipfile.ZipInfo(name)
                info.file_size = path.stat().st_size
                items.append(info)
        return items

    def read(self, info):
        path = (self.root / info.filename).resolve(strict=True)
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ValueError("The rendered HTML page escaped its artifact directory")
        return path.read_bytes()


def measure(site):
    selected = sorted(route for route in site.pages if eligible(route))
    if not selected or MOUNT not in selected:
        raise ValueError("The artifact lacks the public documentation homepage")
    occurrences = Counter()
    for route in selected:
        for kind, href in Links(site.read_ordinary_page(route)).links:
            target = local_destination(route, href)
            if target:
                occurrences[(route, target, kind)] += 1
    targets = sorted({target for _, target, _ in occurrences} | set(selected))
    status = check_http(site, targets)
    if any(status[route] != 200 for route in selected):
        raise ValueError(
            "At least one selected ordinary page was unavailable at the Pages mount"
        )
    broken = Counter(
        {key: count for key, count in occurrences.items() if status[key[1]] == 404}
    )
    return set(selected), len(site.pages) - len(selected), broken


def findings(items):
    return [
        {"page": page, "destination": dest, "context": kind, "occurrences": count}
        for (page, dest, kind), count in sorted(items.items())
    ]


def compare(current, previous=None):
    selected, metadata_only, defects = measure(current)
    result = {
        "mount": MOUNT,
        "ordinary_pages": sorted(selected),
        "html_paths_metadata_only": metadata_only,
        "health": "broken links present" if defects else "healthy",
        "broken_occurrences": defects.total(),
        "distinct_broken_destinations": len({dest for _, dest, _ in defects}),
        "findings": findings(defects),
        "regression": "unverified",
        "issue": "https://github.com/docxology/codomyrmex/issues/731",
    }
    if previous is not None:
        former_scope, _, former_defects = measure(previous)
        missing_pages = sorted(former_scope - selected)
        new = defects - former_defects
        result.update(
            regression="failed" if new or missing_pages else "passed",
            protected_base_page_count=len(former_scope),
            protected_base_occurrences=former_defects.total(),
            retained_issue_debt=(defects & former_defects).total(),
            resolved_issue_debt=(former_defects - defects).total(),
            new_or_increased_findings=findings(new),
            missing_reviewed_pages=missing_pages,
        )
    return result


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit(args):
    result = None
    try:
        site = MountedArchive(DirectoryContents(args.current))
        if args.baseline.is_file():
            digest = sha256(args.baseline)
            if digest != args.baseline_sha256.removeprefix("sha256:"):
                raise ValueError("Protected-base archive digest does not match")
            with zipfile.ZipFile(args.baseline) as archive:
                result = compare(site, MountedArchive(archive))
        else:
            result = compare(site)
            result["diagnostic_error"] = (
                "No authenticated documentation build archive for the protected base"
            )
    except (AssertionError, ValueError, OSError, zipfile.BadZipFile) as error:
        if result is None:
            result = {"health": "unverified", "regression": "unverified"}
        result["diagnostic_error"] = (
            str(error) or "Incomplete mounted ordinary-page audit"
        )

    result["protected_base"] = args.base
    result["published_baseline_source"] = args.baseline_source or args.base
    result["protected_base_archive_sha256"] = args.baseline_sha256
    result["checked_source"] = args.current_source
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + "\n")
    print("Mounted link health:", result["health"])
    if "broken_occurrences" in result:
        print("Broken links:", result["broken_occurrences"])
        print("Distinct broken destinations:", result["distinct_broken_destinations"])
    if "diagnostic_error" in result:
        print("Audit error:", result["diagnostic_error"])
    return 0 if result["health"] == "healthy" else 1


def gate(args):
    if args.report.is_file():
        report = json.loads(args.report.read_text())
    else:
        report = {"health": "unverified", "regression": "unverified"}
    health = report["health"]
    gate_result = report["regression"]
    values = {"health": health, "regression": gate_result}
    if "broken_occurrences" in report:
        values |= {
            "occurrences": report["broken_occurrences"],
            "destinations": report["distinct_broken_destinations"],
        }
    lines = [
        "# Mounted documentation links",
        "",
        f"Rendered-link health: **{health}**.",
        f"Rendered-link regression check: **{gate_result}**.",
    ]
    if "broken_occurrences" in report:
        lines += [
            f"{report['broken_occurrences']} broken occurrences across "
            f"{report['distinct_broken_destinations']} destinations.",
            f"{len(report['ordinary_pages'])} checked ordinary pages. "
            f"{report['html_paths_metadata_only']} other HTML paths indexed by filename.",
        ]
    if "retained_issue_debt" in report:
        published = report["published_baseline_source"]
        lines += [
            f"{report['retained_issue_debt']} retained occurrences from the published baseline "
            f"[{published[:12]}](https://github.com/docxology/codomyrmex/commit/{published}) "
            f"for protected base `{report['protected_base'][:12]}`. "
            "[Tracked documentation issue](https://github.com/docxology/codomyrmex/issues/731).",
            f"{sum(row['occurrences'] for row in report['new_or_increased_findings'])} added or increased broken occurrences.",
        ]
    if "diagnostic_error" in report:
        lines += [
            "",
            "The audit did not verify a protected-base comparison. See the retained JSON and log.",
        ]
    text = "\n".join(lines) + "\n"
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(text)
    if summary_file := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_file).open("a") as stream:
            stream.write(text)
    if output_file := os.environ.get("GITHUB_OUTPUT"):
        with Path(output_file).open("a") as stream:
            stream.writelines(f"{name}={value}\n" for name, value in values.items())
    print(text)
    return 0 if gate_result == "passed" else 1


def main():
    parser = argparse.ArgumentParser(
        description="Measure mounted ordinary links and gate new failures."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("audit")
    collect.add_argument("--current", type=Path, required=True)
    collect.add_argument("--baseline", type=Path, required=True)
    collect.add_argument("--base", required=True)
    collect.add_argument("--baseline-source", default="")
    collect.add_argument("--baseline-sha256", required=True)
    collect.add_argument("--current-source", required=True)
    collect.add_argument("--report", type=Path, required=True)
    check = commands.add_parser("regression")
    check.add_argument("--report", type=Path, required=True)
    check.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(audit(args) if args.command == "audit" else gate(args))


if __name__ == "__main__":
    main()
