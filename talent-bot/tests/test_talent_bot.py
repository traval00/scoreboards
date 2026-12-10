"""Tests for the LOGIQ Talent Scout Bot v1. All offline: the network is faked.
No real people appear in these tests - every name is obviously made up for the test."""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SRC))
import talent_bot as tb  # noqa: E402


# ------------------------------------------------------------- fake network
GH_PROFILES = {
    "strong-user": {"login": "strong-user", "name": "Strong Tester", "bio": "Penetration testing, SIEM, M365 hardening. OSCP, Security+. 8 years.",
                    "location": "Louisville, KY", "blog": "https://strong.example.test", "email": "strong@example.test",
                    "hireable": True, "html_url": "https://github.com/strong-user", "public_repos": 12},
    "ohio-user": {"login": "ohio-user", "name": "Ohio Analyst", "bio": "Security analyst, Splunk, incident response. CySA+",
                  "location": "Columbus, Ohio", "blog": "", "email": None, "hireable": None,
                  "html_url": "https://github.com/ohio-user"},
    "chef-user": {"login": "chef-user", "name": "Cooking Fan", "bio": "I love baking bread", "location": "Kentucky",
                  "blog": "", "email": None, "html_url": "https://github.com/chef-user"},
    "student-user": {"login": "student-user", "name": "Student One", "bio": "Cybersecurity student, aspiring pentester",
                     "location": "Kentucky", "blog": "", "email": None, "html_url": "https://github.com/student-user"},
}


def make_fetch(rate_limit_after_profiles=None, offline=False, reddit_status=200, reddit_body=None):
    calls = {"profiles": 0, "urls": []}

    def fetch(url, headers=None, timeout=12):
        calls["urls"].append(url)
        if offline:
            raise tb.FetchError("could not reach host (no internet)")
        assert headers and headers.get("User-Agent"), "every request needs a clear User-Agent"
        if "api.github.com/search/users" in url:
            items = [{"login": k, "type": "User"} for k in GH_PROFILES]
            return 200, json.dumps({"total_count": len(items), "items": items}), {}
        if "api.github.com/users/" in url:
            calls["profiles"] += 1
            if rate_limit_after_profiles is not None and calls["profiles"] > rate_limit_after_profiles:
                return 403, json.dumps({"message": "API rate limit exceeded"}), {"X-RateLimit-Remaining": "0"}
            login = url.rsplit("/", 1)[1]
            return 200, json.dumps(GH_PROFILES[login]), {}
        if "reddit.com" in url:
            if reddit_status != 200:
                return reddit_status, "blocked", {}
            return 200, reddit_body if reddit_body is not None else REDDIT_JSON, {}
        return 404, "", {}
    fetch.calls = calls
    return fetch


def post(title, text="", author="someone", flair="", permalink="/r/forhire/comments/abc/x/"):
    return {"data": {"title": title, "selftext": text, "author": author, "link_flair_text": flair,
                     "permalink": permalink, "created_utc": 1}}


REDDIT_JSON = json.dumps({"data": {"children": [
    post("[For Hire] Pentester available for contract, OSCP, US remote", "Vulnerability assessments. Email me: pen@example.test", "pentest_person"),
    post("[Hiring] Need a pentester for a small project", "we pay well", "boss_person"),
    post("[For Hire] Logo designer", "Illustrator and branding", "designer_person"),
    post("[For Hire] Sysadmin and network engineer, 1099", "Kentucky based, Security+", "sysadmin_person"),
    post("Weekly thread", "nothing", "AutoModerator"),
]}})

REDDIT_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><entry><author><name>/u/atom_person</name></author>
<title>[For Hire] SOC analyst available for contract work</title>
<link href="https://www.reddit.com/r/forhire/comments/zzz/x/"/>
<content type="html">&lt;p&gt;Splunk and SIEM, 1099 ok&lt;/p&gt;</content></entry></feed>"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="talent_test_")
        # a throwaway copy of the real machine's growth folder + config
        shutil.copytree(SRC / "growth", os.path.join(self.tmp, "growth")) if (SRC / "growth").exists() else os.makedirs(os.path.join(self.tmp, "growth"))
        if (SRC / "config.json").exists():
            shutil.copy2(SRC / "config.json", os.path.join(self.tmp, "config.json"))
        else:
            Path(self.tmp, "config.json").write_text('{"LOGIQ_ACTIVE": false}')
        # test copy must never inherit real talent data
        tf = os.path.join(self.tmp, "growth", "talent.json")
        if os.path.exists(tf):
            os.remove(tf)
        self.paths = tb.Paths(self.tmp)
        self.cfg = tb.load_config(str(SRC))
        self.cfg["github"]["queries_per_run"] = 1
        self.say = lambda *a, **k: None
        self.nosleep = lambda s: None

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def set_active(self, value):
        p = Path(self.tmp, "config.json")
        cfg = json.loads(p.read_text())
        cfg["LOGIQ_ACTIVE"] = value
        p.write_text(json.dumps(cfg))

    def scout(self, **kw):
        fetch = kw.pop("fetch", None) or make_fetch()
        return tb.scout(self.paths, self.cfg, fetch=fetch, sleep=self.nosleep, say=self.say, **kw), fetch


