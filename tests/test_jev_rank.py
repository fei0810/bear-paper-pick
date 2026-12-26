#!/usr/bin/env python3
"""Offline contract tests for the Jev adapter; no API key or network is needed."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import jev_rank  # noqa: E402


class FakeClient:
    def __init__(self):
        self.calls = []
        self.config = {"model": "jev-1.13.0"}

    def list_models(self):
        return {"models": [{"name": "jev-latest"}]}, {"attempts": 1, "latency_ms": 1}

    def answers_for(self, state, questions):
        answers = {}
        for question_id, question in questions.items():
            if question["type"] == "choice":
                choice = next(iter(question["criteria"]))
                answers[question_id] = {"type": "choice", "choice": choice, "probabilities": {key: float(key == choice) for key in question["criteria"]}, "confidence": 1.0}
            elif question["type"] == "score":
                answers[question_id] = {"type": "score", "score": 2.0, "legend": {"0": "x"}, "probabilities": {str(i): float(i == 2) for i in range(len(question["criteria"]))}, "confidence": 1.0}
            else:
                answers[question_id] = {"type": "noul", "noul": 0.0}
        return answers

    def evaluate(self, state, questions):
        self.calls.append((state, questions))
        answers = self.answers_for(state, questions)
        return {"model": "jev-1.13.0", "answers": answers, "usage": {"input_tokens": 9, "output_tokens": 1}}, {"attempts": 1, "latency_ms": 1}


PROFILE = {
    "schema_version": "paper-radar-profile-v1",
    "line_name": "test",
    "seed_ids": ["W0"],
    "positive_axes": [{"id": "method", "description": "Uses a specified method"}],
    "negative_axes": [],
    "logical_form": "Transfer a defined method to a defined research problem.",
    "layer_targets": {"core": "2-4", "adjacent": "2-3", "cross_domain": "0-2", "canonical": "1-2"},
    "language": "en",
}
CONFIG = {"api_key": "test", "model": "jev-1.13.0", "mode": "shadow", "scope": jev_rank.ALLOWED_SCOPE, "min_confidence": None}


def candidate(paper_id, **extra):
    base = {"id": paper_id, "doi": f"10.1/{paper_id}", "title": f"Title {paper_id}", "year": 2026,
            "abstract": "An English abstract. It has a second sentence.", "abstract_language": "en"}
    base.update(extra)
    return base


class JevRankTests(unittest.TestCase):
    def test_dotenv_is_loaded_but_environment_takes_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("TYPESAFE_API_KEY=file-key\nJEV_MODEL=file-model\n", encoding="utf-8")
            with patch.dict(os.environ, {"TYPESAFE_API_KEY": "environment-key"}, clear=True):
                config = jev_rank.load_config(env_file)
            self.assertEqual(config["api_key"], "environment-key")
            self.assertEqual(config["model"], "file-model")

    def test_dotenv_inline_comments_are_stripped_only_when_unquoted(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text('A=abc  # note\nB="x # kept"\nC=abc#nospace\nD=  # empty\n', encoding="utf-8")
            values = jev_rank.read_dotenv(env_file)
        self.assertEqual(values, {"A": "abc", "B": "x # kept", "C": "abc#nospace", "D": ""})

    def test_min_confidence_must_be_between_zero_and_one(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("TYPESAFE_API_KEY=k\nJEV_MIN_CONFIDENCE=1.5\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True), self.assertRaises(jev_rank.ConfigError):
                jev_rank.load_config(env_file)
            env_file.write_text("TYPESAFE_API_KEY=k\nJEV_MIN_CONFIDENCE=0.6\n", encoding="utf-8")
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(jev_rank.load_config(env_file)["min_confidence"], 0.6)

    def test_smoke_writes_audit_without_credentials(self):
        config = {"api_key": "not-written", "model": "jev-1.13.0", "mode": "shadow", "scope": jev_rank.ALLOWED_SCOPE}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            record, path = jev_rank.run_smoke(config, directory, FakeClient())
            content = path.read_text(encoding="utf-8")
        self.assertEqual(record["result"]["model"], "jev-1.13.0")
        self.assertNotIn("not-written", content)
        self.assertEqual(record["sent_scope"], "synthetic_english_abstract_only")

    def test_remote_state_contains_only_public_card_fields_and_minimal_profile(self):
        item = candidate("W1", channel="search:private query words", cites_seed="W999", private_note="local only")
        fake = FakeClient()
        with tempfile.TemporaryDirectory() as directory:
            run, _ = jev_rank.run_rank(CONFIG, PROFILE, [item], directory, client=fake)
        sent_card = fake.calls[0][0]["candidate"]
        sent_questions = fake.calls[0][1]
        sent_profile = fake.calls[0][0]["profile"]
        self.assertEqual(run["question_set_version"], "paper-radar-jev-v2")
        self.assertEqual(set(sent_card), set(jev_rank.REMOTE_CARD_FIELDS))
        self.assertNotIn("abstract_sentences", sent_card)
        self.assertEqual(set(sent_questions), {"layer", "fit", "match_axis", "negative_conflict", "evidence_readiness", "support_sentence"})
        self.assertIn("canonical", sent_questions["layer"]["criteria"])
        for private in ("channel", "cites_seed", "private_note", "hard_risk", "abstract_sentences"):
            self.assertNotIn(private, sent_card)
        self.assertEqual(set(sent_profile), {"positive_axes", "negative_axes", "logical_form", "language"})
        self.assertNotIn("private query words", json.dumps(fake.calls[0][0]))
        # 本地审计记录保留完整卡片与切句映射，方便复核
        self.assertEqual(run["records"][0]["candidate_card"]["channel"], "search:private query words")
        self.assertEqual(len(run["records"][0]["candidate_card"]["abstract_sentences"]), 2)
        self.assertEqual(run["records"][0]["decision"]["route"], "human_review")

    def test_ineligible_candidates_are_skipped_without_stopping_the_run(self):
        items = [candidate("W1"), {"id": "doi:10.1/s2", "title": "From S2", "abstract": "English text."},
                 candidate("W3", abstract=""), candidate("W4")]
        fake = FakeClient()
        with tempfile.TemporaryDirectory() as directory:
            run, path = jev_rank.run_rank(CONFIG, PROFILE, items, directory, limit=2, client=fake)
            self.assertTrue(path.exists())
        self.assertEqual([r["candidate_id"] for r in run["records"]], ["W1", "W4"])
        self.assertEqual({s["candidate_id"]: s["reasons"] for s in run["skipped"]},
                         {"doi:10.1/s2": ["abstract_language_not_en"], "W3": ["no_abstract"]})
        self.assertEqual(run["status"], "complete")

    def test_out_of_option_answers_are_flagged_and_never_cached(self):
        class Weird(FakeClient):
            def answers_for(self, state, questions):
                answers = super().answers_for(state, questions)
                answers["layer"] = {"type": "choice", "choice": "definitely_core", "confidence": 0.05}
                answers["fit"] = {"type": "score", "score": 17}
                return answers
        with tempfile.TemporaryDirectory() as directory:
            run, _ = jev_rank.run_rank(CONFIG, PROFILE, [candidate("W1")], directory, client=Weird())
            cached = list((Path(directory) / "cache").glob("*.json")) if (Path(directory) / "cache").exists() else []
        record = run["records"][0]
        self.assertIn("layer:out_of_options", record["problems"])
        self.assertIn("fit:score_out_of_range", record["problems"])
        self.assertEqual(record["decision"]["priority"], 0.0)
        self.assertEqual(cached, [])

    def test_valid_answers_are_cached_and_reused(self):
        fake = FakeClient()
        with tempfile.TemporaryDirectory() as directory:
            jev_rank.run_rank(CONFIG, PROFILE, [candidate("W1")], directory, client=fake)
            run, _ = jev_rank.run_rank(CONFIG, PROFILE, [candidate("W1")], directory, client=fake)
        self.assertEqual(len(fake.calls), 1)
        self.assertTrue(run["records"][0]["transport"]["cache_hit"])

    def test_review_mode_orders_by_priority_and_shadow_keeps_input_order(self):
        class Graded(FakeClient):
            def answers_for(self, state, questions):
                answers = super().answers_for(state, questions)
                fit = {"W1": 1.0, "W2": 3.0, "W3": 2.0}[state["candidate"]["id"]]
                answers["fit"] = {"type": "score", "score": fit, "confidence": 1.0, "probabilities": {str(i): float(i == fit) for i in range(4)}}
                return answers
        items = [candidate("W1"), candidate("W2"), candidate("W3")]
        with tempfile.TemporaryDirectory() as directory:
            shadow, _ = jev_rank.run_rank(CONFIG, PROFILE, items, directory, client=Graded())
        with tempfile.TemporaryDirectory() as directory:
            review, _ = jev_rank.run_rank(dict(CONFIG, mode="review"), PROFILE, items, directory, client=Graded())
        self.assertEqual([r["candidate_id"] for r in shadow["records"]], ["W1", "W2", "W3"])
        self.assertEqual([r["candidate_id"] for r in review["records"]], ["W2", "W3", "W1"])
        self.assertEqual([r["review_order"] for r in review["records"]], [1, 2, 3])

    def test_low_confidence_is_flagged_only_when_threshold_configured(self):
        class Unsure(FakeClient):
            def answers_for(self, state, questions):
                answers = super().answers_for(state, questions)
                answers["layer"]["confidence"] = 0.3
                return answers
        with tempfile.TemporaryDirectory() as directory:
            unset, _ = jev_rank.run_rank(CONFIG, PROFILE, [candidate("W1")], directory, client=Unsure())
        with tempfile.TemporaryDirectory() as directory:
            gated, _ = jev_rank.run_rank(dict(CONFIG, min_confidence=0.6), PROFILE, [candidate("W1")], directory, client=Unsure())
        self.assertNotIn("low_confidence", unset["records"][0]["decision"]["flags"])
        self.assertIn("low_confidence", gated["records"][0]["decision"]["flags"])

    def test_failure_midway_writes_partial_run_then_raises(self):
        class Flaky(FakeClient):
            def evaluate(self, state, questions):
                if self.calls:
                    raise jev_rank.ApiError(529, "TypeSafe API 返回 HTTP 529")
                return super().evaluate(state, questions)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(jev_rank.ApiError):
                jev_rank.run_rank(CONFIG, PROFILE, [candidate("W1"), candidate("W2")], directory, client=Flaky())
            runs = list((Path(directory) / "runs").glob("rank-run-*.json"))
            self.assertEqual(len(runs), 1)
            partial = json.loads(runs[0].read_text(encoding="utf-8"))
        self.assertEqual(partial["status"], "failed_partial")
        self.assertEqual([r["candidate_id"] for r in partial["records"]], ["W1"])
        self.assertIn("ApiError", partial["error"])

    def test_audit_filename_uses_utc(self):
        before = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        name = jev_rank.audit_path("x", "rank-run").name
        stamp = dt.datetime.strptime(name.split("-")[2], "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        self.assertLessEqual(abs((stamp - before).total_seconds()), 5)

    def test_run_rank_streams_jsonl_and_writes_summary_json_once(self):
        items = [candidate("W1"), candidate("W2"), candidate("W3")]
        run_writes = []
        real_write = jev_rank.write_json

        def spy_write(value, path):
            if "rank-run-" in str(path):
                run_writes.append(str(path))
            return real_write(value, path)

        with tempfile.TemporaryDirectory() as directory, patch.object(jev_rank, "write_json", side_effect=spy_write):
            run, path = jev_rank.run_rank(CONFIG, PROFILE, items, directory, client=FakeClient())
            jsonl_path = path.with_suffix(".jsonl")
            self.assertTrue(jsonl_path.exists())
            recovered = jev_rank.load_run_jsonl(jsonl_path)
        self.assertEqual(len(run_writes), 1)
        self.assertEqual([r["candidate_id"] for r in recovered], ["W1", "W2", "W3"])
        self.assertEqual(len(run["records"]), 3)

    def test_load_run_jsonl_recovers_truncated_tail_and_rejects_middle_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            truncated = Path(directory) / "tail.jsonl"
            truncated.write_text('{"candidate_id":"W1"}\n{"candidate_id":"W2"}\n{"candidate_id":"W3", "trun', encoding="utf-8")
            self.assertEqual([r["candidate_id"] for r in jev_rank.load_run_jsonl(truncated)], ["W1", "W2"])
            corrupt_mid = Path(directory) / "mid.jsonl"
            corrupt_mid.write_text('{"candidate_id":"W1"}\n{broken\n{"candidate_id":"W3"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "第 2 行损坏"):
                jev_rank.load_run_jsonl(corrupt_mid)

    def test_lifo_pool_reuses_keepalive_recovers_disconnect_and_closes_all_sockets(self):
        import http.client
        created = []

        class FakeResp:
            def __init__(self, status, body, headers=None, will_close=False):
                self.status = status
                self._raw = json.dumps(body).encode("utf-8")
                self._headers = headers or {}
                self.will_close = will_close

            def read(self):
                return self._raw

            def getheader(self, name):
                return self._headers.get(name)

        class FakeConn:
            def __init__(self, fail_on_reuse=False):
                self.closed = False
                self.sock = object()
                self.calls = 0
                self.fail_on_reuse = fail_on_reuse

            def close(self):
                self.closed = True
                self.sock = None

            def request(self, method, path, body=None, headers=None):
                self.calls += 1
                if self.fail_on_reuse and self.calls == 2:
                    raise http.client.RemoteDisconnected("idle keep-alive closed")
                self._last_body = json.loads(body.decode("utf-8"))

            def getresponse(self):
                ans = FakeClient().answers_for(self._last_body["state"], self._last_body["questions"])
                return FakeResp(200, {"model": "jev-1.13.0", "answers": ans, "usage": {"input_tokens": 12, "output_tokens": 3}})

        def factory(host, port, timeout, ctx):
            conn = FakeConn(fail_on_reuse=(len(created) == 0))
            created.append(conn)
            return conn

        with self.assertRaises(jev_rank.ConfigError):
            jev_rank.JevClient(CONFIG, concurrency=5)
        with jev_rank.JevClient(CONFIG, concurrency=1, conn_factory=factory) as client:
            state, questions = jev_rank.smoke_state_and_questions()
            _, m1 = client.evaluate(state, questions)
            # Second call hits RemoteDisconnected on reused conn #0, transparently opens conn #1 without failing
            _, m2 = client.evaluate(state, questions)
            # Third call reuses conn #1 cleanly
            _, m3 = client.evaluate(state, questions)
            self.assertFalse(m1["connection_reused"])
            self.assertFalse(m2["connection_reused"])
            self.assertTrue(m3["connection_reused"])
        self.assertEqual(len(created), 2)
        self.assertTrue(all(c.closed for c in created))

    def test_429_honors_retry_after_and_degrades_concurrency_to_serial_without_suicide(self):
        import threading
        import time as _time
        lock = threading.Lock()
        in_flight = [0]
        peak_after_429 = [0]
        saw_429 = [False]
        delays = []
        created = []

        class FakeResp:
            def __init__(self, status, body, retry_after=None):
                self.status = status
                self._raw = json.dumps(body).encode("utf-8")
                self._ra = retry_after
                self.will_close = status != 200

            def read(self):
                return self._raw

            def getheader(self, name):
                return self._ra if name == "Retry-After" else None

        class FakeConn:
            def __init__(self):
                self.closed = False
                self.sock = object()

            def close(self):
                self.closed = True
                self.sock = None

            def request(self, method, path, body=None, headers=None):
                self._body = json.loads(body.decode("utf-8"))

            def getresponse(self):
                with lock:
                    degraded_at_entry = client.active_concurrency_limit == 1
                    in_flight[0] += 1
                    if degraded_at_entry:
                        peak_after_429[0] = max(peak_after_429[0], in_flight[0])
                    first_rate_limit = not saw_429[0] and self._body["state"]["candidate"]["id"] == "W1"
                    if first_rate_limit:
                        saw_429[0] = True
                try:
                    _time.sleep(0.01)
                    if first_rate_limit:
                        return FakeResp(429, {"error": "rate_limited"}, retry_after="3.5")
                    ans = FakeClient().answers_for(self._body["state"], self._body["questions"])
                    return FakeResp(200, {"model": "jev-1.13.0", "answers": ans, "usage": {"input_tokens": 100, "output_tokens": 10}})
                finally:
                    with lock:
                        in_flight[0] -= 1

        def factory(host, port, timeout, ctx):
            c = FakeConn()
            with lock:
                created.append(c)
            return c

        items = [candidate(f"W{i}") for i in range(1, 9)]
        with tempfile.TemporaryDirectory() as directory:
            with jev_rank.JevClient(CONFIG, concurrency=4, sleeper=delays.append, conn_factory=factory) as client:
                run, path = jev_rank.run_rank(CONFIG, PROFILE, items, directory, limit=6, client=client)
                self.assertEqual(client.active_concurrency_limit, 1)
                jsonl_records = jev_rank.load_run_jsonl(path.with_suffix(".jsonl"))
        self.assertEqual(delays, [3.5])
        self.assertEqual([r["candidate_id"] for r in run["records"]], [f"W{i}" for i in range(1, 7)])
        self.assertEqual(run["deferred"], ["W7", "W8"])
        self.assertEqual(len(jsonl_records), 6)
        self.assertEqual(peak_after_429[0], 1)
        self.assertTrue(all(c.closed for c in created))

    def test_token_budget_atomically_defers_overflow_under_concurrency(self):
        items = [candidate(f"W{i}") for i in range(1, 6)]
        sample_card = jev_rank.public_candidate_card(items[0])
        one_est = jev_rank._estimate_input_tokens(
            {"data_scope": jev_rank.ALLOWED_SCOPE, "profile": jev_rank.remote_profile_context(PROFILE), "candidate": jev_rank.remote_card(sample_card)},
            jev_rank.questions_for(PROFILE, sample_card), "jev-1.13.0",
        )

        class ConcurrentFake(FakeClient):
            concurrency = 4

            def evaluate(self, state, questions):
                resp, meta = super().evaluate(state, questions)
                resp["usage"]["input_tokens"] = one_est
                return resp, meta

        fake = ConcurrentFake()
        with tempfile.TemporaryDirectory() as directory:
            run, _ = jev_rank.run_rank(CONFIG, PROFILE, items, directory, client=fake, max_input_tokens=one_est * 2)
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(len(run["records"]), 2)
        self.assertEqual(len(run["deferred"]), 3)


    def test_multi_provider_routing_gemini_adaptation_and_snapshot_prefix_matching(self):
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "or-test"}, clear=True):
            cfg = jev_rank.load_config(Path("/nonexistent/env"))
            self.assertEqual(cfg["provider"], "openrouter")
            self.assertEqual(cfg["model"], "liquid/d1.3-ultra")
        with patch.dict(os.environ, {"GEMINI_API_KEY": "gem-test"}, clear=True):
            cfg = jev_rank.load_config(Path("/nonexistent/env"))
            self.assertEqual(cfg["provider"], "gemini")
            self.assertEqual(cfg["model"], "gemini-decision-2")
        self.assertTrue(jev_rank._model_matches("liquid/d1.3-ultra", "liquid/d1.3-ultra-20261130"))
        self.assertFalse(jev_rank._model_matches("gemini-decision-1", "gemini-decision-10"))
        sample = json.loads((Path(__file__).resolve().parent / "fixtures/jev_candidates.json").read_text(encoding="utf-8"))[0]
        card = jev_rank.public_candidate_card(sample)
        qs = jev_rank.questions_for(PROFILE, card)
        or_body = jev_rank._adapt_questions("openrouter", {"note": "x"}, qs)
        self.assertIsInstance(or_body["questions"]["negative_conflict"]["instructions"], str)
        gem_body = jev_rank._adapt_questions("gemini", {"note": "x"}, qs)
        self.assertIn("input", gem_body)
        self.assertNotIn("criteria", gem_body["questions"]["negative_conflict"])
        # Gemini omitting top-level "model" is filled transparently with model_echoed=False
        class FakeResp:
            def __init__(self, payload): self._b = json.dumps(payload).encode()
            def read(self): return self._b
            def __enter__(self): return self
            def __exit__(self, *a): pass
        captured = {}
        def fake_open(req, timeout=40):
            captured["headers"] = dict(req.header_items())
            return FakeResp({"answers": {"q": {"type": "noul", "noul": 0.1}}, "usage": {"total_input_tokens": 12}})
        cli = jev_rank.JevClient({"provider": "gemini", "api_base": "https://generativelanguage.googleapis.com/v1beta/decisions", "api_key": "k", "model": "gemini-decision-2"}, opener=fake_open)
        payload, meta = cli.evaluate({"note": "hi"}, {"q": {"type": "noul", "instructions": "test?"}})
        self.assertEqual(payload["model"], "gemini-decision-2")
        self.assertFalse(meta["model_echoed"])
        self.assertEqual(captured["headers"].get("X-goog-api-key"), "k")

    def test_legacy_jev_model_in_dotenv_is_rejected_when_switching_to_non_typesafe_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text("TYPESAFE_API_KEY=ts-key\nJEV_MODEL=jev-1.13.0\n", encoding="utf-8")
            with patch.dict(os.environ, {"JEV_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "or-key"}, clear=True):
                with self.assertRaisesRegex(jev_rank.ConfigError, "不能搭配裸 TypeSafe 模型"):
                    jev_rank.load_config(env_file)
                with self.assertRaisesRegex(jev_rank.ConfigError, "不能搭配裸 TypeSafe 模型"):
                    jev_rank.resolve_provider_defaults(env_file)
            with patch.dict(os.environ, {"JEV_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "or-key", "JEV_MODEL": "liquid/d1.3-ultra"}, clear=True):
                cfg = jev_rank.load_config(env_file)
                self.assertEqual(cfg["provider"], "openrouter")
                self.assertEqual(cfg["model"], "liquid/d1.3-ultra")

    def test_all_cli_entrypoints_work_under_python_isolated_mode(self):
        import subprocess
        scripts_dir = Path(__file__).resolve().parents[1] / "scripts"
        with tempfile.TemporaryDirectory() as tmp:
            prof = Path(tmp) / "p.json"
            for args in (
                [str(scripts_dir / "profile_snapshot.py"), "create", "--line", "iso", "--seed", "W1", "--axis", "m=test", "--logical-form", "lf", "--out", str(prof)],
                [str(scripts_dir / "profile_snapshot.py"), "update", str(prof), "--recent-since", "2026-10-01"],
                [str(scripts_dir / "check_repository.py")],
                [str(scripts_dir / "sift.py"), "--help"],
                [str(scripts_dir / "fetch.py"), "--help"],
                [str(scripts_dir / "jev_rank.py"), "--help"],
            ):
                res = subprocess.run([sys.executable, "-I", *args], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, msg=f"{args}: {res.stderr}")


if __name__ == "__main__":
    unittest.main()
