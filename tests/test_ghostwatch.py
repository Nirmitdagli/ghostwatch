import os
import tempfile
import unittest

from ghostwatch import audit, demo, evaluate, signals, sources, store


class TestSources(unittest.TestCase):
    def test_parse_greenhouse(self):
        payload = {"jobs": [{"id": 1, "title": "SRE", "location": {"name": "Austin"},
                             "absolute_url": "https://x/1", "first_published": "2026-10-01T00:00:00Z",
                             "updated_at": "2026-11-01T00:00:00Z", "content": "&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;"}]}
        j = sources.parse_greenhouse("acme", payload)[0]
        self.assertEqual(j["id"], "1")
        self.assertEqual(j["location"], "Austin")
        self.assertEqual(j["text"], "Hello & welcome")

    def test_parse_ashby_skips_unlisted(self):
        payload = {"jobs": [{"id": "a", "title": "A", "isListed": True, "publishedAt": "2026-11-01"},
                            {"id": "b", "title": "B", "isListed": False}]}
        self.assertEqual([j["id"] for j in sources.parse_ashby("x", payload)], ["a"])

    def test_parse_lever_dates(self):
        j = sources.parse_lever("x", [{"id": "u", "text": "Eng", "createdAt": 1764547200000,
                                       "categories": {"location": "NYC"}}])[0]
        self.assertTrue(j["published_at"].startswith("2025-12-01"))

    def test_parse_apply_url(self):
        P = sources.parse_apply_url
        self.assertEqual(P("https://job-boards.greenhouse.io/gleanwork/jobs/4651991005?gh_src=x"),
                         ("greenhouse", "gleanwork", "4651991005", None))
        self.assertEqual(P("https://jobs.ashbyhq.com/cohere/735f26a3-9456-49e2-8f84-23804534cfe4"),
                         ("ashby", "cohere", "735f26a3-9456-49e2-8f84-23804534cfe4", None))
        self.assertEqual(P("https://jobs.ashbyhq.com/openai/735F26A3-9456-49e2-8f84-23804534cfe4/application"),
                         ("ashby", "openai", "735f26a3-9456-49e2-8f84-23804534cfe4", None))
        self.assertIsNone(P("https://careers.example.com/job/1"))
        self.assertIsNone(P(""))

    def test_parse_apply_url_more_shapes(self):
        P = sources.parse_apply_url
        self.assertEqual(P("https://job-boards.eu.greenhouse.io/acme/jobs/123"), ("greenhouse", "acme", "123", "eu"))
        self.assertEqual(P("https://boards.greenhouse.io/embed/job_app?for=acme&token=456"),
                         ("greenhouse", "acme", "456", None))
        self.assertEqual(P("https://boards.greenhouse.io/embed/job_app?token=456"), ("greenhouse", None, "456", None))
        self.assertEqual(P("https://www.mongodb.com/careers/job/?gh_jid=789"), ("greenhouse", None, "789", None))
        self.assertEqual(P("https://acme.com/careers?ashby_jid=735f26a3-9456-49e2-8f84-23804534cfe4"),
                         ("ashby", None, "735f26a3-9456-49e2-8f84-23804534cfe4", None))
        self.assertEqual(P("https://jobs.eu.lever.co/acme/735f26a3-9456-49e2-8f84-23804534cfe4"),
                         ("lever", "acme", "735f26a3-9456-49e2-8f84-23804534cfe4", "eu"))

    def test_board_guesses(self):
        g = sources.board_guesses("https://careers.mongodb.com/x?gh_jid=1", "MongoDB Inc")
        self.assertEqual(g[0], "mongodb")
        self.assertIn("sonyinteractiveentertainment",
                      sources.board_guesses("https://x.sie.com/?gh_jid=1", "Sony Interactive Entertainment"))

    def test_job_404_board_exists_is_closed(self):
        def get(url):
            if url.endswith("/v1/boards/a"):
                return {"name": "A"}
            raise sources.NotFound(url)
        self.assertEqual(sources.fetch_job_status("greenhouse", "a", "1", get=get), ("closed", None))

    def test_job_404_board_missing_is_unknown_not_closed(self):
        def get(url):
            raise sources.NotFound(url)
        st, _, reason = sources.Checker(get).status("greenhouse", "gone", "1")
        self.assertEqual(st, "unknown")
        self.assertIn("not found", reason)

    def test_ashby_board_missing_is_unknown(self):
        def get404(url):
            raise sources.NotFound(url)
        def get_err_body(url):
            return {"success": False, "errors": ["not found"]}
        for get in (get404, get_err_body):
            self.assertEqual(sources.Checker(get).status("ashby", "gone", "x")[0], "unknown")

    def test_ashby_board_fetched_once(self):
        calls = []
        def get(url):
            calls.append(url)
            return {"jobs": [{"id": "j1", "title": "A", "publishedAt": "2026-11-01"}]}
        c = sources.Checker(get)
        self.assertEqual(c.status("ashby", "b", "j1")[0], "live")
        self.assertEqual(c.status("ashby", "b", "j2")[0], "closed")
        self.assertEqual(len(calls), 1)

    def test_greenhouse_date_ignores_updated_at(self):
        def get(url):
            return {"id": 1, "updated_at": "2026-12-01T00:00:00Z"}  # no first_published
        self.assertEqual(sources.fetch_job_status("greenhouse", "a", "1", get=get), ("live", None))

    def test_guessed_board_404_is_never_closed(self):
        def get(url):
            if "/jobs/" in url:
                raise sources.NotFound(url)
            return {"name": "some other company's board"}
        link = ("greenhouse", None, "9", None)
        st, _, reason, board = sources.Checker(get).check_link(link, "https://careers.sony.com/?gh_jid=9", "Sony")
        self.assertEqual((st, board), ("unknown", None))
        self.assertIn("board", reason)

    def test_board_hint_is_trusted(self):
        def get(url):
            if url.endswith("/v1/boards/realtoken"):
                return {"name": "x"}
            raise sources.NotFound(url)
        link = ("greenhouse", None, "9", None)
        st = sources.Checker(get).check_link(link, "https://careers.sony.com/?gh_jid=9", "Sony", "realtoken")
        self.assertEqual(st[0], "closed")

    def test_fetch_job_status_unknown_on_error(self):
        def get(url):
            raise TimeoutError()
        self.assertEqual(sources.fetch_job_status("lever", "a", "1", get=get)[0], "unknown")


