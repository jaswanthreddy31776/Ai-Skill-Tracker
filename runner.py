"""Runs a student's solution against a problem's test cases in a separate Python process.

This is a convenience for LOCAL use, not a hardened sandbox: it uses a timeout, memory/CPU limits (Linux/macOS) and a
temporary folder, but the code can still read files and use the network. It is on by default only when the server is
bound to 127.0.0.1. Set ENABLE_CODE_RUNNER=0/1 to override.
"""
import json
import os
import subprocess
import sys
import tempfile

HARNESS = r'''
import sys, json, io, contextlib
src = open(sys.argv[1]).read()
tests = json.load(open(sys.argv[2]))
fn = sys.argv[3]
out = {}
buf = io.StringIO()
ns = {"__name__": "solution"}
try:
    with contextlib.redirect_stdout(buf):
        exec(compile(src, "solution.py", "exec"), ns)
    f = ns[fn]
except KeyError:
    out = {"error": "Your code must define a function named " + fn}
except BaseException as e:
    out = {"error": type(e).__name__ + ": " + str(e)}
if not out:
    res = []
    for args, expected in tests:
        try:
            with contextlib.redirect_stdout(buf):
                got = f(*json.loads(json.dumps(args)))
            got = json.loads(json.dumps(got))
            res.append({"ok": got == expected, "args": repr(args)[:160], "got": repr(got)[:160], "expected": repr(expected)[:160]})
        except BaseException as e:
            res.append({"ok": False, "args": repr(args)[:160], "got": "Error: " + type(e).__name__ + ": " + str(e)[:120], "expected": repr(expected)[:160]})
    out = {"results": res}
out["stdout"] = buf.getvalue()[:1000]
sys.__stdout__.write("\n@@RESULT@@" + json.dumps(out))
'''


def enabled():
    v = os.environ.get("ENABLE_CODE_RUNNER")
    if v is not None:
        return v == "1"
    return os.environ.get("HOST", "127.0.0.1") in ("127.0.0.1", "localhost")


def _limits():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    except Exception:
        pass


def run_code(code, tests, fn="solve", timeout=6):
    if len(code) > 20000:
        return {"error": "Code is too long"}
    with tempfile.TemporaryDirectory() as d:
        open(os.path.join(d, "h.py"), "w").write(HARNESS)
        open(os.path.join(d, "s.py"), "w").write(code)
        open(os.path.join(d, "t.json"), "w").write(json.dumps(tests))
        try:
            p = subprocess.run([sys.executable, "-I", os.path.join(d, "h.py"), os.path.join(d, "s.py"), os.path.join(d, "t.json"), fn], cwd=d,
                               capture_output=True, text=True, timeout=timeout, env={"PATH": os.environ.get("PATH", "")},
                               preexec_fn=_limits if os.name == "posix" else None)
        except subprocess.TimeoutExpired:
            return {"error": f"Time limit exceeded ({timeout}s). Check for an infinite loop or a slow approach."}
        marker = p.stdout.rfind("@@RESULT@@")
        if marker < 0:
            return {"error": (p.stderr or "The program crashed without output")[-400:]}
        try:
            return json.loads(p.stdout[marker + 10:])
        except ValueError:
            return {"error": "Could not read the result"}
