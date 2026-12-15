#!/usr/bin/env python3
"""Static checks for an Artaios POC page (stdlib only).

Usage: python3 check_page.py index.html

Checks the mechanical rules of the artaios-poc-page checklist. It cannot judge design;
it catches the common violations. Exit code 1 if any check fails.
"""
import re
import sys

CSS_VARS = ["--bg", "--surface", "--text", "--muted", "--primary", "--primary-contrast",
            "--border", "--success", "--danger", "--radius"]


def main(path):
    html = open(path, encoding="utf-8").read()
    results = []

    def check(ok, message, warn=False):
        results.append(("PASS" if ok else ("WARN" if warn else "FAIL"), message))

    scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I)
    code = "\n".join(scripts)
    # Checks on behaviour look at code without comments (naive: block comments, and // at line start or after whitespace).
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"(^|\s)//[^\n]*", r"\1", code)

    check(not re.search(r"<script[^>]*\bsrc=", html, re.I), "no external <script src>")
    check(not re.search(r"<link[^>]+rel=[\"']?(stylesheet|preload)", html, re.I), "no external stylesheet or font link")
    check(not re.search(r"https?://(cdn|unpkg|fonts|cdnjs|ajax|code\.jquery)", html, re.I), "no CDN host in the page")
    check(not re.search(r"@import\s+url|url\(\s*[\"']?https?://", html, re.I), "no remote CSS imports or images")
    check(not re.search(r"<img[^>]+src=[\"']?https?://", html, re.I), "no remote images")

    fetches = len(re.findall(r"\bfetch\s*\(", code)) + len(re.findall(r"XMLHttpRequest|navigator\.sendBeacon|new\s+WebSocket|new\s+EventSource", code))
    check(fetches == 1, "exactly one network call site (found %d); it must live in the ARTAIOS CLIENT" % fetches)
    check(re.search(r"\brunAgent\b", code) is not None, "runAgent is defined")
    check(re.search(r"x-api-key", html, re.I) is None, "no x-api-key anywhere in the page")
    check(re.search(r"\b(sk|ak|key)[-_][A-Za-z0-9]{20,}", html) is None, "no key-looking literal")

    for name in ("CONFIG", "ACTIONS", "SAMPLE_DATA", "DEMO_FIXTURES"):
        check(re.search(r"\b(const|let|var)\s+%s\b" % name, code) is not None, "%s is declared" % name)
    check(re.search(r"function\s+render\s*\(|\brender\s*=\s*(async\s*)?\(", code) is not None, "render(state) is declared")
    check(re.search(r"demoMode\s*:", code) is not None, "CONFIG has demoMode")
    m = re.search(r"demoMode\s*:\s*(true|false)", code)
    check(bool(m and m.group(1) == "true"), "demoMode is true in the committed file", warn=True)

    order = [html.find(tag) for tag in ("1. CONFIG", "2. ARTAIOS CLIENT", "3. ACTIONS", "4. STATE", "5. VIEW")]
    check(all(o >= 0 for o in order) and order == sorted(order), "five section banners in order: CONFIG, ARTAIOS CLIENT, ACTIONS, STATE, VIEW")

    ids = re.findall(r"\bid\s*:\s*[\"']([a-z0-9_]+)[\"']", code)
    check(all(re.fullmatch(r"[a-z][a-z0-9_]*", i) for i in ids), "action ids look snake_case")
    for field in ("label", "description", "agent", "input", "output", "apply"):
        check(len(re.findall(r"\b%s\s*:" % field, code)) >= 1, "ACTIONS use the field '%s'" % field)

    check(not re.search(r"\.innerHTML\s*=|\.outerHTML\s*=|insertAdjacentHTML|document\.write", code), "no innerHTML/outerHTML/insertAdjacentHTML/document.write (use textContent)", warn=True)
    check(not re.search(r"\b(alert|confirm|prompt)\s*\(", code), "no alert/confirm/prompt")
    check(not re.search(r"\beval\s*\(|new\s+Function\s*\(", code), "no eval / new Function")
    check(re.search(r"console\.(log|info|debug)\([^)]*(key|agent)", code, re.I) is None, "no logging of keys")

    root = re.search(r":root\s*\{(.*?)\}", html, re.S)
    declared = root.group(1) if root else ""
    for var in CSS_VARS:
        check(re.search(re.escape(var) + r"\s*:", declared) is not None, "CSS variable %s declared in :root" % var)
    check(not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r":root\s*\{.*?\}", "", html, count=1, flags=re.S)), "colours only through CSS variables outside :root", warn=True)
    check(re.search(r"<meta[^>]+viewport", html, re.I) is not None, "viewport meta tag")
    check(re.search(r"focus-visible", html) is not None, "visible focus style (:focus-visible)", warn=True)
    check(re.search(r"<button\b|createElement\(\s*[\"']button[\"']|\bel\(\s*[\"']button[\"']", html + code) is not None, "real <button> elements")

    failures = 0
    for status, message in results:
        print("%-4s %s" % (status, message))
        failures += status == "FAIL"
    print("\n%d failure(s), %d warning(s)" % (failures, sum(1 for s, _ in results if s == "WARN")))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
