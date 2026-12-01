"""The capability path must never reach a log handler (run: python -m pytest tests or python tests/test_log_masking.py)."""
import logging, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.logmask import MASK, install

SECRET = "mcp-" + "0" * 32  # placeholder of the real shape, not a real path


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(self.format(record))


def run(logger_name, msg, *args):
    log = logging.getLogger(logger_name)
    log.setLevel(logging.INFO)
    cap = Capture()
    log.addHandler(cap)
    try:
        log.info(msg, *args)
    finally:
        log.removeHandler(cap)
    return cap.lines[-1]


install(SECRET)


def test_uvicorn_access_args_masked():
    # uvicorn.access logs: '%s - "%s %s HTTP/%s" %d' with the path as an argument
    line = run("uvicorn.access", '%s - "%s %s HTTP/%s" %d', "203.0.113.5:0", "POST", f"/{SECRET}/mcp", "1.1", 200)
    assert SECRET not in line and f"/{MASK}/mcp" in line


def test_uvicorn_access_query_stripped():
    line = run("uvicorn.access", '%s - "%s %s HTTP/%s" %d', "203.0.113.5:0", "GET",
               "/oauth/authorize?state=STATE123&code_challenge=CHAL123&redirect_uri=x", "1.1", 302)
    assert "STATE123" not in line and "CHAL123" not in line and "/oauth/authorize?<3 params>" in line


def test_gateway_request_log_masked():
    line = run("gemini-proxmox", f"HTTP GET /.well-known/oauth-protected-resource/{SECRET}/mcp -> 200 [Client: x] [UA: y]")
    assert SECRET not in line and MASK in line


def test_other_capability_paths_masked_by_pattern():
    # a stale client still sending an old path, or a guess: never logged in plain text
    from app.logmask import OTHER_MASK
    old = "mcp-" + "ab" * 16
    line = run("gemini-proxmox", f"HTTP POST /{old}/mcp -> 404 [Client: x] [UA: y] [Auth: none]")
    assert old not in line and f"/{OTHER_MASK}/mcp" in line
    line = run("uvicorn.access", '%s - "%s %s HTTP/%s" %d', "203.0.113.5:0", "POST", f"/{old}/mcp", "1.1", 404)
    assert old not in line and f"/{OTHER_MASK}/mcp" in line
    # the current path keeps its own placeholder
    line = run("gemini-proxmox", f"HTTP POST /{SECRET}/mcp -> 200 [Client: x] [UA: y] [Auth: none]")
    assert SECRET not in line and f"/{MASK}/mcp" in line and OTHER_MASK not in line


def test_pattern_masking_without_configured_secret():
    from app.logmask import mask_secret, OTHER_MASK
    assert mask_secret("GET /mcp-" + "f" * 32 + "/mcp", "") == f"GET /{OTHER_MASK}/mcp"


def test_short_default_path_untouched():
    from app.logmask import mask_secret
    assert mask_secret("POST /mcp/mcp", "mcp") == "POST /mcp/mcp"


def test_other_logger_not_filtered_but_unaffected():
    line = run("some.other", "nothing secret here")
    assert line == "nothing secret here"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