class TestSignals(unittest.TestCase):
    def setUp(self):
        self.scored = {k: signals.score_board(h, demo.TODAY.isoformat()) for k, h in demo.history().items()}
        self.acme = self.scored[("greenhouse", "acme")]
        self.globex = self.scored[("greenhouse", "globex")]

    def test_age_component(self):
        A = signals.age_component
        self.assertEqual(A(60, 30), 0)              # under 90 days: nothing
        self.assertEqual(A(120, 30), 21)            # 4x the company median
        self.assertLess(A(400, 31, team_median=200), A(400, 31))  # a slow team is not punished for being slow
        self.assertGreater(A(1704, 102), A(741, 102))  # no flat cap: older keeps scoring higher
        self.assertEqual(A(120, 120), 0)            # typical for this company
        self.assertGreater(A(400, 31), A(400, 100))  # same age, more unusual at a fast-hiring company
        self.assertLess(A(10000, 10), signals.LIKELY_GHOST)  # age alone never says ghost

    def test_newer_copy_open(self):
        def job(jid, pub, loc="Remote"):
            return {"id": jid, "title": "Software Engineer", "location": loc, "text": "x" + jid, "url": jid,
                    "published_at": pub}
        fill = [{"id": "f%d" % i, "title": "Role %d" % i, "location": "Remote", "text": "f%d" % i, "url": str(i),
                 "published_at": "2026-11-01"} for i in range(5)]
        jobs = [job("old", "2024-01-01"), job("new", "2026-10-01"), job("elsewhere", "2026-10-01", "Tokyo")] + fill
        sc = signals.score_board([("2026-12-07", {j["id"]: j for j in jobs})])
        twin = [c for c in sc["old"]["components"] if c["key"] == "twin"]
        self.assertEqual(len(twin), 1)
        self.assertIn("same place", twin[0]["detail"])
        self.assertNotIn("twin", [c["key"] for c in sc["new"]["components"]])

    def test_age_detail_is_company_relative(self):
        c = [c for c in self.acme["a2"]["components"] if c["key"] == "age"][0]
        self.assertIn("median", c["detail"])
        self.assertIn("oldest of its 5 postings", c["detail"])

    def test_bumped_only_on_selective_boards(self):
        text = "Run our data platform with Kafka Spark Airflow and dbt for every analytics team here"
        def job(jid, pub, upd):
            return {"id": jid, "title": "T" + jid, "location": "X", "text": text + jid, "url": jid,
                    "published_at": pub, "updated_at": upd}
        old_bumped = job("a", "2025-06-01", "2026-12-05")
        quiet = [job(str(i), "2026-10-01", "2026-10-02") for i in range(5)]
        sel = signals.score_board([("2026-12-07", {j["id"]: j for j in [old_bumped] + quiet})])
        self.assertIn("bumped", [c["key"] for c in sel["a"]["components"]])
        bulk = [job(str(i), "2026-10-01", "2026-12-06") for i in range(5)]  # board touches everything weekly
        blk = signals.score_board([("2026-12-07", {j["id"]: j for j in [old_bumped] + bulk})])
        self.assertNotIn("bumped", [c["key"] for c in blk["a"]["components"]])

    def test_verdicts(self):
        V = signals.verdict
        self.assertEqual(V(55, 40), "likely ghost")
        self.assertEqual(V(55, 900), "likely ghost")   # evidence of a ghost wins over age
        self.assertEqual(V(45, 800), "evergreen")
        self.assertEqual(V(10, 800), "evergreen")      # two years open is evergreen whatever the score
        self.assertEqual(V(35, 400), "stale, verify")
        self.assertEqual(V(10, 100), "ok")

    def test_pay_status(self):
        P = signals.pay_status
        self.assertEqual(P({"location": "San Francisco, CA", "text": "Pay: $180,000 - $220,000", "pay_summary": ""}),
                         {"required": True, "disclosed": True})
        self.assertEqual(P({"location": "Seattle", "text": "no numbers", "pay_summary": ""}),
                         {"required": True, "disclosed": False})
        self.assertEqual(P({"location": "London, UK", "text": "x", "pay_summary": ""})["required"], False)
        self.assertEqual(P({"location": "New York", "text": "x", "pay_summary": "$200K - $250K"})["disclosed"], True)
        # formats seen on live boards
        for t in ["base salary range is: $200-230K + equity", "range is $65-$85/ hour", "$65 to $85/ hour",
                  "USD 120k-150k", "$147K - $238K", "$142,200 - $216,500",
                  "hourly rate for this role is $41/hr to $63/hr", "hourly rate for this role is $41 a hour"]:
            self.assertTrue(P({"location": "NYC", "text": t, "pay_summary": ""})["disclosed"], t)
        for t in ["A USD$500 Home office setup", "we consider several factors when setting each role's base pay range"]:
            self.assertFalse(P({"location": "NYC", "text": t, "pay_summary": ""})["disclosed"], t)
        # old snapshot without the field: unknown, never 'hidden'
        self.assertIsNone(P({"location": "New York", "text": "x"})["disclosed"])

    def test_fresh_job_ok(self):
        self.assertEqual(self.acme["a1"]["label"], "ok")

    def test_repost_detected(self):
        self.assertEqual(self.acme["a3c"]["reposts"], 2)
        self.assertEqual(self.acme["a3c"]["label"], "likely ghost")

    def test_talent_pool(self):
        self.assertEqual([c["key"] for c in self.acme["a4"]["components"]].count("talent"), 1)
        self.assertEqual(self.acme["a4"]["label"], "likely ghost")

    def test_updated_refresh(self):
        c = [c for c in self.acme["a5"]["components"] if c["key"] == "refreshed"][0]
        self.assertEqual(c["points"], 15)
        self.assertIn("2 time", c["detail"])

    def test_multi_location(self):
        self.assertTrue(any("6 locations" in c["detail"] for c in self.globex["g30"]["components"]))

    def test_known_false_alarm(self):
        # always-hiring role open 200 days: age alone no longer flags it
        self.assertEqual(self.acme["a2"]["label"], "ok")

    def test_talent_pool_phrases(self):
        yes = ["This is a talent pool for GTM Sales and Partnerships professionals",
               "This is a general expression of interest rather than a specific vacancy",
               "Join our talent community to hear about future opportunities.",
               "This is an evergreen requisition."]
        # real false positives seen on live boards with the old pattern
        no = ["launch and improve evergreen programs safely at scale",
              "always looking for ways to improve how work gets done",
              "share strategic recommendations and identify future opportunities",
              "build a talent network that serves OpenAI beyond any one opening",
              "Build targeted sourcing strategies for niche talent pools"]
        for t in yes:
            self.assertTrue(signals.is_talent_pool("Role", t), t)
        for t in no:
            self.assertFalse(signals.is_talent_pool("Recruiter", t), t)
        self.assertTrue(signals.is_talent_pool("Engineering Talent Community", ""))

    def test_overlap(self):
        a, b = signals.shingles("one two three four five"), signals.shingles("one two three four six")
        self.assertAlmostEqual(signals.overlap(a, b), 2 / 3)

    def test_same_location(self):
        self.assertTrue(signals.same_location("Remote - US", "Remote (United States)"))
        self.assertTrue(signals.same_location("New York, NY", "New York, NY, USA"))
        self.assertFalse(signals.same_location("Austin, TX", "Denver, CO"))
        self.assertFalse(signals.same_location("Austin, TX", ""))

    def test_repost_with_reworded_location(self):
        text = "Build and run the data platform at scale with Kafka Spark and Airflow for analytics teams"
        job = lambda jid, loc: {"id": jid, "title": "Data Engineer", "location": loc, "text": text,
                                "published_at": None, "updated_at": None, "url": jid}
        h = [("2026-12-01", {"x1": job("x1", "Remote - US")}), ("2026-12-08", {"x2": job("x2", "Remote (United States)")})]
        self.assertEqual(signals.score_board(h)["x2"]["reposts"], 1)

    def test_company_rate(self):
        r = signals.company_rate(self.acme)
        self.assertEqual(r["jobs"], 5)
        self.assertEqual(r["ghost"], 2)  # talent pool + triple repost