# ------------------------------------------------------------- parsing
class ParsingTests(Base):
    def test_github_profile_to_candidate(self):
        c = tb.profile_to_candidate(GH_PROFILES["strong-user"])
        self.assertEqual(c["handle"], "strong-user")
        self.assertEqual(c["email"], "strong@example.test")
        self.assertTrue(c["hireable"])
        self.assertIn("Public email", c["contact_route"])

    def test_github_profile_missing_fields_ok(self):
        c = tb.profile_to_candidate({"login": "x"})
        self.assertEqual(c["name"], "x")
        self.assertEqual(c["email"], "")
        self.assertIn("No public email", c["contact_route"])

    def test_reddit_json_parse(self):
        posts = tb.parse_reddit_json(REDDIT_JSON)
        self.assertEqual(len(posts), 5)
        self.assertTrue(posts[0]["url"].startswith("https://www.reddit.com/r/forhire"))

    def test_reddit_atom_parse(self):
        posts = tb.parse_reddit_atom(REDDIT_ATOM)
        self.assertEqual(posts[0]["author"], "atom_person")
        self.assertIn("Splunk", posts[0]["text"])

    def test_reddit_garbage_raises_valueerror(self):
        with self.assertRaises(ValueError):
            tb.parse_reddit_atom("<html>nope")
        with self.assertRaises(ValueError):
            tb.parse_reddit_json("not json")

    def test_reddit_forhire_filter(self):
        posts = tb.parse_reddit_json(REDDIT_JSON)
        wanted = [p["author"] for p in posts if tb.reddit_post_wanted(p, "forhire", self.cfg)]
        self.assertEqual(sorted(wanted), ["pentest_person", "sysadmin_person"])  # not hiring, not designer, not bot

    def test_reddit_intent_filter_needs_contract_phrase_and_cyber(self):
        yes = {"author": "a", "title": "Available for contract: pentest", "text": "", "flair": "", "url": ""}
        no1 = {"author": "a", "title": "How do I start in pentest?", "text": "any advice", "flair": "", "url": ""}
        no2 = {"author": "a", "title": "Freelance plumber", "text": "pipes", "flair": "", "url": ""}
        no3 = {"author": "a", "title": "[Hiring] pentest freelance", "text": "", "flair": "", "url": ""}
        self.assertTrue(tb.reddit_post_wanted(yes, "intent", self.cfg))
        self.assertFalse(tb.reddit_post_wanted(no1, "intent", self.cfg))
        self.assertFalse(tb.reddit_post_wanted(no2, "intent", self.cfg))
        self.assertFalse(tb.reddit_post_wanted(no3, "intent", self.cfg))

    def test_reddit_candidate_extracts_stated_email_only(self):
        p = tb.parse_reddit_json(REDDIT_JSON)[0]
        c = tb.post_to_candidate(p, "forhire")
        self.assertEqual(c["email"], "pen@example.test")
        self.assertEqual(c["handle"], "pentest_person")
        c2 = tb.post_to_candidate(tb.parse_reddit_json(REDDIT_JSON)[3], "forhire")
        self.assertEqual(c2["email"], "")
        self.assertIn("Reddit message", c2["contact_route"])

    def test_cert_detection(self):
        self.assertEqual(set(tb.find_certs("I hold Security+, OSCP and AZ-500; also CISSP")),
                         {"Security+", "OSCP", "AZ-500", "CISSP"})
        self.assertEqual(tb.find_certs("I enjoy network security research"), [])  # no cert words by accident

    def test_clearance_only_when_stated(self):
        self.assertEqual(tb.find_clearance("Active Secret clearance"), "Secret")
        self.assertEqual(tb.find_clearance("TS/SCI"), "TS")
        self.assertEqual(tb.find_clearance("secrets management in vault"), "none")

    def test_years_only_when_stated(self):
        self.assertEqual(tb.find_years("8+ years in infosec"), 8)
        self.assertIsNone(tb.find_years("security person"))


