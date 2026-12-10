#!/usr/bin/env python3
"""rpc_probe.py - finds out WHY the desk cannot reach its Solana RPC address.
Run me from inside the MemeDeskV4Live folder:  python rpc_probe.py
I never print the address or the key - only the host name and the errors."""
import json
import os
import sys
import traceback
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
WALLET = "DcAS8sKu49zWMaJUoSH9jyek54iMQh92ovmnaCgH9iRp"

import feeds  # the desk's own code, so this reads the file exactly like the desk


def show(label, fn):
    print("---- %s" % label)
    try:
        out = fn()
        print("OK: %s" % str(out)[:300])
        return True
    except Exception:
        print("FAILED - the real error:")
        traceback.print_exc()
        return False


def main():
    url = feeds.rpc_url_from_file(os.path.join(HERE, "rpc_url.txt"))
    if not url:
        print("NO ADDRESS FOUND in rpc_url.txt - the file is missing or has no https:// line.")
        return 1
    host = url.split("/")[2] if "://" in url else "?"
    print("Address host: %s (the full address and key stay hidden)" % host)
    body = {"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [WALLET]}

    # 1. exactly what the desk does at start-up
    show("TEST 1 - the desk's own call, full saved address",
         lambda: feeds.http_json(url, body))

    # 2. raw urllib POST to the full saved address, no wrapping - full error text
    def raw_full():
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"User-Agent": "desk_v4-paper/1.0",
                                              "Content-Type": "application/json",
                                              "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return "HTTP %s: %s" % (r.status, r.read()[:200])
    show("TEST 2 - raw POST, full saved address", raw_full)

    # 3. raw urllib POST to the bare host only (no key) - a 401 here is GOOD news:
    #    it proves the machine + Python + host all talk; the problem is then the
    #    saved address/key itself.
    bare = "https://" + host + "/"

    def raw_bare():
        req = urllib.request.Request(bare, data=json.dumps(body).encode(),
                                     headers={"User-Agent": "desk_v4-paper/1.0",
                                              "Content-Type": "application/json",
                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return "HTTP %s" % r.status
        except urllib.error.HTTPError as e:
            return "HTTP %s (answered - connection works)" % e.code
    show("TEST 3 - raw POST, bare host, no key", raw_bare)

    print("---- done. Photo this whole window and send it to Orion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
