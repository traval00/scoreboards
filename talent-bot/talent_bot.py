#!/usr/bin/env python3
"""
LOGIQ Talent Scout Bot v1 - companion to the LOGIQ micro-purchase machine v1.1.

What it does (read-only, no logins, no keys, standard library only):
  1. SCOUT   public GitHub profiles and public Reddit [For Hire] style posts
             for real cybersecurity people (Kentucky / nearby / US remote).
  2. MANUAL  lets Ariel type or paste people she found by hand (a LinkedIn
             URL she copied while browsing is just stored text - nothing is
             ever fetched from LinkedIn).
  3. SCORE   0-100 against LOGIQ's five cyber service lanes, location, public
             cert mentions, and public contactability.
  4. CARD    a 7-item screening card per person (same checklist as the growth
             machine) plus the official issuer links to check certs.
  5. SYNC    writes approved / high-scoring people into growth/talent.json in
             the growth machine's exact format (status "found"), so they show
             up at once in start_logiq.bat menu 41 "list talent".
  6. DRAFTS  plain-English 1099 intro drafts. NOTHING IS EVER SENT.

NEVER: invents a person, logs in, scrapes behind a login, messages anyone,
claims SAM / HUBZone / an Active LLC, or asks for an SSN, EIN or password.
Certs found in a public bio are CLAIMS - they are only checked on the
issuer's own site.

Run:  python talent_bot.py            (menu)
      python talent_bot.py scout | bench | sync | drafts | add | paste |
                           import-csv FILE | approve ID | reject ID |
                           report | selftest
"""

import csv
import datetime
import html
import importlib.util
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

VERSION = "1.0"
HERE = os.path.dirname(os.path.abspath(__file__))

# Same values the growth machine uses (we read the real ones from
# growth/growth_machine.py when it is present; these are the fallbacks).
FALLBACK_CHECKLIST = [
    "certs_verified_on_issuer_portal",
    "baseline_cert_for_role",
    "experience_3_to_5_years",
    "clearance_already_held",
    "technical_screen_passed",
    "background_check_done",
    "resume_honest_no_inflation",
]
FALLBACK_ROLES = ["pen tester", "red team", "SOC", "GRC"]
FALLBACK_CLEARANCES = ["none", "public trust", "Secret", "TS"]

CHECKLIST_HELP = {
    "certs_verified_on_issuer_portal": "Check every cert on the ISSUER's own site (links below). Never the resume's word.",
    "baseline_cert_for_role": "Security+ baseline; CEH/PenTest+ for testing; OSCP for red team.",
    "experience_3_to_5_years": "3-5+ years of real experience for mid-level roles. Ask for specifics.",
    "clearance_already_held": "LOGIQ cannot sponsor a fresh clearance. Record only what the person states; the prime verifies.",
    "technical_screen_passed": "A paid senior tester interviews them before a first placement.",
    "background_check_done": "A background check (for example Checkr) with the person's written OK.",
    "resume_honest_no_inflation": "Compare resume, public profile, and certs. One inflated placement kills a prime relationship.",
}

# Official issuer verification pages (checked Dec 9, 2026).
ISSUER_LINKS = {
    "CompTIA": ("CompTIA (Security+, CySA+, PenTest+, Network+)",
                "https://verify.comptia.org/",
                "Needs the person's verification code from their certificate."),
    "OffSec": ("OffSec (OSCP, OSEP, OSWE)",
               "https://help.offsec.com/hc/en-us/articles/360040160152-How-do-I-verify-someone-s-certification",
               "Use the QR code / Accredible link on their certificate, or ask OffSec with their full name and OSID."),
    "ISC2": ("ISC2 (CISSP)",
             "https://www.isc2.org/MemberVerification",
             "Needs their last name and ISC2 member ID."),
    "Microsoft": ("Microsoft (AZ-500, SC-200, other role certs)",
                  "https://learn.microsoft.com/en-us/credentials/",
                  "Ask them to share their Microsoft Learn credentials/transcript link; verify on learn.microsoft.com."),
    "AWS": ("AWS (AWS Security Specialty)",
            "https://aws.amazon.com/verification",
            "Needs their AWS validation number."),
    "EC-Council": ("EC-Council (CEH)",
                   "https://aspen.eccouncil.org/verify",
                   "Needs their certificate number."),
    "ISACA": ("ISACA (CISM)",
              "https://www.isaca.org/credentialing/verify-a-certification",
              "Follow the page's steps for the person's name / ID."),
    "GIAC": ("GIAC (GPEN, GCIH)",
             "https://www.giac.org/",
             "Use the 'Verify a certificate' / certification search on giac.org."),
}
CERT_ISSUER = {
    "Security+": "CompTIA", "CySA+": "CompTIA", "PenTest+": "CompTIA", "Network+": "CompTIA",
    "OSCP": "OffSec", "OSEP": "OffSec", "OSWE": "OffSec",
    "CISSP": "ISC2",
    "AZ-500": "Microsoft", "SC-200": "Microsoft",
    "AWS Security": "AWS",
    "CEH": "EC-Council",
    "CISM": "ISACA",
    "GPEN": "GIAC", "GCIH": "GIAC",
}
CERT_PATTERNS = [
    ("OSCP", r"\boscp\b"), ("OSEP", r"\bosep\b"), ("OSWE", r"\boswe\b"),
    ("CISSP", r"\bcissp\b"),
    ("Security+", r"\bsecurity\s?\+|\bsec\s?\+|\bcomptia security\b"),
    ("CySA+", r"\bcysa\s?\+?"), ("PenTest+", r"\bpentest\s?\+|\bpen\s?test\s?\+"),
    ("Network+", r"\bnetwork\s?\+"),
    ("AZ-500", r"\baz-?500\b"), ("SC-200", r"\bsc-?200\b"),
    ("AWS Security", r"\baws (?:certified )?security(?: specialty)?\b"),
    ("CEH", r"\bceh\b|\bcertified ethical hacker\b"),
    ("CISM", r"\bcism\b"), ("GPEN", r"\bgpen\b"), ("GCIH", r"\bgcih\b"),
]

BENCH_STATUSES = ["new", "approved", "rejected", "synced"]

SKIP_RECHECK_DAYS = 30  # profiles that were not a fit are not re-read for this long (saves GitHub's rate limit)

USER_AGENT_FALLBACK = "LOGIQ-TalentBot/1.0 (read-only public lookup; contact: LOGIQ Investment Group LLC)"


# ====================================================================== utils

class BotError(Exception):
    """A plain-English problem. Message is safe to show Traval or Ariel."""


def ensure_utf8_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def today_iso():
    return datetime.date.today().isoformat()


def pretty_date(d=None):
    """'Dec 9, 2026', built by hand so it works the same on every Windows PC."""
    d = d or datetime.date.today()
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return "%s %d, %d" % (months[d.month - 1], d.day, d.year)


