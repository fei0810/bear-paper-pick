#!/usr/bin/env python3
"""Offline regression checks for state handling, retries, exit codes and multi-seed merging."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import fetch  # noqa: E402


def run_cli(*args, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPTS / "fetch.py"), *args], capture_output=True, text=True, cwd=cwd)


class FetchRegressionTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch("config.read_dotenv", return_value={}).start()
        patch.dict(os.environ, {"OPENALEX_API_KEY": ""}).start()

    def run_main(self, *args):
        with patch.object(sys, "argv", ["fetch.py", *args]):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                fetch.main()
        return output.getvalue()

    def test_seen_is_idempotent_and_feedback_is_history(self):
        with tempfile.TemporaryDirectory() as directory:
            seen = str(Path(directory) / "seen.json")
            self.run_main("seen", "init", seen)
            self.run_main("seen", "add", seen, "W1", "A paper")
            self.run_main("seen", "add", seen, "W1", "A paper")
            self.run_main("seen", "feedback", seen, "W1", "up")
            self.run_main("seen", "feedback", seen, "W1", "down")
            state = json.loads(Path(seen).read_text())
            self.assertEqual(len(state), 1)
            self.assertEqual([item["value"] for item in state[0]["feedback"]], ["up", "down"])

    def test_candidates_and_seen_deduplicate_normalized_dois(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            candidates = directory / "candidates.json"
            seen = str(directory / "seen.json")
            fetch.save([
                {"id": "W1", "doi": "10.1/example"},
                {"id": "W2", "doi": "https://doi.org/10.1/EXAMPLE"},
            ], str(candidates))
            self.assertEqual(len(json.loads(candidates.read_text())), 1)
            self.run_main("seen", "init", seen)
            self.run_main("seen", "add", seen, "W1", "A paper", "--doi", "10.1/example")
            self.run_main("seen", "add", seen, "W2", "The same paper", "--doi", "https://doi.org/10.1/EXAMPLE")
            self.assertEqual(len(json.loads(Path(seen).read_text())), 1)

    def test_archive_only_removes_eligible_candidates(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            candidates = directory / "candidates.json"
            seen = directory / "seen.json"
            fetch.write_json([{"id": "W-seen"}], str(seen))
            fetch.write_json([
                {"id": "W-seen", "year": 2024, "channel": "cites:W0"},
                {"id": "W-old", "year": 2010, "channel": "search:test"},
                {"id": "W-keep", "year": 2024, "channel": "refs"},
            ], str(candidates))
            fetch.archive_pool(str(candidates), maximum=2)
            active = json.loads(candidates.read_text())
            archived = list((directory / "archive").glob("candidates-*.json"))
            self.assertEqual({item["id"] for item in active}, {"W-old", "W-keep"})
            self.assertEqual(len(archived), 1)
            self.assertEqual(json.loads(archived[0].read_text())["records"][0]["id"], "W-seen")

    def test_bibtex_keys_are_unique_and_values_are_escaped(self):
        work = {
            "id": "https://openalex.org/W1",
            "display_name": "A {test}",
            "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
            "publication_year": 2026,
            "doi": "https://doi.org/10.1/x",
            "primary_location": {},
            "best_oa_location": {},
            "abstract_inverted_index": {},
            "type": "preprint",
        }
        keys = set()
        first = fetch.bibtex(work, used_keys=keys)
        second = fetch.bibtex(work, used_keys=keys)
        self.assertIn("@misc{Lovelace2026,", first)
        self.assertIn("@misc{Lovelace2026a,", second)
        self.assertIn(r"A \{test\}", first)

    def test_s2_merges_all_positive_seed_results(self):
        def fake_get(url, headers=None):
            title = "first" if "/p1?" in url else "second"
            return {"recommendedPapers": [{
                "paperId": title,
                "title": title,
                "year": 2026,
                "authors": [],
                "externalIds": {},
            }]}

        with patch.dict(os.environ, {"SEMANTIC_SCHOLAR_API_KEY": "test-key"}, clear=False), patch.object(fetch, "get", fake_get):
            output = self.run_main("s2", "--pos", "p1,p2", "--limit", "6", "--noabstract")
        self.assertIn("title: first", output)
        self.assertIn("title: second", output)

    @unittest.skipIf(fetch.fcntl is None, "fcntl unavailable on this platform")
    def test_concurrent_savers_do_not_lose_records(self):
        with tempfile.TemporaryDirectory() as directory:
            pool = Path(directory) / "candidates.json"
            code = ("import sys, io, contextlib; sys.path.insert(0, sys.argv[1]); import fetch\n"
                    "for i in range(40):\n"
                    "    with contextlib.redirect_stdout(io.StringIO()):\n"
                    "        fetch.save([{'id': sys.argv[2] + str(i), 'doi': ''}], sys.argv[3])\n")
            workers = [subprocess.Popen([sys.executable, "-c", code, str(SCRIPTS), prefix, str(pool)]) for prefix in "ABC"]
            for worker in workers:
                self.assertEqual(worker.wait(), 0)
            self.assertEqual(len(json.loads(pool.read_text())), 120)

    def test_seed_identifiers_block_s2_and_doi_variants(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / "seeds.txt").write_text(
                "# Transformer\nW2626778328 10.48550/arXiv.1706.03762 arXiv:1706.03762  # 同一粒种子\nW111\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                fetch.save([
                    {"id": "W2626778328", "doi": ""},
                    {"id": "arXiv:1706.03762", "doi": "10.48550/arXiv.1706.03762", "channel": "s2"},
                    {"id": "doi:10.48550/arxiv.1706.03762", "doi": "https://doi.org/10.48550/ARXIV.1706.03762"},
                    {"id": "W111", "doi": None},
                    {"id": "W5", "doi": "10.1/keep"},
                ], str(directory / "candidates.json"))
            self.assertIn("种子剔除 4", output.getvalue())
            self.assertEqual([c["id"] for c in json.loads((directory / "candidates.json").read_text())], ["W5"])

    def test_record_without_abstract_has_no_abstract_language(self):
        work = {"id": "https://openalex.org/W1", "display_name": "T", "language": "en", "abstract_inverted_index": None}
        self.assertIsNone(fetch.record(work, "search:x")["abstract_language"])
        work["abstract_inverted_index"] = {"Hello": [0], "world.": [1]}
        self.assertEqual(fetch.record(work, "search:x")["abstract_language"], "en")

    def test_get_retries_transient_errors_then_succeeds(self):
        calls, delays = [], []

        def fake_urlopen(request, timeout):
            calls.append(request.full_url)
            if len(calls) < 3:
                raise urllib.error.HTTPError(request.full_url, 503, "busy", {"Retry-After": "0"}, None)
            return io.BytesIO(b'{"ok": true}')

        with patch.object(fetch.urllib.request, "urlopen", fake_urlopen):
            self.assertEqual(fetch.get("https://api.openalex.org/works", sleeper=delays.append), {"ok": True})
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(delays), 2)

    def test_get_does_not_retry_client_errors(self):
        calls = []

        def fake_urlopen(request, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(request.full_url, 404, "missing", {}, None)

        with patch.object(fetch.urllib.request, "urlopen", fake_urlopen), self.assertRaises(urllib.error.HTTPError):
            fetch.get("https://api.openalex.org/works/W0", sleeper=lambda _: None)
        self.assertEqual(len(calls), 1)

    def test_exit_codes_separate_usage_state_and_success(self):
        with tempfile.TemporaryDirectory() as directory:
            seen = str(Path(directory) / "seen.json")
            self.assertEqual(run_cli("search", "llm", "--limit").returncode, 64)
            self.assertEqual(run_cli("search", "llm", "--limit", "ten").returncode, 64)
            self.assertEqual(run_cli("search", "llm", "--limit", "0").returncode, 64)
            self.assertEqual(run_cli("no-such-command").returncode, 64)
            self.assertEqual(run_cli("work").returncode, 64)
            self.assertEqual(run_cli("seen", "init", seen).returncode, 0)
            self.assertEqual(run_cli("seen", "init", seen).returncode, 65)
            self.assertEqual(run_cli("seen", "feedback", seen, "W404", "up").returncode, 65)
            Path(seen).write_text("{broken", encoding="utf-8")
            self.assertEqual(run_cli("seen", "list", seen).returncode, 65)

    def test_s2_api_key_alias_fallback_and_precedence(self):
        import config
        with patch.dict(os.environ, {"S2_API_KEY": "alias-key"}, clear=True):
            self.assertEqual(config.setting("SEMANTIC_SCHOLAR_API_KEY", aliases=("S2_API_KEY",)), "alias-key")
        with patch.dict(os.environ, {"SEMANTIC_SCHOLAR_API_KEY": "primary-key", "S2_API_KEY": "alias-key"}, clear=True):
            self.assertEqual(config.setting("SEMANTIC_SCHOLAR_API_KEY", aliases=("S2_API_KEY",)), "primary-key")

    def test_report_written_on_upstream_failure_and_s2_skip_but_not_usage_error(self):
        with tempfile.TemporaryDirectory() as directory:
            failed_report = Path(directory) / "failed.json"
            skipped_report = Path(directory) / "skipped.json"
            usage_report = Path(directory) / "usage.json"
            err = urllib.error.HTTPError("https://api.openalex.org/works", 429, "Too Many Requests", {}, None)
            with patch.object(fetch, "get", side_effect=err), self.assertRaises(urllib.error.HTTPError):
                self.run_main("search", "test", "--report", str(failed_report))
            report = json.loads(failed_report.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["returned"], 0)
            self.assertEqual(report["error"], "HTTP 429")
            with patch.dict(os.environ, {"SEMANTIC_SCHOLAR_API_KEY": "", "S2_API_KEY": ""}, clear=False), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    self.run_main("s2", "--pos", "W1", "--report", str(skipped_report))
            self.assertEqual(ctx.exception.code, 2)
            self.assertEqual(json.loads(skipped_report.read_text(encoding="utf-8"))["status"], "skipped")
            with self.assertRaises(fetch.UsageError):
                self.run_main("search", "--report", str(usage_report))
            self.assertFalse(usage_report.exists())

    def test_work_batch_ids_and_from_file_import(self):
        calls = []

        def fake_get(url, headers=None):
            calls.append(url)
            if "ids.openalex" in url:
                return {"results": [
                    {"id": "https://openalex.org/W2", "display_name": "Paper Two"},
                    {"id": "https://openalex.org/W1", "display_name": "Paper One"},
                ]}
            return {"id": "https://openalex.org/W3", "display_name": "Paper Three", "doi": "https://doi.org/10.1/three"}

        with tempfile.TemporaryDirectory() as directory:
            id_file = Path(directory) / "discovery.json"
            id_file.write_text(json.dumps({"schema_version": "bear-paper-pick-discovery-v1", "items": [{"id": "W1"}, {"id": "W2"}, {"doi": "10.1/three"}]}), encoding="utf-8")
            pool = Path(directory) / "candidates.json"
            with patch.object(fetch, "get", fake_get):
                self.run_main("work", "--from-file", str(id_file), "--save", str(pool))
            saved = json.loads(pool.read_text(encoding="utf-8"))
            self.assertEqual([item["id"] for item in saved], ["W1", "W2", "W3"])
            self.assertEqual(len(calls), 2)
            self.assertIn("ids.openalex%3AW1%7CW2", calls[0])
            # Text file with comments and missing W ID raises UpstreamError
            txt_file = Path(directory) / "ids.txt"
            txt_file.write_text("# comment\nW1\nW999\n", encoding="utf-8")
            with patch.object(fetch, "get", lambda url, headers=None: {"results": [{"id": "https://openalex.org/W1", "display_name": "One"}]}):
                with self.assertRaises(fetch.UpstreamError):
                    self.run_main("work", "--from-file", str(txt_file))
            # arXiv prefix & URL normalize to OpenAlex-resolvable DataCite DOI; missing file exits 65
            self.assertEqual(fetch.norm_id("arXiv:2401.12345"), "doi:10.48550/arXiv.2401.12345")
            self.assertEqual(fetch.norm_id("https://arxiv.org/abs/2401.12345v2"), "doi:10.48550/arXiv.2401.12345")
            self.assertEqual(run_cli("work", "--from-file", str(Path(directory) / "missing.txt")).returncode, 65)

    def test_refs_and_canon_use_select_only_on_first_hop_and_list_works_uses_200(self):
        urls = []

        def fake_get(url, headers=None):
            urls.append(url)
            if "select=id%2Creferenced_works" in url:
                if "cites%3AW1" in url:
                    return {"results": [{"id": "https://openalex.org/W10", "referenced_works": ["https://openalex.org/W99"]}]}
                return {"id": "https://openalex.org/W1", "referenced_works": ["https://openalex.org/W99"]}
            return {"meta": {"count": 1, "next_cursor": None}, "results": [{"id": "https://openalex.org/W99", "display_name": "Ref", "is_retracted": False, "language": "en"}]}

        with patch.object(fetch, "get", fake_get):
            self.run_main("refs", "W1")
            self.run_main("canon", "W1")
            fetch.list_works({"search": "x"}, 250)
        self.assertIn("select=id%2Creferenced_works", urls[0])
        self.assertNotIn("select=", urls[1])
        self.assertIn("select=id%2Creferenced_works", urls[2])
        self.assertNotIn("select=", urls[3])
        self.assertIn("per-page=200", urls[4])

    def test_profile_snapshot_selection_policy_flags(self):
        import profile_snapshot
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "profile.json"
            with contextlib.redirect_stdout(io.StringIO()):
                rc = profile_snapshot.main([
                    "create", "--line", "demo", "--seed", "W1",
                    "--axis", "method=Uses causal inference",
                    "--logical-form", "Test causal generalization.",
                    "--recent-since", "2026-07-01", "--max-per-seed", "3",
                    "--out", str(out),
                ])
            self.assertEqual(rc, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["selection_policy"], {"recent_since": "2026-07-01", "max_per_seed": 3})
            with contextlib.redirect_stderr(io.StringIO()):
                bad_rc = profile_snapshot.main([
                    "create", "--line", "demo", "--seed", "W1",
                    "--axis", "method=Uses causal inference",
                    "--logical-form", "Test.", "--max-per-seed", "0", "--out", str(out),
                ])
            self.assertEqual(bad_rc, 1)

    def test_enrich_verifies_s2_doi_enforces_native_english_tags_and_skips_epmc_for_cs(self):
        with tempfile.TemporaryDirectory() as directory:
            pool_path = Path(directory) / "candidates.json"
            cs_pool = [
                {"id": "W_cs_arxiv", "doi": "10.48550/arXiv.2501.00001", "title": "CS Preprint", "type": "preprint",
                 "topics": [{"domain": {"display_name": "Physical Sciences"}}], "abstract": "", "abstract_language": None},
                {"id": "W_cs_neurips", "doi": "10.5555/neurips.2025.1", "title": "CS Proceedings", "type": "proceedings-article",
                 "topics": [{"domain": {"display_name": "Physical Sciences"}}], "abstract": "Proceedings abstract.", "abstract_language": "en"},
                {"id": "W_s2_unlabeled", "doi": "10.1145/999999", "title": "ACM Paper", "type": "proceedings-article",
                 "topics": [{"domain": {"display_name": "Physical Sciences"}}], "abstract": "", "abstract_language": None},
            ]
            fetch.write_json(cs_pool, str(pool_path))
            called_urls = []

            def fake_cs_get(url, headers=None, **kw):
                called_urls.append(url)
                if "semanticscholar.org/graph/v1/paper/batch" in url:
                    # Deliberately out-of-order + wrong DOI at index 0 + duplicate conflict check
                    return [
                        {"paperId": "wrong", "externalIds": {"DOI": "10.9999/other-paper"}, "abstract": "WRONG ABSTRACT MUST NOT TRANSPLANT."},
                        {"paperId": "ok_acm", "externalIds": {"DOI": "10.1145/999999"}, "abstract": "English text from S2 without native language metadata."},
                        {"paperId": "ok_ax", "externalIds": {"DOI": "10.48550/arXiv.2501.00001"}, "abstract": "ArXiv abstract from S2."},
                    ]
                if "api.crossref.org/works" in url:
                    return {"message": {"items": [
                        {"DOI": "10.48550/arxiv.2501.00001", "language": "en", "relation": {"is-preprint-of": [{"id": "10.5555/neurips.2025.1", "id-type": "doi"}]}},
                        {"DOI": "10.1145/999999"},  # No language tag in Crossref
                    ]}}
                raise AssertionError(f"Unexpected non-CS upstream call: {url}")

            with patch.object(fetch, "get", fake_cs_get):
                self.run_main("enrich", str(pool_path))
            self.assertFalse(any("europepmc" in u or "biorxiv" in u for u in called_urls))
            enriched = {it["id"]: it for it in json.loads(pool_path.read_text(encoding="utf-8"))}
            # Crossref provided native language='en' for W_cs_arxiv; S2 provided verified-DOI abstract
            self.assertEqual(enriched["W_cs_arxiv"]["abstract"], "ArXiv abstract from S2.")
            self.assertEqual(enriched["W_cs_arxiv"]["abstract_language"], "en")
            # W_s2_unlabeled got S2 abstract (NOT wrong index-0 abstract!), but NO native 'en' tag -> stays None
            self.assertEqual(enriched["W_s2_unlabeled"]["abstract"], "English text from S2 without native language metadata.")
            self.assertIsNone(enriched["W_s2_unlabeled"]["abstract_language"])
            # Bidirectional version_links between arXiv preprint and NeurIPS proceedings-article
            self.assertEqual(enriched["W_cs_arxiv"]["version_links"][0]["target_id"], "W_cs_neurips")
            self.assertEqual(enriched["W_cs_neurips"]["version_links"][0]["target_id"], "W_cs_arxiv")
            self.assertEqual(enriched["W_cs_neurips"]["version_links"][0]["relation"], "has-preprint")

    def test_enrich_biomed_epmc_native_eng_and_non_english_veto(self):
        with tempfile.TemporaryDirectory() as directory:
            pool_path = Path(directory) / "candidates.json"
            biomed_pool = [
                {"id": "W_bio_pre", "doi": "10.1101/2026.01.01.111", "title": "BioRxiv Preprint", "type": "preprint", "abstract": "", "abstract_language": None},
                {"id": "W_french", "doi": "10.1016/j.annonc.2026.02", "title": "Bilingual Oncology Paper", "type": "journal-article",
                 "abstract": "Short English summary followed by French text.", "abstract_language": None},
            ]
            fetch.write_json(biomed_pool, str(pool_path))

            def fake_bio_get(url, headers=None, **kw):
                if "semanticscholar.org" in url:
                    return []
                if "api.crossref.org" in url:
                    return {"message": {"items": [{"DOI": "10.1016/j.annonc.2026.02", "language": "en"}]}}
                if "api.biorxiv.org" in url:
                    return {"collection": [{"published_doi": "10.1038/s41591-026-9999-z"}]}
                if "europepmc" in url:
                    return {"resultList": {"result": [
                        {"doi": "10.1101/2026.01.01.111", "language": "eng", "abstractText": "<p>Abstract: Native EPMC English abstract.</p>"},
                        {"doi": "10.1016/j.annonc.2026.02", "language": "fre", "abstractText": "Resume en francais."},
                    ]}}
                raise AssertionError(url)

            with patch.object(fetch, "get", fake_bio_get):
                self.run_main("enrich", str(pool_path))
            enriched = {it["id"]: it for it in json.loads(pool_path.read_text(encoding="utf-8"))}
            self.assertEqual(enriched["W_bio_pre"]["abstract"], "Native EPMC English abstract.")
            self.assertEqual(enriched["W_bio_pre"]["abstract_language"], "en")
            self.assertEqual(enriched["W_bio_pre"]["version_links"][0]["doi"], "10.1038/s41591-026-9999-z")
            # EPMC 'fre' vetoes stamping abstract_language='en'
            self.assertIsNone(enriched["W_french"]["abstract_language"])

    def test_feedback_note_and_profile_snapshot_update_workflow(self):
        import profile_snapshot
        with tempfile.TemporaryDirectory() as directory:
            seen = str(Path(directory) / "seen.json")
            self.run_main("seen", "init", seen)
            self.run_main("seen", "add", seen, "W1", "Retrospective Cohort Paper")
            self.run_main("seen", "feedback", seen, "W1", "down", "--note", "回顾性小样本病例对照，非前瞻筛查")
            listed = self.run_main("seen", "list", seen)
            self.assertIn("回顾性小样本病例对照", listed)
            state = json.loads(Path(seen).read_text(encoding="utf-8"))
            self.assertEqual(state[0]["feedback"][-1]["note"], "回顾性小样本病例对照，非前瞻筛查")

            prof_path = Path(directory) / "profile.json"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(profile_snapshot.main([
                    "create", "--line", "cs-agents", "--seed", "W1",
                    "--axis", "method=Tool-use planning", "--logical-form", "Plan and verify.",
                    "--recent-since", "2026-07-01", "--out", str(prof_path),
                ]), 0)
                self.assertEqual(profile_snapshot.main([
                    "update", str(prof_path), "--recent-since", "2026-10-01",
                    "--add-seed", "W2", "--axis", "method=Tool-use planning with execution verification",
                    "--negative-axis", "pure_chat=Prompt-only chat without environment verification",
                ]), 0)
            updated = json.loads(prof_path.read_text(encoding="utf-8"))
            self.assertEqual(updated["selection_policy"]["recent_since"], "2026-10-01")
            self.assertEqual(updated["seed_ids"], ["W1", "W2"])
            self.assertIn("execution verification", updated["positive_axes"][0]["description"])
            self.assertEqual(updated["negative_axes"][0]["id"], "pure_chat")

    def test_verify_datacite_arxiv_fallback_subcommand_help_and_archive_dry_run(self):
        import urllib.error
        with tempfile.TemporaryDirectory() as directory:
            pool_path = Path(directory) / "candidates.json"
            items = [
                {"id": "W_arxiv", "doi": "10.48550/arxiv.2511.13646", "title": "Live-SWE-agent: Can Software Engineering Agents Self-Evolve on the Fly?", "year": 2025, "publication_date": "2025-11-01", "channel": "search:swe"},
                {"id": "W_zen", "doi": "10.9999/custom-datacite.1", "title": "Custom DataCite Paper", "year": 2026, "channel": "search:swe"},
                {"id": "W_old", "doi": "10.1000/old", "title": "Old Search Paper", "year": 2012, "channel": "search:swe"},
            ]
            pool_path.write_text(json.dumps(items), encoding="utf-8")

            def fake_get(url, headers=None, body=None):
                if "crossref.org" in url:
                    raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
                if "api.datacite.org/dois/10.48550%2Farxiv.2511.13646" in url:
                    return {"data": {"attributes": {
                        "doi": "10.48550/arxiv.2511.13646",
                        "titles": [{"title": "Live-SWE-agent: Can Software Engineering Agents Self-Evolve on the Fly?"}],
                        "dates": [
                            {"date": "2025-11-24T15:55:51Z", "dateType": "Submitted", "dateInformation": "v3"},
                            {"date": "2025-11-17T17:58:18Z", "dateType": "Submitted", "dateInformation": "v1"},
                        ],
                    }}}
                if "api.datacite.org/dois/10.9999%2Fcustom-datacite.1" in url:
                    return {"data": {"attributes": {
                        "doi": "10.9999/custom-datacite.1",
                        "titles": [{"title": "Custom DataCite Paper"}],
                        "dates": [{"date": "2026-06-15", "dateType": "Issued"}],
                    }}}
                raise AssertionError(url)

            with patch.object(fetch, "get", fake_get):
                self.run_main("verify", str(pool_path), "W_arxiv", "W_zen")
            verified = {it["id"]: it for it in json.loads(pool_path.read_text(encoding="utf-8"))}
            self.assertFalse(verified["W_arxiv"]["metadata_conflict"])
            self.assertEqual(verified["W_arxiv"]["publication_date"], "2025-11-17")
            self.assertEqual(verified["W_arxiv"]["metadata_verification"]["date_field"], "datacite:Submitted")
            self.assertFalse(verified["W_zen"]["metadata_conflict"])
            self.assertEqual(verified["W_zen"]["publication_date"], "2026-06-15")

            # Subcommand --help prints docstring instead of raising UsageError
            help_out = self.run_main("verify", "--help")
            self.assertIn("paper-radar 取数助手", help_out)

            # pool archive --dry-run previews without mutating candidates.json
            preview = self.run_main("pool", "archive", str(pool_path), "--max", "2", "--dry-run")
            self.assertIn("预览将归档 1 条", preview)
            self.assertEqual(len(json.loads(pool_path.read_text(encoding="utf-8"))), 3)

    def test_datacite_prefers_submitted_over_created_and_enrich_no_s2_and_language_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            pool_path = Path(directory) / "candidates.json"
            items = [
                {"id": "W_dc", "doi": "10.48550/arxiv.2601.00001", "title": "DataCite Date Priority", "year": 2026},
                {"id": "W_fr_orig", "doi": "10.1000/fr1", "title": "Article Francais", "abstract": "Texte francais.", "abstract_language": "fr"},
                {"id": "W_conflict", "doi": "10.1000/conf1", "type": "preprint", "title": "Bilingual Entry", "abstract": "Some text.", "abstract_language": "en"},
                {"id": "W_noabs", "doi": "10.1000/noabs1", "title": "Needs Abstract"},
            ]
            pool_path.write_text(json.dumps(items), encoding="utf-8")

            def fake_dc(url, headers=None, body=None):
                if "api.datacite.org" in url:
                    return {"data": {"attributes": {
                        "doi": "10.48550/arxiv.2601.00001",
                        "titles": [{"title": "DataCite Date Priority"}],
                        "dates": [
                            {"date": "2025-12-01", "dateType": "Created"},
                            {"date": "2026-01-05T12:00:00Z", "dateType": "Submitted", "dateInformation": "v1"},
                        ],
                    }}}
                raise AssertionError(url)

            with patch.object(fetch, "get", fake_dc):
                self.run_main("verify", str(pool_path), "W_dc")
            after_verify = {it["id"]: it for it in json.loads(pool_path.read_text(encoding="utf-8"))}
            self.assertEqual(after_verify["W_dc"]["publication_date"], "2026-01-05")
            self.assertEqual(after_verify["W_dc"]["metadata_verification"]["date_field"], "datacite:Submitted")

            s2_called = []
            def fake_enrich(url, headers=None, body=None):
                if "semanticscholar.org" in url:
                    s2_called.append(url)
                    raise AssertionError("S2 should not be called when --no-s2 is passed")
                if "api.crossref.org/works?" in url:
                    return {"message": {"items": [
                        {"DOI": "10.1000/fr1", "language": "en"},
                        {"DOI": "10.1000/conf1", "language": "fre"},
                        {"DOI": "10.1000/noabs1", "language": "en", "abstract": "<jats:p>Crossref English abstract.</jats:p>"},
                    ]}}
                raise AssertionError(url)

            with patch.object(fetch, "get", fake_enrich):
                self.run_main("enrich", str(pool_path), "--no-s2")
            self.assertEqual(s2_called, [])
            after_enrich = {it["id"]: it for it in json.loads(pool_path.read_text(encoding="utf-8"))}
            # Existing 'fr' is preserved, not overwritten by Crossref 'en'
            self.assertEqual(after_enrich["W_fr_orig"]["abstract_language"], "fr")
            # Existing 'en' conflicted by Crossref 'fre' is revoked
            self.assertIsNone(after_enrich["W_conflict"]["abstract_language"])
            self.assertTrue(after_enrich["W_conflict"]["language_conflict"])
            # Missing abstract filled from Crossref without S2
            self.assertEqual(after_enrich["W_noabs"]["abstract"], "Crossref English abstract.")
            self.assertEqual(after_enrich["W_noabs"]["abstract_language"], "en")


    def test_archive_protects_multichannel_and_prioritizes_excludes_plus_inproceedings_and_recipes(self):
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            cpath = d / "candidates.json"
            fetch.write_json([], str(d / "seen.json"))
            fetch.write_json([
                {"id": "W_promoted", "year": 2012, "channel": "search:old", "channels": ["search:old", "cites:W0"]},
                {"id": "W_excl", "year": 2026, "channel": "cites:W0", "channels": ["cites:W0"]},
                {"id": "W_pure_search", "year": 2020, "channel": "search:x", "channels": ["search:x"]},
            ], str(cpath))
            fetch.archive_pool(str(cpath), maximum=2, exclude_ids={"W_excl"})
            active = json.loads(cpath.read_text(encoding="utf-8"))
            self.assertEqual({x["id"] for x in active}, {"W_promoted", "W_pure_search"})

            bib = fetch.bibtex_record({"id": "W_conf", "title": "Conf Paper", "authors": ["Grace Hopper"], "year": 2025,
                                       "type": "proceedings-article", "venue": "NeurIPS 2025", "doi": "10.1000/c"})
            self.assertTrue(bib.startswith("@inproceedings{"))
            self.assertIn("booktitle = {NeurIPS 2025}", bib)

            import profile_snapshot
            prof_path = d / "profile.json"
            profile_snapshot.main(["create", "--line", "t", "--seed", "W1", "--seed", "W2",
                                   "--axis", "a=desc a", "--axis", "b=desc b", "--logical-form", "test form", "--out", str(prof_path)])
            profile_snapshot.main(["update", str(prof_path), "--lookback-days", "14",
                                   "--remove-seed", "W2", "--remove-axis", "b",
                                   "--add-query", "MOF DFT", "--add-author", "A123"])
            updated = profile_snapshot.read_profile(prof_path)
            self.assertEqual(updated["seed_ids"], ["W1"])
            self.assertEqual([a["id"] for a in updated["positive_axes"]], ["a"])
            self.assertEqual(updated["selection_policy"]["lookback_days"], 14)
            self.assertEqual(updated["search_recipes"], {"queries": ["MOF DFT"], "author_ids": ["A123"]})


if __name__ == "__main__":
    unittest.main()