# ------------------------------------------------------------- scoring
class ScoringTests(Base):
    def cand(self, **kw):
        base = {"source": "github", "handle": "h", "name": "N", "url": "https://github.com/h", "bio": "", "location": ""}
        base.update(kw)
        return base

    def test_score_range_and_breakdown(self):
        c = tb.finalize(tb.profile_to_candidate(GH_PROFILES["strong-user"]), self.cfg)
        self.assertTrue(0 <= c["score"] <= 100)
        self.assertEqual(c["score"], min(100, sum(c["breakdown"][k] for k in
                         ("lanes", "certs", "location", "contact", "availability")) + c["breakdown"]["entry_level_penalty"]))
        self.assertGreaterEqual(c["score"], 80)

    def test_kentucky_beats_border_beats_other(self):
        ky = tb.location_points("Louisville, KY", self.cfg)[0]
        oh = tb.location_points("Columbus, Ohio", self.cfg)[0]
        tx = tb.location_points("Austin, TX", self.cfg)[0]
        none = tb.location_points("", self.cfg)[0]
        self.assertTrue(ky > oh > tx > none)

    def test_location_abbrev_and_remote(self):
        self.assertEqual(tb.location_points("Bowling Green", self.cfg)[1], "Kentucky")
        self.assertEqual(tb.location_points("Nashville, TN", self.cfg)[1], "bordering state")
        self.assertEqual(tb.location_points("Remote", self.cfg)[1], "remote")
        self.assertEqual(tb.location_points("", self.cfg, "US only, remote ok")[1], "US (stated in post)")

    def test_certs_add_points_and_cap(self):
        a = tb.finalize(self.cand(bio="pentest"), self.cfg)
        b = tb.finalize(self.cand(bio="pentest OSCP CISSP Security+ CEH"), self.cfg)
        self.assertGreater(b["score"], a["score"])
        self.assertEqual(b["breakdown"]["certs"], self.cfg["score_weights"]["certs"])

    def test_role_mapping_only_uses_growth_roles(self):
        _chk, roles, _cl = tb.growth_constants(self.paths)
        for bio in ("pentest", "red team operator", "SIEM splunk", "GRC NIST compliance", "phishing awareness",
                    "m365 intune", "just security stuff"):
            c = tb.finalize(self.cand(bio=bio), self.cfg)
            self.assertIn(c["role"], roles, bio)
        self.assertEqual(tb.finalize(self.cand(bio="red team operator"), self.cfg)["role"], "red team")

    def test_five_lanes_all_detectable(self):
        bios = {"Vulnerability / Perimeter Check": "vulnerability scans", "Phishing / Awareness": "phishing training",
                "M365 / Endpoint Hardening": "M365 hardening", "SOC / SIEM Monitoring": "SIEM monitoring",
                "GRC / Compliance": "NIST compliance"}
        for lane, bio in bios.items():
            self.assertIn(lane, tb.finalize(self.cand(bio=bio), self.cfg)["lanes"])

    def test_entry_level_penalty(self):
        a = tb.finalize(self.cand(bio="pentest Kentucky"), self.cfg)
        b = tb.finalize(self.cand(bio="pentest student"), self.cfg)
        self.assertLess(b["score"], a["score"])

    def test_contactability_points(self):
        a = tb.finalize(self.cand(bio="pentest"), self.cfg)["breakdown"]["contact"]
        b = tb.finalize(self.cand(bio="pentest", email="a@b.test", website="https://x.test"), self.cfg)["breakdown"]["contact"]
        self.assertEqual(a, 3)
        self.assertEqual(b, 15)

    def test_non_cyber_profile_is_dropped_by_signal_gate(self):
        self.assertFalse(tb.has_cyber_signal(tb.profile_to_candidate(GH_PROFILES["chef-user"]), self.cfg))
        self.assertTrue(tb.has_cyber_signal(tb.profile_to_candidate(GH_PROFILES["strong-user"]), self.cfg))


