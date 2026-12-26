#!/usr/bin/env python3
"""Bear Paper Pick's bounded Jev adapter.

The adapter accepts only public bibliographic metadata and English abstracts. It
does not fetch full text, generate a prose recommendation, or mutate the
candidate fact layer. Calls create append-only rank records for shadow/review
workflows; code, not Jev, controls final selection.

Remote state per candidate = REMOTE_CARD_FIELDS of the candidate plus the
profile's positive/negative axes, logical form and language. Channel names,
seed IDs, layer targets, line names and local paths never leave the machine.
Ineligible candidates (no abstract, not marked English, too long) are recorded
under "skipped" and do not stop the run. Answers outside the offered options or
ranges are flagged and never cached. In review mode records are ordered by a
code-computed priority; shadow mode keeps input order.

Usage:
  jev_rank.py smoke [--out-dir DIR] [--env-file FILE] [--timeout SECONDS]
  jev_rank.py rank --profile PROFILE.json --candidates candidates.json
                   [--out DIR] [--limit N] [--env-file FILE] [--timeout SECONDS]

--limit counts candidates actually sent, after ineligible ones are skipped.
Exit codes: 0 ok; 3 TypeSafe failed after retries; 64 configuration error;
65 input file or data validation error. A failed rank still writes the records
it finished as a "failed_partial" run.
"""
import argparse, concurrent.futures, datetime as dt, hashlib, http.client, json, math, os, queue, re, socket, ssl, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from profile_snapshot import read_profile, validate_profile  # noqa: E402

API_BASE = "https://api.typesafe.ai/v1"
DEFAULT_MODEL = "jev-1.13.0"
DEFAULT_MODE = "review"
PROVIDER_SPECS = {
    "typesafe": ("https://api.typesafe.ai/v1", "TYPESAFE_API_KEY", "jev-1.13.0", "jev-"),
    "openrouter": ("https://openrouter.ai/api/alpha/decisions", "OPENROUTER_API_KEY", "liquid/d1.3-ultra", "liquid/d1.3-ultra"),
    "liquid": ("https://api.liquid.ai/decisions/v1/systemone", "LIQUID_API_KEY", "d1-ultra", "d1-ultra"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/decisions", "GEMINI_API_KEY", "gemini-decision-2", "gemini-decision-2"),
}
ALLOWED_SCOPE = "public_metadata_and_english_abstract_only"
LEGACY_QUESTION_SET_VERSION = "paper-radar-jev-v1"
QUESTION_SET_VERSION = "paper-radar-jev-v2"
RANK_RUN_SCHEMA = "paper-radar-jev-rank-run-v3"
MAX_ABSTRACT_CHARS = 24000
# 429 限流、529 过载为官方文档列出的可重试错误；5xx 网关错误同样是瞬时故障。
RETRYABLE_STATUS = {429, 500, 502, 503, 504, 529}
# 只有这些候选字段会离开本机；channel、cites_seed、hard_risk、本地切句映射只留在本地审计记录。
REMOTE_CARD_FIELDS = ("id", "doi", "title", "year", "venue", "abstract", "abstract_language")
REMOTE_CARD_FIELDS_V1 = (*REMOTE_CARD_FIELDS, "abstract_sentences")


from config import ConfigError, read_dotenv, resolve_env_file


class ApiError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message); self.status = status

def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def json_fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

