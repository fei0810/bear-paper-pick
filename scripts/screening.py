"""Bind Jev decisions to candidate evidence and the final reading list."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch
import jev_rank

LEGACY_SCHEMA = "bear-sift-screening-v1"
SCHEMA = "bear-sift-screening-v2"


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def make_packet(pool, profile, cards, *, run=None, reason=None, carryover=None):
    if run is None and not (isinstance(reason, str) and reason.strip()):
        raise ValueError("基础模式须记录原因")
    if run is not None and (run.get("status") != "complete" or run.get("configuration", {}).get("mode") != "review"):
        raise ValueError("主流程需要已完成的 Jev review 运行")
    evaluated_ids = [r["candidate_id"] for r in (run or {}).get("records", []) if isinstance(r, dict) and "candidate_id" in r]
    pkt = {"schema_version": SCHEMA, "mode": "jev" if run is not None else "basic",
           "pool_snapshot_hash": fingerprint(pool), "profile_hash": fingerprint(profile),
           "evaluated_ids": evaluated_ids, "baseline": cards, "reason": reason, "jev_run": run}
    if carryover:
        pkt["carryover_records"] = carryover
    return pkt


def records(packet):
    out = {r["candidate_id"]: r for r in (packet.get("carryover_records") or ()) if isinstance(r, dict) and "candidate_id" in r}
    out.update({r["candidate_id"]: r for r in (packet.get("jev_run") or {}).get("records", [])})
    return out


def _expected_sentences(abstract):
    return [{"id": f"s{i + 1}", "text": s} for i, s in enumerate(jev_rank.split_sentences(str(abstract or "")))]


FORMAL_TYPES = {"article", "journal-article", "proceedings-article", "book-chapter", "review"}


def publication_role(item):
    doi = fetch.doi_key(item.get("doi")) or ""
    kind = str(item.get("type") or "").strip().lower()
    if kind in {"preprint", "posted-content"} or doi.startswith(fetch.PREPRINT_DOI_PREFIXES):
        return "preprint"
    return "published" if kind in FORMAL_TYPES else (kind or "unknown")


def in_pool_version_groups(pool):
    if not pool: return {}, [], []
    by_id = {p["id"]: p for p in pool if isinstance(p, dict) and p.get("id")}
    by_doi = {}
    for p in by_id.values():
        if d := fetch.doi_key(p.get("doi")): by_doi.setdefault(d, []).append(p["id"])
    parent = {pid: pid for pid in by_id}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: parent[max(ra, rb)] = min(ra, rb)
    sources, external = {}, []
    shared_target_doi = {}
    for pid, item in by_id.items():
        for lk in (item.get("version_links") or []):
            if not isinstance(lk, dict): continue
            tid, tdoi = lk.get("target_id"), fetch.doi_key(lk.get("doi"))
            peers = ([tid] if tid in by_id else []) + [x for x in by_doi.get(tdoi, ()) if x != pid]
            if peers:
                for peer in dict.fromkeys(peers):
                    if peer != pid:
                        union(pid, peer)
                        sources.setdefault(tuple(sorted((pid, peer))), set()).add(f"{lk.get('source')}:{lk.get('relation')}")
            elif tdoi:
                if lk.get("relation") in {"is-preprint-of", "published_doi"}:
                    if tdoi in shared_target_doi and shared_target_doi[tdoi] != pid:
                        union(pid, shared_target_doi[tdoi])
                    else:
                        shared_target_doi[tdoi] = pid
                external.append((pid, lk.get("relation"), tdoi, lk.get("source")))
    members = {}
    for pid in by_id: members.setdefault(find(pid), []).append(pid)
    groups = [(gid, sorted(mids, key=lambda i: (publication_role(by_id[i]) != "published", i)), sources)
              for gid, mids in sorted(members.items()) if len(mids) > 1]
    id_to_group = {pid: gid for gid, mids, _ in groups for pid in mids}
    return id_to_group, groups, external


def validate_packet(packet, pool, profile, *, selected_ids=None):
    schema = packet.get("schema_version") if isinstance(packet, dict) else None
    if schema not in {LEGACY_SCHEMA, SCHEMA}:
        return ["须提供本期 screening.json，使用 sift.py screen 生成"]
    errors = []
    if schema == LEGACY_SCHEMA:
        if packet.get("pool_hash") != fingerprint(pool) or packet.get("profile_hash") != fingerprint(profile):
            return ["筛选记录与当前候选池或画像不一致，请重新 screen；相同 Jev 输入可命中缓存"]
    elif packet.get("profile_hash") != fingerprint(profile):
        return ["筛选记录与当前画像不一致，请重新 screen；相同 Jev 输入可命中缓存"]
    if packet.get("mode") == "basic":
        if not isinstance(packet.get("reason"), str) or not packet["reason"].strip():
            errors.append("基础模式缺少原因")
        if packet.get("jev_run") is not None:
            errors.append("基础模式不可带有 Jev 运行并冒充已筛选")
        return errors
    if packet.get("mode") != "jev":
        return ["未知筛选模式"]
    run = packet.get("jev_run")
    if not isinstance(run, dict) or run.get("status") != "complete":
        return ["Jev 运行未完整完成，请重试或显式选择基础模式"]
    qver = run.get("question_set_version")
    if run.get("schema_version") != jev_rank.RANK_RUN_SCHEMA or qver not in {jev_rank.LEGACY_QUESTION_SET_VERSION, jev_rank.QUESTION_SET_VERSION}:
        errors.append("Jev 运行或问题集版本不匹配")
    is_v1_q = qver == jev_rank.LEGACY_QUESTION_SET_VERSION
    q_fn = jev_rank.questions_for_v1 if is_v1_q else jev_rank.questions_for
    remote_fields = jev_rank.REMOTE_CARD_FIELDS_V1 if is_v1_q else jev_rank.REMOTE_CARD_FIELDS
    cfg_fields = run.get("configuration", {}).get("remote_card_fields")
    if cfg_fields is not None and cfg_fields != list(remote_fields):
        errors.append("Jev 远程字段契约与问题集版本不匹配")
    if run.get("profile") != profile or run.get("configuration", {}).get("mode") != "review":
        errors.append("Jev 画像或模式不匹配")
    items = run.get("records")
    if not isinstance(items, list):
        return errors + ["Jev records 须为数组"]
    carryover = packet.get("carryover_records") or []
    if not isinstance(carryover, list):
        return errors + ["carryover_records 须为数组"]
    by_id = {p["id"]: p for p in pool}
    selected = set(selected_ids) if selected_ids is not None else None
    used = set()
    model = run.get("configuration", {}).get("model_requested")
    for record in [*items, *carryover]:
        item_id = record.get("candidate_id") if isinstance(record, dict) else None
        if not isinstance(item_id, str) or not item_id or item_id in used:
            errors.append("Jev 记录包含未知或重复候选")
            continue
        used.add(item_id)
        check_pool = schema == LEGACY_SCHEMA or selected is None or item_id in selected
        if check_pool and item_id not in by_id:
            errors.append("Jev 记录包含未知或重复候选")
            continue
        source_item = by_id[item_id] if check_pool else record.get("candidate_card")
        try:
            card = jev_rank.public_candidate_card(source_item)
            questions = q_fn(profile, card)
            state = {"data_scope": jev_rank.ALLOWED_SCOPE, "profile": jev_rank.remote_profile_context(profile), "candidate": jev_rank.remote_card(card, remote_fields)}
            expected = jev_rank.json_fingerprint({"state": state, "questions": questions, "model": model})
            stored_card = record.get("candidate_card", {})
            if (record.get("input_fingerprint") != expected
                    or jev_rank.remote_card(stored_card, remote_fields) != jev_rank.remote_card(card, remote_fields)
                    or stored_card.get("abstract_sentences") != _expected_sentences(card["abstract"])):
                errors.append(f"{item_id}: Jev 输入已过期")
            answers = record.get("answers")
            if not isinstance(answers, dict):
                errors.append(f"{item_id}: Jev 答案无效")
                continue
            problems = jev_rank.answer_problems(answers, questions)
            if not jev_rank._model_matches(model, record.get("response_model")):
                problems.append("response_model_mismatch")
            decision = jev_rank.decision_from(answers, problems, run["configuration"].get("min_confidence"))
            if record.get("problems") != problems or record.get("decision") != decision:
                errors.append(f"{item_id}: Jev 校验或排序记录已变化")
        except (KeyError, TypeError, ValueError):
            errors.append(f"{item_id}: 无法验证 Jev 记录")
    return errors


def pick_issues(pick, packet, *, record_map=None):
    if packet["mode"] == "basic":
        return []
    record = (record_map if record_map is not None else records(packet)).get(pick.get("id"))
    if record is None:
        return ["本篇未经 Jev 评估"]
    if record.get("problems"):
        return ["本篇 Jev 返回未通过契约校验"]
    answer = record["answers"]["layer"]["choice"]
    issues = []
    if answer != pick.get("layer"):
        issues.append(f"Jev 分层为 {answer}，最终分层为 {pick.get('layer')}")
    # The independent evidence flag is handled by canonical_basis/isomorphism.
    issues.extend(flag for flag in record["decision"]["flags"] if flag != "layer_requires_independent_evidence")
    return issues


def validate_picks(selection, packet, pool, profile):
    picks = selection.get("picks", []) if isinstance(selection, dict) else []
    selected_ids = {p["id"] for p in picks if isinstance(p, dict) and isinstance(p.get("id"), str)}
    errors = validate_packet(packet, pool, profile, selected_ids=selected_ids)
    if errors: return errors
    record_map, by_id = records(packet), {p["id"]: p for p in pool}
    for pick in picks:
        if not isinstance(pick, dict): continue
        pid = pick.get("id")
        record = record_map.get(pid)
        if record is not None and pid in by_id and (record.get("candidate_card") or {}).get("abstract_sentences") != _expected_sentences(by_id[pid].get("abstract")):
            errors.append(f"{pid}: 摘要切句与当前候选不一致")
        issues = pick_issues(pick, packet, record_map=record_map)
        if issues and not (isinstance(pick.get("screening_note"), str) and pick["screening_note"].strip()):
            errors.append(f"{pid}: {'；'.join(issues)}；须填写 screening_note 说明采用依据")
    return errors

def unassessed_count(packet, pool, *, seeds=None, seen=None):
    if pool is None or packet.get("mode") != "jev": return 0
    run = packet.get("jev_run") or {}
    known = ({r.get("candidate_id") for r in run.get("records", []) if isinstance(r, dict)}
             | {r.get("candidate_id") for r in (packet.get("carryover_records") or ()) if isinstance(r, dict)}
             | {s.get("candidate_id") for s in run.get("skipped", []) if isinstance(s, dict)}
             | set(run.get("deferred", [])))
    excluded = set(seeds or ()) or set().union(*(fetch.identity_keys(x) for x in (run.get("profile") or {}).get("seed_ids", [])))
    if seen: excluded |= set().union(*(fetch.identity_keys(x) for x in seen))
    return sum(1 for item in pool if isinstance(item, dict) and item.get("id") not in known
               and not (fetch.identity_keys(item) & excluded) and not item.get("is_retracted")
               and not item.get("metadata_conflict") and not jev_rank.eligibility(item))

def summary(packet, pool=None, *, seeds=None, seen=None):
    if packet["mode"] == "basic": return "基础模式，未调用 Jev。原因：" + packet["reason"]
    run = packet["jev_run"]
    good = sum(not r["problems"] for r in run["records"])
    text = (f"Jev {run['configuration']['model_requested']}：有效评估 {good} 篇，异常响应 {len(run['records']) - good} 篇，"
            f"跳过 {len(run.get('skipped', []))} 篇，超出调用上限暂缓 {len(run.get('deferred', []))} 篇。宿主 Agent 复核并决定最终采用。")
    carry_cnt = len(packet.get("carryover_records") or ())
    if carry_cnt:
        text += f" 另附 {carry_cnt} 篇往期当前画像有效缓存备选（未占本期配额）。"
    extra = unassessed_count(packet, pool, seeds=seeds, seen=seen)
    return text + (f" 筛选后候选池新增 {extra} 篇未评估候选。" if extra else "")

def pick_evidence(pick, packet, *, record_map=None, pool_by_id=None):
    if packet["mode"] == "basic": return []
    record = (record_map if record_map is not None else records(packet)).get(pick["id"])
    result = []
    if record is None or record.get("problems"):
        result.append("Jev 状态：本篇无有效筛选结果。")
    else:
        answers = record["answers"]
        result.append(f"Jev 判断：{answers['layer']['choice']}；研究轴 {answers['match_axis']['choice']}；匹配分 {answers['fit']['score']}/3。")
        source_abs = pool_by_id[pick["id"]].get("abstract") if pool_by_id and pick["id"] in pool_by_id else record["candidate_card"].get("abstract")
        sentences = {s["id"]: s["text"] for s in _expected_sentences(source_abs)}
        if answers["support_sentence"]["choice"] in sentences:
            result.append("摘要依据（作者原文）：" + sentences[answers["support_sentence"]["choice"]])
        if record["decision"]["flags"]: result.append("复核信号：" + ", ".join(record["decision"]["flags"]))
    if pick.get("screening_note"): result.append("采用说明：" + pick["screening_note"])
    return result


def _card_meta_line(src):
    venue = src.get("venue") or "刊名未知"
    date = src.get("publication_date") or (f"{src['year']}（仅年份）" if src.get("year") else "日期未知")
    dtype = src.get("type") or "type未知"
    channels = ", ".join(str(c) for c in (src.get("channels") or [src.get("channel")]) if c)
    cites = ", ".join(str(s) for s in (src.get("cites_seeds") or [src.get("cites_seed")]) if s)
    parts = [venue, date, f"类型 {dtype}"]
    if channels: parts.append(f"通道 {channels}")
    if cites: parts.append(f"施引种子 {cites}")
    return "书目与来源：" + "｜".join(parts) + "。"


def review_markdown(packet, pool=None, *, seeds=None, seen=None):
    text = ["# Bear Paper Pick 筛选审阅", "", summary(packet, pool=pool, seeds=seeds, seen=seen), "",
            "按下面的顺序审阅。最终选择仅填写候选 ID、层、理由和必要的复核说明；Jev 分数不代表论文质量。", ""]
    if seen:
        fb_rows = []
        for entry in seen:
            fb_list = entry.get("feedback") if isinstance(entry, dict) else None
            if isinstance(fb_list, list) and fb_list and isinstance(fb_list[-1], dict):
                last = fb_list[-1]
                icon = "👍" if last.get("value") == "up" else "👎"
                note = f" — {last['note']}" if last.get("note") else ""
                fb_rows.append((str(last.get("date") or entry.get("date") or ""), f"- {icon} {entry.get('id')}：{entry.get('title') or ''}{note}"))
        if fb_rows:
            fb_rows.sort(key=lambda pair: pair[0])
            text.extend(["## 历史反馈参考（按日期排序，仅作审阅参考，未自动改写画像）", "", *(row for _, row in fb_rows[-10:]), ""])
    pool_map = {p["id"]: p for p in pool if isinstance(p, dict) and p.get("id")} if pool else {}
    if pool_map and seen:
        upgrades = fetch.preprint_upgrade_matches(pool, seen)
        if upgrades:
            text.extend(["## 往期已读预印本正式发表提醒（勿重复占用核心推荐名额）", ""])
            for pid, ptitle, tdoi, src in upgrades:
                text.append(f"- {pid}：{ptitle}（关联已读预印本 {tdoi}，依据 {src}）")
            text.append("")
    if pool_map:
        _, groups, external = in_pool_version_groups(pool)
        if groups or external:
            text.extend(["## 版本血统提示", ""])
            for _, mids, sources in groups:
                labels = [f"{mid}（{'正式发表' if publication_role(pool_map[mid]) == 'published' else '预印本/其他'}：{pool_map[mid].get('type') or 'unknown'}）" for mid in mids]
                ev = sorted({tag for i in range(len(mids)) for j in range(i + 1, len(mids)) for tag in sources.get(tuple(sorted((mids[i], mids[j]))), ())})
                text.append(f"- 同稿多版本：{' ↔ '.join(labels)}（依据 {', '.join(ev) or 'version_links'}；同一期不可同时选入）。")
            for pid, rel, tdoi, src in external:
                text.append(f"- 外部关联版本：{pid} → {rel} {tdoi}（来源 {src}，目标未在当前池）。")
            text.append("")
    if packet["mode"] == "jev":
        record_map = records(packet)
        pool_by_id = pool_map or None
        recs_all = [*packet["jev_run"]["records"], *(packet.get("carryover_records") or ())]
        by_layer = {}
        for rec in recs_all:
            if not rec.get("problems"):
                lc = ((rec.get("answers") or {}).get("layer") or {}).get("choice")
                if lc in {"core", "adjacent", "cross_domain", "canonical"}:
                    by_layer.setdefault(lc, []).append(rec)
        if any(by_layer.get(k) for k in ("cross_domain", "canonical")):
            text.extend(["## 各层高分速览（防止跨域与经典被核心层压沉）", ""])
            for lk, ll in (("core", "核心近邻"), ("adjacent", "相邻启发"), ("cross_domain", "跨域同构"), ("canonical", "经典回溯")):
                top_l = sorted(by_layer.get(lk, ()), key=lambda r: (-r["decision"]["priority"], r["candidate_id"]))[:3]
                if top_l:
                    text.append(f"- **{ll}**：" + "；".join(f"{r['candidate_id']}（{r['decision']['priority']:.2f}，{r['candidate_card']['title'][:50]}）" for r in top_l))
            text.append("")
        for record in packet["jev_run"]["records"]:
            card = record["candidate_card"]
            src = pool_map.get(card["id"], card)
            text.extend([f"## {card['id']}: {card['title']}", "", _card_meta_line(src)])
            text.extend(pick_evidence({"id": card["id"]}, packet, record_map=record_map, pool_by_id=pool_by_id))
            text.append("")
        carry_list = packet.get("carryover_records") or []
        if carry_list:
            text.extend(["## 往期已评估高分备选（当前画像缓存有效，未占本期配额）", ""])
            for record in carry_list[:10]:
                card = record["candidate_card"]
                src = pool_map.get(card["id"], card)
                text.extend([f"### {card['id']}: {card['title']}", "", _card_meta_line(src)])
                text.extend(pick_evidence({"id": card["id"]}, packet, record_map=record_map, pool_by_id=pool_by_id))
                text.append("")
        skipped_list = packet["jev_run"].get("skipped", [])
        text.extend(["## skipped", ""])
        if not skipped_list:
            text.append("无。")
        else:
            for s in skipped_list:
                cid = s.get("candidate_id") if isinstance(s, dict) else str(s)
                src = pool_map.get(cid) or {}
                meta = f"：{src.get('title')}（{src.get('venue') or '刊名未知'}，{src.get('publication_date') or src.get('year') or '日期未知'}，DOI: {src.get('doi') or '无'}）" if src.get("title") else ""
                reasons = ", ".join(s.get("reasons") or []) if isinstance(s, dict) else ""
                text.append(f"- {cid}{meta} — 跳过原因：{reasons}")
        text.append("")
        deferred_list = packet["jev_run"].get("deferred", [])
        text.extend(["## deferred", ""])
        if not deferred_list:
            text.append("无。")
        else:
            for cid in deferred_list:
                src = pool_map.get(cid) or {}
                meta = f"：{src.get('title')}（{src.get('venue') or '刊名未知'}，{src.get('publication_date') or src.get('year') or '日期未知'}）" if src.get("title") else ""
                text.append(f"- {cid}{meta}")
        text.append("")
    else:
        for card in packet["baseline"]:
            src = pool_map.get(card["id"], card)
            words = ", ".join(card.get("matched_words") or []) or "无"
            text.extend([f"## {card['id']}: {card['title']}", "", _card_meta_line(src), f"规则分：{card['rule_score']}（命中词：{words}）。", ""])
    return "\n".join(text) + "\n"
