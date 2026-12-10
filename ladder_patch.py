# ladder_patch.py -- GRADUATION LADDER install (Travell's order, Dec 9, 2026)
# Changes ONLY the five BANKER lines in desk_rules.txt, in this folder.
# Everything else in the file is left byte-for-byte alone.
# Makes a backup first: desk_rules.txt.bak-preladder
import os, sys, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "desk_rules.txt")

NEW = {
    "TP1_PCT": "50",            # was 25  -- sell half at +50% (1.5x)
    "TP2_PCT": "100",           # was 60  -- sell the rest at +100% (2x)
    "TP2_SELL_FRACTION": "0.5", # was 0.3 -- TP2 sells the other half of the position
    "MAX_HOLD_SECS": "300",     # was 900 -- everything is out by the 5-minute mark
    "TRAIL_PCT": "99",          # was 15  -- trail OFF (the 2x / 5-minute exits run the rest)
}
NOTE = " # GRADUATION LADDER (Travell, Dec 9 2026)"

def main():
    print("GRADUATION LADDER PATCH")
    print("Folder:", HERE)
    if not os.path.exists(PATH):
        print("PROBLEM: desk_rules.txt is not in this folder.")
        print("Put ladder_patch.py inside the MemeDeskV4Live folder, next to desk_rules.txt, and run it again.")
        return 1
    lines = open(PATH, "r", encoding="utf-8", errors="replace").read().splitlines()
    found = {}
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key = s.split("=", 1)[0].strip()
        if key in NEW:
            found[key] = (i, s.split("=", 1)[1].split("#")[0].strip())
    missing = [k for k in NEW if k not in found]
    if missing:
        print("PROBLEM: these lines were not found, so NOTHING was changed:", ", ".join(missing))
        print("Send Orion a photo of this screen.")
        return 1
    bak = PATH + ".bak-preladder"
    if not os.path.exists(bak):
        shutil.copy2(PATH, bak)
        print("Backup saved:", os.path.basename(bak))
    for key, val in NEW.items():
        i, old = found[key]
        lines[i] = "%s = %s%s" % (key, val, NOTE)
        print("  %-18s %s -> %s" % (key, old, val))
    with open(PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    # verify by reading it back
    back = open(PATH, "r", encoding="utf-8", errors="replace").read()
    ok = True
    for key, val in NEW.items():
        want = "%s = %s" % (key, val)
        if want not in back:
            ok = False
            print("VERIFY FAILED for", key)
    if not ok:
        print("PROBLEM: the file did not save right. The backup is untouched. Send Orion a photo.")
        return 1
    print("VERIFIED: the ladder is in the file.")
    print("NEXT STEP: close the meme desk window and start the desk again, so it reads the new rules.")
    print("STOP_PCT stays 12. TP1 still sells half. Stop still moves to entry after TP1.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