def atomic_write_text(path, text, retries=10):
    """Temp file + os.replace, retried - a locked file must not kill the run."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    last = None
    for attempt in range(retries):
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, path)
            return
        except OSError as e:
            last = e
            time.sleep(0.2 * (attempt + 1))
    raise BotError("Could not save %s after %d tries. Another program (Excel, OneDrive, "
                   "antivirus) may have it open. Close it and run again - nothing was "
                   "lost. (Details: %s)" % (os.path.basename(path), retries, last))


def atomic_write_json(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise BotError("I could not read %s (%s). The file may be damaged. Nothing was "
                       "changed." % (os.path.basename(path), e))


def deep_merge(base, over):
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(root):
    """Reads talent_config.json. A broken file never stops the bot - we say so
    and fall back to the safe built-in basics."""
    path = os.path.join(root, "talent_config.json")
    shipped = os.path.join(HERE, "talent_config.json")
    cfg = None
    for p in (path, shipped):
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8-sig") as f:
                    cfg = json.load(f)
                break
            except (OSError, ValueError) as e:
                print("NOTE: talent_config.json could not be read (%s). Using safe built-in "
                      "defaults instead. Fix the file (a missing comma or quote?) to use your "
                      "own settings." % e)
    if cfg is None:
        cfg = dict(MINIMAL_DEFAULTS)
    else:
        cfg = deep_merge(MINIMAL_DEFAULTS, cfg)
    return cfg


MINIMAL_DEFAULTS = {
    "user_agent": USER_AGENT_FALLBACK,
    "timeout_seconds": 12,
    "github": {"enabled": True, "queries": ["location:Kentucky cybersecurity"], "queries_per_run": 3,
               "results_per_query": 10, "max_profiles_per_run": 20,
               "pause_seconds_between_searches": 7, "pause_seconds_between_profiles": 1},
    "reddit": {"enabled": True, "feeds": [{"subreddit": "forhire", "mode": "forhire"}],
               "posts_per_feed": 50, "pause_seconds_between_feeds": 3},
    "thresholds": {"keep_score": 20, "sync_score": 40},
    "score_weights": {"lanes": 35, "certs": 25, "location": 20, "contact": 15, "availability": 5},
    "lanes": {
        "Vulnerability / Perimeter Check": {"role": "pen tester", "keywords": ["vulnerability", "pentest", "penetration test"]},
        "SOC / SIEM Monitoring": {"role": "SOC", "keywords": ["soc", "siem", "incident response"]},
    },
    "red_team_words": ["red team"],
    "general_cyber_words": ["cybersecurity", "infosec", "security"],
    "it_words": ["sysadmin", "network"],
    "entry_level_words": ["student", "aspiring"],
    "cert_points": {"OSCP": 12, "CISSP": 10, "Security+": 8, "CEH": 6, "CySA+": 6, "PenTest+": 6,
                    "AZ-500": 6, "AWS Security": 6, "Network+": 3},
    "location_points": {"kentucky": 20, "bordering_state": 14, "other_us": 9, "remote_or_unclear_country": 6},
    "kentucky_cities": ["louisville", "lexington"],
    "bordering_states": ["tennessee", "ohio", "indiana", "illinois", "missouri", "west virginia", "virginia"],
    "bordering_abbrev": ["tn", "oh", "in", "il", "mo", "wv", "va"],
    "outreach": {"sender_name": "Travell Evans", "company": "LOGIQ Investment Group LLC",
                 "reply_note": "Reply here, or tell me to stop and I will."},
}

US_STATES = [
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
    "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky",
    "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico",
    "new york", "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania",
    "rhode island", "south carolina", "south dakota", "tennessee", "texas", "utah", "vermont",
    "virginia", "washington", "west virginia", "wisconsin", "wyoming", "district of columbia",
]
US_ABBREV = ("al ak az ar ca co ct de fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj "
             "nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy dc").split()


# ====================================================================== paths

class Paths:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.data = os.path.join(self.root, "talent_bot_data")
        self.bench = os.path.join(self.data, "bench.json")
        self.drafts = os.path.join(self.data, "drafts")
        self.cards = os.path.join(self.data, "cards")
        self.report_html = os.path.join(self.data, "talent_bench_report.html")
        self.report_md = os.path.join(self.data, "talent_bench_report.md")
        self.growth_dir = os.path.join(self.root, "growth")
        self.talent = os.path.join(self.growth_dir, "talent.json")
        self.logiq_config = os.path.join(self.root, "config.json")


def logiq_active(paths):
    """True ONLY when config.json says LOGIQ_ACTIVE is exactly true.
    Anything missing, unreadable, or odd counts as false."""
    try:
        with open(paths.logiq_config, "r", encoding="utf-8-sig") as f:
            return json.load(f).get("LOGIQ_ACTIVE") is True
    except (OSError, ValueError, AttributeError):
        return False


def growth_constants(paths):
    """Real checklist / roles / clearances from growth_machine.py if present."""
    gm = os.path.join(paths.growth_dir, "growth_machine.py")
    if os.path.exists(gm):
        try:
            spec = importlib.util.spec_from_file_location("logiq_growth_machine_ro", gm)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return (list(mod.SCREENING_CHECKLIST), list(mod.TALENT_ROLES), list(mod.TALENT_CLEARANCES))
        except Exception:
            pass
    return (list(FALLBACK_CHECKLIST), list(FALLBACK_ROLES), list(FALLBACK_CLEARANCES))


# ====================================================================== http

class FetchError(Exception):
    pass


def default_fetch(url, headers=None, timeout=12):
    """GET one public URL. Returns (status_code, body_text, response_headers).
    HTTP errors come back as a status code; network trouble raises FetchError."""
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return resp.status, body, dict(resp.headers.items())
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return e.code, body, dict(e.headers.items()) if e.headers else {}
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise FetchError("could not reach %s (%s)" % (urllib.parse.urlparse(url).netloc or url, e))


# ====================================================================== text helpers

def clean_text(s):
    if not s:
        return ""
    s = html.unescape(str(s))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def word_in(text, word):
    """Whole-word / phrase match, case-insensitive."""
    return re.search(r"(?<![a-z0-9])" + re.escape(word.lower()) + r"(?![a-z0-9])", text.lower()) is not None


def norm_name(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def norm_url(u):
    if not u:
        return ""
    u = u.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", u, re.I):
        u = "https://" + u
    p = urllib.parse.urlparse(u)
    host = p.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/").lower()
    return host + path


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40] or "person"


def find_certs(text):
    found = []
    low = text.lower()
    for canon, pat in CERT_PATTERNS:
        if re.search(pat, low):
            found.append(canon)
    return found


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+")


def find_clearance(text):
    low = text.lower()
    if re.search(r"ts\s*/\s*sci|top secret", low):
        return "TS"
    if re.search(r"secret\s+(?:security\s+)?clearance|clearance[:\s]+(?:active\s+)?secret|active secret\b", low):
        return "Secret"
    if re.search(r"public trust", low):
        return "public trust"
    return "none"


def find_years(text):
    m = re.search(r"(\d{1,2})\s*\+?\s*(?:years|yrs)\b", text.lower())
    if m:
        v = int(m.group(1))
        if 0 < v < 50:
            return v
    return None


# ====================================================================== scoring

def match_lanes(text, cfg):
    """Returns {lane: hit_count} for lanes with at least one keyword hit."""
    out = {}
    for lane, spec in cfg["lanes"].items():
        n = sum(1 for kw in spec["keywords"] if word_in(text, kw))
        if n:
            out[lane] = n
    return out


def location_points(location_text, cfg, extra_text=""):
    """Returns (points, label). Looks at the location field first."""
    pts = cfg["location_points"]
    loc = (location_text or "").lower()
    ext = (extra_text or "").lower()

    def has_state_abbrev(text, abbrevs):
        return any(re.search(r"(?:,|\s)\s*" + a + r"\b(?!\w)", text) for a in abbrevs if text)

    def kentucky(text):
        if re.search(r"\bkentucky\b", text) or re.search(r"(?:,|\s)ky\b", text) or text.strip() == "ky":
            return True
        return any(c in text for c in cfg["kentucky_cities"])

    if loc:
        if kentucky(loc):
            return pts["kentucky"], "Kentucky"
        if any(word_in(loc, s) for s in cfg["bordering_states"]) or \
                any(re.search(r",\s*" + a + r"\b", loc) for a in cfg["bordering_abbrev"]):
            return pts["bordering_state"], "bordering state"
        if any(word_in(loc, s) for s in US_STATES) or any(re.search(r",\s*" + a + r"\b", loc) for a in US_ABBREV) \
                or re.search(r"\b(usa|u\.s\.a?\.?|united states)\b", loc):
            return pts["other_us"], "elsewhere in the US"
        if "remote" in loc:
            return pts["remote_or_unclear_country"], "remote"
    if ext:
        if re.search(r"\bkentucky\b|,\s*ky\b", ext):
            return pts["kentucky"], "Kentucky (stated in post)"
        if re.search(r"\b(us only|u\.s\. only|usa|united states|us-based|us based|us remote|remote \(us\)|remote us)\b", ext):
            return pts["other_us"], "US (stated in post)"
        if re.search(r"\bremote\b", ext):
            return pts["remote_or_unclear_country"], "remote (stated in post)"
    return 0, "location not stated"


def score_candidate(c, cfg):
    """Returns (score 0-100, breakdown dict, lanes list, role). Pure function."""
    w = cfg["score_weights"]
    text = " ".join([c.get("name", ""), c.get("bio", ""), c.get("company", ""), c.get("post_title", ""),
                     c.get("post_text", ""), c.get("skills", ""), c.get("notes", "")])
    lane_hits = match_lanes(text, cfg)
    general = any(word_in(text, g) for g in cfg["general_cyber_words"])
    it_only = any(word_in(text, g) for g in cfg["it_words"])

    # lanes
    if lane_hits:
        ordered = sorted(lane_hits.items(), key=lambda kv: (-kv[1], kv[0]))
        best_n = ordered[0][1]
        lane_pts = min(20, 8 + 4 * best_n) + 5 * (len(ordered) - 1)
        lanes = [k for k, _ in ordered]
        role = cfg["lanes"][lanes[0]]["role"]
        if role == "pen tester" and any(word_in(text, rw) for rw in cfg["red_team_words"]):
            role = "red team"
    elif general:
        lane_pts, lanes, role = 8, ["General security (no specific lane stated)"], "SOC"
    elif it_only:
        lane_pts, lanes, role = 3, ["General IT / network (no security lane stated)"], "SOC"
    else:
        lane_pts, lanes, role = 0, [], "SOC"
    lane_pts = min(w["lanes"], lane_pts)

    # certs (claims only)
    certs = sorted(set(c.get("certs") or []) | set(find_certs(text)), key=lambda x: x.lower())
    cert_pts = min(w["certs"], sum(cfg["cert_points"].get(x, 0) for x in certs))

    # location
    loc_pts, loc_label = location_points(c.get("location", ""), cfg, c.get("post_text", "") + " " + c.get("post_title", ""))
    loc_pts = min(w["location"], loc_pts)

    # contactability: email 8, website 4, a public handle/profile 3
    contact_pts = 0
    if c.get("email"):
        contact_pts += 8
    if c.get("website"):
        contact_pts += 4
    if c.get("handle") or c.get("url"):
        contact_pts += 3
    contact_pts = min(w["contact"], contact_pts)

    # availability signal
    avail_text = (c.get("post_title", "") + " " + c.get("post_text", "") + " " + c.get("bio", "") + " " + c.get("notes", "")).lower()
    avail = bool(c.get("hireable")) or any(
        p in avail_text for p in ("for hire", "available for", "open to work", "open to contract", "freelance",
                                  "1099", "contract work", "looking for contract"))
    avail_pts = w["availability"] if avail else 0

    # entry-level penalty (LOGIQ wants 3-5+ years)
    pen = 0
    if any(word_in(text, e) for e in cfg["entry_level_words"]):
        pen = -10

    total = max(0, min(100, lane_pts + cert_pts + loc_pts + contact_pts + avail_pts + pen))
    breakdown = {"lanes": lane_pts, "certs": cert_pts, "location": loc_pts, "location_label": loc_label,
                 "contact": contact_pts, "availability": avail_pts, "entry_level_penalty": pen}
    return total, breakdown, lanes, role, certs


# ====================================================================== bench store

def empty_bench():
    return {"version": 1, "updated": "", "candidates": [], "github_query_cursor": 0, "last_scout": {},
            "github_skipped": {}}


def load_bench(paths):
    b = read_json(paths.bench, None)
    if b is None:
        return empty_bench()
    if not isinstance(b, dict) or "candidates" not in b:
        raise BotError("talent_bot_data\\bench.json does not look right. Nothing was changed. "
                       "Rename it to bench.json.bad and run again to start a fresh bench.")
    b.setdefault("github_query_cursor", 0)
    b.setdefault("last_scout", {})
    b.setdefault("github_skipped", {})
    return b


def save_bench(paths, bench):
    bench["updated"] = today_iso()
    atomic_write_json(paths.bench, bench)


def keys_for(c):
    keys = []
    if c.get("source") == "github" and c.get("handle"):
        keys.append("github:" + c["handle"].lower())
    if c.get("source") == "reddit" and c.get("handle"):
        keys.append("reddit:" + c["handle"].lower().lstrip("/").replace("u/", ""))
    if c.get("url"):
        keys.append("url:" + norm_url(c["url"]))
    for extra in c.get("extra_urls") or []:
        keys.append("url:" + norm_url(extra))
    if c.get("email"):
        keys.append("email:" + c["email"].lower())
    nm = c.get("name", "")
    if len(nm.split()) >= 2 and not nm.lower().startswith("u/"):
        keys.append("name:" + norm_name(nm))
    return sorted(set(k for k in keys if k and not k.endswith(":")))


def next_bench_id(bench):
    n = 0
    for r in bench["candidates"]:
        m = re.match(r"B(\d+)$", str(r.get("id", "")))
        if m:
            n = max(n, int(m.group(1)))
    return "B%03d" % (n + 1)


def finalize(c, cfg):
    """Fills score / lanes / role / certs / clearance / years on a raw candidate."""
    text = " ".join([c.get("bio", ""), c.get("post_title", ""), c.get("post_text", ""), c.get("skills", ""), c.get("notes", "")])
    c["certs"] = sorted(set(c.get("certs") or []) | set(find_certs(text)), key=lambda x: x.lower())
    if not c.get("clearance") or c.get("clearance") == "none":
        c["clearance"] = find_clearance(text)
    if c.get("years") in (None, ""):
        c["years"] = find_years(text)
    total, breakdown, lanes, role, certs = score_candidate(c, cfg)
    c["score"], c["breakdown"], c["lanes"], c["role"], c["certs"] = total, breakdown, lanes, role, certs
    c["keys"] = keys_for(c)
    return c


def upsert(bench, cand, cfg, want_record=False):
    """Adds or merges one candidate. Returns 'added' or 'updated' (and the
    bench record when want_record is True). Never creates a duplicate: any
    shared handle / URL / email / full name merges into the existing person."""
    cand = finalize(cand, cfg)
    mine = set(cand["keys"])
    for r in bench["candidates"]:
        if mine & set(r.get("keys", [])):
            # merge: keep the status/approval humans set; fill in new facts
            for f in ("name", "bio", "location", "company", "website", "email", "post_title", "post_text",
                      "post_url", "hireable", "contact_route", "skills"):
                if cand.get(f) and not r.get(f):
                    r[f] = cand[f]
            if cand.get("bio") and cand.get("source") == r.get("source"):
                r["bio"] = cand["bio"]
            r["certs"] = sorted(set(r.get("certs") or []) | set(cand["certs"]), key=lambda x: x.lower())
            if cand["source"] != r.get("source"):
                r["also_seen_on"] = sorted(set(r.get("also_seen_on", [])) | {cand["source"]})
            extra = set(r.get("extra_urls") or [])
            if cand.get("url") and cand["url"] != r.get("url"):
                extra.add(cand["url"])
            r["extra_urls"] = sorted(extra)
            r["last_seen"] = today_iso()
            if cand.get("status") == "approved" and r.get("status") == "new":
                r["status"] = "approved"
            if r.get("clearance", "none") == "none" and cand.get("clearance", "none") != "none":
                r["clearance"] = cand["clearance"]
            if not r.get("years") and cand.get("years"):
                r["years"] = cand["years"]
            rescored = finalize(dict(r), cfg)
            for f in ("score", "breakdown", "lanes", "role", "certs"):
                r[f] = rescored[f]
            r["keys"] = sorted(set(r.get("keys", [])) | set(rescored["keys"]) | mine)
            return ("updated", r) if want_record else "updated"
    cand["id"] = next_bench_id(bench)
    cand["status"] = cand.get("status") or "new"
    cand["first_seen"] = today_iso()
    cand["last_seen"] = today_iso()
    bench["candidates"].append(cand)
    return ("added", cand) if want_record else "added"


# ====================================================================== GitHub scout

def github_headers(cfg):
    return {"User-Agent": cfg.get("user_agent") or USER_AGENT_FALLBACK, "Accept": "application/vnd.github+json"}


def github_limited(status, body, headers):
    if status == 429:
        return True
    if status == 403:
        low = (body or "").lower()
        rem = {k.lower(): v for k, v in (headers or {}).items()}.get("x-ratelimit-remaining")
        return "rate limit" in low or "abuse" in low or rem == "0"
    return False


def profile_to_candidate(p):
    """One GitHub /users/<login> JSON -> raw candidate. Only fields GitHub
    publicly returns; nothing invented."""
    login = p.get("login") or ""
    blog = (p.get("blog") or "").strip()
    website = blog if blog else ""
    cand = {
        "source": "github",
        "source_label": "GitHub public profile",
        "handle": login,
        "name": (p.get("name") or "").strip() or login,
        "url": p.get("html_url") or ("https://github.com/" + login),
        "bio": clean_text(p.get("bio")),
        "location": clean_text(p.get("location")),
        "company": clean_text(p.get("company")),
        "email": (p.get("email") or "").strip(),
        "website": website,
        "hireable": bool(p.get("hireable")),
        "public_repos": p.get("public_repos"),
        "contact_route": "",
    }
    if cand["email"]:
        cand["contact_route"] = "Public email on GitHub profile: " + cand["email"]
    elif website:
        cand["contact_route"] = "Website listed on profile: " + website
    else:
        cand["contact_route"] = "No public email. Use the GitHub profile / listed site only if the person invites contact."
    return cand


def has_cyber_signal(c, cfg):
    text = " ".join([c.get("name", ""), c.get("bio", ""), c.get("company", ""), c.get("website", "")])
    if match_lanes(text, cfg) or find_certs(text):
        return True
    return any(word_in(text, g) for g in cfg["general_cyber_words"])


def scout_github(cfg, bench, fetch=default_fetch, sleep=time.sleep, say=print):
    """Public GitHub search + profile lookups. Returns (raw_candidates, report dict)."""
    gh = cfg["github"]
    rep = {"queries_run": 0, "profiles_fetched": 0, "kept": 0, "skipped_no_cyber_signal": 0,
           "already_known": 0, "stopped": ""}
    out = []
    if not gh.get("enabled", True):
        rep["stopped"] = "GitHub scouting is turned off in talent_config.json."
        return out, rep
    queries = list(gh["queries"])
    if not queries:
        rep["stopped"] = "No GitHub queries listed in talent_config.json."
        return out, rep
    n = min(int(gh["queries_per_run"]), len(queries))
    cursor = int(bench.get("github_query_cursor", 0)) % len(queries)
    chosen = [queries[(cursor + i) % len(queries)] for i in range(n)]
    bench["github_query_cursor"] = (cursor + n) % len(queries)
    known = set()
    for r in bench["candidates"]:
        known.update(k for k in r.get("keys", []) if k.startswith("github:"))
    skipped_recent = {}
    for login, when in (bench.get("github_skipped") or {}).items():
        try:
            age = (datetime.date.today() - datetime.date.fromisoformat(when)).days
        except ValueError:
            age = 999
        if age < SKIP_RECHECK_DAYS:
            skipped_recent["github:" + login.lower()] = when
    seen_now = set()
    budget = int(gh["max_profiles_per_run"])
    headers = github_headers(cfg)
    timeout = cfg.get("timeout_seconds", 12)
    for qi, q in enumerate(chosen):
        if rep["profiles_fetched"] >= budget:
            rep["stopped"] = "Reached the per-run profile limit (%d). Run again later for more." % budget
            break
        url = "https://api.github.com/search/users?q=%s&per_page=%d" % (
            urllib.parse.quote(q), int(gh["results_per_query"]))
        try:
            status, body, hdrs = fetch(url, headers, timeout)
        except FetchError as e:
            rep["stopped"] = "Could not reach GitHub (%s). Saved what I already had; try again when the internet is back." % e
            say("  GitHub: " + rep["stopped"])
            break
        rep["queries_run"] += 1
        if github_limited(status, body, hdrs):
            rep["stopped"] = "GitHub says slow down (rate limit). Saved what I found so far. Try again in about an hour."
            say("  GitHub: " + rep["stopped"])
            break
        if status != 200:
            say("  GitHub search '%s' answered code %s - skipping that query." % (q, status))
            continue
        try:
            items = json.loads(body).get("items", [])
        except ValueError:
            say("  GitHub search '%s' gave an unreadable answer - skipping." % q)
            continue
        say("  GitHub search '%s': %d public profile(s)" % (q, len(items)))
        stop = False
        for it in items:
            login = (it.get("login") or "").strip()
            if not login or it.get("type", "User") != "User":
                continue
            k = "github:" + login.lower()
            if k in known or k in seen_now or k in skipped_recent:
                rep["already_known"] += 1
                continue
            if rep["profiles_fetched"] >= budget:
                rep["stopped"] = "Reached the per-run profile limit (%d). Run again later for more." % budget
                stop = True
                break
            seen_now.add(k)
            try:
                st, pb, ph = fetch("https://api.github.com/users/" + urllib.parse.quote(login), headers, timeout)
            except FetchError as e:
                rep["stopped"] = "Lost the connection mid-run (%s). Saved what I had." % e
                stop = True
                break
            rep["profiles_fetched"] += 1
            if github_limited(st, pb, ph):
                rep["stopped"] = "GitHub says slow down (rate limit) after %d profile(s). Saved what I found. Try again in about an hour." % (rep["profiles_fetched"] - 1)
                say("  GitHub: " + rep["stopped"])
                stop = True
                break
            if st != 200:
                continue
            try:
                prof = json.loads(pb)
            except ValueError:
                continue
            cand = profile_to_candidate(prof)
            if not has_cyber_signal(cand, cfg):
                rep["skipped_no_cyber_signal"] += 1
                bench.setdefault("github_skipped", {})[login.lower()] = today_iso()
                continue
            out.append(cand)
            rep["kept"] += 1
            sleep(float(gh.get("pause_seconds_between_profiles", 1)))
        if stop:
            break
        if qi < len(chosen) - 1:
            sleep(float(gh.get("pause_seconds_between_searches", 7)))
    return out, rep


# ====================================================================== Reddit scout

INTENT_PHRASES = ["[for hire]", "for hire", "available for contract", "available for freelance",
                  "available for hire", "open to contract", "open to freelance", "looking for contract",
                  "contract work", "freelance", "1099", "open to work", "available for work"]
HIRING_MARKERS = ["[hiring]", "we are hiring", "we're hiring", "now hiring", "hiring:", "[task]", "looking to hire", "i'm hiring", "i am hiring"]


def parse_reddit_json(text):
    """Reddit listing JSON -> list of post dicts. Raises ValueError if it is not a listing."""
    data = json.loads(text)
    kids = data["data"]["children"]
    posts = []
    for k in kids:
        d = k.get("data", {})
        posts.append({
            "author": d.get("author") or "",
            "title": clean_text(d.get("title")),
            "text": clean_text(d.get("selftext")),
            "flair": clean_text(d.get("link_flair_text")),
            "url": "https://www.reddit.com" + d["permalink"] if d.get("permalink") else "",
            "created": d.get("created_utc"),
        })
    return posts


def parse_reddit_atom(text):
    """Reddit Atom/RSS feed -> list of post dicts. Raises ValueError if not a feed."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError(str(e))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    posts = []
    for e in root.findall("a:entry", ns):
        title = clean_text((e.findtext("a:title", default="", namespaces=ns)))
        content = clean_text((e.findtext("a:content", default="", namespaces=ns)))
        auth = e.find("a:author/a:name", ns)
        author = (auth.text or "") if auth is not None else ""
        author = author.replace("/u/", "").replace("u/", "").strip()
        link = e.find("a:link", ns)
        url = link.get("href") if link is not None else ""
        posts.append({"author": author, "title": title, "text": content, "flair": "", "url": url, "created": None})
    if not posts and root.tag.lower().find("feed") < 0:
        raise ValueError("not an Atom feed")
    return posts


