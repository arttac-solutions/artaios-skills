#!/usr/bin/env python3
"""Tiny dependency-free client for the Artaios REST API (Python 3.8+, stdlib only).

Usage:
  python3 artaios.py METHOD PATH [BODY] [options]

  METHOD   GET, POST, PATCH, PUT or DELETE
  PATH     path below the base URL, e.g. /api/v1/agent/  (keep the trailing slash
           on /api/v1/agent/... paths; a query string may be part of the path)
  BODY     JSON text, or @file.json to read a file, or - to read stdin.
           With --yaml-field NAME the body is {NAME: <text of the file/stdin>}.

Options:
  -q, --query KEY=VALUE   add a query parameter (repeatable)
  --origin URL            send an Origin header (to test a public agent) and send
                          NO API key; use with --query agent_key=...
  --yaml-field NAME       wrap the BODY text as a JSON string under NAME
                          (for POST /api/v1/agent/{id}/import_yaml/ use: yaml_content)
  --timeout SECONDS       default 180 (execute runs the agent to completion)
  --raw                   print the response body as received, without re-indenting

Environment:
  ARTAIOS_API_KEY    required unless --origin is used. Never printed by this script.
  ARTAIOS_BASE_URL   default https://api.artaios.ai

Output: the response body on stdout; "HTTP <status>" on stderr.
Exit code: 0 for 2xx/3xx, 1 for HTTP errors, 2 for usage or network errors.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://api.artaios.ai"


def fail(message, code=2):
    print(message, file=sys.stderr)
    sys.exit(code)


def parse_args(argv):
    positional, queries = [], []
    opts = {"origin": None, "yaml_field": None, "timeout": 180.0, "raw": False}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-q", "--query"):
            i += 1
            if i >= len(argv) or "=" not in argv[i]:
                fail("--query needs KEY=VALUE")
            key, value = argv[i].split("=", 1)
            queries.append((key, value))
        elif arg == "--origin":
            i += 1
            opts["origin"] = argv[i] if i < len(argv) else fail("--origin needs a URL")
        elif arg == "--yaml-field":
            i += 1
            opts["yaml_field"] = argv[i] if i < len(argv) else fail("--yaml-field needs a name")
        elif arg == "--timeout":
            i += 1
            try:
                opts["timeout"] = float(argv[i])
            except (IndexError, ValueError):
                fail("--timeout needs a number")
        elif arg == "--raw":
            opts["raw"] = True
        elif arg in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        elif arg == "-" or not arg.startswith("-"):
            positional.append(arg)
        else:
            fail("unknown option: " + arg)
        i += 1
    return positional, queries, opts


def read_body(spec, yaml_field):
    if spec is None:
        return None
    if spec == "-":
        text = sys.stdin.read()
    elif spec.startswith("@"):
        with open(spec[1:], "r", encoding="utf-8") as handle:
            text = handle.read()
    else:
        text = spec
    if yaml_field:
        return json.dumps({yaml_field: text}).encode("utf-8")
    try:
        json.loads(text)
    except ValueError as exc:
        fail("BODY is not valid JSON: %s" % exc)
    return text.encode("utf-8")


def main(argv):
    positional, queries, opts = parse_args(argv)
    if len(positional) < 2 or len(positional) > 3:
        fail(__doc__)
    method, path = positional[0].upper(), positional[1]
    if method not in ("GET", "POST", "PATCH", "PUT", "DELETE"):
        fail("METHOD must be GET, POST, PATCH, PUT or DELETE")
    body = read_body(positional[2] if len(positional) == 3 else None, opts["yaml_field"])

    base = os.environ.get("ARTAIOS_BASE_URL", DEFAULT_BASE).rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    url = base + path
    if queries:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(queries)

    headers = {"Accept": "application/json", "User-Agent": "artaios-skills/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    key = os.environ.get("ARTAIOS_API_KEY", "")
    if opts["origin"]:
        headers["Origin"] = opts["origin"]  # public-agent test: agent_key query, no API key
    elif key:
        headers["x-api-key"] = key
    else:
        fail("ARTAIOS_API_KEY is not set (ask the user to export it; do not ask them to paste it into files).")

    request = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=opts["timeout"]) as response:
            status, payload = response.status, response.read()
    except urllib.error.HTTPError as err:
        status, payload = err.code, err.read()
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        fail("request failed: %s" % err)

    text = payload.decode("utf-8", errors="replace")
    if key:
        text = text.replace(key, "***")  # never echo the key
    print("HTTP %d" % status, file=sys.stderr)
    if text:
        if not opts["raw"]:
            try:
                text = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
            except ValueError:
                pass
        print(text)
    sys.exit(0 if status < 400 else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
