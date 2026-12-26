#!/usr/bin/env python3
"""Deterministic selection validation, rendering and registration.

The host agent proposes selection.json. This CLI owns bibliographic rendering
and mechanical acceptance, while seen.json remains the sole pushed-state source.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch
import jev_rank
import screening
from profile_snapshot import LAYER_IDS, read_profile

LAYERS = dict(zip(LAYER_IDS, ("核心近邻", "相邻启发", "跨域同构", "经典回溯")))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def context(pool_path, profile_path):
    pool_path = Path(pool_path)
    profile = read_profile(profile_path)
    pool = fetch.load_list(pool_path, "candidates.json")
    if any(not isinstance(p, dict) or not p.get("id") or not p.get("title") for p in pool):
        raise ValueError("候选记录须有 id 和 title")
    if len({p["id"] for p in pool}) != len(pool):
        raise ValueError("候选池有重复 id，须先修复")
    ids, dois = fetch.seed_identity(pool_path.parent)
    seeds = set().union(*(fetch.identity_keys(x) for x in [*ids, *dois, *profile["seed_ids"]]))
    seen = fetch.load_list(pool_path.parent / "seen.json", "seen.json")
    return pool, profile, seeds, seen


def validate(selection, pool, profile, seeds, seen, packet=None):
    if not isinstance(selection, dict) or not isinstance(selection.get("picks"), list):
        return ["selection 须为包含 picks 数组的对象"]
    errors, counts, cited = [], Counter(), Counter()
    if selection.get("line") != profile["line_name"]:
        errors.append("selection.line 与画像不一致")
    if selection.get("overview") is not None and not isinstance(selection.get("overview"), str):
        errors.append("overview 须为字符串")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", str(selection.get("run_id", ""))):
        errors.append("run_id 须为安全的文件名，至多 80 字符")
    try:
        cutoff = dt.date.fromisoformat(selection["as_of"])
        if cutoff > dt.date.today():
            errors.append("as_of 不可晚于今天")
    except (KeyError, TypeError, ValueError):
        cutoff = dt.date.today()
        errors.append("as_of 须为 YYYY-MM-DD")
    policy = profile.get("selection_policy", {})
    window = policy.get("recent_since")
    if window:
        dt.date.fromisoformat(window)
    maximum = policy.get("max_per_seed", 2)
    if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
        raise ValueError("selection_policy.max_per_seed 须为正整数")
    by_id = {p["id"]: p for p in pool}
    version_group_of, _, _ = screening.in_pool_version_groups(pool)
    pushed = set().union(*(fetch.identity_keys(x) for x in seen))
    used, used_groups = set(), {}
    for pick in selection["picks"]:
        if not isinstance(pick, dict):
            errors.append("每项选题须为对象")
            continue
        paper_id, layer = pick.get("id"), pick.get("layer")
        item = by_id.get(paper_id)
        if not item:
            errors.append(f"{paper_id}: 不在候选池")
            continue
        keys = fetch.identity_keys(item)
        if keys & seeds: errors.append(f"{paper_id}: 是种子或已登记版本")
        if keys & pushed: errors.append(f"{paper_id}: 已推送")
        if keys & used: errors.append(f"{paper_id}: 本期重复论文或 DOI")
        used.update(keys)
        if paper_id in version_group_of:
            gid = version_group_of[paper_id]
            if gid in used_groups and used_groups[gid] != paper_id:
                errors.append(f"{paper_id}: 与本期已选 {used_groups[gid]} 属同一作品的不同版本（journal-article 与 proceedings-article 同属正式发表，不可同期重复选入）")
            else:
                used_groups[gid] = paper_id
        if layer not in LAYERS:
            errors.append(f"{paper_id}: 无效分层")
        else:
            counts[layer] += 1
        if not isinstance(pick.get("why"), str) or not pick["why"].strip():
            errors.append(f"{paper_id}: 缺少推荐理由")
        if layer == "cross_domain" and not str(pick.get("isomorphism") or "").strip():
            errors.append(f"{paper_id}: 缺少跨域同构说明")
        if layer == "canonical" and not str(pick.get("canonical_basis") or "").strip():
            errors.append(f"{paper_id}: 经典层须有可复核的引用或历史依据")
        if item.get("is_retracted") or item.get("metadata_conflict"):
            errors.append(f"{paper_id}: 元数据风险未解决")
        publication = item.get("publication_date")
        has_note = bool(str(pick.get("screening_note") or "").strip())
        if window and layer in {"core", "adjacent"} and item.get("date_precision") == "unknown":
            errors.append(f"{paper_id}: 核验未获得完整日期，无法确认本期资格")
        if publication:
            try:
                date = dt.date.fromisoformat(publication)
                if date > cutoff: errors.append(f"{paper_id}: 发表日期晚于截止日")
                if layer in {"core", "adjacent"} and window and publication < window:
                    errors.append(f"{paper_id}: 不在本期时间窗")
                if layer == "cross_domain" and window and publication < window and not has_note:
                    errors.append(f"{paper_id}: 跨域条目早于本期时间窗，须在 screening_note 说明跨期采用依据")
            except ValueError:
                errors.append(f"{paper_id}: 无效发表日期")
        elif window and layer in {"core", "adjacent"}:
            errors.append(f"{paper_id}: 缺完整日期，无法确认本期资格")
        elif layer == "cross_domain" and window and (not isinstance(item.get("year"), int) or item["year"] < int(window[:4])) and not has_note:
            errors.append(f"{paper_id}: 跨域条目早于本期时间窗或缺完整日期，须在 screening_note 说明跨期采用依据")
        elif isinstance(item.get("year"), int) and item["year"] > cutoff.year:
            errors.append(f"{paper_id}: 年份晚于截止年")
        for seed in set(item.get("cites_seeds") or filter(None, [item.get("cites_seed")])):
            cited[seed] += 1
    for seed, count in cited.items():
        if count > maximum: errors.append(f"{seed}: 同种子施引选了 {count} 篇，上限 {maximum}")
    shortfalls = selection.get("shortfalls", {})
    if not isinstance(shortfalls, dict):
        errors.append("shortfalls 须为对象")
        shortfalls = {}
    for layer, target in profile["layer_targets"].items():
        lower, upper = map(int, target.split("-"))
        if counts[layer] > upper:
            errors.append(f"{layer}: 超过配额 {upper}")
        if counts[layer] < lower and not str(shortfalls.get(layer) or "").strip():
            errors.append(f"{layer}: 不足 {lower} 篇，须说明缺额原因，禁止填充无关论文")
    if packet is not None:
        errors.extend(screening.validate_picks(selection, packet, pool, profile))
    return errors


def channel_summary(reports, skips):
    result = {layer: [] for layer in LAYERS}
    for argument in reports:
        layer, path = argument.split("=", 1)
        if layer not in result: raise ValueError("未知通道层")
        report = read(path)
        if report.get("schema_version") != "paper-radar-fetch-run-v1":
            raise ValueError("通道战报须来自 fetch.py --report")
        entry = {"channel": report["channel"], "status": report["status"], "returned": report.get("returned", 0), "run_id": report["run_id"], "source_hash": fingerprint(report), "requests": report.get("requests", []), "limits": report.get("limits", [])}
        if report.get("error"): entry["error"] = report["error"]
        if report.get("reason"): entry["reason"] = report["reason"]
        result[layer].append(entry)
    for argument in skips:
        layer, reason = argument.split("=", 1)
        if layer not in result or not reason.strip(): raise ValueError("跳过须指定层和理由")
        result[layer].append({"status": "skipped", "reason": reason})
    missing = [k for k, v in result.items() if not v]
    if missing: raise ValueError("通道战报缺层：" + ", ".join(missing))
    return result


def _verified_date_label(item):
    mv = item.get("metadata_verification") or {}
    if mv.get("publication_date"):
        src_url, df = str(mv.get("source") or ""), str(mv.get("date_field") or "")
        if "datacite.org" in src_url or df.startswith("datacite:"):
            dtype = df.split(":", 1)[1] if ":" in df else "日期"
            return f"（DataCite {dtype} 完整日期）"
        return "（Crossref 完整日期）"
    return "（来源记录，核验未获完整日精度）" if mv else "（来源记录，未独立核验）"


def md(value):
    return re.sub(r"([\\`*_{}\[\]<>#|])", r"\\\1", str(value or "")).replace("\n", " ")


def _format_layer_channels(entries):
    parts, plain_counts = [], {}
    for entry in entries:
        if entry["status"] == "skipped":
            parts.append(("raw", ("跳过：" + md(entry.get("reason") or "未说明原因")).rstrip("。.")))
        elif entry["status"] == "failed":
            parts.append(("raw", f"{md(entry.get('channel') or '通道')} 失败（上游错误，非零结果）：{md(entry.get('error') or '请求未完成')}".rstrip("。.")))
        elif not entry.get("limits"):
            ch = entry["channel"]
            if ch not in plain_counts: plain_counts[ch] = [0, 0]; parts.append(("plain", ch))
            plain_counts[ch][0] += 1; plain_counts[ch][1] += entry.get("returned", 0)
        else:
            detail = f"{entry['channel']} 取回 {entry['returned']} 条"
            for limit in entry.get("limits", []):
                if limit.get("truncated"): detail += f"（命中 {limit['total']}，达到本次上限，结果有截断）"
                if "reference_union" in limit: detail += f"（参考并集 {limit['reference_union']}，解析 {limit['resolved']}；按共引或前 20 入池）"
                if "sampling" in limit: detail += "（" + limit["sampling"] + "）"
            parts.append(("raw", detail.rstrip("。.")))
    rendered = []
    for kind, val in parts:
        if kind == "plain":
            runs, total = plain_counts[val]
            rendered.append(f"{val} 取回 {total} 条" if runs == 1 else f"{val}（{runs} 次）共取回 {total} 条")
        else:
            rendered.append(val)
    return "；".join(rendered) + "。"


def render(selection, pool, profile, seeds, seen, channels, destination, packet=None):
    if packet is None:
        raise ValueError("本期交付需要 screening.json；基础模式也须明确记录原因")
    errors = validate(selection, pool, profile, seeds, seen, packet)
    if errors: raise ValueError("；".join(errors))
    destination = Path(destination)
    if destination.exists(): raise ValueError("输出目录已存在，请指定新的期次目录")
    by_id = {p["id"]: p for p in pool}
    chosen = [by_id[p["id"]] for p in selection["picks"]]
    window = profile.get("selection_policy", {}).get("recent_since") or "未指定"
    text = [f"# Bear Paper Pick：{md(selection['line'])}", "",
            f"截至 {selection['as_of']}｜近邻与相邻窗口自 {window}｜本期入选 {len(chosen)} 篇。推荐理由由宿主 Agent 撰写，书目字段从冻结候选记录生成；摘要只支持相关性判断。", ""]
    if isinstance(selection.get("overview"), str) and selection["overview"].strip():
        text.extend(["## 本期导读", "", md(selection["overview"].strip()), ""])
    record_map = screening.records(packet)
    number = 0
    for layer, label in LAYERS.items():
        text.extend([f"## {label}", ""])
        picks = [p for p in selection["picks"] if p["layer"] == layer]
        for pick in picks:
            number += 1
            item = by_id[pick["id"]]
            authors = item.get("authors") or []
            author_text = "；".join(authors) if len(authors) <= 3 else authors[0] + " 等；末位作者 " + authors[-1]
            date = item.get("publication_date") or (str(item.get("year")) + "（仅年份）" if item.get("year") else "日期缺失")
            date += _verified_date_label(item)
            text.extend([f"### {number}. {md(item['title'])}", "", f"{md(author_text or '作者缺失')}。{md(item.get('venue') or '刊名缺失')}。{date}。", ""])
            doi = fetch.doi_key(item.get("doi"))
            link = "https://doi.org/" + doi if doi else ("https://openalex.org/" + item['id'] if re.fullmatch(r"W\d+", item['id']) else None)
            pdf = str(item.get("pdf") or "").strip()
            links = ([f"[来源]({link})"] if link else []) + ([f"[开放全文/PDF]({pdf})"] if pdf.startswith(("http://", "https://")) and pdf != link else [])
            if links: text.extend([" · ".join(links), ""])
            text.extend(["推荐理由：" + md(pick["why"]), ""])
            if layer == "cross_domain": text.extend(["同构与迁移边界：" + md(pick["isomorphism"]), ""])
            if layer == "canonical": text.extend(["经典依据：" + md(pick["canonical_basis"]), ""])
            for evidence in screening.pick_evidence(pick, packet, record_map=record_map, pool_by_id=by_id):
                text.extend([md(evidence), ""])
            text.extend([f"候选 ID：{md(item['id'])}｜取数时间：{md(item.get('fetched_at') or '旧记录未保存')}。", ""])
        if not picks: text.extend([md(selection.get("shortfalls", {}).get(layer) or "本期无满足条件的候选。"), ""])
        elif layer in selection.get("shortfalls", {}): text.extend(["配额说明：" + md(selection["shortfalls"][layer]), ""])
    text.extend(["## 方法与审计记录", "", "### 筛选方式", "", md(screening.summary(packet, pool=pool, seeds=seeds, seen=seen)), "", "### 通道战报", ""])
    for layer, entries in channels.items():
        text.extend([f"{LAYERS[layer]}：{_format_layer_channels(entries)}", ""])
    text.extend(["各通道数量允许重叠；取回数不等于去重候选数或推荐数。", "",
                 "## 反馈", "", "可回复条目编号加 👍 或 👎 并附原因（或执行 `fetch.py seen feedback <seen.json> <候选ID> up|down --note \"原因\"`）；未说明原因时只记录反馈，不推断偏好。", ""])
    keys = set()
    bib = "\n\n".join(fetch.bibtex_record(item, used_keys=keys) for item in chosen) + "\n"
    destination.mkdir(parents=True)
    (destination / "digest.md").write_text("\n".join(text), encoding="utf-8")
    (destination / "references.bib").write_text(bib, encoding="utf-8")
    fetch.write_json(selection, destination / "selection.json")
    fetch.write_json(packet, destination / "screening.json")
    receipt = {"schema_version": "bear-sift-delivery-v2", "created_at": fetch.utc_now(), "selection": selection,
               "selected_metadata": chosen, "selected_metadata_hash": fingerprint(chosen),
               "pool_snapshot_hash": fingerprint(pool), "profile_hash": fingerprint(profile), "channels": channels,
               "files": {name: hashlib.sha256((destination / name).read_bytes()).hexdigest() for name in ("digest.md", "references.bib", "selection.json", "screening.json")}}
    fetch.write_json(receipt, destination / "receipt.json")
    return receipt


def register(receipt_path, pool_path, profile_path):
    receipt_path = Path(receipt_path)
    receipt = read(receipt_path)
    schema = receipt.get("schema_version")
    if schema not in {"paper-radar-delivery-v1", "bear-sift-delivery-v1", "bear-sift-delivery-v2"}: raise ValueError("交付回执类型错误")
    if schema in {"bear-sift-delivery-v1", "bear-sift-delivery-v2"} and set(receipt["files"]) != {"digest.md", "references.bib", "selection.json", "screening.json"}:
        raise ValueError("新回执缺少筛选证据或交付文件")
    for name, digest in receipt["files"].items():
        if name not in {"digest.md", "references.bib", "selection.json", "screening.json"}: raise ValueError("非法交付文件名")
        if hashlib.sha256((receipt_path.parent / name).read_bytes()).hexdigest() != digest:
            raise ValueError("交付文件已改动，请重新校验和渲染")
    selection = receipt["selection"]
    if "selection.json" in receipt["files"] and read(receipt_path.parent / "selection.json") != selection:
        raise ValueError("回执与选题文件内容不一致")
    token = fingerprint(selection)
    seen_path = Path(pool_path).parent / "seen.json"
    with fetch.locked(seen_path):
        pool, profile, seeds, seen = context(pool_path, profile_path)
        if fingerprint(profile) != receipt["profile_hash"]:
            raise ValueError("候选池或画像已变化，须重新渲染")
        by_id = {p["id"]: p for p in pool}
        if schema in {"paper-radar-delivery-v1", "bear-sift-delivery-v1"}:
            if fingerprint(pool) != receipt.get("pool_hash", receipt.get("pool_snapshot_hash")):
                raise ValueError("候选池或画像已变化，须重新渲染")
        else:
            selected_meta = receipt.get("selected_metadata")
            pick_ids = [p["id"] for p in selection.get("picks", []) if isinstance(p, dict) and "id" in p]
            if (not isinstance(selected_meta, list) or fingerprint(selected_meta) != receipt.get("selected_metadata_hash")
                    or [s.get("id") for s in selected_meta if isinstance(s, dict)] != pick_ids):
                raise ValueError("回执书目快照损坏，须重新渲染")
            for saved in selected_meta:
                current = by_id.get(saved.get("id")) if isinstance(saved, dict) else None
                if (current is None or current.get("is_retracted") or current.get("metadata_conflict")
                        or fetch.doi_key(current.get("doi")) != fetch.doi_key(saved.get("doi"))
                        or current.get("title") != saved.get("title") or current.get("year") != saved.get("year")
                        or current.get("publication_date") != saved.get("publication_date")):
                    raise ValueError("已选书目已变化或存在元数据风险，须重新渲染")
        previous = [x for x in seen if x.get("delivery") != token]
        packet = read(receipt_path.parent / "screening.json") if "screening.json" in receipt["files"] else None
        errors = validate(selection, pool, profile, seeds, previous, packet)
        if errors: raise ValueError("；".join(errors))
        existing = {x["id"] for x in seen}
        for pick in selection["picks"]:
            item = by_id[pick["id"]]
            if item["id"] not in existing:
                seen.append({"id": item["id"], "doi": item.get("doi"), "aliases": item.get("aliases", []), "title": item["title"], "date": dt.date.today().isoformat(), "feedback": [], "delivery": token})
        fetch.write_json(seen, seen_path)
    return len(selection["picks"])


def _resolve_model_and_min_conf(env_file=None):
    _, _, _, model, min_conf = jev_rank.resolve_provider_defaults(env_file)
    return model, min_conf


def _valid_cached_records(line_dir, profile, pool, seeds, seen, *, model=None, min_confidence=None):
    """Return active eligible candidates whose current remote input_fingerprint already has a valid cached response."""
    model = model or jev_rank.DEFAULT_MODEL
    used = seeds | set().union(*(fetch.identity_keys(x) for x in seen))
    cached_records = []
    for item in pool:
        if (fetch.identity_keys(item) & used) or item.get("is_retracted") or item.get("metadata_conflict") or jev_rank.eligibility(item):
            continue
        card = jev_rank.public_candidate_card(item)
        state = {"data_scope": jev_rank.ALLOWED_SCOPE, "profile": jev_rank.remote_profile_context(profile), "candidate": jev_rank.remote_card(card)}
        qs = jev_rank.questions_for(profile, card)
        resp, transport, fp, problems = jev_rank.read_cached_response(line_dir, model, state, qs)
        if resp is not None and not problems:
            dec = jev_rank.decision_from(resp["answers"], [], min_confidence)
            cached_records.append({
                "candidate_id": card["id"], "input_fingerprint": fp, "candidate_card": card,
                "answers": resp["answers"], "problems": [], "response_model": resp["model"],
                "usage": resp.get("usage") or {}, "transport": transport, "decision": dec,
            })
    cached_records.sort(key=lambda r: (-r["decision"]["priority"], r["candidate_id"]))
    return cached_records


_ACRONYM_RE = re.compile(r"\b(?:[A-Z]{2,6}|ctDNA|cfDNA|scRNA|mRNA|siRNA|CRISPR)\b")


def _lex_tokens(text):
    stop = {"with", "from", "that", "this", "using", "uses", "research", "methods", "method", "data", "models", "model", "only", "into", "their", "through"}
    words = set(re.findall(r"[a-z]{4,}", text.lower())) - stop
    acrs = {m.lower() for m in _ACRONYM_RE.findall(text)} - {"the", "and", "for", "with"}
    return words | acrs


def prerank(pool, profile, seeds, seen, top=40, *, excluded_ids=None):
    """Transparent lexical/channel baseline; matches short uppercase acronyms and prioritizes in-window/classic candidates."""
    words = _lex_tokens(" ".join(x["description"] for x in profile["positive_axes"]))
    used = seeds | set().union(*(fetch.identity_keys(x) for x in seen))
    skip_ids = set(excluded_ids or ())
    window = (profile.get("selection_policy") or {}).get("recent_since")
    cards = []
    for item in pool:
        if item["id"] in skip_ids or (fetch.identity_keys(item) & used): continue
        channels = item.get("channels") or [item.get("channel")]
        matches = sorted(words & _lex_tokens(item["title"] + " " + item.get("abstract", "")))
        cites = item.get("cites_seeds") or list(filter(None, [item.get("cites_seed")]))
        score = len(matches) + min(len(channels), 3) + 2 * bool(cites)
        pub = item.get("publication_date")
        is_classic_ch = any(str(c or "") in {"refs", "canon"} for c in channels)
        in_win = (not window) or is_classic_ch or bool(pub and pub >= window) or (not pub and isinstance(item.get("year"), int) and str(item["year"]) >= window[:4])
        cards.append({"id": item["id"], "title": item["title"], "year": item.get("year"), "publication_date": pub,
                      "venue": item.get("venue"), "type": item.get("type"), "channels": channels, "rule_score": score,
                      "matched_words": matches, "abstract_available": bool(item.get("abstract")), "in_window": in_win})
    return sorted(cards, key=lambda x: (not x["in_window"], -x["rule_score"], x["id"]))[:top]


def screen(pool_path, profile_path, destination, mode="jev", reason=None, limit=300, plan_only=False, env_file=None, client=None,
           *, concurrency=jev_rank.DEFAULT_CONCURRENCY, max_input_tokens=None, fresh=False):
    if limit < 1 or limit > 1000:
        raise ValueError("每次 screen 的 limit 须在 1 至 1000 之间")
    pool, profile, seeds, seen = context(pool_path, profile_path)
    line_dir = Path(pool_path).parent
    preview_model, preview_mc = _resolve_model_and_min_conf(env_file)
    carryover = _valid_cached_records(line_dir, profile, pool, seeds, seen, model=preview_model, min_confidence=preview_mc) if (fresh and mode == "jev") else []
    excluded = {r["candidate_id"] for r in carryover} if carryover else None
    baseline = prerank(pool, profile, seeds, seen, max(1, len(pool)), excluded_ids=excluded)
    by_id = {p["id"]: p for p in pool}
    ordered = [by_id[c["id"]] for c in baseline]
    destination = Path(destination)
    if (destination / "screening.json").exists() or (destination / "review.md").exists():
        raise ValueError("筛选输出已存在，请使用新的期次或修订目录")
    if plan_only:
        if mode != "jev": raise ValueError("基础模式无需外发预览")
        return jev_rank.run_plan(profile, ordered, destination, model=preview_model, limit=limit, seen=seen,
                                 cache_dir=line_dir, max_input_tokens=max_input_tokens)[1]
    if mode == "basic":
        packet = screening.make_packet(pool, profile, baseline[:limit], reason=reason)
    elif mode == "jev":
        config = jev_rank.load_config(env_file)
        # The product workflow always uses review. Direct jev_rank keeps shadow for comparisons.
        config["mode"] = "review"
        if fresh and (config["model"] != preview_model or config.get("min_confidence") != preview_mc):
            carryover = _valid_cached_records(line_dir, profile, pool, seeds, seen, model=config["model"], min_confidence=config.get("min_confidence"))
            excluded = {r["candidate_id"] for r in carryover} if carryover else None
            baseline = prerank(pool, profile, seeds, seen, max(1, len(pool)), excluded_ids=excluded)
            ordered = [by_id[c["id"]] for c in baseline]
        jev_rank.run_plan(profile, ordered, destination, model=config["model"], limit=limit, seen=seen,
                          cache_dir=line_dir, max_input_tokens=max_input_tokens)
        own_client = client is None
        active_client = client or jev_rank.JevClient(config, concurrency=concurrency)
        try:
            run, _ = jev_rank.run_rank(config, profile, ordered, line_dir, limit=limit, client=active_client,
                                       seen=seen, max_input_tokens=max_input_tokens)
        finally:
            if own_client and hasattr(active_client, "close"):
                active_client.close()
        packet = screening.make_packet(pool, profile, baseline[:limit], run=run, carryover=carryover or None)
    else:
        raise ValueError("未知筛选模式")
    errors = screening.validate_packet(packet, pool, profile)
    if errors: raise ValueError("；".join(errors))
    destination.mkdir(parents=True, exist_ok=True)
    fetch.write_json(packet, destination / "screening.json")
    (destination / "review.md").write_text(screening.review_markdown(packet, pool=pool, seeds=seeds, seen=seen), encoding="utf-8")
    return destination / "screening.json"


def deliver(pool_path, profile_path, selection_path, screening_path, destination, reports, skips, *, skip_verify=False, raw_dir=None, audit_claims_flag=False, env_file=None, client=None):
    selection = read(selection_path)
    pool, profile, seeds, seen = context(pool_path, profile_path)
    if not skip_verify:
        by_id = {p["id"]: p for p in pool}
        picks = selection.get("picks", []) if isinstance(selection, dict) else []
        to_verify = [p["id"] for p in picks if isinstance(p, dict) and p.get("id") in by_id
                     and by_id[p["id"]].get("doi") and not by_id[p["id"]].get("metadata_verification")]
        if to_verify:
            prev_raw = fetch.RAW_DIR
            fetch.RAW_DIR = raw_dir
            try:
                fetch.verify_metadata(str(pool_path), to_verify)
            finally:
                fetch.RAW_DIR = prev_raw
            pool, profile, seeds, seen = context(pool_path, profile_path)
    receipt = render(selection, pool, profile, seeds, seen, channel_summary(reports, skips), destination, read(screening_path))
    if audit_claims_flag:
        by_id = {p["id"]: p for p in pool}
        own = client is None
        active = client or jev_rank.JevClient(jev_rank.load_config(env_file), concurrency=1)
        try:
            audit = jev_rank.audit_claims(active, selection.get("picks", []), by_id)
        finally:
            if own and hasattr(active, "close"): active.close()
        fetch.write_json(audit, Path(destination) / "claim-audit.json")
        if audit["flagged_count"]:
            print(f"WARN: 出口反夸大探针提示 {audit['flagged_count']} 篇推荐理由可能含未获摘要支持的表述，请复核 {Path(destination) / 'claim-audit.json'}", file=sys.stderr)
    return receipt


def _recommended_since(profile):
    policy = profile.get("selection_policy") or {}
    window, lb = policy.get("recent_since"), policy.get("lookback_days", 10)
    if not window: return None
    try: return (dt.date.fromisoformat(window) - dt.timedelta(days=lb)).isoformat()
    except ValueError: return window


def status_report(pool_path=None, profile_path=None, env_file=None, *, root_dir=None):
    """Zero-network environment doctor and single/multi-line Monday morning dashboard (never prints secret values)."""
    ver_file = Path(__file__).resolve().parents[1] / "VERSION"
    version = ver_file.read_text(encoding="utf-8").strip() if ver_file.is_file() else "unknown"
    resolved = jev_rank.resolve_env_file(env_file)
    vals = jev_rank.read_dotenv(resolved)
    pick_val = lambda k, *al: next((jev_rank.os.environ.get(x) or vals.get(x) for x in (k, *al) if (jev_rank.os.environ.get(x) or vals.get(x))), "")
    prov, _, key_env, jev_model, _ = jev_rank.resolve_provider_defaults(env_file)
    has_jev = bool(pick_val(key_env).strip())
    has_oa = bool(pick_val("OPENALEX_API_KEY").strip())
    has_s2 = bool(pick_val("SEMANTIC_SCHOLAR_API_KEY", "S2_API_KEY").strip())
    lines = [
        f"Bear Paper Pick v{version}｜环境与配置检查（零网络）：Python {sys.version.split()[0]}｜配置文件 {resolved}（{'存在' if resolved.exists() else '未创建'}）",
        f"服务就绪：Jev={('已配置（' + (jev_model if prov == 'typesafe' else prov + ':' + jev_model) + '）') if has_jev else '未配置'}｜OpenAlex Key={'已配置' if has_oa else '未配置（可用公开额度）'}｜S2 Key={'已配置' if has_s2 else '未配置（s2 推荐跳过；enrich 仍匿名查公开 DOI，可用 --no-s2 关闭）'}",
    ]
    if not has_jev:
        lines.append("未配置 TYPESAFE_API_KEY 可选路径：① 配置 TYPESAFE_API_KEY、OPENROUTER_API_KEY（推荐 liquid/d1.3-ultra，300 篇约 $0.02）、LIQUID_API_KEY 或 GEMINI_API_KEY；② 由用户显式确认后运行 --mode basic --reason \"原因\"（禁止静默降级）。")
    if root_dir:
        base = Path(root_dir)
        sublines = sorted(p for p in base.iterdir() if p.is_dir() and (p / "profile_snapshot.json").is_file() and (p / "candidates.json").is_file())
        lines.append(f"多研究线晨读汇总（{base}，共 {len(sublines)} 条线）：")
        for sub in sublines:
            pool, profile, seeds, seen = context(sub / "candidates.json", sub / "profile_snapshot.json")
            used = seeds | set().union(*(fetch.identity_keys(x) for x in seen))
            active = [p for p in pool if not (fetch.identity_keys(p) & used)]
            elig = [p for p in active if not p.get("is_retracted") and not p.get("metadata_conflict") and not jev_rank.eligibility(p)]
            cached_ids = {r["candidate_id"] for r in _valid_cached_records(sub, profile, pool, seeds, seen, model=jev_model)}
            upg = len(fetch.preprint_upgrade_matches(pool, seen))
            rec_s = _recommended_since(profile) or "-"
            lines.append(f"- {profile['line_name']}：活跃 {len(active)}｜合格 {len(elig)}｜已缓存 {len(cached_ids)}｜待评 {len([p for p in elig if p['id'] not in cached_ids])}｜已推 {len(seen)}｜预印转正 {upg}｜建议抓数 --since {rec_s}")
        return "\n".join(lines)
    if pool_path or profile_path:
        if not (pool_path and profile_path):
            raise ValueError("查看研究线水位须同时提供 --pool 与 --profile")
        pool, profile, seeds, seen = context(pool_path, profile_path)
        used = seeds | set().union(*(fetch.identity_keys(x) for x in seen))
        active = [p for p in pool if not (fetch.identity_keys(p) & used)]
        elig = [p for p in active if not p.get("is_retracted") and not p.get("metadata_conflict") and not jev_rank.eligibility(p)]
        need_enrich = sum(1 for p in active if p.get("doi") and (not (p.get("abstract") or "").strip() or str(p.get("abstract_language") or "").lower() != "en"))
        line_dir = Path(pool_path).parent
        cached = _valid_cached_records(line_dir, profile, pool, seeds, seen, model=jev_model)
        cached_ids = {r["candidate_id"] for r in cached}
        uncached_elig = [p for p in elig if p["id"] not in cached_ids]
        est_tok = sum(jev_rank._estimate_input_tokens(
            {"data_scope": jev_rank.ALLOWED_SCOPE, "profile": jev_rank.remote_profile_context(profile),
             "candidate": jev_rank.remote_card(card := jev_rank.public_candidate_card(p))},
            jev_rank.questions_for(profile, card), jev_model) for p in uncached_elig)
        up_cnt = sum(1 for s in seen if isinstance(s.get("feedback"), list) and s["feedback"] and s["feedback"][-1].get("value") == "up")
        dn_cnt = sum(1 for s in seen if isinstance(s.get("feedback"), list) and s["feedback"] and s["feedback"][-1].get("value") == "down")
        window = (profile.get("selection_policy") or {}).get("recent_since") or "未指定"
        rec_s = _recommended_since(profile)
        upg_cnt = len(fetch.preprint_upgrade_matches(pool, seen))
        recipes = profile.get("search_recipes") or {}
        lines.append(f"研究线：{profile['line_name']}｜时间窗起点 {window}" + (f"（建议抓数重叠起点 --since {rec_s}）" if rec_s else "") + f"｜种子标识 {len(seeds)}｜已推送 {len(seen)}（👍 {up_cnt} / 👎 {dn_cnt}）")
        lines.append(f"候选池：总计 {len(pool)}｜未推活跃 {len(active)}｜Jev 合格 {len(elig)}（当前画像已缓存 {len(cached_ids)}，待新评 {len(uncached_elig)}，全量新请求预估 ~{est_tok} input tokens）｜待补摘要/语种 {need_enrich}"
                     + ("（建议先运行 fetch.py enrich）" if need_enrich else "") + (f"｜已读预印转正 {upg_cnt}" if upg_cnt else ""))
        if recipes.get("queries") or recipes.get("author_ids"):
            lines.append(f"检索配方：queries {len(recipes.get('queries') or [])} 条｜关注作者 {len(recipes.get('author_ids') or [])} 位")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "doctor"):
        st = sub.add_parser(name)
        st.add_argument("--pool")
        st.add_argument("--profile")
        st.add_argument("--root", help="扫描目录下多条研究线并一屏汇总")
        st.add_argument("--env-file")
    for name in ("prerank", "screen", "validate", "render", "deliver", "register"):
        command = sub.add_parser(name)
        command.add_argument("--pool", required=True)
        command.add_argument("--profile", required=True)
        if name in {"validate", "render", "deliver"}: command.add_argument("--selection", required=True)
        if name in {"render", "deliver", "prerank", "screen"}: command.add_argument("--out", required=True)
        if name in {"validate", "render", "deliver"}: command.add_argument("--screening", required=True)
        if name == "screen":
            command.add_argument("--mode", choices=("jev", "basic"), default="jev")
            command.add_argument("--reason")
            command.add_argument("--limit", type=int, default=300)
            command.add_argument("--concurrency", type=int, default=jev_rank.DEFAULT_CONCURRENCY)
            command.add_argument("--max-input-tokens", type=int)
            command.add_argument("--fresh", action="store_true", help="仅将本次配额用于当前画像下尚无有效缓存的新候选/变更候选，并保留往期有效缓存备选")
            command.add_argument("--plan-only", action="store_true")
            command.add_argument("--env-file")
        if name == "prerank": command.add_argument("--top", type=int, default=40)
        if name == "register": command.add_argument("--receipt", required=True)
        if name in {"render", "deliver"}:
            command.add_argument("--channel-report", action="append", default=[])
            command.add_argument("--channel-skip", action="append", default=[])
        if name == "deliver":
            command.add_argument("--skip-verify", action="store_true")
            command.add_argument("--audit-claims", action="store_true", help="调用 Decision API 轻量审计入选推荐理由是否越出摘要范围")
            command.add_argument("--env-file")
            command.add_argument("--raw-dir")
    args = parser.parse_args(argv)
    try:
        if args.command in {"status", "doctor"}:
            print(status_report(args.pool, args.profile, args.env_file, root_dir=args.root))
        elif args.command == "screen":
            path = screen(args.pool, args.profile, args.out, args.mode, args.reason, args.limit, args.plan_only, args.env_file,
                          concurrency=args.concurrency, max_input_tokens=args.max_input_tokens, fresh=args.fresh)
            print(f"已生成 {path}")
        elif args.command == "prerank":
            if args.top < 1: raise ValueError("--top 须为正整数")
            pool, profile, seeds, seen = context(args.pool, args.profile)
            fetch.write_json({"baseline_version": "lexical-channels-v1", "pool_hash": fingerprint(pool), "profile_hash": fingerprint(profile), "cards": prerank(pool, profile, seeds, seen, args.top)}, args.out)
        elif args.command == "register":
            print(f"已登记 {register(args.receipt, args.pool, args.profile)} 篇（重复运行幂等）")
        elif args.command == "deliver":
            deliver(args.pool, args.profile, args.selection, args.screening, args.out, args.channel_report, args.channel_skip,
                    skip_verify=args.skip_verify, raw_dir=args.raw_dir, audit_claims_flag=args.audit_claims, env_file=args.env_file)
            print(f"已生成 digest.md、references.bib 和 receipt.json：{args.out}")
        elif args.command == "render":
            pool, profile, seeds, seen = context(args.pool, args.profile)
            channels = channel_summary(args.channel_report, args.channel_skip)
            render(read(args.selection), pool, profile, seeds, seen, channels, args.out, read(args.screening))
            print(f"已生成 digest.md、references.bib 和 receipt.json：{args.out}")
        else:
            pool, profile, seeds, seen = context(args.pool, args.profile)
            errors = validate(read(args.selection), pool, profile, seeds, seen, read(args.screening))
            if errors: raise ValueError("；".join(errors))
            print("选题校验通过")
    except (jev_rank.ApiError, fetch.UpstreamError, *fetch.NETWORK_ERRORS) as error:
        print(f"UPSTREAM: {error}", file=sys.stderr)
        return 3
    except jev_rank.ConfigError as error:
        print(f"CONFIG: {error}", file=sys.stderr)
        return 64
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"STATE: {error}", file=sys.stderr)
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