def reddit_post_wanted(p, mode, cfg):
    """Strict filter: only people OFFERING cyber / IT / security services."""
    title = p["title"].lower()
    body = (p["title"] + " " + p["text"]).lower()
    if not p["author"] or p["author"].lower() in ("[deleted]", "automoderator"):
        return False
    if any(m in title for m in HIRING_MARKERS):
        return False
    domain_words = list(cfg["general_cyber_words"]) + list(cfg["it_words"]) + \
        [kw for spec in cfg["lanes"].values() for kw in spec["keywords"]]
    on_topic = any(word_in(body, w) for w in domain_words)
    if not on_topic:
        return False
    if mode == "forhire":
        return ("[for hire]" in title) or ("for hire" in p["flair"].lower()) or title.startswith("for hire")
    # intent mode: must say they are available for contract-ish work
    return any(ph in body for ph in INTENT_PHRASES)


def post_to_candidate(p, subreddit):
    handle = p["author"]
    body = p["title"] + " " + p["text"]
    emails = EMAIL_RE.findall(body)
    urls = [u for u in URL_RE.findall(body) if "reddit.com" not in u.lower() and "redd.it" not in u.lower()]
    cand = {
        "source": "reddit",
        "source_label": "Reddit r/%s public post" % subreddit,
        "handle": handle,
        "name": "u/" + handle,
        "url": "https://www.reddit.com/user/" + handle,
        "post_url": p["url"],
        "post_title": p["title"][:200],
        "post_text": p["text"][:1500],
        "bio": "",
        "location": "",
        "email": emails[0] if emails else "",
        "website": urls[0] if urls else "",
        "contact_route": ("Email stated in their public post: " + emails[0]) if emails else
                         "Reddit message to u/%s (send by hand, only if the post invites contact)" % handle,
        "hireable": True,
    }
    return cand


