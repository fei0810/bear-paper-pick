"""Offline tests of the Jev-to-delivery contract; never a new-user acceptance."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import config
import fetch
import jev_rank
import screening
import sift
from test_jev_rank import FakeClient, PROFILE, candidate


class ScreeningTests(unittest.TestCase):
    def inputs(self, root, extra=None):
        pool = [candidate("W1", publication_date="2026-01-01")]
        if extra: pool.extend(extra)
        profile = copy.deepcopy(PROFILE)
        profile["layer_targets"] = {x: "0-3" for x in sift.LAYERS}
        fetch.write_json(pool, root / "candidates.json")
        fetch.write_json(profile, root / "profile.json")
        selection = {"line": "test", "run_id": "test", "as_of": "2026-09-29", "picks": [{"id": "W1", "layer": "core", "why": "Matches the defined method."}]}
        return pool, profile, selection

    def screen(self, root, name="review", **kwargs):
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": "test", "JEV_MODE": "shadow"}, clear=True):
            return sift.screen(root / "candidates.json", root / "profile.json", root / name, **kwargs)

    def test_default_workflow_uses_jev_and_carries_evidence_to_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            fake = FakeClient()
            packet = sift.read(self.screen(root, client=fake))
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(packet["jev_run"]["configuration"]["mode"], "review")
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            sift.render(selection, pool, profile, set(), [], channels, root / "digest", packet)
            text = (root / "digest/digest.md").read_text()
            self.assertIn("Jev 判断", text)
            self.assertIn("An English abstract.", text)
            for _ in range(2): sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json")
            self.assertEqual(len(sift.read(root / "seen.json")), 1)
            bound = sift.read(root / "digest/screening.json")
            bound["mode"] = "basic"
            fetch.write_json(bound, root / "digest/screening.json")
            with self.assertRaisesRegex(ValueError, "改动"):
                sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json")

    def test_disagreement_requires_reason_and_is_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet = sift.read(self.screen(root, client=FakeClient()))
            selection["picks"][0]["layer"] = "adjacent"
            self.assertTrue(any("screening_note" in e for e in screening.validate_picks(selection, packet, pool, profile)))
            selection["picks"][0]["screening_note"] = "The abstract describes a neighboring object, not the target object."
            self.assertEqual(screening.validate_picks(selection, packet, pool, profile), [])
            self.assertIn("采用说明", " ".join(screening.pick_evidence(selection["picks"][0], packet)))

    def test_pool_and_profile_changes_invalidate_old_screening(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, _ = self.inputs(root)
            packet = sift.read(self.screen(root, client=FakeClient()))
            changed = copy.deepcopy(pool)
            changed[0]["title"] = "Different paper"
            self.assertTrue(screening.validate_packet(packet, changed, profile))
            changed_profile = copy.deepcopy(profile)
            changed_profile["logical_form"] = "Different target"
            self.assertTrue(screening.validate_packet(packet, pool, changed_profile))

    def test_invalid_and_unassessed_picks_need_explicit_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root, [candidate("W2", abstract="", abstract_language=None)])
            packet = sift.read(self.screen(root, client=FakeClient()))
            selection["picks"][0]["id"] = "W2"
            self.assertTrue(any("未经 Jev" in e for e in screening.validate_picks(selection, packet, pool, profile)))
            selection["picks"][0]["screening_note"] = "Publisher page independently reviewed; abstract unavailable."
            self.assertEqual(screening.validate_picks(selection, packet, pool, profile), [])

    def test_missing_key_does_not_silently_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            root = Path(tmp)
            self.inputs(root)
            with self.assertRaises(jev_rank.ConfigError):
                sift.screen(root / "candidates.json", root / "profile.json", root / "out", env_file=root / "absent")
            self.assertFalse((root / "out/screening.json").exists())

    def test_basic_is_explicit_and_has_no_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(jev_rank.JevClient, "request", side_effect=AssertionError("network")):
            root = Path(tmp)
            self.inputs(root)
            with self.assertRaisesRegex(ValueError, "原因"):
                self.screen(root, mode="basic")
            packet = sift.read(self.screen(root, mode="basic", reason="User chose offline review"))
            self.assertEqual(packet["mode"], "basic")
            self.assertIsNone(packet["jev_run"])
            self.assertIn("未调用 Jev", screening.summary(packet))

    def test_plan_is_bounded_and_uses_external_config_model_without_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(jev_rank.JevClient, "request", side_effect=AssertionError("network")):
            root = Path(tmp)
            self.inputs(root, [candidate("W2"), candidate("W3")])
            env = root / "local.env"
            env.write_text("JEV_MODEL=example-pinned-model\n")
            for alias in ("BEAR_PAPER_PICK_ENV_FILE", "BEAR_SIFT_ENV_FILE"):
                with self.subTest(alias=alias), patch.dict(os.environ, {alias: str(env)}, clear=True):
                    path = sift.screen(root / "candidates.json", root / "profile.json", root / alias, plan_only=True, limit=1)
                plan = sift.read(path)
                self.assertEqual(plan["network_calls"], 0)
                self.assertEqual(len(plan["requests"]), 1)
                self.assertEqual(len(plan["deferred"]), 2)
                self.assertEqual(plan["requests"][0]["model"], "example-pinned-model")

    def test_config_rename_preserves_precedence_and_plan_matches_execution(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(jev_rank.JevClient, "request", side_effect=AssertionError("network")):
            root = Path(tmp)
            self.inputs(root)
            files = {name: root / (name + ".env") for name in ("new", "legacy", "explicit")}
            for name, path in files.items():
                path.write_text(f"TYPESAFE_API_KEY=test\nJEV_MODEL=model-{name}\nOPENALEX_API_KEY=key-{name}\n")
            both = {"BEAR_PAPER_PICK_ENV_FILE": str(files["new"]), "BEAR_SIFT_ENV_FILE": str(files["legacy"])}
            cases = [
                ("legacy", {"BEAR_SIFT_ENV_FILE": str(files["legacy"])}, None, "legacy", "legacy"),
                ("new", both, None, "new", "new"),
                ("explicit", both, files["explicit"], "explicit", "new"),
                ("process", dict(both, JEV_MODEL="model-process", OPENALEX_API_KEY="key-process"), None, "process", "process"),
            ]
            for label, environ, explicit, model, retrieval in cases:
                with self.subTest(case=label), patch.dict(os.environ, environ, clear=True):
                    loaded = jev_rank.load_config(explicit)
                    preview = sift.read(sift.screen(root / "candidates.json", root / "profile.json", root / label, plan_only=True, env_file=explicit))
                    self.assertEqual(loaded["model"], "model-" + model)
                    self.assertEqual(preview["requests"][0]["model"], loaded["model"])
                    self.assertEqual(config.setting("OPENALEX_API_KEY"), "key-" + retrieval)

    def test_budget_skips_deferred_and_reuses_cache_across_output_revisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, _ = self.inputs(root, [candidate("W2")])
            fake = FakeClient()
            first = sift.read(self.screen(root, client=fake, limit=1))
            second = sift.read(self.screen(root, name="r2", client=fake, limit=1))
            # Cache hit for W1 must not consume limit=1, so W2 uses the 1 remote request slot.
            self.assertEqual(len(fake.calls), 2)
            self.assertEqual(len(first["jev_run"]["deferred"]), 1)
            self.assertEqual(second["jev_run"]["deferred"], [])
            by_id = {r["candidate_id"]: r for r in second["jev_run"]["records"]}
            self.assertTrue(by_id["W1"]["transport"]["cache_hit"])
            self.assertFalse(by_id["W2"]["transport"]["cache_hit"])
            with self.assertRaisesRegex(ValueError, "已存在"):
                self.screen(root, client=fake)

    def test_failure_preserves_partial_without_complete_packet(self):
        class Failing(FakeClient):
            def evaluate(self, state, questions):
                raise jev_rank.ApiError(503, "offline failure")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.inputs(root)
            with self.assertRaises(jev_rank.ApiError): self.screen(root, client=Failing())
            self.assertFalse((root / "review/screening.json").exists())
            runs = [sift.read(p) for p in root.rglob("rank-run*.json")]
            self.assertEqual(runs[0]["status"], "failed_partial")

    def test_legacy_delivery_receipt_can_still_be_registered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet = screening.make_packet(pool, profile, [], reason="Compatibility fixture")
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            receipt = sift.render(selection, pool, profile, set(), [], channels, root / "digest", packet)
            receipt["schema_version"] = "paper-radar-delivery-v1"
            del receipt["files"]["screening.json"]
            fetch.write_json(receipt, root / "digest/receipt.json")
            self.assertEqual(sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json"), 1)


    def test_changed_decision_cannot_be_used_as_valid_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, _ = self.inputs(root)
            packet = sift.read(self.screen(root, client=FakeClient()))
            packet["jev_run"]["records"][0]["decision"]["priority"] = 99
            self.assertTrue(any("排序" in e for e in screening.validate_packet(packet, pool, profile)))

    def test_metadata_refresh_can_rebind_without_new_remote_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, _ = self.inputs(root)
            fake = FakeClient()
            self.screen(root, client=fake)
            pool[0]["publication_date"] = "2026-01-02"
            fetch.write_json(pool, root / "candidates.json")
            packet = sift.read(self.screen(root, name="r2", client=fake))
            self.assertEqual(len(fake.calls), 1)
            self.assertEqual(screening.validate_packet(packet, pool, profile), [])

    def test_v2_verify_metadata_and_pool_growth_do_not_invalidate_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            fake = FakeClient()
            packet_path = self.screen(root, client=fake)
            self.assertEqual(len(list((root / "review/runs").glob("send-plan-*.json"))), 1)
            packet = sift.read(packet_path)
            self.assertEqual(packet["schema_version"], "bear-sift-screening-v2")
            # Simulate post-screen fetch.py verify writing timestamp + same-year date + new unassessed paper
            pool[0]["metadata_verification"] = {"source": "https://api.crossref.org/works/10.1%2FW1", "verified_at": "2026-12-25T00:00:00Z", "publication_date": "2026-02-03", "date_precision": "day"}
            pool[0]["date_precision"] = "day"
            pool[0]["publication_date"] = "2026-02-03"
            pool.append(candidate("W2", publication_date="2026-03-01"))
            fetch.write_json(pool, root / "candidates.json")
            self.assertEqual(screening.validate_picks(selection, packet, pool, profile), [])
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            receipt = sift.render(selection, pool, profile, set(), [], channels, root / "digest", packet)
            self.assertEqual(receipt["schema_version"], "bear-sift-delivery-v2")
            self.assertIn("新增 1 篇未评估候选", (root / "digest/digest.md").read_text(encoding="utf-8"))
            self.assertEqual(sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json"), 1)

    def test_v2_year_drift_blocks_picked_but_allows_unpicked_edit_or_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root, [candidate("W2", publication_date="2026-01-01")])
            packet = sift.read(self.screen(root, client=FakeClient()))
            # Mutate year on unpicked W2 -> picks still valid
            unpicked_changed = copy.deepcopy(pool)
            unpicked_changed[1]["year"] = 2025
            self.assertEqual(screening.validate_picks(selection, packet, unpicked_changed, profile), [])
            # Archive unpicked W2 out of pool -> picks still valid
            archived_pool = [pool[0]]
            self.assertEqual(screening.validate_picks(selection, packet, archived_pool, profile), [])
            # Mutate year on picked W1 -> blocked
            picked_changed = copy.deepcopy(pool)
            picked_changed[0]["year"] = 2025
            self.assertTrue(any("已过期" in e for e in screening.validate_picks(selection, packet, picked_changed, profile)))
            # Same-year publication_date shifted before selection_policy.recent_since -> rejected by validate() with 0 new Jev calls
            profile_windowed = copy.deepcopy(profile)
            profile_windowed["selection_policy"] = {"recent_since": "2026-06-01"}
            fetch.write_json(profile_windowed, root / "profile.json")
            fake = FakeClient()
            windowed_packet = sift.read(self.screen(root, name="r-win", client=fake))
            pool_pre_window = copy.deepcopy(pool)
            pool_pre_window[0]["publication_date"] = "2026-02-01"
            self.assertEqual(screening.validate_picks(selection, windowed_packet, pool_pre_window, profile_windowed), [])
            self.assertTrue(any("时间窗" in e for e in sift.validate(selection, pool_pre_window, profile_windowed, set(), [], windowed_packet)))
            self.assertEqual(len(fake.calls), 0)

    def test_v2_tampered_quote_answer_and_retraction_are_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet = sift.read(self.screen(root, client=FakeClient()))
            tampered_quote = copy.deepcopy(packet)
            tampered_quote["jev_run"]["records"][0]["candidate_card"]["abstract_sentences"][0]["text"] = "Fabricated quote."
            self.assertTrue(screening.validate_picks(selection, tampered_quote, pool, profile))
            tampered_model = copy.deepcopy(packet)
            tampered_model["jev_run"]["records"][0]["response_model"] = "other-model"
            self.assertTrue(screening.validate_picks(selection, tampered_model, pool, profile))
            tampered_probs = copy.deepcopy(packet)
            tampered_probs["jev_run"]["records"][0]["answers"]["layer"]["probabilities"]["core"] = 0.5
            self.assertTrue(screening.validate_picks(selection, tampered_probs, pool, profile))
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            sift.render(selection, pool, profile, set(), [], channels, root / "digest", packet)
            # Post-render publication_date drift blocks registration
            pool_date = copy.deepcopy(pool)
            pool_date[0]["publication_date"] = "2026-01-05"
            fetch.write_json(pool_date, root / "candidates.json")
            with self.assertRaisesRegex(ValueError, "已选书目已变化"):
                sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json")
            # Post-render retraction blocks registration
            pool[0]["is_retracted"] = True
            fetch.write_json(pool, root / "candidates.json")
            with self.assertRaisesRegex(ValueError, "元数据风险"):
                sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json")

    def test_legacy_v1_screening_and_delivery_remain_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet = sift.read(self.screen(root, client=FakeClient()))
            legacy_packet = copy.deepcopy(packet)
            legacy_packet["schema_version"] = "bear-sift-screening-v1"
            legacy_packet["pool_hash"] = screening.fingerprint(pool)
            del legacy_packet["pool_snapshot_hash"]
            self.assertEqual(screening.validate_packet(legacy_packet, pool, profile), [])
            mutated = copy.deepcopy(pool)
            mutated[0]["date_precision"] = "day"
            self.assertTrue(screening.validate_packet(legacy_packet, mutated, profile))
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            receipt = sift.render(selection, pool, profile, set(), [], channels, root / "digest", legacy_packet)
            receipt["schema_version"] = "bear-sift-delivery-v1"
            receipt["pool_hash"] = sift.fingerprint(pool)
            fetch.write_json(receipt, root / "digest/receipt.json")
            self.assertEqual(sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json"), 1)

    def test_legacy_jev_v1_question_set_packet_still_validates_and_blocks_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            card = jev_rank.public_candidate_card(pool[0])
            q_v1 = jev_rank.questions_for_v1(profile, card)
            self.assertIn("analogy_status", q_v1)
            self.assertIn("transfer_boundary", q_v1)
            state_v1 = {"data_scope": jev_rank.ALLOWED_SCOPE, "profile": jev_rank.remote_profile_context(profile),
                        "candidate": jev_rank.remote_card(card, jev_rank.REMOTE_CARD_FIELDS_V1)}
            answers_v1 = FakeClient().answers_for(state_v1, q_v1)
            fp_v1 = jev_rank.json_fingerprint({"state": state_v1, "questions": q_v1, "model": "jev-1.13.0"})
            dec_v1 = jev_rank.decision_from(answers_v1, [])
            run_v1 = {
                "schema_version": jev_rank.RANK_RUN_SCHEMA, "run_id": "legacy-v1", "created_at": "2026-09-29T00:00:00Z",
                "status": "complete",
                "configuration": {"model_requested": "jev-1.13.0", "mode": "review", "external_send_scope": jev_rank.ALLOWED_SCOPE,
                                  "min_confidence": None, "remote_card_fields": list(jev_rank.REMOTE_CARD_FIELDS_V1)},
                "question_set_version": "paper-radar-jev-v1", "profile": profile, "skipped": [], "deferred": [],
                "records": [{"candidate_id": "W1", "input_fingerprint": fp_v1, "candidate_card": card,
                             "answers": answers_v1, "problems": [], "response_model": "jev-1.13.0",
                             "usage": {"input_tokens": 10, "output_tokens": 2}, "transport": {"attempts": 1}, "decision": dec_v1}],
            }
            packet_v1 = screening.make_packet(pool, profile, [], run=run_v1)
            self.assertEqual(screening.validate_picks(selection, packet_v1, pool, profile), [])
            bad_mix = copy.deepcopy(packet_v1)
            bad_mix["jev_run"]["configuration"]["remote_card_fields"] = list(jev_rank.REMOTE_CARD_FIELDS)
            self.assertTrue(any("远程字段契约" in e for e in screening.validate_packet(bad_mix, pool, profile)))

    def test_failed_channel_report_renders_explicit_failure_never_zero_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet = screening.make_packet(pool, profile, [], reason="Offline test")
            failed_report = root / "core_failed.json"
            fetch.write_json({"schema_version": "paper-radar-fetch-run-v1", "run_id": "r1", "created_at": "2026-12-25T00:00:00Z", "channel": "cites", "status": "failed", "returned": 0, "error": "HTTP 429", "requests": [], "limits": []}, failed_report)
            channels = sift.channel_summary([f"core={failed_report}"], ["adjacent=skip", "cross_domain=skip", "canonical=skip"])
            sift.render(selection, pool, profile, set(), [], channels, root / "digest", packet)
            digest = (root / "digest/digest.md").read_text(encoding="utf-8")
            self.assertIn("失败（上游错误，非零结果）：HTTP 429", digest)
            self.assertNotIn("取回 0 条", digest)

    def test_deliver_verifies_unverified_picks_then_renders_without_rescreen(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pool, profile, selection = self.inputs(root)
            packet_path = self.screen(root, client=FakeClient())
            sel_path = root / "selection.json"
            fetch.write_json(selection, sel_path)
            # --skip-verify makes zero Crossref calls even on unverified pool
            with patch.object(fetch, "get", side_effect=AssertionError("should not call network")):
                sift.deliver(root / "candidates.json", root / "profile.json", sel_path, packet_path, root / "digest-skip", [], [f"{layer}=offline" for layer in sift.LAYERS], skip_verify=True)
            crossref_resp = {"message": {"DOI": "10.1/W1", "title": ["Title W1"], "published-online": {"date-parts": [[2026, 2, 14]]}}}
            with patch.object(fetch, "get", return_value=crossref_resp) as mocked_get, contextlib.redirect_stdout(io.StringIO()):
                receipt = sift.deliver(root / "candidates.json", root / "profile.json", sel_path, packet_path, root / "digest", [], [f"{layer}=offline" for layer in sift.LAYERS])
            self.assertEqual(mocked_get.call_count, 1)
            self.assertEqual(receipt["schema_version"], "bear-sift-delivery-v2")
            self.assertIn("2026-02-14（Crossref 完整日期）", (root / "digest/digest.md").read_text(encoding="utf-8"))
            self.assertEqual(sift.register(root / "digest/receipt.json", root / "candidates.json", root / "profile.json"), 1)

    def test_version_links_show_in_review_and_validate_blocks_duplicate_versions_across_cs_and_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            preprint_cs = candidate("W_arxiv", doi="10.48550/arXiv.2601.00001", type="preprint", publication_date="2026-01-10",
                                    version_links=[{"relation": "is-preprint-of", "doi": "10.5555/neurips.1", "target_id": "W_neurips", "source": "crossref"}])
            formal_cs = candidate("W_neurips", doi="10.5555/neurips.1", type="proceedings-article", publication_date="2026-05-01",
                                  version_links=[{"relation": "has-preprint", "doi": "10.48550/arxiv.2601.00001", "target_id": "W_arxiv", "source": "crossref"}])
            pool, profile, _ = self.inputs(root, [preprint_cs, formal_cs])
            self.assertEqual(screening.publication_role(formal_cs), "published")
            self.assertEqual(screening.publication_role({"type": "journal-article", "doi": "10.1038/x"}), "published")
            self.assertEqual(screening.publication_role(preprint_cs), "preprint")
            packet_path = self.screen(root, client=FakeClient())
            packet = sift.read(packet_path)
            review_md = (root / "review/review.md").read_text(encoding="utf-8")
            self.assertIn("## 版本血统提示", review_md)
            self.assertIn("W_neurips（正式发表：proceedings-article）", review_md)
            self.assertIn("W_arxiv（预印本/其他：preprint）", review_md)
            # Selecting both preprint and proceedings-article in the same issue is blocked
            both_sel = {"line": "test", "run_id": "vdup", "as_of": "2026-09-29", "picks": [
                {"id": "W_neurips", "layer": "core", "why": "Formal conference version."},
                {"id": "W_arxiv", "layer": "adjacent", "why": "Preprint of same work.", "screening_note": "Tried picking both."},
            ]}
            errs = sift.validate(both_sel, pool, profile, set(), [], packet)
            self.assertTrue(any("同一作品的不同版本" in e and "proceedings-article" in e for e in errs))
            # Selecting only the proceedings-article passes cleanly
            single_sel = {"line": "test", "run_id": "vok", "as_of": "2026-09-29", "picks": [
                {"id": "W_neurips", "layer": "core", "why": "Formal conference version."},
            ]}
            self.assertEqual(sift.validate(single_sel, pool, profile, set(), [], packet), [])

    def test_reader_first_digest_rich_review_weekly_fresh_and_status_doctor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_item = candidate("W_old", publication_date="2026-05-01", venue="Old Venue", type="article", channel="search:method")
            classic_item = candidate("W_classic", publication_date="2019-01-01", venue="Classic Conf", type="proceedings-article", channel="refs")
            new_item = candidate("W_new", publication_date="2026-09-15", venue="NeurIPS", type="proceedings-article",
                                 channel="cites:W0", cites_seed="W0", pdf="https://example.org/w_new.pdf")
            skipped_item = candidate("W_noabs", publication_date="2026-09-20", venue="Nature Methods", type="article", abstract="", abstract_language=None)
            pool, profile, _ = self.inputs(root, [old_item, classic_item, new_item, skipped_item])
            profile["selection_policy"] = {"recent_since": "2026-09-01", "max_per_seed": 2}
            # W1 from self.inputs is 2026-01-01 (out of window); W_new (2026-09-15) and W_classic (refs) are in-window/classic
            fetch.write_json(profile, root / "profile.json")
            fetch.write_json([{"id": "W_prev", "title": "Prior Paper", "date": "2026-08-20",
                               "feedback": [{"value": "down", "date": "2026-08-21", "note": "缺少基线对比"}]}], root / "seen.json")

            env_file = root / "secret.env"
            env_file.write_text("TYPESAFE_API_KEY=super-secret-jev-token-value\nOPENALEX_API_KEY=oa-secret-value\n", encoding="utf-8")
            status_txt = sift.status_report(root / "candidates.json", root / "profile.json", env_file=env_file)
            self.assertIn("Jev=已配置", status_txt)
            self.assertIn("待补摘要/语种 1", status_txt)
            self.assertNotIn("super-secret-jev-token-value", status_txt)
            self.assertNotIn("oa-secret-value", status_txt)

            # Prerank prioritizes in-window (W_new) and classic (W_classic) over out-of-window W1 / W_old
            top2 = [c["id"] for c in sift.prerank(pool, profile, set(), sift.read(root / "seen.json"), top=2)]
            self.assertEqual(set(top2), {"W_new", "W_classic"})

            fake = FakeClient()
            pkt_path = self.screen(root, client=fake, limit=2)
            rev_md = (root / "review/review.md").read_text(encoding="utf-8")
            self.assertIn("## 历史反馈参考", rev_md)
            self.assertIn("缺少基线对比", rev_md)
            self.assertIn("书目与来源：NeurIPS｜2026-09-15｜类型 proceedings-article", rev_md)
            self.assertIn("W_noabs：Title W_noabs（Nature Methods", rev_md)

            # Week-2 --fresh skips W_new and W_classic already evaluated in first run
            pool.append(candidate("W_week2", publication_date="2026-09-25", venue="ICLR", type="proceedings-article"))
            fetch.write_json(pool, root / "candidates.json")
            fresh_pkt = sift.read(self.screen(root, name="r-fresh", client=fake, limit=1, fresh=True))
            self.assertEqual([r["candidate_id"] for r in fresh_pkt["jev_run"]["records"]], ["W_week2"])

            # Reader-first digest: overview & layers appear BEFORE 方法与审计记录, PDF link rendered, repeated work reports merged without '。。'
            rep1, rep2 = root / "w1.json", root / "w2.json"
            for idx, rp in enumerate((rep1, rep2), 1):
                fetch.write_json({"schema_version": "paper-radar-fetch-run-v1", "run_id": f"r{idx}", "created_at": "2026-09-29T00:00:00Z",
                                  "channel": "work", "status": "complete", "returned": 1, "requests": [], "limits": []}, rp)
            channels = sift.channel_summary([f"core={rep1}", f"core={rep2}"], ["adjacent=离线跳过。", "cross_domain=跳过。", "canonical=跳过。"])
            sel = {"line": "test", "run_id": "ux1", "as_of": "2026-09-29",
                   "overview": "先读第 1 篇正式会议结果，再对照经典基线。",
                   "picks": [{"id": "W_new", "layer": "core", "why": "Direct evaluation."}]}
            sift.render(sel, pool, profile, set(), sift.read(root / "seen.json"), channels, root / "digest-ux", sift.read(pkt_path))
            digest_md = (root / "digest-ux/digest.md").read_text(encoding="utf-8")
            self.assertIn("## 本期导读", digest_md)
            self.assertIn("[开放全文/PDF](https://example.org/w_new.pdf)", digest_md)
            self.assertIn("work（2 次）共取回 2 条", digest_md)
            self.assertNotIn("。。", digest_md)
            self.assertLess(digest_md.index("## 核心近邻"), digest_md.index("## 方法与审计记录"))

    def test_cross_domain_pre_window_pick_requires_screening_note(self):
        profile = copy.deepcopy(PROFILE)
        profile["selection_policy"] = {"recent_since": "2026-07-01", "max_per_seed": 2}
        profile["layer_targets"] = {"core": "0-2", "adjacent": "0-2", "cross_domain": "1-2", "canonical": "0-2"}
        pool = [candidate("W_old_xd", publication_date="2024-01-01", year=2024)]
        base_sel = {"line": "test", "run_id": "xd1", "as_of": "2026-09-29",
                    "picks": [{"id": "W_old_xd", "layer": "cross_domain", "why": "Execution eval.", "isomorphism": "Action -> OS -> eval script."}]}
        errs_no_note = sift.validate(base_sel, pool, profile, set(), [])
        self.assertTrue(any("跨域条目早于本期时间窗" in e for e in errs_no_note), errs_no_note)
        with_note = dict(base_sel, picks=[dict(base_sel["picks"][0], screening_note="2024 跨操作系统执行判定奠基基准，池内无更新的同构环境工作")])
        self.assertEqual(sift.validate(with_note, pool, profile, set(), []), [])

    def test_datacite_vs_crossref_date_labels_fingerprint_fresh_carryover_and_plan_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_cr = candidate("W_cr", publication_date="2026-09-10", metadata_verification={"source": "https://api.crossref.org/works/10.1/a", "publication_date": "2026-09-10", "date_field": "published-online"})
            p_dc = candidate("W_dc", publication_date="2026-09-12", metadata_verification={"source": "https://api.datacite.org/dois/10.48550%2Farxiv.2609.1", "publication_date": "2026-09-12", "date_field": "datacite:Submitted"})
            p_yr = candidate("W_yr", publication_date="2024-01-01", year=2024, metadata_verification={"source": "https://api.crossref.org/works/10.1/b", "publication_date": None, "date_precision": "unknown"})
            pool = [p_cr, p_dc, p_yr]
            profile = copy.deepcopy(PROFILE)
            profile["selection_policy"] = {"recent_since": "2026-07-01", "max_per_seed": 2}
            profile["layer_targets"] = {x: "0-3" for x in sift.LAYERS}
            fetch.write_json(pool, root / "candidates.json")
            fetch.write_json(profile, root / "profile.json")
            fetch.write_json([], root / "seen.json")

            fake = FakeClient()
            pkt1_path = self.screen(root, name="r1", client=fake, limit=3)
            self.assertEqual(len(fake.calls), 3)
            channels = {x: [{"status": "skipped", "reason": "Offline fixture"}] for x in sift.LAYERS}
            sel1 = {"line": "test", "run_id": "d1", "as_of": "2026-09-29", "picks": [
                {"id": "W_cr", "layer": "core", "why": "Crossref verified."},
                {"id": "W_yr", "layer": "canonical", "why": "Year only.", "canonical_basis": "Foundational work.", "screening_note": "Canonical baseline."},
            ]}
            sift.render(sel1, pool, profile, set(), [], channels, root / "digest1", sift.read(pkt1_path))
            d1_text = (root / "digest1/digest.md").read_text(encoding="utf-8")
            self.assertIn("2026-09-10（Crossref 完整日期）", d1_text)
            self.assertIn("2024-01-01（来源记录，核验未获完整日精度）", d1_text)
            sift.register(root / "digest1/receipt.json", root / "candidates.json", root / "profile.json")

            # Plan accounting reflects cached W_dc (1 cached, 1 new remote call when W_w2 is added)
            pool.append(candidate("W_w2", publication_date="2026-09-20"))
            fetch.write_json(pool, root / "candidates.json")
            with patch.dict(os.environ, {}, clear=True):
                plan_path = sift.screen(root / "candidates.json", root / "profile.json", root / "plan-check", limit=2, plan_only=True, env_file=root / "missing.env")
            plan = sift.read(plan_path)
            self.assertEqual(plan["cached_ids"], ["W_dc"])
            self.assertEqual(plan["planned_remote_calls"], 1)
            self.assertGreater(plan["estimated_remote_input_tokens"], 0)

            # Week-2 --fresh advances recent_since only: W_dc stays valid carryover, W_w2 gets the 1 fresh slot, and W_dc can still be picked!
            profile["selection_policy"]["recent_since"] = "2026-09-01"
            fetch.write_json(profile, root / "profile.json")
            pkt2_path = self.screen(root, name="r2-fresh", client=fake, limit=1, fresh=True)
            self.assertEqual(len(fake.calls), 4)
            pkt2 = sift.read(pkt2_path)
            self.assertEqual([r["candidate_id"] for r in pkt2["jev_run"]["records"]], ["W_w2"])
            self.assertEqual([r["candidate_id"] for r in pkt2["carryover_records"]], ["W_dc"])
            rev2_md = (root / "r2-fresh/review.md").read_text(encoding="utf-8")
            self.assertIn("## 往期已评估高分备选", rev2_md)
            self.assertNotIn("新增 1 篇未评估候选", rev2_md)
            sel2 = {"line": "test", "run_id": "d2", "as_of": "2026-09-29", "picks": [
                {"id": "W_dc", "layer": "core", "why": "Carryover arXiv pick."},
                {"id": "W_w2", "layer": "core", "why": "Fresh week-2 pick."},
            ]}
            sift.render(sel2, pool, profile, set(), sift.read(root / "seen.json"), channels, root / "digest2", pkt2)
            d2_text = (root / "digest2/digest.md").read_text(encoding="utf-8")
            self.assertIn("2026-09-12（DataCite Submitted 完整日期）", d2_text)

            # When profile positive_axes change, remote input_fingerprint changes -> --fresh MUST re-evaluate W_dc & W_w2!
            profile["positive_axes"][0]["description"] = "Completely updated research direction requiring fresh Jev evaluation."
            fetch.write_json(profile, root / "profile.json")
            pkt3 = sift.read(self.screen(root, name="r3-profile-changed", client=fake, limit=2, fresh=True))
            self.assertEqual(len(fake.calls), 6)
            self.assertEqual(sorted(r["candidate_id"] for r in pkt3["jev_run"]["records"]), ["W_dc", "W_w2"])
            self.assertNotIn("carryover_records", pkt3)


    def test_v2_acronym_prerank_layer_summary_preprint_upgrade_feedback_sort_and_multi_line_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            line1 = root / "chem"
            line2 = root / "cs"
            line1.mkdir(); line2.mkdir()
            prof = copy.deepcopy(PROFILE)
            prof["line_name"] = "chem"
            prof["positive_axes"] = [{"id": "dft", "description": "DFT screening of MOF catalysts using XRD."}]
            prof["selection_policy"] = {"recent_since": "2026-09-15", "lookback_days": 10}
            prof["search_recipes"] = {"queries": ["MOF DFT"], "author_ids": ["A123"]}
            # Confirm recipes & lookback never leak to remote profile context
            rem = jev_rank.remote_profile_context(prof)
            self.assertNotIn("search_recipes", rem)
            self.assertNotIn("selection_policy", rem)
            c_acr = candidate("W_acr", title="High-throughput MOF and DFT catalysis", abstract="We run DFT and XRD.", publication_date="2026-09-20")
            c_plain = candidate("W_plain", title="Unrelated generic study", abstract="Nothing matching here.", publication_date="2026-09-20")
            c_upg = candidate("W_formal", title="Formal Version", doi="10.1000/formal", publication_date="2026-09-21",
                              version_links=[{"relation": "has-preprint", "doi": "10.1101/2026.01.01.0001", "source": "crossref"}])
            pool1 = [c_plain, c_acr, c_upg]
            seen1 = [
                {"id": "W_old_pre", "doi": "10.1101/2026.01.01.0001", "title": "Old Preprint", "date": "2026-08-01",
                 "feedback": [{"value": "up", "date": "2026-08-02", "note": "older"}]},
                {"id": "W_early", "title": "Early Entry", "date": "2026-07-01",
                 "feedback": [{"value": "down", "date": "2026-09-25", "note": "newest"}]},
            ]
            # Deliberately put newer feedback on an earlier list item to verify global date sorting
            seen1[0], seen1[1] = seen1[1], seen1[0]
            fetch.write_json(pool1, line1 / "candidates.json")
            fetch.write_json(prof, line1 / "profile_snapshot.json")
            fetch.write_json(seen1, line1 / "seen.json")
            ranked = sift.prerank(pool1, prof, set(), seen1, top=3)
            self.assertEqual(ranked[0]["id"], "W_acr")
            self.assertIn("dft", ranked[0]["matched_words"])
            self.assertIn("mof", ranked[0]["matched_words"])

            class CrossDomainFake(FakeClient):
                def evaluate(self, state, questions):
                    resp, meta = super().evaluate(state, questions)
                    if state["candidate"]["id"] == "W_plain":
                        resp["answers"]["layer"] = {"type": "choice", "choice": "cross_domain", "confidence": 0.9,
                                                    "probabilities": {"core": 0.02, "adjacent": 0.04, "cross_domain": 0.9, "canonical": 0.02, "exclude": 0.01, "insufficient": 0.01}}
                    return resp, meta

            with patch.dict(os.environ, {"TYPESAFE_API_KEY": "t"}, clear=True):
                pkt_path = sift.screen(line1 / "candidates.json", line1 / "profile_snapshot.json", line1 / "rev",
                                       client=CrossDomainFake(), limit=10, env_file=line1 / "missing.env")
            rev_md = (line1 / "rev/review.md").read_text(encoding="utf-8")
            self.assertIn("## 往期已读预印本正式发表提醒", rev_md)
            self.assertIn("W_formal", rev_md)
            self.assertIn("## 各层高分速览", rev_md)
            self.assertLess(rev_md.index("older"), rev_md.index("newest"))

            prof2 = copy.deepcopy(PROFILE); prof2["line_name"] = "cs"
            fetch.write_json([candidate("W_cs")], line2 / "candidates.json")
            fetch.write_json(prof2, line2 / "profile_snapshot.json")
            fetch.write_json([], line2 / "seen.json")
            with patch.dict(os.environ, {}, clear=True):
                dash = sift.status_report(root_dir=root, env_file=root / "missing.env")
            self.assertIn("多研究线晨读汇总", dash)
            self.assertIn("chem：", dash)
            self.assertIn("建议抓数 --since 2026-09-05", dash)
            self.assertIn("预印转正 1", dash)
            self.assertIn("cs：", dash)

            # Deliver --audit-claims advisory probe
            class ClaimAuditFake:
                config = {"model": "liquid/d1.3-ultra"}
                def evaluate(self, state, questions):
                    return {"model": "liquid/d1.3-ultra-20261130", "answers": {"unsupported": {"type": "noul", "noul": 0.88}}, "usage": {"input_tokens": 50}}, {}
            sel = {"line": "chem", "run_id": "d_aud", "as_of": "2026-09-29", "picks": [
                {"id": "W_acr", "layer": "core", "why": "Exaggerated claim.", "screening_note": "Test."},
            ]}
            prof_ok = copy.deepcopy(prof); prof_ok["layer_targets"] = {x: "0-2" for x in sift.LAYERS}
            fetch.write_json(prof_ok, line1 / "profile_snapshot.json")
            pkt_ok = sift.screen(line1 / "candidates.json", line1 / "profile_snapshot.json", line1 / "rev2", mode="basic", reason="test")
            fetch.write_json(sel, line1 / "sel.json")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                sift.deliver(line1 / "candidates.json", line1 / "profile_snapshot.json", line1 / "sel.json", pkt_ok, line1 / "dig",
                             [], [f"{k}=fixture" for k in sift.LAYERS], skip_verify=True, audit_claims_flag=True, client=ClaimAuditFake())
            audit = sift.read(line1 / "dig/claim-audit.json")
            self.assertEqual(audit["flagged_count"], 1)
            self.assertIn("出口反夸大探针提示 1 篇", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