class TestEvaluate(unittest.TestCase):
    def test_demo_eval(self):
        scored = {k: signals.score_board(h, demo.TODAY.isoformat()) for k, h in demo.history().items()}
        m = evaluate.evaluate(scored, demo.LABELS)
        # Known misses, deliberately not tuned away to flatter the synthetic eval:
        # g30 (6-city copy, 70 days) is the known miss: copies alone (10) stay under STALE 30
        self.assertEqual((m["tp"], m["fp"], m["fn"]), (3, 0, 1))


class TestAudit(unittest.TestCase):
    def test_audit_demo(self):
        res = audit.audit_rows(demo.AUDIT_ROWS, get=demo.fake_get)
        self.assertEqual([r["status"] for r in res], ["live", "live", "closed", "unknown", "live"])
        self.assertEqual(res[4]["resolved_board"], "initrode")
        self.assertEqual(res[1]["date_gap_days"], 188)
        s = audit.summarize(res)
        self.assertEqual((s["closed"], s["looks_fresher"], s["domain_mismatch"]), (1, 1, 1))

    def test_domain_mismatch(self):
        self.assertFalse(audit.domain_mismatch("https://careers.acme.com/1", "Acme Inc"))
        self.assertFalse(audit.domain_mismatch("https://acme.wd5.myworkdayjobs.com/x", "Acme"))
        self.assertTrue(audit.domain_mismatch("https://bobshandyman.com/apply", "Globex Corp"))
        # acronym domains
        self.assertFalse(audit.domain_mismatch("https://jobs.sie.com/x", "Sony Interactive Entertainment"))
        # ATS allow-list is on a dot boundary
        self.assertTrue(audit.domain_mismatch("https://evil-greenhouse.io/apply", "Acme"))
        self.assertTrue(audit.domain_mismatch("https://greenhouse.io.evil.com/apply", "Acme"))
        self.assertFalse(audit.domain_mismatch("https://greenhouse.io/x", "Acme"))

    def test_render(self):
        out = audit.render(audit.audit_rows(demo.AUDIT_ROWS, get=demo.fake_get))
        self.assertIn("Already closed", out)
        weird = audit.render([{"company": "A|B", "title": "t", "status": "live", "date_gap_days": None, "flags": []}])
        self.assertIn("A\\|B", weird)