def scout_reddit(cfg, bench, fetch=default_fetch, sleep=time.sleep, say=print):
    rd = cfg["reddit"]
    rep = {"feeds_ok": 0, "feeds_blocked": 0, "posts_seen": 0, "kept": 0, "notes": []}
    out = []
    if not rd.get("enabled", True):
        rep["notes"].append("Reddit scouting is turned off in talent_config.json.")
        return out, rep
    headers = {"User-Agent": cfg.get("user_agent") or USER_AGENT_FALLBACK,
               "Accept": "application/json, application/atom+xml;q=0.9, */*;q=0.5"}
    timeout = cfg.get("timeout_seconds", 12)
    feeds = rd["feeds"]
    for i, feed in enumerate(feeds):
        sub, mode = feed["subreddit"], feed.get("mode", "intent")
        lim = int(rd.get("posts_per_feed", 50))
        posts, why, reasons = None, "", []
        for url, parser in (("https://www.reddit.com/r/%s/new.json?limit=%d" % (sub, lim), parse_reddit_json),
                            ("https://www.reddit.com/r/%s/new/.rss?limit=%d" % (sub, lim), parse_reddit_atom)):
            try:
                status, body, _h = fetch(url, headers, timeout)
            except FetchError as e:
                reasons.append("could not reach Reddit (%s)" % e)
                break  # no internet: do not hammer the second URL
            if status in (403, 429):
                reasons.append("Reddit refused the automated read (code %s - it blocks some networks and busy times)" % status)
                continue
            if status != 200:
                reasons.append("Reddit answered code %s" % status)
                continue
            try:
                posts = parser(body)
                break
            except (ValueError, KeyError, TypeError):
                reasons.append("Reddit sent something I could not read")
                continue
        if posts is None:
            why = "; ".join(dict.fromkeys(reasons)) or "no answer"
            rep["feeds_blocked"] += 1
            msg = "r/%s skipped: %s. Nothing was invented; try again later or from a home connection." % (sub, why)
            rep["notes"].append(msg)
            say("  Reddit: " + msg)
        else:
            rep["feeds_ok"] += 1
            rep["posts_seen"] += len(posts)
            wanted = [p for p in posts if reddit_post_wanted(p, mode, cfg)]
            say("  Reddit r/%s: %d recent post(s), %d are people offering cyber/IT work" % (sub, len(posts), len(wanted)))
            for p in wanted:
                out.append(post_to_candidate(p, sub))
                rep["kept"] += 1
        if i < len(feeds) - 1:
            sleep(float(rd.get("pause_seconds_between_feeds", 3)))
    return out, rep