# ------------------------------------------------------------- scouting + resilience
class ScoutTests(Base):
    def test_scout_adds_only_real_cyber_profiles(self):
        (summary, fetch) = self.scout(sources=("github",))
        b = tb.load_bench(self.paths)
        handles = sorted(c["handle"] for c in b["candidates"])
        self.assertEqual(handles, ["ohio-user", "strong-user", "student-user"])  # chef has no cyber signal
        scores = {c["handle"]: c["score"] for c in b["candidates"]}
        self.assertLess(scores["student-user"], self.cfg["thresholds"]["sync_score"])  # kept, but not auto-synced
        self.assertEqual(summary["github"]["skipped_no_cyber_signal"], 1)
        for c in b["candidates"]:
            self.assertTrue(c["url"].startswith("https://github.com/"))  # every record has a real source link

    def test_rerun_never_duplicates(self):
        self.scout(sources=("github",))
        n1 = len(tb.load_bench(self.paths)["candidates"])
        self.scout(sources=("github",))
        self.scout(sources=("github",))
        self.assertEqual(len(tb.load_bench(self.paths)["candidates"]), n1)

    def test_rerun_does_not_refetch_known_profiles(self):
        self.scout(sources=("github",))
        f2 = make_fetch()
        self.scout(sources=("github",), fetch=f2)
        self.assertEqual(f2.calls["profiles"], 0)

    def test_offline_is_plain_english_and_saves_nothing_fake(self):
        (summary, _f) = self.scout(fetch=make_fetch(offline=True))
        self.assertEqual(summary["added"], 0)
        self.assertIn("Could not reach GitHub", summary["github"]["stopped"])
        self.assertEqual(summary["reddit"]["feeds_blocked"], len(self.cfg["reddit"]["feeds"]))
        self.assertEqual(tb.load_bench(self.paths)["candidates"], [])

    def test_github_rate_limit_keeps_partial_results(self):
        (summary, _f) = self.scout(sources=("github",), fetch=make_fetch(rate_limit_after_profiles=1))
        self.assertIn("slow down", summary["github"]["stopped"])
        self.assertEqual(len(tb.load_bench(self.paths)["candidates"]), 1)

    def test_reddit_blocked_is_graceful(self):
        (summary, _f) = self.scout(sources=("reddit",), fetch=make_fetch(reddit_status=429))
        self.assertEqual(summary["reddit"]["kept"], 0)
        self.assertTrue(any("refused" in n for n in summary["reddit"]["notes"]))
        self.assertEqual(tb.load_bench(self.paths)["candidates"], [])

    def test_reddit_scout_saves_only_for_hire_cyber(self):
        self.cfg["reddit"]["feeds"] = [{"subreddit": "forhire", "mode": "forhire"}]
        self.scout(sources=("reddit",))
        handles = sorted(c["handle"] for c in tb.load_bench(self.paths)["candidates"])
        self.assertEqual(handles, ["pentest_person", "sysadmin_person"])

    def test_reddit_falls_back_to_rss_when_json_unreadable(self):
        self.cfg["reddit"]["feeds"] = [{"subreddit": "forhire", "mode": "forhire"}]
        calls = []

        def fetch(url, headers=None, timeout=12):
            calls.append(url)
            if url.endswith(".rss?limit=50") or ".rss" in url:
                return 200, REDDIT_ATOM, {}
            return 403, "blocked", {}
        self.scout(sources=("reddit",), fetch=fetch)
        self.assertEqual([c["handle"] for c in tb.load_bench(self.paths)["candidates"]], ["atom_person"])

    def test_requests_are_read_only_public_urls(self):
        _s, fetch = self.scout()
        for u in fetch.calls["urls"]:
            self.assertTrue(u.startswith("https://api.github.com/") or u.startswith("https://www.reddit.com/"), u)
            self.assertNotIn("linkedin", u)
            self.assertNotIn("token", u.lower())

    def test_query_rotation_cycles_all_queries(self):
        self.cfg["github"]["queries"] = ["a", "b", "c"]
        self.cfg["github"]["queries_per_run"] = 2
        seen = []

        def fetch(url, headers=None, timeout=12):
            if "search/users" in url:
                seen.append(urllib_unquote(url))
                return 200, json.dumps({"items": []}), {}
            return 404, "", {}
        for _ in range(3):
            tb.scout(self.paths, self.cfg, fetch=fetch, sleep=self.nosleep, say=self.say, sources=("github",))
        flat = " ".join(seen)
        for q in ("q=a", "q=b", "q=c"):
            self.assertIn(q, flat)

    def test_profile_budget_respected(self):
        self.cfg["github"]["max_profiles_per_run"] = 1
        f = make_fetch()
        self.scout(sources=("github",), fetch=f)
        self.assertEqual(f.calls["profiles"], 1)

    def test_broken_config_falls_back_with_plain_message(self):
        Path(self.tmp, "talent_config.json").write_text("{ this is not json")
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            cfg = tb.load_config(self.tmp)
        # falls back to the shipped file next to talent_bot.py, which is valid
        self.assertIn("lanes", cfg)
        self.assertIn("could not be read", buf.getvalue())


def urllib_unquote(u):
    import urllib.parse
    return urllib.parse.unquote(u)