class TestExport(unittest.TestCase):
    def test_export_demo(self):
        import json
        from ghostwatch import export
        scored = {k: signals.score_board(h, demo.TODAY.isoformat()) for k, h in demo.history().items()}
        with tempfile.TemporaryDirectory() as d:
            export.export(scored, d, demo.TODAY.isoformat(), 3)
            b = json.load(open(os.path.join(d, "boards.json")))
            f = json.load(open(os.path.join(d, "flagged.json")))
        self.assertEqual([r["board"] for r in b["rows"]], ["acme", "globex"])
        self.assertEqual(f["rows"][0]["verdict"], "likely ghost")
        self.assertEqual(len({r["id"] for r in f["rows"]}), len(f["rows"]))
        self.assertEqual(b["meta"][0]["type"], "code")


class TestSite(unittest.TestCase):
    def test_render_site_escapes(self):
        from ghostwatch import site
        h = demo.history()
        h[("greenhouse", "acme")][-1][1]["a1"]["title"] = "<script>alert(1)</script>"
        h[("greenhouse", "acme")][-1][1]["a4"]["url"] = "javascript:alert(1)"
        scored = {k: signals.score_board(v, demo.TODAY.isoformat()) for k, v in h.items()}
        out = site.render_site(scored, demo.TODAY.isoformat(), 3)
        self.assertIn("<!DOCTYPE html>", out)
        self.assertNotIn("<script>alert(1)", out)
        self.assertNotIn('href="javascript:', out)
        self.assertIn("Engineering Talent Community", out)