# ====================================================================== orchestration

def scout(paths, cfg, fetch=default_fetch, sleep=time.sleep, say=print, sources=("github", "reddit")):
    """Runs the live scouts and saves every REAL result. Returns a summary dict."""
    bench = load_bench(paths)
    summary = {"added": 0, "updated": 0, "github": None, "reddit": None, "below_keep": 0}
    keep = cfg["thresholds"]["keep_score"]
    say("Scouting public sources (read-only, no logins)...")
    batches = []
    if "github" in sources:
        raw, rep = scout_github(cfg, bench, fetch, sleep, say)
        summary["github"] = rep
        batches.append(raw)
    if "reddit" in sources:
        raw, rep = scout_reddit(cfg, bench, fetch, sleep, say)
        summary["reddit"] = rep
        batches.append(raw)
    for raw in batches:
        for cand in raw:
            probe = finalize(dict(cand), cfg)
            if probe["score"] < keep:
                summary["below_keep"] += 1
                if cand.get("source") == "github":
                    bench.setdefault("github_skipped", {})[cand["handle"].lower()] = today_iso()
                continue
            res = upsert(bench, cand, cfg)
            summary[res] += 1
    bench["last_scout"] = {"date": today_iso(), "added": summary["added"], "updated": summary["updated"]}
    save_bench(paths, bench)
    return summary


def print_scout_summary(s, say=print):
    say("")
    say("SCOUT RESULT")
    say("  New people added to the bench: %d" % s["added"])
    say("  Already known, refreshed:      %d" % s["updated"])
    say("  Real but below the keep score: %d (not saved)" % s["below_keep"])
    g, r = s.get("github"), s.get("reddit")
    if g:
        say("  GitHub: %d search(es), %d profile(s) read, %d with a cyber signal, %d skipped (no cyber signal), %d already known"
            % (g["queries_run"], g["profiles_fetched"], g["kept"], g["skipped_no_cyber_signal"], g["already_known"]))
        if g["stopped"]:
            say("          note: " + g["stopped"])
    if r:
        say("  Reddit: %d feed(s) read, %d blocked, %d post(s) seen, %d from people offering cyber/IT work"
            % (r["feeds_ok"], r["feeds_blocked"], r["posts_seen"], r["kept"]))
        for n in r["notes"]:
            say("          note: " + n)
    say("  Every person above came from a real public page. Certs are CLAIMS until checked on the issuer's site.")


def add_manual(paths, cfg, name, url="", skills="", certs="", location="", email="", years=None,
               clearance="none", notes="", say=print):
    """Ariel's hand entry. LinkedIn URLs are stored as text only."""
    name = (name or "").strip()
    if not name:
        raise BotError("A name (or handle) is needed to add someone. Nothing was added.")
    clearance = (clearance or "none").strip()
    _cl, _roles, clearances = growth_constants(paths)
    if clearance not in clearances:
        raise BotError("Clearance must be one of: %s (write only what the person told you). Nothing was added."
                       % ", ".join(clearances))
    if years not in (None, ""):
        try:
            years = int(years)
        except (TypeError, ValueError):
            raise BotError("Years must be a whole number like 4 (or leave it blank). Nothing was added.")
    else:
        years = None
    cert_list = [c.strip() for c in re.split(r"[,;]", certs or "") if c.strip()]
    email = (email or "").strip()
    if email and not EMAIL_RE.fullmatch(email):
        raise BotError("That email does not look right: %s. Nothing was added." % email)
    for bad in ("ssn", "password", "social security"):
        if bad in (notes or "").lower() or bad in (skills or "").lower():
            raise BotError("Do not type sensitive personal details here (SSN, passwords). Nothing was added.")
    src = "manual"
    label = "Added by hand (Ariel/Traval)"
    if url and "linkedin.com" in url.lower():
        label = "Added by hand from a LinkedIn profile the person made public (URL stored as text only)"
    cand = {
        "source": src, "source_label": label, "handle": "", "name": name, "url": (url or "").strip(),
        "bio": "", "skills": skills or "", "location": location or "", "email": email, "website": "",
        "certs": cert_list, "years": years, "clearance": clearance, "notes": notes or "",
        "contact_route": ("Email given: " + email) if email else
                         ("Profile: " + url.strip() if url else "No contact route yet - ask the person directly."),
        "status": "approved",
    }
    # manual cert text may carry canonical names in free form
    cand["certs"] = sorted(set(cand["certs"]) | set(find_certs(" ".join([skills or "", certs or "", notes or ""]))),
                           key=lambda x: x.lower())
    bench = load_bench(paths)
    res, rec = upsert(bench, cand, cfg, want_record=True)
    save_bench(paths, bench)
    say("%s: %s (%s, score %s). Marked approved because a person added them." % (
        "Added" if res == "added" else "Already on the bench - details merged", name, rec["id"], rec["score"]))
    return res, rec


def parse_paste_line(line):
    """'Name | URL | skills | certs | location | email' (extra bars ignored)."""
    parts = [p.strip() for p in line.split("|")]
    parts += [""] * (6 - len(parts))
    return dict(name=parts[0], url=parts[1], skills=parts[2], certs=parts[3], location=parts[4], email=parts[5])


def import_csv(paths, cfg, csv_path, say=print):
    """Columns (any order, header row required): name,url,skills,certs,location,email,years,clearance,notes"""
    if not os.path.exists(csv_path):
        raise BotError("I could not find the file %s. Check the spelling and try again." % csv_path)
    added = updated = bad = 0
    try:
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    except (OSError, csv.Error, UnicodeDecodeError) as e:
        raise BotError("I could not read that CSV (%s). Save it as plain CSV (UTF-8) and try again." % e)
    for row in rows:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            res, _ = add_manual(paths, cfg, row.get("name", ""), row.get("url", ""), row.get("skills", ""),
                                row.get("certs", ""), row.get("location", ""), row.get("email", ""),
                                row.get("years") or None, row.get("clearance") or "none", row.get("notes", ""),
                                say=lambda *_a, **_k: None)
            if res == "added":
                added += 1
            else:
                updated += 1
        except BotError as e:
            bad += 1
            say("  Skipped a row (%s): %s" % (row.get("name") or "no name", e))
    say("CSV import: %d added, %d merged into existing, %d skipped." % (added, updated, bad))
    return added, updated, bad