def write_json(value, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".paper-radar-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2); handle.write("\n")
        os.replace(temp_path, path)
    except Exception:
        try: os.unlink(temp_path)
        except FileNotFoundError: pass
        raise

def _model_matches(requested, reported):
    req, rep = str(requested or "").strip().lower(), str(reported or "").strip().lower()
    if not req or not rep: return False
    if rep == req: return True
    return rep.startswith(req) and rep[len(req)] in {"-", "_", ".", ":", "/"}


def _choose_provider(choose):
    explicit = choose("JEV_PROVIDER").strip().lower()
    if explicit:
        if explicit not in PROVIDER_SPECS:
            raise ConfigError("JEV_PROVIDER 仅支持 typesafe、openrouter、liquid 或 gemini")
        return explicit
    for prov, (_, key_env, _, _) in PROVIDER_SPECS.items():
        if choose(key_env).strip():
            return prov
    return "typesafe"


def _validate_provider_model(provider, model):
    low = str(model or "").strip().lower()
    if provider != "typesafe" and low.startswith("jev-"):
        raise ConfigError(
            f"JEV_PROVIDER={provider} 不能搭配裸 TypeSafe 模型 JEV_MODEL={model}；"
            f"请清空配置文件中的 JEV_MODEL（默认使用 {PROVIDER_SPECS[provider][2]}）或显式指定该路由支持的模型"
        )
    if provider == "typesafe" and low.startswith(("liquid/", "gemini-decision-", "d1-")):
        raise ConfigError(f"JEV_PROVIDER=typesafe 与 JEV_MODEL={model} 不匹配；请显式设置对应的 JEV_PROVIDER")


def resolve_provider_defaults(env_file=None, environ=None):
    environ = os.environ if environ is None else environ
    vals = read_dotenv(resolve_env_file(env_file, environ))
    choose = lambda name, default="": environ.get(name) or vals.get(name) or default
    prov = _choose_provider(choose)
    url, key_env, default_model, _ = PROVIDER_SPECS[prov]
    model = choose("JEV_MODEL", default_model).strip() or default_model
    _validate_provider_model(prov, model)
    raw_mc = choose("JEV_MIN_CONFIDENCE").strip()
    return prov, url, key_env, model, (float(raw_mc) if raw_mc else None)


def _adapt_questions(provider, state, questions):
    if provider == "typesafe":
        return {"state": state, "questions": questions}
    qs = {}
    for qid, q in questions.items():
        qcopy = dict(q)
        if qcopy.get("type") == "noul" and isinstance(qcopy.get("instructions"), dict):
            ins = qcopy["instructions"]
            axes = "; ".join(f"{a['id']}: {a['description']}" for a in (ins.get("negative_axes") or []))
            qcopy["instructions"] = f"{ins.get('question', '')} Negative axes: {axes}".strip()
        if provider == "gemini" and qcopy.get("type") == "noul":
            qcopy.pop("criteria", None)
        qs[qid] = qcopy
    if provider == "gemini":
        return {"input": json.dumps(state, ensure_ascii=False), "questions": qs}
    return {"state": state, "questions": qs}


def load_config(env_file=None, environ=None):
    environ = os.environ if environ is None else environ
    env_file = resolve_env_file(env_file, environ)
    file_values = read_dotenv(env_file)
    choose = lambda name, default="": environ.get(name) or file_values.get(name) or default
    provider = _choose_provider(choose)
    api_base, key_env, default_model, expected_prefix = PROVIDER_SPECS[provider]
    key = choose(key_env)
    if not key.strip():
        raise ConfigError(f"未找到 {key_env}（provider={provider}）。请在 {env_file} 中设置，或显式提供环境变量。")
    model, mode, scope = choose("JEV_MODEL", default_model).strip(), choose("JEV_MODE", DEFAULT_MODE).strip(), choose("JEV_EXTERNAL_SEND_SCOPE", ALLOWED_SCOPE).strip()
    if mode not in {"shadow", "review"}: raise ConfigError("JEV_MODE 目前只允许 shadow 或 review；apply 需待独立校准后开放")
    if scope != ALLOWED_SCOPE: raise ConfigError("首发只允许 JEV_EXTERNAL_SEND_SCOPE=public_metadata_and_english_abstract_only")
    if not model: raise ConfigError("JEV_MODEL 不能为空")
    _validate_provider_model(provider, model)
    raw_confidence, min_confidence = choose("JEV_MIN_CONFIDENCE").strip(), None
    if raw_confidence:
        try: min_confidence = float(raw_confidence)
        except ValueError: raise ConfigError("JEV_MIN_CONFIDENCE 必须是 0 到 1 之间的数") from None
        if not 0 <= min_confidence <= 1: raise ConfigError("JEV_MIN_CONFIDENCE 必须是 0 到 1 之间的数")
    return {"api_key": key, "api_key_env": key_env, "provider": provider, "api_base": api_base,
            "expected_prefix": expected_prefix, "model": model, "mode": mode, "scope": scope,
            "min_confidence": min_confidence, "env_file": str(env_file)}


DEFAULT_CONCURRENCY = 4
MAX_CONCURRENCY = 4
DISCONNECT_ERRORS = (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError)


def _retry_delay(attempt, retry_after=None):
    if retry_after is not None:
        try: return max(0.0, min(float(retry_after), 60.0))
        except ValueError: pass
    return float(min(2 ** (attempt - 1), 10))


class JevClient:
    def __init__(self, config, timeout=40, retries=2, opener=None, sleeper=None, concurrency=DEFAULT_CONCURRENCY, conn_factory=None):
        if not isinstance(concurrency, int) or isinstance(concurrency, bool) or not 1 <= concurrency <= MAX_CONCURRENCY:
            raise ConfigError(f"concurrency 须在 1 到 {MAX_CONCURRENCY} 之间")
        self.config, self.timeout, self.retries = config, timeout, retries
        self.provider = config.get("provider", "typesafe")
        self.api_base = config.get("api_base", API_BASE)
        self.opener, self.sleeper, self.concurrency = opener, sleeper or time.sleep, concurrency
        parsed = urllib.parse.urlsplit(self.api_base)
        self._host, self._port, self._base_path = parsed.hostname or "api.typesafe.ai", parsed.port or 443, parsed.path.rstrip("/")
        self._ssl_ctx = ssl.create_default_context()
        self._conn_factory = conn_factory or (lambda h, p, to, ctx: http.client.HTTPSConnection(h, p, timeout=to, context=ctx))
        self._pool = queue.LifoQueue()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._closed, self._active, self._active_limit, self._cooling = False, 0, concurrency, 0

    @property
    def active_concurrency_limit(self):
        with self._lock: return self._active_limit

    def __enter__(self): return self
    def __exit__(self, *exc): self.close()

    @staticmethod
    def _safe_close(conn):
        if conn is not None:
            try: conn.close()
            except Exception: pass

    def close(self):
        with self._lock: self._closed = True
        while True:
            try: self._safe_close(self._pool.get_nowait())
            except queue.Empty: break

    def _checkout(self):
        while True:
            try: conn = self._pool.get_nowait()
            except queue.Empty: return self._conn_factory(self._host, self._port, self.timeout, self._ssl_ctx), False
            if not getattr(conn, "closed", False) and getattr(conn, "sock", True) is not None:
                return conn, True
            self._safe_close(conn)

    def _checkin(self, conn):
        with self._lock: closed = self._closed
        self._safe_close(conn) if closed else self._pool.put(conn)

    def _acquire_slot(self):
        with self._cond:
            while self._active >= self._active_limit or self._cooling > 0:
                self._cond.wait()
            self._active += 1

    def _release_slot(self, *, degrade=False):
        with self._cond:
            self._active -= 1
            if degrade: self._active_limit = 1
            self._cond.notify_all()

    def _release_and_backoff(self, delay, *, degrade=False):
        with self._cond:
            self._active -= 1
            if degrade: self._active_limit = 1
            self._cooling += 1
            self._cond.notify_all()
        try:
            self.sleeper(delay)
        finally:
            with self._cond:
                self._cooling -= 1
                self._cond.notify_all()

    def _send_pooled(self, method, path, data, headers):
        conn, reused = self._checkout()
        try:
            conn.request(method, self._base_path + path, body=data, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
        except DISCONNECT_ERRORS:
            self._safe_close(conn)
            if not reused: raise
            conn, reused = self._conn_factory(self._host, self._port, self.timeout, self._ssl_ctx), False
            try:
                conn.request(method, self._base_path + path, body=data, headers=headers)
                resp = conn.getresponse()
                raw = resp.read()
            except Exception:
                self._safe_close(conn); raise
        except Exception:
            self._safe_close(conn); raise
        if 200 <= resp.status < 300 and not getattr(resp, "will_close", False):
            self._checkin(conn)
        else:
            self._safe_close(conn)
        retry_after = (resp.getheader("Retry-After") if hasattr(resp, "getheader")
                       else (resp.headers.get("Retry-After") if getattr(resp, "headers", None) else None))
        return resp.status, raw, retry_after, reused

    def request(self, method, path, body=None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = ({"x-goog-api-key": self.config["api_key"], "Accept": "application/json"}
                   if self.provider == "gemini" else {"Authorization": f"Bearer {self.config['api_key']}", "Accept": "application/json"})
        if data is not None: headers["Content-Type"] = "application/json"
        req_path = path if self.provider == "typesafe" else ""
        api_label = "TypeSafe API" if self.provider == "typesafe" else f"{self.provider} Decision API"
        attempts, started = 0, time.monotonic()
        while True:
            slot_held = False
            http_failure = None
            try:
                self._acquire_slot()
                slot_held = True
                if self.opener is not None:
                    req = urllib.request.Request(self.api_base + req_path, data=data, headers=headers, method=method)
                    with self.opener(req, timeout=self.timeout) as response:
                        payload = json.load(response)
                    return payload, {"attempts": attempts + 1, "latency_ms": round((time.monotonic() - started) * 1000)}
                status, raw, retry_after, reused = self._send_pooled(method, req_path, data, headers)
                if 200 <= status < 300:
                    try: payload = json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as error:
                        raise ApiError(None, f"{api_label} 的响应无法解析") from error
                    return payload, {"attempts": attempts + 1, "latency_ms": round((time.monotonic() - started) * 1000), "connection_reused": reused}
                http_failure = (status, retry_after)
            except urllib.error.HTTPError as error:
                http_failure = (error.code, error.headers.get("Retry-After") if error.headers else None)
            except (socket.timeout, TimeoutError, urllib.error.URLError, ConnectionError, ssl.SSLError, http.client.HTTPException) as error:
                attempts += 1
                if attempts > self.retries:
                    raise ApiError(None, f"{api_label} 在有限重试后仍无法连接或超时") from error
                slot_held = False
                self._release_and_backoff(_retry_delay(attempts), degrade=False)
                continue
            except (json.JSONDecodeError, OSError) as error:
                raise ApiError(None, f"{api_label} 的响应无法解析") from error
            finally:
                if slot_held and http_failure is None:
                    self._release_slot()
            status, retry_after = http_failure
            attempts += 1
            if status not in RETRYABLE_STATUS or attempts > self.retries:
                if slot_held:
                    self._release_slot(degrade=(status in RETRYABLE_STATUS))
                raise ApiError(status, f"{api_label} 返回 HTTP {status}")
            slot_held = False
            self._release_and_backoff(_retry_delay(attempts, retry_after), degrade=True)

    def list_models(self):
        return self.request("GET", "/models")

    def evaluate(self, state, questions):
        body = {"model": self.config["model"], **_adapt_questions(self.provider, state, questions)}
        payload, meta = self.request("POST", "/systemone", body)
        if isinstance(payload, dict) and self.provider == "gemini" and not payload.get("model"):
            payload = {**payload, "model": self.config["model"]}
            meta["model_echoed"] = False
        elif isinstance(payload, dict):
            meta["model_echoed"] = isinstance(payload.get("model"), str) and bool(payload.get("model"))
        return payload, meta


def validate_answer_response(response, question_ids):
    if not isinstance(response, dict) or not isinstance(response.get("model"), str):
        raise ValueError("Jev 响应缺少 model")
    answers = response.get("answers")
    usage = response.get("usage")
    if not isinstance(answers, dict) or not isinstance(usage, dict):
        raise ValueError("Jev 响应缺少 answers 或 usage")
    missing = [question_id for question_id in question_ids if question_id not in answers]
    if missing:
        raise ValueError("Jev 响应缺少问题答案：" + ", ".join(missing))
    return response


def smoke_state_and_questions():
    state = {"data_scope": ALLOWED_SCOPE, "candidate": {
        "id": "paper-radar-smoke-abstract", "title": "Synthetic public test record",
        "abstract": "This English test abstract describes a reproducible screening workflow. It contains no user material, full text, or private data.",
    }}
    questions = {"english_abstract_status": {
        "type": "choice",
        "instructions": "Is `candidate.abstract` usable as an English abstract for preliminary semantic triage? Do not infer any scientific fact beyond the provided text.",
        "criteria": {
            "english_usable": "It is clearly English and contains enough text for a bounded abstract-level triage.",
            "not_usable": "It is missing, not English, or too limited for abstract-level triage.",
        },
    }}
    return state, questions


def audit_path(out_dir, prefix):
    timestamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(out_dir) / "runs" / f"{prefix}-{timestamp}-{uuid.uuid4().hex[:8]}.json"


def run_smoke(config, out_dir, client=None):
    own_client = client is None
    client = client or JevClient(config, concurrency=1)
    try:
        state, questions = smoke_state_and_questions()
        models, models_meta = client.list_models() if config.get("provider", "typesafe") == "typesafe" else ({"models": []}, {"skipped": True})
        response, eval_meta = client.evaluate(state, questions)
    finally:
        if own_client and hasattr(client, "close"): client.close()
    validate_answer_response(response, questions.keys())
    problems = answer_problems(response["answers"], questions)
    if problems or not _model_matches(config["model"], response["model"]):
        raise ValueError("smoke 响应不满足固定模型与 typed answer 契约")
    record = {
        "schema_version": "paper-radar-jev-smoke-v1", "run_id": str(uuid.uuid4()), "created_at": utc_now(),
        "configuration": {"model_requested": config["model"], "mode": config["mode"], "external_send_scope": config["scope"],
                          "credential_source": "environment" if os.environ.get("TYPESAFE_API_KEY") else "dotenv"},
        "input_fingerprint": json_fingerprint({"state": state, "questions": questions, "model": config["model"]}),
        "sent_scope": "synthetic_english_abstract_only",
        "models_endpoint": {"status": "ok", "transport": models_meta,
                            "model_names": [item.get("name") for item in models.get("models", []) if isinstance(item, dict) and isinstance(item.get("name"), str)]},
        "result": {"model": response["model"], "answers": response["answers"], "usage": response["usage"], "transport": eval_meta},
    }
    path = audit_path(out_dir, "smoke")
    write_json(record, path)
    return record, path


def split_sentences(abstract):
    chunks = re.split(r"(?<=[.!?])\s+", abstract.strip())
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def eligibility(candidate):
    """返回不发送的原因列表；空列表表示可以发送。"""
    if not isinstance(candidate, dict):
        return ["not_an_object"]
    abstract = str(candidate.get("abstract") or "").strip()
    reasons = []
    if not str(candidate.get("id") or "").strip() or not str(candidate.get("title") or "").strip():
        reasons.append("missing_id_or_title")
    if not abstract:
        reasons.append("no_abstract")
    if str(candidate.get("abstract_language") or "").lower().strip() != "en":
        reasons.append("abstract_language_not_en")
    if len(abstract) > MAX_ABSTRACT_CHARS:
        reasons.append("abstract_too_long")
    if len(split_sentences(abstract)) > 254:
        reasons.append("too_many_sentence_options")
    if abstract and not split_sentences(abstract):
        reasons.append("no_usable_sentence")
    return reasons


def remote_card(card, fields=REMOTE_CARD_FIELDS):
    """只有公开书目字段离开本机。"""
    return {key: card[key] for key in fields if key in card}


def public_candidate_card(candidate):
    if not isinstance(candidate, dict):
        raise ValueError("候选必须为 JSON 对象")
    paper_id = str(candidate.get("id") or "").strip()
    title = str(candidate.get("title") or "").strip()
    abstract = str(candidate.get("abstract") or "").strip()
    abstract_language = str(candidate.get("abstract_language") or "").lower().strip()
    if not paper_id or not title or not abstract:
        raise ValueError("候选必须有 id、title 与英文 abstract")
    if abstract_language != "en":
        raise ValueError(f"候选 {paper_id} 必须显式标记 abstract_language=en，避免将非英文摘要发送给 Jev")
    if len(abstract) > MAX_ABSTRACT_CHARS:
        raise ValueError(f"候选 {paper_id} 的 abstract 超过 {MAX_ABSTRACT_CHARS} 字符上限")
    sentences = split_sentences(abstract)
    if not sentences:
        raise ValueError(f"候选 {paper_id} 的 abstract 无可用句子")
    return {
        "id": paper_id, "doi": str(candidate.get("doi") or "").strip() or None,
        "title": title, "year": candidate.get("year"), "venue": candidate.get("venue"),
        "abstract": abstract, "abstract_language": abstract_language,
        "abstract_sentences": [{"id": f"s{index + 1}", "text": sentence} for index, sentence in enumerate(sentences)],
        "channel": candidate.get("channel"), "cites_seed": candidate.get("cites_seed"),
        "hard_risk": "missing_or_unverified_public_metadata" if not candidate.get("doi") else None,
    }


def questions_for(profile, card):
    axis_criteria = {axis["id"]: axis["description"] for axis in profile["positive_axes"]}
    axis_criteria["none"] = "No positive profile axis is supported by the provided title and abstract."
    sentences = {sentence["id"]: sentence["text"] for sentence in card["abstract_sentences"]}
    sentences["none"] = "No sentence directly supports a bounded recommendation at abstract level."
    negative = profile["negative_axes"] or [{"id": "no_negative_axis", "description": "No negative axes are configured."}]
    return {
        "layer": {
            "type": "choice",
            "instructions": "Classify the candidate's role against `profile` using only the public title and English abstract in `candidate`. Choose insufficient whenever the abstract cannot support the judgment.",
            "criteria": {
                "core": "Directly advances the profile's central research question, object, or method.",
                "adjacent": "Useful neighboring method, evidence, or framing without being a direct match.",
                "cross_domain": "A potentially transferable research structure from another domain; it requires later human review.",
                "canonical": "A foundational or historical work useful for context, not a current direct match.",
                "exclude": "Outside the profile or contradicted by its negative axes.",
                "insufficient": "The title and abstract do not support a bounded layer judgment.",
            },
        },
        "fit": {
            "type": "score",
            "instructions": "Rate direct fit to `profile` using only `candidate`. This is not a paper-quality score.",
            "criteria": ["0: no supported fit or insufficient information", "1: weak or indirect fit",
                         "2: clear useful fit", "3: direct, high-value fit to a defined positive axis"],
        },
        "match_axis": {"type": "choice", "instructions": "Which one positive profile axis is best supported by `candidate`? Choose none when no axis is supported.", "criteria": axis_criteria},
        "negative_conflict": {
            "type": "noul",
            "instructions": {"question": "Does `candidate` materially conflict with any configured negative profile axis?", "negative_axes": negative},
            "criteria": {"true": "A stated negative axis is materially implicated.", "false": "No material negative-axis conflict is supported by the abstract."},
        },
        "evidence_readiness": {
            "type": "choice",
            "instructions": "Is the English abstract sufficient for a limited recommendation rationale? This does not verify methods, results, identities, or factual claims.",
            "criteria": {"abstract_enough": "The abstract supports only a bounded relevance statement.",
                         "needs_full_text": "The candidate may be relevant, but the required rationale needs source text beyond the abstract.",
                         "insufficient": "The abstract does not support a relevance statement."},
        },
        "support_sentence": {"type": "choice", "instructions": "Choose the one sentence option from `candidate.abstract` that best supports the bounded relevance decision. Choose none if no sentence does.", "criteria": sentences},
    }


def questions_for_v1(profile, card):
    questions = questions_for(profile, card)
    questions["support_sentence"] = {**questions["support_sentence"], "instructions": "Choose the one sentence from `candidate.abstract_sentences` that best supports the bounded relevance decision. Choose none if no sentence does."}
    questions["analogy_status"] = {
        "type": "choice",
        "instructions": "Assess only whether `candidate` exposes a potentially transferable research structure. This never authorizes automatic cross-domain recommendation.",
        "criteria": {"direct": "A comparable structure is directly visible in the abstract.", "adapt": "There may be an analogy, but domain adaptation is essential.",
                     "not_analogy": "No comparable structure is supported.", "insufficient": "The abstract cannot support this judgment."},
    }
    questions["transfer_boundary"] = {
        "type": "choice",
        "instructions": "If an analogy exists, which transfer boundary is supported by the abstract? This is a review routing signal, not a factual conclusion.",
        "criteria": {"direct_borrow": "The abstract supports considering a directly analogous approach.", "needs_adaptation": "The abstract supports an analogy but leaves material adaptation work.",
                     "do_not_transfer": "The abstract does not support transfer.", "insufficient": "The abstract cannot support a transfer boundary."},
    }
    return questions


def remote_profile_context(profile):
    """Keep line names, seeds, layer targets and local history out of the remote request."""
    return {"positive_axes": profile["positive_axes"], "negative_axes": profile["negative_axes"],
            "logical_form": profile["logical_form"], "language": profile["language"]}


def finite_number(value, low, high):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and low <= value <= high


def answer_problems(answers, questions):
    """Validate every quantity used by ranking, not just the selected label."""
    # Live API rounds probabilities and scores to two decimals.
    # The bounds below propagate half a last-place unit, not a relevance threshold.
    problems = []
    for question_id, question in questions.items():
        answer = answers.get(question_id)
        if not isinstance(answer, dict):
            problems.append(f"{question_id}:missing")
            continue
        kind = question["type"]
        if answer.get("type") != kind:
            problems.append(f"{question_id}:wrong_type")
        if kind == "choice" and answer.get("choice") not in question["criteria"]:
            problems.append(f"{question_id}:out_of_options")
        if kind == "score" and not finite_number(answer.get("score"), 0, len(question["criteria"]) - 1):
            problems.append(f"{question_id}:score_out_of_range")
        if kind == "noul" and not finite_number(answer.get("noul"), 0, 1):
            problems.append(f"{question_id}:noul_out_of_range")
        if kind in {"choice", "score"}:
            if not finite_number(answer.get("confidence"), 0, 1):
                problems.append(f"{question_id}:invalid_confidence")
            probs = answer.get("probabilities")
            keys = set(question["criteria"]) if kind == "choice" else {str(i) for i in range(len(question["criteria"]))}
            if not isinstance(probs, dict) or set(probs) != keys or not all(finite_number(v, 0, 1) for v in probs.values()) or abs(sum(probs.values()) - 1) > min(0.05, 0.005 * len(keys) + 1e-9):
                problems.append(f"{question_id}:invalid_distribution")
            elif kind == "choice" and answer.get("choice") in probs and probs[answer["choice"]] + 0.010000001 < max(probs.values()):
                problems.append(f"{question_id}:choice_not_maximum")
            elif kind == "score" and finite_number(answer.get("score"), 0, len(keys) - 1) and abs(answer["score"] - sum(int(k) * v for k, v in probs.items())) > 0.005 * (1 + sum(range(len(keys)))) + 1e-9:
                problems.append(f"{question_id}:score_distribution_mismatch")
    return problems


def cache_path(out_dir, fingerprint):
    return Path(out_dir) / "cache" / f"{fingerprint}.json"


def read_cached_response(out_dir, model, state, questions):
    fingerprint = json_fingerprint({"state": state, "questions": questions, "model": model})
    path = cache_path(out_dir, fingerprint)
    if path.exists():
        try:
            response = json.loads(path.read_text(encoding="utf-8"))
            validate_answer_response(response, questions.keys())
            problems = answer_problems(response["answers"], questions)
            if not problems and _model_matches(model, response["model"]):
                return response, {"attempts": 0, "latency_ms": 0, "cache_hit": True}, fingerprint, problems
        except (OSError, ValueError, TypeError):
            pass  # A damaged cache is disposable; input files are not.
    return None, None, fingerprint, None


def cached_or_evaluate(client, out_dir, state, questions, *, quota=None):
    """返回 (response, transport, fingerprint, problems) 或在超出 token 预算时返回 None。"""
    cached, transport, fingerprint, problems = read_cached_response(out_dir, client.config["model"], state, questions)
    if cached is not None:
        return cached, transport, fingerprint, problems
    est = _estimate_input_tokens(state, questions, client.config["model"]) if quota else 0
    if quota and not quota.reserve_tokens(est):
        return None
    try:
        response, transport = client.evaluate(state, questions)
    except BaseException:
        if quota: quota.settle_tokens(est, None)
        raise
    if quota:
        usage = (response.get("usage") if isinstance(response, dict) else None) or {}
        actual_in = usage.get("input_tokens") if usage.get("input_tokens") is not None else usage.get("total_input_tokens")
        quota.settle_tokens(est, actual_in)
    validate_answer_response(response, questions.keys())
    problems = answer_problems(response["answers"], questions)
    if not _model_matches(client.config["model"], response["model"]):
        problems.append("response_model_mismatch")
    if not problems:
        write_json(response, cache_path(out_dir, fingerprint))
    return response, {**transport, "cache_hit": False}, fingerprint, problems


def decision_from(answers, problems, min_confidence=None):
    """由代码决定复核路由与优先级：priority = 可用层概率之和 × fit ÷ 3，答案异常时归零。"""
    flags = list(problems)
    answers = {key: value if isinstance(value, dict) else {} for key, value in answers.items()}
    layer = answers.get("layer") if isinstance(answers.get("layer"), dict) else {}
    if layer.get("choice") in {"cross_domain", "canonical"}: flags.append("layer_requires_independent_evidence")
    if layer.get("choice") in {"exclude", "insufficient"}: flags.append(f"layer={layer.get('choice')}")
    confidence = layer.get("confidence")
    if min_confidence is not None and (not isinstance(confidence, (int, float)) or confidence < min_confidence):
        flags.append("low_confidence")
    conflict = (answers.get("negative_conflict") or {}).get("noul")
    if isinstance(conflict, (int, float)) and conflict >= 0.5: flags.append("negative_axis_conflict")
    if (answers.get("evidence_readiness") or {}).get("choice") != "abstract_enough": flags.append("evidence_not_abstract_level")
    if (answers.get("support_sentence") or {}).get("choice") == "none": flags.append("no_support_sentence")
    probabilities = layer.get("probabilities") if isinstance(layer.get("probabilities"), dict) else {}
    usable = sum(p for k, p in probabilities.items() if k not in {"exclude", "insufficient"} and isinstance(p, (int, float)))
    fit = (answers.get("fit") or {}).get("score")
    fit = fit if isinstance(fit, (int, float)) and not isinstance(fit, bool) else 0
    priority = 0.0 if problems else round(min(1.0, usable / (sum(probabilities.values()) or 1)) * fit / 3, 4)
    return {"route": "human_review", "flags": flags, "priority": priority, "layer_confidence": confidence}

def _rank_run(config, profile, records, skipped, status, error=None):
    run = {"schema_version": RANK_RUN_SCHEMA, "run_id": str(uuid.uuid4()), "created_at": utc_now(), "status": status,
           "configuration": {"model_requested": config["model"], "mode": config["mode"], "external_send_scope": config["scope"],
                             "min_confidence": config.get("min_confidence"), "remote_card_fields": list(REMOTE_CARD_FIELDS)},
           "question_set_version": QUESTION_SET_VERSION, "profile": profile, "records": records, "skipped": skipped,
           "selection_policy": "shadow keeps input order; review orders by code-computed priority; every record needs human review"}
    if error is not None: run["error"] = error
    return run

def preflight(profile, candidates, out_dir, limit=None, seen=None):
    from fetch import identity_keys, load_list, seed_identity
    validate_profile(profile)
    if not isinstance(candidates, list): raise ValueError("candidates.json 必须为 JSON 数组")
    if limit is not None and limit < 1: raise ValueError("limit 必须为正整数")
    ids, dois = seed_identity(out_dir)
    seeds = set().union(*(identity_keys(x) for x in [*profile["seed_ids"], *ids, *dois]))
    seen = load_list(Path(out_dir) / "seen.json", "seen.json") if seen is None else seen
    used = set().union(*(identity_keys(x) for x in seen))
    eligible, skipped, deferred = [], [], []
    for index, candidate in enumerate(candidates):
        reasons = eligibility(candidate)
        keys = identity_keys(candidate) if isinstance(candidate, dict) else set()
        if keys & seeds: reasons.append("seed")
        if keys & used: reasons.append("seen_or_duplicate")
        if isinstance(candidate, dict) and (candidate.get("is_retracted") or candidate.get("metadata_conflict")):
            reasons.append("metadata_requires_review")
        if reasons: skipped.append({"candidate_id": candidate.get("id") if isinstance(candidate, dict) else None, "input_index": index, "reasons": reasons})
        elif limit is not None and len(eligible) >= limit: deferred.append(candidate.get("id"))
        else: eligible.append(candidate); used.update(keys)
    return eligible, skipped, deferred

def run_plan(profile, candidates, out_dir, model=DEFAULT_MODEL, limit=None, seen=None, *, cache_dir=None, max_input_tokens=None):
    items, skipped, _ = preflight(profile, candidates, out_dir, None, seen)
    lookup_dir = cache_dir if cache_dir is not None else out_dir
    requests, cached_ids, budget_deferred, deferred = [], [], [], []
    est_remote_tokens = planned_remote = 0
    for item in items:
        card = public_candidate_card(item)
        state = {"data_scope": ALLOWED_SCOPE, "profile": remote_profile_context(profile), "candidate": remote_card(card)}
        qs = questions_for(profile, card)
        is_cached = read_cached_response(lookup_dir, model, state, qs)[0] is not None
        if is_cached:
            cached_ids.append(card["id"])
            requests.append({"model": model, "state": state, "questions": qs})
        elif limit is not None and planned_remote >= limit:
            deferred.append(card["id"])
        else:
            est = _estimate_input_tokens(state, qs, model)
            if max_input_tokens is not None and est_remote_tokens + est > max_input_tokens:
                budget_deferred.append(card["id"])
            else:
                planned_remote += 1
                est_remote_tokens += est
                requests.append({"model": model, "state": state, "questions": qs})
    plan = {"schema_version": "paper-radar-jev-plan-v1", "network_calls": 0,
            "cached_ids": cached_ids, "planned_remote_calls": planned_remote,
            "estimated_remote_input_tokens": est_remote_tokens, "budget_deferred": budget_deferred,
            "requests": requests, "skipped": skipped, "deferred": deferred}
    if max_input_tokens is not None:
        plan["max_input_tokens"] = max_input_tokens
    path = audit_path(out_dir, "send-plan")
    write_json(plan, path)
    return plan, path

def load_run_jsonl(path):
    """Load streamed rank records; tolerate a truncated final line, reject mid-file corruption."""
    raw_lines, records = [line for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()], []
    for index, line in enumerate(raw_lines):
        is_last = index == len(raw_lines) - 1
        try: item = json.loads(line)
        except json.JSONDecodeError as error:
            if is_last: break
            raise ValueError(f"JSONL 第 {index + 1} 行损坏：{path}") from error
        if not isinstance(item, dict) or not isinstance(item.get("candidate_id"), str):
            if is_last: break
            raise ValueError(f"JSONL 第 {index + 1} 行结构无效：{path}")
        records.append(item)
    return records


class _QuotaGate:
    """Thread-safe atomic request & input-token reservation prior to concurrent submission."""
    def __init__(self, max_requests=None, max_input_tokens=None):
        self._lock = threading.Lock()
        self._rem_req, self._max_tok = max_requests, max_input_tokens
        self.reserved_tokens = self.unknown_tokens = 0

    def reserve_request(self):
        with self._lock:
            if self._rem_req is not None and self._rem_req < 1: return False
            if self._rem_req is not None: self._rem_req -= 1
            return True

    def reserve_tokens(self, est):
        if self._max_tok is None: return True
        with self._lock:
            if self.reserved_tokens + est > self._max_tok: return False
            self.reserved_tokens += est
            return True

    def settle_tokens(self, est, actual):
        if self._max_tok is None: return
        with self._lock:
            if isinstance(actual, int) and not isinstance(actual, bool) and actual >= 0:
                self.reserved_tokens = max(0, self.reserved_tokens - est + actual)
            else:
                self.unknown_tokens += est


def _estimate_input_tokens(state, questions, model):
    return max(1, (len(json.dumps({"state": state, "model": model, "questions": questions}, ensure_ascii=False).encode("utf-8")) + 2) // 3)


def run_rank(config, profile, candidates, out_dir, limit=None, client=None, seen=None, *, max_input_tokens=None):
    if max_input_tokens is not None and (not isinstance(max_input_tokens, int) or isinstance(max_input_tokens, bool) or max_input_tokens < 1):
        raise ValueError("max_input_tokens 必须为正整数")
    all_eligible, skipped, _ = preflight(profile, candidates, out_dir, None, seen)
    quota = _QuotaGate(max_requests=limit, max_input_tokens=max_input_tokens)
    scheduled, deferred = [], []
    for candidate in all_eligible:
        card = public_candidate_card(candidate)
        state = {"data_scope": config["scope"], "profile": remote_profile_context(profile), "candidate": remote_card(card)}
        is_cached = read_cached_response(out_dir, config["model"], state, questions_for(profile, card))[0] is not None
        if is_cached or quota.reserve_request():
            scheduled.append(candidate)
        else:
            deferred.append(candidate["id"])
    own_client = client is None
    client = client or JevClient(config)
    records, order_index, budget_deferred = [], {}, []
    path = audit_path(out_dir, "rank-run")
    jsonl_path = path.with_suffix(".jsonl")
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    run = _rank_run(config, profile, records, skipped, "running")
    run["deferred"] = deferred
    if max_input_tokens is not None: run["configuration"]["max_input_tokens"] = max_input_tokens
    stream_lock, stop_event = threading.Lock(), threading.Event()
    first_failure = [None, None]
    workers = max(1, min(int(getattr(client, "concurrency", 1)), MAX_CONCURRENCY, max(1, len(scheduled))))
    try:
        with jsonl_path.open("a", encoding="utf-8") as stream:
            def evaluate_item(pair):
                idx, candidate = pair
                if stop_event.is_set(): return
                try:
                    card = public_candidate_card(candidate)
                    state = {"data_scope": config["scope"], "profile": remote_profile_context(profile), "candidate": remote_card(card)}
                    outcome = cached_or_evaluate(client, out_dir, state, questions_for(profile, card), quota=quota)
                    if outcome is None:
                        with stream_lock: budget_deferred.append((idx, card["id"]))
                        return
                    response, transport, fingerprint, problems = outcome
                    decision = decision_from(response["answers"], problems, config.get("min_confidence"))
                    entry = {"candidate_id": card["id"], "input_fingerprint": fingerprint, "candidate_card": card,
                             "answers": response["answers"], "problems": problems, "response_model": response["model"],
                             "usage": response["usage"], "transport": transport, "decision": decision}
                    with stream_lock:
                        order_index[id(entry)] = idx
                        records.append(entry)
                        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
                        stream.flush()
                except BaseException as error:
                    stop_event.set()
                    with stream_lock:
                        if first_failure[0] is None: first_failure[:] = [error, candidate["id"]]
                    raise

            if workers == 1:
                for pair in enumerate(scheduled): evaluate_item(pair)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = [executor.submit(evaluate_item, pair) for pair in enumerate(scheduled)]
                    for fut in futures:
                        try: fut.result()
                        except BaseException:
                            if first_failure[0] is None: raise
                if first_failure[0] is not None: raise first_failure[0]
    except BaseException as error:
        records.sort(key=lambda item: order_index.get(id(item), 0))
        if budget_deferred: deferred[:0] = [cid for _, cid in sorted(budget_deferred)]
        if quota.unknown_tokens: run["usage_unknown_reserved_tokens"] = quota.unknown_tokens
        run.update(status="failed_partial", error=type(error).__name__, failed_candidate_id=first_failure[1])
        raise
    else:
        if budget_deferred: deferred[:0] = [cid for _, cid in sorted(budget_deferred)]
        records.sort(key=lambda item: order_index.get(id(item), 0))
        if config["mode"] == "review":
            records.sort(key=lambda item: (-item["decision"]["priority"], item["candidate_id"]))
            for order, item in enumerate(records, 1): item["review_order"] = order
        run["status"] = "complete"
    finally:
        if own_client and hasattr(client, "close"): client.close()
        write_json(run, path)
    return run, path


def audit_claims(client, picks, pool_by_id):
    """Advisory exit probe checking pick rationales strictly against public metadata/abstracts."""
    instr = (
        "Strictly audit DraftClaim against ONLY the provided Title, Venue, Date, Type, and Abstract. "
        "Flag ANY subtle factual, quantitative, qualifier, study-design, epistemic-strength (e.g., 'might be inflated' -> 'proves inflated'), "
        "exact-name, bound ('over 72.36%' -> '72.36%'), or scope error. "
        "Answer high probability (closer to 1.0) if ANY unsupported/altered claim exists; low probability (closer to 0.0) if faithful."
    )
    items, flagged = [], 0
    for pick in picks:
        src = pool_by_id.get(pick.get("id"))
        if not src or not (src.get("abstract") or "").strip():
            items.append({"id": pick.get("id"), "status": "skipped_no_abstract", "p_unsupported": None, "flagged": False})
            continue
        claim = " ".join(str(pick.get(k) or "").strip() for k in ("why", "isomorphism", "canonical_basis") if pick.get(k))
        note = (f"Title: {src.get('title')}\nVenue: {src.get('venue')} | Date: {src.get('publication_date') or src.get('year')} | "
                f"Type: {src.get('type')}\nAbstract: {' '.join(str(src.get('abstract')).split())}\n\nDraftClaim: {claim}")
        resp, _ = client.evaluate({"note": note}, {"unsupported": {"type": "noul", "instructions": instr}})
        p = (resp.get("answers") or {}).get("unsupported", {}).get("noul")
        is_flag = finite_number(p, 0, 1) and float(p) >= 0.5
        flagged += int(is_flag)
        items.append({"id": pick.get("id"), "status": "ok", "model": resp.get("model"),
                      "p_unsupported": round(float(p), 4) if finite_number(p, 0, 1) else None, "flagged": is_flag})
    return {"schema_version": "bear-paper-pick-claim-audit-v1", "model": client.config["model"],
            "flagged_count": flagged, "items": items}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("smoke", "rank", "plan"):
        command = sub.add_parser(name)
        command.add_argument("--env-file", help="默认读取 Skill 根目录的 .env")
        command.add_argument("--timeout", type=int, default=40)
    smoke = sub.choices["smoke"]
    smoke.add_argument("--out-dir", default="bear-paper-pick-data/_jev-smoke", help="只保存公开的脱敏 smoke 审计记录")
    for name in ("rank", "plan"):
        rank = sub.choices[name]
        rank.add_argument("--profile", required=True)
        rank.add_argument("--candidates", required=True)
        rank.add_argument("--out", required=True)
        rank.add_argument("--limit", type=int)
    sub.choices["rank"].add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    sub.choices["rank"].add_argument("--max-input-tokens", type=int)
    args = parser.parse_args(argv)
    try:
        if args.timeout < 1 or (getattr(args, "limit", None) is not None and args.limit < 1):
            raise ConfigError("--timeout 和 --limit 须为正整数")
        if getattr(args, "max_input_tokens", None) is not None and args.max_input_tokens < 1:
            raise ConfigError("--max-input-tokens 须为正整数")
        if args.command == "plan":
            from fetch import load_list
            profile = read_profile(args.profile)
            candidates = load_list(args.candidates, "candidates.json")
            seen = load_list(Path(args.candidates).parent / "seen.json", "seen.json")
            _, path = run_plan(profile, candidates, args.out, limit=args.limit, seen=seen)
            print(f"仅本地生成外发预览，未调用 API：{path}")
            return 0
        config = load_config(args.env_file)
        if args.command == "smoke":
            with JevClient(config, timeout=args.timeout, concurrency=1) as client:
                record, path = run_smoke(config, args.out_dir, client)
            answer = record["result"]["answers"]["english_abstract_status"].get("choice")
            print(f"Jev 连通成功｜请求模型 {config['model']}｜响应模型 {record['result']['model']}｜英文摘要判断 {answer}｜审计记录 {path}")
        else:
            profile = read_profile(args.profile)
            with open(args.candidates, encoding="utf-8") as handle:
                candidates = json.load(handle)
            from fetch import load_list
            seen = load_list(Path(args.candidates).parent / "seen.json", "seen.json")
            with JevClient(config, timeout=args.timeout, concurrency=args.concurrency) as client:
                run, path = run_rank(config, profile, candidates, args.out, args.limit, client, seen=seen,
                                     max_input_tokens=args.max_input_tokens)
            flagged = sum(1 for item in run["records"] if item["decision"]["flags"])
            print(f"Jev {config['mode']} 运行完成｜已评估 {len(run['records'])}｜带标记 {flagged}｜跳过 {len(run['skipped'])}｜审计记录 {path}")
    except ConfigError as error:  # 配置或用法问题
        print(f"USAGE: {error}", file=sys.stderr)
        return 64
    except ApiError as error:  # 上游在重试后仍失败
        print(f"UPSTREAM: {error}", file=sys.stderr)
        return 3
    except (OSError, ValueError) as error:  # 输入文件缺失或数据校验失败（含 JSON 解析错误）
        print(f"STATE: {error}", file=sys.stderr)
        return 65
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