class TestSiteHelpers(unittest.TestCase):
    def test_initials_and_names(self):
        from ghostwatch import site
        self.assertEqual(site._initials("Schrödinger"), "S")
        self.assertEqual(site._initials("Sony Interactive Entertainment"), "SI")
        self.assertEqual(site._display("liveramp-inc", {}), "Liveramp Inc")
        self.assertEqual(site._reason_parts("open 517 days (published date) +25"), ("Open 517 days (published date)", "+25"))


class TestPayRate(unittest.TestCase):
    def test_pay_rate_unknown_before_collection(self):
        from ghostwatch import export
        def board(with_field):
            jobs = {}
            for i, txt in enumerate(["Salary $150,000 - $200,000", "no pay here"]):
                j = {"id": str(i), "title": "T%d" % i, "location": "New York", "text": txt, "url": str(i),
                     "published_at": "2026-11-01", "updated_at": None}
                if with_field:
                    j["pay_summary"] = ""
                jobs[str(i)] = j
            return signals.score_board([("2026-12-07", jobs)])
        old = export.board_rows({("ashby", "x"): board(False)})[0]
        new = export.board_rows({("ashby", "x"): board(True)})[0]
        self.assertIsNone(old["pay_disclosed_pct"])   # not 100%
        self.assertEqual(new["pay_disclosed_pct"], 50.0)


class TestStore(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            store.save_snapshot("2026-12-01", "greenhouse", "acme", [{"id": "1", "title": "x"}], d)
            store.save_snapshot("2026-12-02", "greenhouse", "acme", [{"id": "2", "title": "y"}], d)
            h = store.load_history(d)[("greenhouse", "acme")]
            self.assertEqual([day for day, _ in h], ["2026-12-01", "2026-12-02"])

    def test_text_stored_once_and_rehydrated(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.join(d, "snapshots")
            job = {"id": "1", "title": "x", "text": "same long description"}
            for day in ("2026-12-01", "2026-12-02", "2026-12-03"):
                store.save_snapshot(day, "greenhouse", "acme", [dict(job)], root)
            texts = [f for _, _, fs in os.walk(os.path.join(d, "texts")) for f in fs]
            self.assertEqual(len(texts), 1)
            with open(os.path.join(root, "2026-12-01", "greenhouse__acme.json")) as f:
                self.assertNotIn("same long description", f.read())
            h = store.load_history(root)[("greenhouse", "acme")]
            self.assertEqual(h[-1][1]["1"]["text"], "same long description")

    def test_old_inline_text_snapshots_still_load(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "2026-11-01"))
            with open(os.path.join(d, "2026-11-01", "greenhouse__acme.json"), "w") as f:
                json.dump([{"id": "1", "title": "x", "text": "inline"}], f)
            self.assertEqual(store.load_history(d)[("greenhouse", "acme")][0][1]["1"]["text"], "inline")

    def test_read_boards(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "b.txt")
            with open(p, "w") as f:
                f.write("# comment\ngreenhouse gleanwork  # Glean\n\nashby cohere\n")
            self.assertEqual(store.read_boards(p), [("greenhouse", "gleanwork"), ("ashby", "cohere")])


if __name__ == "__main__":
    unittest.main()


class ReadmeStatsTest(unittest.TestCase):
    def test_only_marked_blocks_change(self):
        from ghostwatch import readme
        text = "keep\n<!-- stats:tldr -->old<!-- /stats:tldr -->\nkeep too\n<!-- stats:findings -->\nx\n<!-- /stats:findings -->"
        out = readme.update_readme(text, {"tldr": "new line", "findings": "a\nb"})
        self.assertIn("<!-- stats:tldr -->new line<!-- /stats:tldr -->", out)
        self.assertIn("<!-- stats:findings -->\na\nb\n<!-- /stats:findings -->", out)
        self.assertTrue(out.startswith("keep\n") and "keep too" in out)

    def test_blocks_count_postings(self):
        from ghostwatch import readme
        scored = {k: signals.score_board(h, demo.TODAY.isoformat()) for k, h in demo.history().items()}
        b = readme.stats_blocks(scored, demo.TODAY.isoformat(), {})
        n = sum(len(v) for v in scored.values())
        self.assertIn("%d open postings" % n, b["tldr"])
        self.assertIn("| Verdict | Count |", b["findings"])