def set_status(paths, bid, status):
    if status not in ("approved", "rejected", "new"):
        raise BotError("Status must be approved, rejected or new.")
    bench = load_bench(paths)
    for r in bench["candidates"]:
        if r["id"].lower() == bid.lower():
            if r["status"] == "synced":
                raise BotError("%s is already in the growth machine queue (%s). Move them with menu 41 there."
                               % (r["id"], r.get("synced_id", "")))
            r["status"] = status
            save_bench(paths, bench)
            return r
    raise BotError("No bench entry with id %s. Use option 2 to see the ids." % bid)


# ====================================================================== sync into growth machine

def person_label(c):
    if c["source"] == "github":
        return "%s (github: %s)" % (c["name"], c["handle"]) if c["name"].lower() != c["handle"].lower() else "github: %s" % c["handle"]
    if c["source"] == "reddit":
        return "%s (Reddit)" % c["name"]
    return c["name"]


def eligible_for_sync(c, cfg):
    if c.get("status") in ("rejected", "synced"):
        return False
    return c.get("status") == "approved" or c["score"] >= cfg["thresholds"]["sync_score"]


def sync_to_growth(paths, cfg, say=print):
    """Writes eligible bench people into growth/talent.json (status 'found')
    in the growth machine's exact record shape. Never changes existing records."""
    checklist, roles, clearances = growth_constants(paths)
    if not os.path.isdir(paths.growth_dir):
        raise BotError("I can't find the growth folder next to this program (%s). Put talent_bot.py in the "
                       "same folder as start_logiq.bat (C:\\LOGIQ\\microbuy_v1_1) and try again." % paths.growth_dir)
    if os.path.exists(paths.talent):
        data = read_json(paths.talent)
        if not isinstance(data, dict):
            raise BotError("growth\\talent.json does not look right. Nothing was changed.")
    else:
        data = {"screening_checklist": checklist, "candidates": []}
    data.setdefault("candidates", [])
    data.setdefault("screening_checklist", checklist)
    bench = load_bench(paths)
    existing_labels = set()
    existing_keys = set()
    for r in data["candidates"]:
        existing_labels.add(str(r.get("name_or_handle", "")).lower())
        for k in r.get("source_keys", []) or []:
            existing_keys.add(k)
    added, skipped = [], 0
    for c in sorted(bench["candidates"], key=lambda x: -x["score"]):
        if not eligible_for_sync(c, cfg):
            continue
        label = person_label(c)
        if label.lower() in existing_labels or existing_keys & set(c["keys"]):
            c["status"] = "synced"
            skipped += 1
            continue
        role = c["role"] if c["role"] in roles else roles[0]
        clearance = c.get("clearance") if c.get("clearance") in clearances else "none"
        n = 0
        for r in data["candidates"]:
            rid = str(r.get("id", ""))
            if rid.startswith("T"):
                try:
                    n = max(n, int(rid[1:]))
                except ValueError:
                    pass
        tid = "T%03d" % (n + 1)
        notes = ("Talent Scout score %d/100. Lanes: %s. Certs are CLAIMS from public text, NOT verified - check each on the "
                 "issuer's site. Years: %s. Clearance: %s. Contact: %s. Link: %s"
                 % (c["score"], "; ".join(c["lanes"]) or "none stated", c["years"] if c.get("years") else "not stated (0 = unknown)",
                    "as stated by the person" if clearance != "none" else "not stated", c.get("contact_route", ""),
                    c.get("post_url") or c.get("url") or ""))
        rec = dict(id=tid, name_or_handle=label, role=role,
                   certs=["%s (claimed)" % x for x in c["certs"]], years=int(c["years"]) if c.get("years") else 0,
                   clearance=clearance, clearance_note="as stated by source only - prime verifies",
                   source=("%s - %s" % (c["source_label"], c.get("post_url") or c.get("url") or "")).strip(" -"),
                   status="found", screening={k: False for k in data["screening_checklist"]},
                   added=today_iso(), last_action="", notes=notes,
                   source_keys=c["keys"], talent_bot_score=c["score"], talent_bot_id=c["id"])
        data["candidates"].append(rec)
        existing_labels.add(label.lower())
        c["status"] = "synced"
        c["synced_id"] = tid
        added.append(rec)
    if added:
        atomic_write_json(paths.talent, data)
    save_bench(paths, bench)
    say("SYNC RESULT: %d person(s) written to the growth machine talent queue (status: found)." % len(added))
    for r in added:
        say("  %s  %s  (%s, score %s)" % (r["id"], r["name_or_handle"], r["role"], r["talent_bot_score"]))
    if skipped:
        say("  %d already in the queue - left alone." % skipped)
    if not added and not skipped:
        say("  Nobody on the bench is approved or at score %d+ yet. Run Scout, add people by hand, or approve someone." % cfg["thresholds"]["sync_score"])
    if added:
        say("Now open start_logiq.bat -> menu 41 -> type: list talent")
    return added


# ====================================================================== cards, drafts, reports

def verify_links_for(c):
    issuers = []
    for cert in c.get("certs", []):
        iss = CERT_ISSUER.get(cert)
        if iss and iss not in issuers:
            issuers.append(iss)
    if not issuers:
        issuers = ["CompTIA", "OffSec", "ISC2"]  # nothing claimed: still show the big three
    return issuers


def screening_card(c, checklist):
    L = []
    L.append("SCREENING CARD - %s  [%s]  score %s/100" % (person_label(c), c["id"], c["score"]))
    L.append("=" * 72)
    L.append("Role fit: %s | Lanes: %s" % (c["role"], "; ".join(c["lanes"]) or "none stated"))
    L.append("Where found: %s" % c.get("source_label", ""))
    L.append("Link: %s" % (c.get("post_url") or c.get("url") or "(none)"))
    L.append("Contact: %s" % c.get("contact_route", ""))
    L.append("Certs they CLAIM publicly (NOT verified): %s" % (", ".join(c["certs"]) or "none mentioned"))
    L.append("")
    L.append("THE 7-ITEM CHECKLIST (all start UNCHECKED - tick them in the growth machine only when really done)")
    for i, k in enumerate(checklist, 1):
        L.append("  [ ] %d. %s" % (i, k))
        L.append("        %s" % CHECKLIST_HELP.get(k, ""))
    L.append("")
    L.append("OFFICIAL ISSUER VERIFICATION - do this on the issuer's own site, never from a resume:")
    for iss in verify_links_for(c):
        name, url, how = ISSUER_LINKS[iss]
        L.append("  * %s" % name)
        L.append("    %s" % url)
        L.append("    How: %s" % how)
    L.append("")
    L.append("Reminder: LOGIQ cannot sponsor a clearance, and one inflated resume can end a prime relationship.")
    return "\n".join(L) + "\n"


FORBIDDEN_IN_DRAFTS = [
    (r"\bSAM\b", "SAM"), (r"\bSAM\.gov\b", "SAM.gov"), (r"(?i)hubzone", "HUBZone"), (r"\bSSN\b", "SSN"),
    (r"\bEIN\b", "EIN"), (r"(?i)password", "password"), (r"(?i)social security", "social security"),
    (r"(?i)\bguarantee", "guarantee"), (r"(?i)sdvosb|8\(a\)", "set-aside claim"),
    (r"(?i)\bregistered\b", "registered"), (r"(?i)\bcertified small business", "certified small business"),
]


def draft_problems(text):
    """Returns a list of forbidden words found in a draft (empty = safe)."""
    return [label for pat, label in FORBIDDEN_IN_DRAFTS if re.search(pat, text)]


LANE_PHRASES = {
    "Vulnerability / Perimeter Check": "vulnerability and perimeter testing",
    "Phishing / Awareness": "phishing and security awareness",
    "M365 / Endpoint Hardening": "Microsoft 365 and endpoint hardening",
    "SOC / SIEM Monitoring": "SOC and SIEM monitoring",
    "GRC / Compliance": "compliance and risk (GRC)",
}


def first_name(c):
    n = c.get("name", "")
    if c["source"] == "reddit" or n.lower().startswith("u/"):
        return "there"
    if c["source"] == "github" and c.get("name", "").lower() == c.get("handle", "").lower():
        return "there"
    parts = n.split()
    return parts[0] if parts else "there"