# ------------------------------------------------------------- dedup + manual
class DedupManualTests(Base):
    def test_manual_add_scores_and_is_approved(self):
        res, rec = tb.add_manual(self.paths, self.cfg, "Test Person", "https://www.linkedin.com/in/test-person/?trk=x",
                                 "pentest, SIEM", "Security+, OSCP", "Madisonville, KY", "tp@example.test", "6", "none",
                                 "", say=self.say)
        self.assertEqual(res, "added")
        self.assertEqual(rec["status"], "approved")
        self.assertIn("OSCP", rec["certs"])
        self.assertGreater(rec["score"], 50)
        self.assertEqual(rec["years"], 6)

    def test_manual_dedups_by_url_variants(self):
        tb.add_manual(self.paths, self.cfg, "Test Person", "https://www.linkedin.com/in/test-person/", say=self.say)
        res, _ = tb.add_manual(self.paths, self.cfg, "T. Person", "linkedin.com/in/test-person?utm=1", say=self.say)
        self.assertEqual(res, "updated")
        self.assertEqual(len(tb.load_bench(self.paths)["candidates"]), 1)

    def test_manual_dedups_by_full_name_against_github(self):
        self.scout(sources=("github",))
        before = len(tb.load_bench(self.paths)["candidates"])
        res, rec = tb.add_manual(self.paths, self.cfg, "Strong Tester", "", "adds CISSP", "CISSP", say=self.say)
        self.assertEqual(res, "updated")
        self.assertEqual(len(tb.load_bench(self.paths)["candidates"]), before)
        self.assertIn("CISSP", rec["certs"])
        self.assertEqual(rec["status"], "approved")

    def test_manual_dedups_by_email(self):
        tb.add_manual(self.paths, self.cfg, "Alpha One", "", "pentest", "", "", "same@example.test", say=self.say)
        res, _ = tb.add_manual(self.paths, self.cfg, "Different Name", "", "SIEM", "", "", "same@example.test", say=self.say)
        self.assertEqual(res, "updated")

    def test_manual_rejects_bad_input_in_plain_english(self):
        for kwargs, msg in (({"name": ""}, "name"), ({"name": "A B", "years": "abc"}, "whole number"),
                            ({"name": "A B", "clearance": "ultra"}, "Clearance"),
                            ({"name": "A B", "email": "nope"}, "email"),
                            ({"name": "A B", "notes": "my SSN is 123"}, "sensitive")):
            with self.assertRaises(tb.BotError) as cm:
                tb.add_manual(self.paths, self.cfg, say=self.say, **kwargs)
            self.assertIn(msg, str(cm.exception))
        self.assertEqual(tb.load_bench(self.paths)["candidates"], [])

    def test_paste_line(self):
        d = tb.parse_paste_line("Jane Roe | linkedin.com/in/jane | pentest | OSCP | Lexington, KY | j@example.test")
        self.assertEqual(d["certs"], "OSCP")
        self.assertEqual(d["email"], "j@example.test")
        d2 = tb.parse_paste_line("Only Name")
        self.assertEqual(d2["url"], "")

    def test_csv_import(self):
        p = os.path.join(self.tmp, "in.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["Name", "URL", "Skills", "Certs", "Location", "Email", "Years", "Clearance", "Notes"])
            w.writerow(["Csv Person", "linkedin.com/in/csv-person", "SOC SIEM", "Security+", "Owensboro, KY", "", "5", "Secret", ""])
            w.writerow(["", "", "", "", "", "", "", "", ""])
            w.writerow(["Csv Person", "linkedin.com/in/csv-person", "", "", "", "", "", "", ""])
        self.assertEqual(tb.import_csv(self.paths, self.cfg, p, say=self.say), (1, 1, 1))
        rec = tb.load_bench(self.paths)["candidates"][0]
        self.assertEqual(rec["clearance"], "Secret")

    def test_csv_missing_file(self):
        with self.assertRaises(tb.BotError):
            tb.import_csv(self.paths, self.cfg, os.path.join(self.tmp, "nope.csv"))

    def test_approve_reject_and_rejected_stays_rejected_on_rescout(self):
        self.scout(sources=("github",))
        r = tb.set_status(self.paths, "B001", "rejected")
        self.assertEqual(r["status"], "rejected")
        self.scout(sources=("github",))
        b = tb.load_bench(self.paths)
        self.assertEqual([c["status"] for c in b["candidates"] if c["id"] == "B001"], ["rejected"])
        with self.assertRaises(tb.BotError):
            tb.set_status(self.paths, "B999", "approved")


# ------------------------------------------------------------- atomic saves
class AtomicTests(Base):
    def test_write_and_no_tmp_left(self):
        p = os.path.join(self.tmp, "x", "a.json")
        tb.atomic_write_json(p, {"a": 1})
        self.assertEqual(json.loads(Path(p).read_text()), {"a": 1})
        self.assertFalse(os.path.exists(p + ".tmp"))

    def test_retries_on_locked_file_then_succeeds(self):
        p = os.path.join(self.tmp, "locked.json")
        real = os.replace
        state = {"n": 0}

        def flaky(a, b):
            state["n"] += 1
            if state["n"] < 4:
                raise PermissionError("file in use")
            return real(a, b)
        tb.os.replace = flaky
        orig_sleep = tb.time.sleep
        tb.time.sleep = lambda s: None
        try:
            tb.atomic_write_text(p, "ok")
        finally:
            tb.os.replace = real
            tb.time.sleep = orig_sleep
        self.assertEqual(Path(p).read_text(), "ok")
        self.assertEqual(state["n"], 4)

    def test_gives_up_after_10_tries_in_plain_english(self):
        p = os.path.join(self.tmp, "stuck.json")
        real = os.replace
        state = {"n": 0}

        def always(a, b):
            state["n"] += 1
            raise PermissionError("file in use")
        tb.os.replace = always
        orig_sleep = tb.time.sleep
        tb.time.sleep = lambda s: None
        try:
            with self.assertRaises(tb.BotError) as cm:
                tb.atomic_write_text(p, "x")
        finally:
            tb.os.replace = real
            tb.time.sleep = orig_sleep
        self.assertEqual(state["n"], 10)
        self.assertIn("Close it and run again", str(cm.exception))

    def test_damaged_bench_is_not_overwritten(self):
        os.makedirs(self.paths.data)
        Path(self.paths.bench).write_text("{broken")
        with self.assertRaises(tb.BotError):
            tb.load_bench(self.paths)
        self.assertEqual(Path(self.paths.bench).read_text(), "{broken")

    def test_no_percent_dash_strftime_in_source(self):
        src = (SRC / "talent_bot.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"%-[a-zA-Z]", "\n".join(l for l in src.splitlines() if "strftime" in l)))
        self.assertNotIn("strftime", src)  # we build dates by hand instead


# ------------------------------------------------------------- sync into the growth machine
class SyncTests(Base):
    def gm(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("gm_under_test", os.path.join(self.tmp, "growth", "growth_machine.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.TALENT_FILE = self.paths.talent
        return mod

    def test_sync_matches_growth_machine_schema_exactly(self):
        gm = self.gm()
        # the growth machine's own record for comparison
        ref = gm.add_talent("Ref Person", "SOC", ["Security+"], 4, "none", "test", path=self.paths.talent)
        os.remove(self.paths.talent)
        tb.add_manual(self.paths, self.cfg, "Sync Person", "linkedin.com/in/sync-person", "SIEM splunk", "Security+",
                      "Louisville, KY", "s@example.test", "5", say=self.say)
        added = tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        self.assertEqual(len(added), 1)
        data = json.loads(Path(self.paths.talent).read_text())
        self.assertEqual(data["screening_checklist"], gm.SCREENING_CHECKLIST)
        rec = data["candidates"][0]
        for key in ref:  # every key the growth machine itself writes is present
            self.assertIn(key, rec)
        self.assertEqual(rec["status"], "found")
        self.assertIn(rec["status"], gm.TALENT_STATUSES)
        self.assertIn(rec["role"], gm.TALENT_ROLES)
        self.assertIn(rec["clearance"], gm.TALENT_CLEARANCES)
        self.assertEqual(rec["screening"], {k: False for k in gm.SCREENING_CHECKLIST})
        self.assertEqual(len(rec["screening"]), 7)
        self.assertIsInstance(rec["years"], int)
        self.assertIsInstance(rec["certs"], list)
        self.assertEqual(rec["id"], "T001")

    def test_synced_people_show_in_growth_list_advance_status_export(self):
        gm = self.gm()
        tb.add_manual(self.paths, self.cfg, "Sync Person", "", "SIEM splunk", "Security+", "KY", say=self.say)
        tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            gm.list_queue("talent")
            gm.advance("talent", "T001")
            gm.advance("talent", "T001")
            print(gm.daily_status())
        out = buf.getvalue()
        self.assertIn("Sync Person", out)
        self.assertIn("found -> " if False else "T001: screened -> pool-ready", out)

    def test_sync_ids_continue_after_existing_manual_entries(self):
        gm = self.gm()
        gm.add_talent("Hand Entry", "GRC", ["Security+"], 3, "none", "by hand", path=self.paths.talent)
        tb.add_manual(self.paths, self.cfg, "Bot Entry", "", "SIEM", "", "KY", say=self.say)
        tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        ids = [c["id"] for c in json.loads(Path(self.paths.talent).read_text())["candidates"]]
        self.assertEqual(ids, ["T001", "T002"])

    def test_sync_is_idempotent_and_never_touches_existing(self):
        gm = self.gm()
        gm.add_talent("Hand Entry", "GRC", ["Security+"], 3, "none", "by hand", path=self.paths.talent)
        gm.advance  # noqa
        data = json.loads(Path(self.paths.talent).read_text())
        data["candidates"][0]["status"] = "screened"
        Path(self.paths.talent).write_text(json.dumps(data))
        tb.add_manual(self.paths, self.cfg, "Bot Entry", "", "SIEM", "", "KY", say=self.say)
        tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        first = Path(self.paths.talent).read_text()
        self.assertEqual(len(tb.sync_to_growth(self.paths, self.cfg, say=self.say)), 0)
        self.assertEqual(Path(self.paths.talent).read_text(), first)
        self.assertEqual(json.loads(first)["candidates"][0]["status"], "screened")

    def test_sync_does_not_duplicate_someone_already_queued_by_label(self):
        gm = self.gm()
        gm.add_talent("Bot Entry", "SOC", [], 0, "none", "by hand", path=self.paths.talent)
        tb.add_manual(self.paths, self.cfg, "Bot Entry", "", "SIEM", "", "KY", say=self.say)
        self.assertEqual(len(tb.sync_to_growth(self.paths, self.cfg, say=self.say)), 0)

    def test_sync_threshold_and_rejected(self):
        self.scout(sources=("github",))  # strong-user (high), ohio-user (medium)
        b = tb.load_bench(self.paths)
        scores = {c["handle"]: c["score"] for c in b["candidates"]}
        self.assertGreaterEqual(scores["strong-user"], 40)
        tb.set_status(self.paths, [c["id"] for c in b["candidates"] if c["handle"] == "strong-user"][0], "rejected")
        added = tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        names = [a["name_or_handle"] for a in added]
        self.assertFalse(any("strong-user" in n for n in names))

    def test_sync_marks_certs_as_claimed_and_never_verified(self):
        tb.add_manual(self.paths, self.cfg, "Cert Person", "", "pentest", "OSCP", "KY", say=self.say)
        tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        rec = json.loads(Path(self.paths.talent).read_text())["candidates"][0]
        self.assertEqual(rec["certs"], ["OSCP (claimed)"])
        self.assertFalse(any(rec["screening"].values()))
        self.assertIn("NOT verified", rec["notes"])

    def test_sync_without_growth_folder_is_plain_english(self):
        shutil.rmtree(self.paths.growth_dir)
        with self.assertRaises(tb.BotError) as cm:
            tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        self.assertIn("growth folder", str(cm.exception))

    def test_sync_creates_talent_file_when_missing(self):
        self.assertFalse(os.path.exists(self.paths.talent))
        tb.add_manual(self.paths, self.cfg, "New File", "", "SIEM", "", "KY", say=self.say)
        tb.sync_to_growth(self.paths, self.cfg, say=self.say)
        self.assertTrue(os.path.exists(self.paths.talent))


# ------------------------------------------------------------- drafts, cards, reports
class DraftTests(Base):
    def person(self, **kw):
        args = dict(name="Draft Person", url="linkedin.com/in/draft-person", skills="pentest SIEM", certs="Security+",
                    location="Louisville, KY", email="d@example.test")
        args.update(kw)
        return tb.add_manual(self.paths, self.cfg, say=self.say, **args)[1]

    def test_draft_on_hold_while_inactive(self):
        rec = self.person()
        text, ready = tb.build_draft(rec, self.cfg, tb.logiq_active(self.paths))
        self.assertFalse(ready)
        self.assertIn("HOLD", text)
        self.assertIn("LOGIQ_ACTIVE is false", text)

    def test_draft_ready_only_when_active_true_and_approved(self):
        rec = self.person()
        self.set_active(True)
        text, ready = tb.build_draft(rec, self.cfg, tb.logiq_active(self.paths))
        self.assertTrue(ready)
        self.assertIn("REVIEW AND SEND BY HAND", text)
        rec["status"] = "new"
        text2, ready2 = tb.build_draft(rec, self.cfg, True)
        self.assertFalse(ready2)
        self.assertIn("not approved", text2)

    def test_logiq_active_strict_parsing(self):
        for v, expect in ((True, True), (False, False), ("true", False), (1, False), (None, False)):
            self.set_active(v)
            self.assertEqual(tb.logiq_active(self.paths), expect, repr(v))
        os.remove(os.path.join(self.tmp, "config.json"))
        self.assertFalse(tb.logiq_active(self.paths))
        Path(self.tmp, "config.json").write_text("{bad")
        self.assertFalse(tb.logiq_active(self.paths))

    def test_drafts_never_contain_forbidden_claims_for_any_source(self):
        self.scout()
        self.person()
        self.set_active(True)
        b = tb.load_bench(self.paths)
        self.assertGreaterEqual(len(b["candidates"]), 3)
        for c in b["candidates"]:
            c["status"] = "approved"
            text, _ = tb.build_draft(c, self.cfg, True)
            self.assertEqual(tb.draft_problems(text), [], c["name"])
            for bad in ("SAM", "HUBZone", "SSN", "EIN", "password", "Social Security", "guarantee", "registered"):
                self.assertNotIn(bad, text.replace("SAM.gov", ""), bad)
            self.assertIn("DRAFT ONLY", text)
            self.assertIn("won't follow up", text)

    def test_safety_scanner_catches_bad_drafts(self):
        self.assertIn("SAM", tb.draft_problems("We are in SAM and ready"))
        self.assertIn("HUBZone", tb.draft_problems("a HUBZone firm"))
        self.assertIn("SSN", tb.draft_problems("send your SSN"))
        self.assertIn("EIN", tb.draft_problems("your EIN please"))
        self.assertIn("password", tb.draft_problems("share a Password"))
        self.assertEqual(tb.draft_problems("Hi Sam, quick intro"), [])  # a person named Sam is fine

    def test_unsafe_draft_is_held_even_when_active(self):
        rec = self.person()
        self.cfg["outreach"]["reply_note"] = "We are in SAM already."
        text, ready = tb.build_draft(rec, self.cfg, True)
        self.assertFalse(ready)
        self.assertIn("safety check", text)

    def test_draft_does_not_claim_active_status(self):
        rec = self.person()
        text, _ = tb.build_draft(rec, self.cfg, True)
        self.assertNotIn("Active", text.split("-" * 60, 1)[1])
        self.assertIn("can't promise placements or rates", text)

    def test_cards_and_drafts_written_with_issuer_links(self):
        self.person(certs="Security+, OSCP, CISSP, AZ-500")
        made = tb.generate_cards_and_drafts(self.paths, self.cfg, say=self.say)
        self.assertEqual(made, 1)
        card = next(Path(self.paths.cards).glob("*_card.txt")).read_text()
        for url in ("https://verify.comptia.org/", "https://www.isc2.org/MemberVerification",
                    "https://aws.amazon.com/verification" if False else "https://learn.microsoft.com/en-us/credentials/",
                    "help.offsec.com"):
            self.assertIn(url, card)
        chk, _r, _c = tb.growth_constants(self.paths)
        self.assertEqual(len(chk), 7)
        for k in chk:
            self.assertIn(k, card)
        self.assertEqual(card.count("[ ]"), 7)  # all unchecked
        draft_files = list(Path(self.paths.drafts).glob("*_draft.txt"))
        self.assertEqual(len(draft_files), 1)

    def test_nothing_is_ever_sent_no_send_code(self):
        src = (SRC / "talent_bot.py").read_text(encoding="utf-8")
        for bad in ("smtplib", "sendmail", "send_message", "POST", "login(", "getpass", "webbrowser"):
            self.assertNotIn(bad, src)
        self.assertNotIn("import requests", src)
        for line in src.splitlines():
            if line.startswith(("import ", "from ")):
                mod = line.split()[1].split(".")[0]
                self.assertIn(mod, sys.stdlib_module_names if hasattr(sys, "stdlib_module_names") else [mod])

    def test_reports_html_and_md_escape_content(self):
        tb.add_manual(self.paths, self.cfg, "<script>alert(1)</script> Eve", "", "pentest", "OSCP", "KY", say=self.say)
        out = tb.export_report(self.paths, self.cfg, say=self.say)
        h = Path(out).read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIn("Official verification pages", h)
        self.assertTrue(os.path.exists(self.paths.report_md))
        self.assertIn("LOGIQ_ACTIVE: false", h)

    def test_empty_bench_messages_do_not_crash(self):
        lines = []
        tb.print_bench(self.paths, self.cfg, say=lines.append)
        self.assertIn("bench is empty", lines[0])
        tb.export_report(self.paths, self.cfg, say=self.say)
        self.assertEqual(tb.generate_cards_and_drafts(self.paths, self.cfg, say=self.say), 0)
        self.assertEqual(tb.sync_to_growth(self.paths, self.cfg, say=self.say), [])

    def test_pretty_date(self):
        import datetime
        self.assertEqual(tb.pretty_date(datetime.date(2026, 12, 9)), "Dec 9, 2026")


# ------------------------------------------------------------- command line + packaging
class CliTests(Base):
    def run_cli(self, *args, stdin=""):
        env = dict(os.environ, PYTHONUTF8="1")
        return subprocess.run([sys.executable, str(SRC / "talent_bot.py")] + list(args), input=stdin,
                              capture_output=True, text=True, cwd=str(SRC), env=env, timeout=60)

    def test_selftest_passes(self):
        r = self.run_cli("selftest")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALL PASS", r.stdout)

    def test_unknown_command_is_plain_english(self):
        r = self.run_cli("dance")
        self.assertEqual(r.returncode, 1)
        self.assertIn("did not understand", r.stdout)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_menu_exits_cleanly_on_zero(self):
        r = self.run_cli("menu", stdin="0\n")
        self.assertEqual(r.returncode, 0)
        self.assertIn("LOGIQ TALENT SCOUT BOT", r.stdout)

    def test_shipped_config_is_valid_and_complete(self):
        cfg = json.loads((SRC / "talent_config.json").read_text(encoding="utf-8"))
        for key in ("github", "reddit", "lanes", "cert_points", "thresholds", "score_weights"):
            self.assertIn(key, cfg)
        self.assertEqual(len(cfg["lanes"]), 5)
        self.assertEqual(sum(cfg["score_weights"].values()), 100)
        self.assertIn("LOGIQ-TalentBot", cfg["user_agent"])

    def test_bat_files_exist_with_menu_and_windows_line_endings(self):
        for name in ("start_talent_bot.bat", "run_talent_tests.bat"):
            raw = (SRC / name).read_bytes()
            self.assertIn(b"\r\n", raw, name)
        self.assertIn(b"talent_bot.py menu", (SRC / "start_talent_bot.bat").read_bytes())
        self.assertTrue((SRC / "TALENT_BOT_START_HERE.txt").exists())


if __name__ == "__main__":
    unittest.main()