def build_draft(c, cfg, active):
    o = cfg["outreach"]
    hi = first_name(c)
    if c["source"] == "reddit":
        spot = "your public post in r/%s" % (c["source_label"].split("r/")[-1].split(" ")[0] or "forhire")
        if c.get("post_title"):
            spot += (" (\"%s\")" % c["post_title"][:90])
    elif c["source"] == "github":
        spot = "your public GitHub profile (%s)" % c["url"]
    else:
        spot = "your public professional profile"
        if c.get("url"):
            spot += " (%s)" % c["url"]
    lanes = [l for l in c["lanes"] if not l.startswith("General")]
    focus = ""
    if lanes:
        focus = " Your public work in %s caught my eye." % LANE_PHRASES.get(lanes[0], lanes[0].lower())
    subject = "Contract cybersecurity work - quick intro from %s" % o["company"]
    body = (
        "Hi %s,\n\n"
        "I'm %s with %s, a small Kentucky company that is building a bench of security practitioners "
        "for 1099 / subcontract work. I found %s.%s\n\n"
        "If you're open to contract work, I'd like a short 15-minute call to explain what we're lining up "
        "and hear what you do best. No commitment from either side on the call.\n\n"
        "To be upfront: we're early. I can't promise placements or rates yet. If we do work together, "
        "we check credentials directly with the issuing organization, and nobody is ever asked to send "
        "sensitive personal or account details through a message.\n\n"
        "If this isn't for you, just say so and I won't follow up. %s\n\n"
        "Thanks,\n%s\n%s\n"
    ) % (hi, o["sender_name"], o["company"], spot, focus, o["reply_note"], o["sender_name"], o["company"])
    problems = draft_problems(subject + "\n" + body)
    has_route = bool(c.get("email") or c.get("url") or c.get("post_url"))
    reasons = []
    if not active:
        reasons.append("LOGIQ_ACTIVE is false in config.json (Kentucky must show Active AND Traval says go)")
    if c.get("status") != "approved" and c.get("status") != "synced":
        reasons.append("person is not approved yet (menu 8)")
    if not has_route:
        reasons.append("no contact route yet")
    if problems:
        reasons.append("draft failed safety check: " + ", ".join(problems))
    if reasons:
        flag = "HOLD - NOT READY. Reason(s): " + "; ".join(reasons) + "."
    else:
        flag = "READY FOR TRAVAL TO REVIEW AND SEND BY HAND. This bot has not sent anything and cannot."
    head = ("DRAFT ONLY - this program never sends anything.\n"
            "STATUS: %s\nTO: %s\nVIA: %s\nSUBJECT: %s\n%s\n\n") % (
        flag, person_label(c), c.get("contact_route", ""), subject, "-" * 60)
    return head + body, (not reasons)


def generate_cards_and_drafts(paths, cfg, say=print, min_score=None):
    checklist, _r, _c = growth_constants(paths)
    bench = load_bench(paths)
    active = logiq_active(paths)
    floor = cfg["thresholds"]["sync_score"] if min_score is None else min_score
    made = 0
    ready = 0
    shown = []
    for c in sorted(bench["candidates"], key=lambda x: -x["score"]):
        if c.get("status") == "rejected":
            continue
        if not (c["score"] >= floor or c.get("status") in ("approved", "synced")):
            continue
        card = screening_card(c, checklist)
        draft, is_ready = build_draft(c, cfg, active)
        base = "%s_%s" % (c["id"], slug(c["name"]))
        atomic_write_text(os.path.join(paths.cards, base + "_card.txt"), card)
        atomic_write_text(os.path.join(paths.drafts, base + "_draft.txt"), draft)
        made += 1
        ready += 1 if is_ready else 0
        shown.append(c)
    say("Made %d screening card(s) and %d outreach draft(s)." % (made, made))
    say("  Cards:  %s" % paths.cards)
    say("  Drafts: %s" % paths.drafts)
    if active:
        say("  LOGIQ_ACTIVE is true: %d draft(s) are flagged ready for Traval to review and send BY HAND." % ready)
    else:
        say("  LOGIQ_ACTIVE is false: every draft is marked HOLD. Nothing can be flagged ready until Traval flips it.")
    say("  Nothing was sent. This bot cannot send.")
    if shown:
        say("")
        say("Official issuer check pages (verify certs HERE, never from a resume):")
        for iss in ("CompTIA", "OffSec", "ISC2", "Microsoft", "AWS"):
            say("  %-9s %s" % (iss, ISSUER_LINKS[iss][1]))
    elif made == 0:
        say("  Nobody qualifies yet (score %d+ or approved). Run Scout or add people by hand." % floor)
    return made


def bench_lines(paths, cfg):
    bench = load_bench(paths)
    rows = sorted(bench["candidates"], key=lambda x: -x["score"])
    return rows


def print_bench(paths, cfg, say=print):
    rows = bench_lines(paths, cfg)
    if not rows:
        say("The bench is empty. That's honest, not broken - run option 1 (Scout) or option 5 (add by hand).")
        return rows
    say("SCORED BENCH (%d) - best first. Sync cutoff: %d, or approved." % (len(rows), cfg["thresholds"]["sync_score"]))
    say("%-5s %5s %-9s %-34s %-10s %s" % ("ID", "SCORE", "STATUS", "PERSON", "ROLE", "WHERE / CERTS CLAIMED"))
    for r in rows:
        say("%-5s %5d %-9s %-34s %-10s %s | %s" % (
            r["id"], r["score"], r["status"], person_label(r)[:34], r["role"],
            r["breakdown"].get("location_label", ""), ", ".join(r["certs"]) or "no certs mentioned"))
    return rows


def build_report_md(paths, cfg):
    rows = bench_lines(paths, cfg)
    active = logiq_active(paths)
    L = ["# LOGIQ Talent Bench - %s" % pretty_date(), "",
         "LOGIQ_ACTIVE: **%s**. Drafts only. Nothing is ever sent by this bot." % ("true" if active else "false"),
         "Certs below are what people CLAIM publicly. Verify each on the issuer's own site.", "",
         "People on bench: %d" % len(rows), "",
         "| ID | Score | Status | Person | Role | Location | Certs claimed | Where found | Link |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["score"], r["status"], person_label(r).replace("|", "/"), r["role"],
            r["breakdown"].get("location_label", ""), ", ".join(r["certs"]) or "-",
            r.get("source_label", ""), r.get("post_url") or r.get("url") or ""))
    L += ["", "## Official verification pages", ""]
    for iss, (name, url, how) in ISSUER_LINKS.items():
        L.append("- %s: %s" % (name, url))
    return "\n".join(L) + "\n"


def build_report_html(paths, cfg):
    rows = bench_lines(paths, cfg)
    active = logiq_active(paths)
    e = html.escape
    out = ["<!doctype html><html><head><meta charset='utf-8'><title>LOGIQ Talent Bench</title>",
           "<style>body{font-family:Segoe UI,Arial,sans-serif;margin:24px;background:#0f1419;color:#e6e6e6}"
           "h1{margin-bottom:0}.sub{color:#9aa5b1;margin-top:4px}table{border-collapse:collapse;width:100%;margin-top:16px}"
           "th,td{border-bottom:1px solid #2a323c;padding:8px;text-align:left;vertical-align:top;font-size:14px}"
           "th{background:#18202a}.s{font-weight:700;border-radius:4px;padding:2px 8px;display:inline-block}"
           ".hi{background:#1f6f3f}.mid{background:#8a6d1a}.lo{background:#4a4f57}"
           ".warn{background:#3a2a12;border:1px solid #8a6d1a;padding:10px;border-radius:6px;margin-top:12px}"
           "a{color:#6cb2ff}</style></head><body>",
           "<h1>LOGIQ Talent Bench</h1><div class='sub'>%s &middot; %d people &middot; LOGIQ_ACTIVE: %s</div>"
           % (e(pretty_date()), len(rows), "true" if active else "false"),
           "<div class='warn'>Drafts only - this bot never sends anything. Certs shown are public CLAIMS; "
           "verify every one on the issuer's own site before anyone is placed.</div>",
           "<table><tr><th>ID</th><th>Score</th><th>Status</th><th>Person</th><th>Role</th><th>Location</th>"
           "<th>Certs claimed</th><th>Lanes</th><th>Where found</th></tr>"]
    for r in rows:
        cls = "hi" if r["score"] >= cfg["thresholds"]["sync_score"] else ("mid" if r["score"] >= cfg["thresholds"]["keep_score"] else "lo")
        link = r.get("post_url") or r.get("url") or ""
        who = e(person_label(r))
        if link.startswith("http"):
            who = "<a href='%s' target='_blank' rel='noopener'>%s</a>" % (e(link, quote=True), who)
        out.append("<tr><td>%s</td><td><span class='s %s'>%d</span></td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
                   "<td>%s</td><td>%s</td><td>%s</td></tr>" % (
                       e(r["id"]), cls, r["score"], e(r["status"]), who, e(r["role"]),
                       e(r["breakdown"].get("location_label", "")), e(", ".join(r["certs"]) or "-"),
                       e("; ".join(r["lanes"]) or "-"), e(r.get("source_label", ""))))
    out.append("</table><h2>Official verification pages</h2><ul>")
    for iss, (name, url, how) in ISSUER_LINKS.items():
        out.append("<li>%s &mdash; <a href='%s' target='_blank' rel='noopener'>%s</a><br><small>%s</small></li>"
                   % (e(name), e(url, quote=True), e(url), e(how)))
    out.append("</ul></body></html>")
    return "\n".join(out) + "\n"


def export_report(paths, cfg, say=print):
    atomic_write_text(paths.report_html, build_report_html(paths, cfg))
    atomic_write_text(paths.report_md, build_report_md(paths, cfg))
    say("Report saved. Double-click to open in your browser:")
    say("  " + paths.report_html)
    say("  (plain-text version: %s)" % paths.report_md)
    return paths.report_html


# ====================================================================== self-test

def selftest(say=print):
    """Quick offline check with built-in fake NETWORK answers (never real people):
    runs in a temp folder and touches nothing of yours."""
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="talent_selftest_")
    ok = True

    def check(label, cond):
        nonlocal ok
        say("  [%s] %s" % ("PASS" if cond else "FAIL", label))
        ok = ok and bool(cond)

    try:
        cfg = load_config(HERE)
        paths = Paths(tmp)
        os.makedirs(paths.growth_dir)
        with open(paths.logiq_config, "w") as f:
            json.dump({"LOGIQ_ACTIVE": False}, f)
        sample = {"login": "selftest-user", "name": "Test Person", "bio": "Pentest and SIEM, OSCP, Security+",
                  "location": "Louisville, Kentucky", "blog": "https://example.test", "email": "t@example.test",
                  "hireable": True, "html_url": "https://github.com/selftest-user"}
        check("profile parses", profile_to_candidate(sample)["handle"] == "selftest-user")
        c = finalize(profile_to_candidate(sample), cfg)
        check("scoring gives a high score for a strong profile", c["score"] >= 60)
        bench = empty_bench()
        check("add works", upsert(bench, profile_to_candidate(sample), cfg) == "added")
        check("re-add does not duplicate", upsert(bench, profile_to_candidate(sample), cfg) == "updated"
              and len(bench["candidates"]) == 1)
        save_bench(paths, bench)
        added = sync_to_growth(paths, cfg, say=lambda *_a: None)
        check("sync writes growth-format record", len(added) == 1 and added[0]["status"] == "found"
              and len(added[0]["screening"]) == 7)
        check("second sync adds nothing", len(sync_to_growth(paths, cfg, say=lambda *_a: None)) == 0)
        d, ready = build_draft(bench["candidates"][0], cfg, logiq_active(paths))
        check("draft is HOLD while LOGIQ_ACTIVE is false", "HOLD" in d and not ready)
        check("draft passes the safety scan", not draft_problems(d))
        check("atomic save left no temp file", not os.path.exists(paths.talent + ".tmp"))
    except Exception as e:  # plain English, never a stack trace for Ariel
        say("  [FAIL] self-test hit a problem: %s" % e)
        ok = False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    say("SELF-TEST: %s" % ("ALL PASS" if ok else "SOMETHING FAILED - tell Traval"))
    return 0 if ok else 1


# ====================================================================== CLI / menu

MENU = """
============================================================
 LOGIQ TALENT SCOUT BOT v%s   (drafts only - nothing is sent)
============================================================
  1  Scout public talent now (GitHub + Reddit, read-only)
  2  View scored bench
  3  Sync to LOGIQ growth machine (shows in start_logiq menu 41)
  4  Generate cert-check cards & outreach drafts
  5  Manual add a candidate (type or paste)
  6  Export browser report
  7  Run self-test
  8  Approve / reject someone
  0  Exit
"""


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def manual_add_interactive(paths, cfg):
    print("Add someone you found by hand. Leave a line blank to skip it.")
    print("(A LinkedIn link is only saved as text - this bot never opens LinkedIn.)")
    print("Tip: to paste many people at once, type PASTE here.")
    name = ask("  Full name (or PASTE): ")
    if name.upper() == "PASTE":
        print("  Paste one person per line as:  Name | URL | skills | certs | location | email")
        print("  Finish with an empty line.")
        n = 0
        while True:
            line = ask("  > ")
            if not line:
                break
            try:
                add_manual(paths, cfg, **parse_paste_line(line))
                n += 1
            except BotError as e:
                print("  Skipped: %s" % e)
        print("Pasted %d person(s)." % n)
        return
    url = ask("  Profile link (LinkedIn etc., optional): ")
    skills = ask("  Skills (for example: pentest, SIEM, M365 hardening): ")
    certs = ask("  Certs they TOLD you (for example: Security+, OSCP): ")
    location = ask("  Location (city, state): ")
    email = ask("  Email they gave you (optional): ")
    years = ask("  Years of experience they stated (number, optional): ")
    clearance = ask("  Clearance they stated (none / public trust / Secret / TS) [none]: ") or "none"
    notes = ask("  Notes: ")
    add_manual(paths, cfg, name, url, skills, certs, location, email, years or None, clearance, notes)


def run_command(argv, root=HERE):
    ensure_utf8_console()
    paths = Paths(root)
    cfg = load_config(root)
    cmd = argv[0].lower() if argv else "menu"
    try:
        if cmd == "scout":
            print_scout_summary(scout(paths, cfg))
        elif cmd == "bench":
            print_bench(paths, cfg)
        elif cmd == "sync":
            sync_to_growth(paths, cfg)
        elif cmd == "drafts":
            generate_cards_and_drafts(paths, cfg)
        elif cmd == "report":
            export_report(paths, cfg)
        elif cmd == "selftest":
            return selftest()
        elif cmd == "approve" and len(argv) == 2:
            r = set_status(paths, argv[1], "approved")
            print("%s approved." % person_label(r))
        elif cmd == "reject" and len(argv) == 2:
            r = set_status(paths, argv[1], "rejected")
            print("%s rejected (kept on file so they are not re-added)." % person_label(r))
        elif cmd == "import-csv" and len(argv) == 2:
            import_csv(paths, cfg, argv[1])
        elif cmd == "add":
            manual_add_interactive(paths, cfg)
        elif cmd == "paste":
            print("Paste lines like:  Name | URL | skills | certs | location | email   (empty line to finish)")
            while True:
                line = ask("> ")
                if not line:
                    break
                try:
                    add_manual(paths, cfg, **parse_paste_line(line))
                except BotError as e:
                    print("Skipped: %s" % e)
        elif cmd == "menu":
            return menu(paths, cfg)
        else:
            print(__doc__)
            print("PROBLEM: I did not understand that command - nothing was changed.")
            return 1
    except BotError as e:
        print("PROBLEM: %s" % e)
        return 1
    return 0


def menu(paths, cfg):
    while True:
        print(MENU % VERSION)
        choice = ask("Pick a number: ")
        try:
            if choice == "1":
                print_scout_summary(scout(paths, cfg))
            elif choice == "2":
                print_bench(paths, cfg)
            elif choice == "3":
                sync_to_growth(paths, cfg)
            elif choice == "4":
                generate_cards_and_drafts(paths, cfg)
            elif choice == "5":
                manual_add_interactive(paths, cfg)
            elif choice == "6":
                export_report(paths, cfg)
            elif choice == "7":
                selftest()
            elif choice == "8":
                print_bench(paths, cfg)
                bid = ask("Which ID? ")
                what = ask("approve or reject? ").lower()
                if what in ("approve", "a"):
                    print("%s approved." % person_label(set_status(paths, bid, "approved")))
                elif what in ("reject", "r"):
                    print("%s rejected." % person_label(set_status(paths, bid, "rejected")))
                else:
                    print("Nothing changed.")
            elif choice in ("0", "q", ""):
                if choice == "":
                    # blank with no console (EOF) exits instead of looping forever
                    if not sys.stdin or sys.stdin.closed or not sys.stdin.isatty():
                        return 0
                    continue
                return 0
            else:
                print("I did not understand '%s'. Pick a number from the list." % choice)
        except BotError as e:
            print("PROBLEM: %s" % e)
        except KeyboardInterrupt:
            print("\nStopped. Nothing was lost.")


if __name__ == "__main__":
    sys.exit(run_command(sys.argv[1:]))
