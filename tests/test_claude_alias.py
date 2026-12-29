# -*- coding: utf-8 -*-
"""Claude Desktop custom-3p (providerId=gateway) 内置别名视图回归测试。

全部离线运行：
  - HTTP 服务仅绑定 127.0.0.1 随机临时端口（不连接 8791 常驻网关）；
  - fetch_models / open_upstream / 池可用性全部 mock，绝不请求上游；
  - settings.json 写入 tempfile.TemporaryDirectory()；
  - 若任何代码路径尝试读取 intl 模型目录，立即记入 intl_fetches 并断言为空。
"""
import copy
import http.client
import json
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest import mock

import trae_claude_alias as A
import trae_proxy as P
import trae_settings as S


class _FakeV5Stream:
    """与 tests/test_issue_v115.py 相同的 v5 SSE 信封迭代器。"""

    def __init__(self, events):
        raw = b""
        for ev, obj in events:
            raw += ("event: " + ev + "\ndata: "
                    + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")
        self._lines = raw.splitlines(keepends=True)
        self.closed = False

    def __iter__(self):
        return iter(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def close(self):
        self.closed = True


# ---------------------------------------------------------------------------
# Claude Desktop (index.chunk-f21yum0m.js) 纯函数逐行移植，用于离线验证
# /v1/models 响应经过客户端真实发现管道后的最终选择器与默认档位环境变量。
# ---------------------------------------------------------------------------
_BD = ["sonnet", "opus", "haiku", "fable", "mythos"]  # Qv / Bd
_CLIENT_E2 = re.compile(
    r"ark-code|astron|command-r|deepseek|doubao|gemini|gemma|glm|gpt|grok|hermes|"
    r"hy3|kimi|lfm|\bling\b|llama|longcat|mimo|minimax|mistral|mixtral|moonshot|"
    r"nemotron|openai|phi-|qianfan|qwen|tc-code|\bunic\b|yi-|stepfun|step-3|seed-|"
    r"bytedance|hunyuan|granite|amazon\.nova|nova-|devstral|ministral|ernie|codex|"
    r"arcee|trinity|abab|phi\d|\bk2\.|\bm2\.|jamba|arctic|solar|mercury|zamba|"
    r"kat-coder|\bds-|\bdpsk")
_CLIENT_ZY = re.compile(r"^(" + "|".join(_BD) + r")(-[\d.]+)?$")
_CLIENT_KEYWORDS = ["claude"] + _BD + ["anthropic"]


def _cc(value, limit):
    if not isinstance(value, str):
        return None
    v = value.strip()
    return v[:limit] if v else None


def _qli_tier(value):
    if not isinstance(value, str):
        return None
    t = value.lower()
    return t if t in _BD else None


def _wp_gateway_ok(model_id):
    """wp("gateway", id).ok：u2("gateway", t) -> l2(t) -> r2(t)。"""
    t = str(model_id or "").lower()
    if _CLIENT_E2.search(t):
        return False
    return bool(_CLIENT_ZY.match(t)) or any(w in t for w in _CLIENT_KEYWORDS)


def _strip_1m(eid):
    return re.sub(r"\[1m\]$", "", eid, flags=re.I)


def _client_xui_parse(body):
    """xui 的 o.data.flatMap(...)（注意 eui 输出 camelCase anthropicFamilyTier）。"""
    out = []
    for e in (body.get("data") or []):
        if not e or not isinstance(e.get("id"), str):
            continue
        t_id = e["id"]
        label = _cc(t_id, 255)
        sup = e.get("supports_1m")
        if isinstance(sup, bool):
            sup_flag = sup
        elif isinstance(e.get("max_input_tokens"), (int, float)):
            sup_flag = e["max_input_tokens"] >= 1000000
        else:
            sup_flag = None
        n = _qli_tier(e.get("anthropic_family_tier"))
        desc = _cc(e.get("description"), 100)
        item = {"id": t_id}
        if desc:
            item["description"] = desc
        if n:
            item["anthropicFamilyTier"] = n
        if sup_flag is not None and _strip_1m(t_id) == t_id:
            item["supports1m"] = sup_flag
        item["name"] = _cc(e.get("display_name"), 255) or label
        if n and e.get("is_family_default") is True:
            item["isFamilyDefault"] = True
        out.append(item)
    return out


def _client_qli(l):
    """qli(e)（此处只可能出现或合并 [1m] 变体，默认响应无 [1m] 行时恒等）。"""
    t = {}
    for n in l:
        base = _strip_1m(n["id"])
        if base == n["id"] and base not in t:
            t[base] = n

    def kli(e):
        return e.get("anthropicFamilyTier") is None and not e.get("isFamilyDefault")

    def pair(e):
        base = _strip_1m(e["id"])
        other = None if base == e["id"] else t.get(base)
        if other and kli(other) and kli(e):
            return other
        return None

    paired_set = {id(pair(e)) for e in l if pair(e) is not None}
    seen = set()
    out = []
    for e in l:
        tgt = pair(e) if pair(e) is not None else (e if id(e) in paired_set else None)
        if tgt is None:
            out.append(e)
        else:
            if id(tgt) in seen:
                continue
            seen.add(id(tgt))
            merged = dict(tgt)
            merged["supports1m"] = True
            out.append(merged)
    return out


def _client_jli(qli_in):
    """Jli(e)（Gli 分组键为 `${name}\\n${Wli}`，HAt = r2）。"""
    n = []
    seen = set()
    for e in qli_in:
        if e["id"] not in seen:
            seen.add(e["id"])
            n.append(e)

    def wli(e):
        if e.get("anthropicFamilyTier"):
            return e["anthropicFamilyTier"]
        last = e["id"].lower().split("/")[-1]
        m = re.search("(" + "|".join(_BD) + ")", last)
        return m.group(0) if m else ""

    def gli(e):
        if _wp_gateway_ok(e["id"]) and not e["id"].endswith("[1m]"):
            return "%s\n%s" % (e["name"], wli(e))
        return None

    r_map = {}
    for e in n:
        g = gli(e)
        if g is not None:
            r_map.setdefault(g, []).append(e)

    primary = {}
    a, o = [], []
    for e in n:
        g = gli(e)
        group = r_map.get(g)
        if g is None or not group or len(group) == 1:
            a.append(e)
            continue
        if g not in primary:
            fam = [x for x in group if x.get("isFamilyDefault")]
            chosen = fam[0] if fam else group[0]
            primary[g] = chosen
            a.append(chosen)
        chosen = primary[g]
        if e is not chosen:
            c = dict(e)
            c["variantOf"] = chosen["id"]
            o.append(c)
    return a + o


def _client_discover_pipeline(body):
    """bui 过滤 + Jli(qli(l)) -> _cs 过滤 -> 选择器列表 + shortnameIdentityOverrides()。"""
    l = _client_xui_parse(body)
    l = [e for e in l if _wp_gateway_ok(e["id"]) or e.get("anthropicFamilyTier")]
    discovered = _client_jli(_client_qli(l))
    picker = [dict(m, restricted=False) for m in discovered
              if _wp_gateway_ok(m["id"])]
    picker_id_set = {m["id"] for m in picker}

    env = {}
    flagged = set()
    for r in discovered:
        tier = r.get("anthropicFamilyTier")
        if not tier or r["id"] not in picker_id_set:
            continue
        key = "ANTHROPIC_DEFAULT_%s_MODEL" % tier.upper()
        if key not in env or (r.get("isFamilyDefault") and key not in flagged):
            env[key] = r["id"]
            if r.get("isFamilyDefault"):
                flagged.add(key)
    return picker, env


def _client_nz(models):
    """Nz(models)（probeInference/probeWire 默认选模：haiku -> sonnet -> opus 取最短）。"""
    if models:
        for tier in ("haiku", "sonnet", "opus"):
            hits = [m for m in models if tier in m["name"].lower()]
            if not hits:
                continue
            non_ft = [m for m in hits
                      if not re.search(r"ft_snap|fine.?tun|:ft-", m["name"], re.I)]
            pool = non_ft or hits
            return min(pool, key=lambda m: len(m["name"]))["name"]
    return None


class AliasUnitTests(unittest.TestCase):
    def test_alias_namespace_and_client_whitelist(self):
        self.assertEqual(A._BLACKLIST_RE.pattern, _CLIENT_E2.pattern)
        for ok in ("sonnet-cn01", "haiku-cn01", "opus-cn01", "sonnet-a1b2"):
            self.assertTrue(A.valid_alias(ok), ok)
            self.assertTrue(A.client_model_allowed(ok), ok)
            self.assertTrue(A.needs_local_reject(ok), ok)
        # claude* 本身能过 r2，但属于 INTL_EXCLUSIVE_PREFIXES，禁止作别名并本地拦截
        self.assertTrue(A.client_model_allowed("claude-sonnet-4-5"))
        self.assertFalse(A.valid_alias("claude-sonnet-4-5"))
        self.assertTrue(A.needs_local_reject("claude-sonnet-4-5"))
        for bad in ("deepseek-cn01", "glm-cn01", "my-model", "sonnet-",
                    "sonnet-UPPER", " sonnet-a", "sonnet/a", "sonnet-kimi01", ""):
            self.assertFalse(A.valid_alias(bad), bad)

    def test_canonical_cn_target_rejects_intl_and_non_cn_span(self):
        cn_keys = [m for m, _ in P.fetch_models(realm="cn")]
        excl = P.exclusive_realm
        self.assertEqual(
            A.canonical_cn_target("DeepSeek-V4-Flash-Official", cn_keys, excl),
            "DeepSeek-V4-Flash-Official")
        for bad in ("claude-sonnet-4-5", "aws_claude_4.6_sonnet", "gpt-5.5",
                    "nonexistent-model-xyz", "", "foo/bar", "auto"):
            self.assertIsNone(
                A.canonical_cn_target(bad, cn_keys, excl), bad)

    def test_default_aliases_deterministic_and_lookup_variants(self):
        cn_keys = ["glm-5.2", "DeepSeek-V4-Flash-Official"]
        m1 = A.default_aliases(cn_keys)
        m2 = A.default_aliases(list(reversed(cn_keys)))
        self.assertEqual(m1, m2)
        for k in ("sonnet-cn01", "haiku-cn01", "opus-cn01"):
            self.assertIn(k, m1)
        self.assertEqual(A.lookup_alias("SONNET-CN01[1m]", m1), m1["sonnet-cn01"])
        self.assertIsNone(A.lookup_alias("sonnet-cn99", m1))


class ClaudeAliasGatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

        snap_rows = P.fetch_models(realm="cn")
        self.all_rows = [(k, copy.deepcopy(m)) for k, m in snap_rows]
        self.cn_keys = [k for k, _ in self.all_rows]
        self.rows = copy.deepcopy(self.all_rows)
        self.intl_fetches = []
        self.upstream_calls = []
        self.fake_key_entry = None
        self.pool_ready = 0  # 默认池无就绪账号：验证发现列表不依赖瞬时池可用性

        orig_cache = {"at": P._CLAUDE_CN_ROWS_CACHE["at"],
                      "rows": P._CLAUDE_CN_ROWS_CACHE["rows"]}
        P._CLAUDE_CN_ROWS_CACHE["at"] = 0.0
        P._CLAUDE_CN_ROWS_CACHE["rows"] = []
        self.addCleanup(self._restore_cache, orig_cache)

        def fake_fetch_models(realm=None, **kw):
            r = realm or "cn"
            if r != "cn":
                self.intl_fetches.append(r)
                return []
            return [(k, dict(m)) for k, m in self.rows]

        self.account = SimpleNamespace(
            uid="acct-test", token="tok", realm="cn", extra={}, enabled=True,
            note_error=mock.Mock(), note_success=mock.Mock())
        pool = SimpleNamespace(
            count_ready=lambda *a, **k: self.pool_ready,
            affinity=SimpleNamespace(unbind=mock.Mock()))

        def fake_open_upstream(chat_req, **kwargs):
            self.upstream_calls.append({
                "model": chat_req.get("model"),
                "target_realm": kwargs.get("target_realm"),
                "solo_model": kwargs.get("solo_model"),
                "stream": bool(chat_req.get("stream")),
            })
            events = [
                ("output_text_delta", {"delta": "hello "}),
                ("output_text_delta", {"delta": "from cn"}),
                ("request_completion", {"finish_reason": "stop"}),
            ]
            return _FakeV5Stream(events), self.account, b""

        class Quiet(P.Handler):
            def log_message(self, *args, **kwargs):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        self.thread = threading.Thread(
            target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)

        patches = [
            mock.patch.object(P, "ACCOUNTS_DIR", self.dir),
            mock.patch.object(P, "fetch_models", side_effect=fake_fetch_models),
            mock.patch.object(P, "POOL", pool),
            mock.patch.object(P, "API_KEY", None),
            mock.patch.object(P, "auth_required", return_value=False),
            mock.patch.object(P, "identify_key",
                              side_effect=lambda k: self.fake_key_entry),
            mock.patch.object(P, "PANEL", SimpleNamespace(
                valid=lambda token: token == "panel-ok")),
            mock.patch.object(P, "open_upstream", side_effect=fake_open_upstream),
            mock.patch.object(P, "record_usage", mock.Mock()),
            mock.patch.object(P, "record_error", mock.Mock()),
            mock.patch.object(P.Handler, "_prepare_degrade", return_value=None),
            mock.patch.object(P, "structured_tool_history_enabled",
                              return_value=True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def _restore_cache(self, orig):
        P._CLAUDE_CN_ROWS_CACHE["at"] = orig["at"]
        P._CLAUDE_CN_ROWS_CACHE["rows"] = orig["rows"]

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def req(self, method, path, body=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=10)
        try:
            conn.request(method, path, data, hdrs)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8")
            return resp.status, dict(resp.getheaders()), raw
        finally:
            conn.close()

    def discover(self, extra_headers=None, path="/v1/models?limit=1000"):
        hdrs = {"anthropic-version": "2023-06-01", "Authorization": "Bearer sk-test"}
        hdrs.update(extra_headers or {})
        st, _, raw = self.req("GET", path, headers=hdrs)
        self.assertEqual(st, 200, raw)
        return json.loads(raw)

    def mapping(self):
        return P.claude_alias_mapping()

    # ---------------- 发现视图 ----------------

    def test_discovery_lists_only_valid_aliases_even_when_pool_cold(self):
        body = self.discover()
        self.assertTrue(body["claude_alias_view"])
        self.assertEqual(body["realm"], "cn")
        self.assertFalse(body["has_more"])
        entries = body["data"]
        self.assertGreater(len(entries), 10)
        ids = [e["id"] for e in entries]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("DeepSeek-V4-Flash-Official", ids)

        mapping = self.mapping()
        families = {}
        defaults = {}
        for e in entries:
            aid = e["id"]
            self.assertIn(aid, mapping)
            self.assertTrue(A.valid_alias(aid), aid)
            self.assertTrue(A.client_model_allowed(aid), aid)
            self.assertFalse(aid.startswith("claude"), aid)
            self.assertEqual(e["available"], True)
            self.assertEqual(e["pool_available"], False)
            tier = e["anthropic_family_tier"]
            self.assertIn(tier, ("sonnet", "haiku", "opus"))
            families[tier] = families.get(tier, 0) + 1
            if e.get("is_family_default"):
                defaults[tier] = defaults.get(tier, 0) + 1
        self.assertEqual(set(families), {"sonnet", "haiku", "opus"})
        self.assertEqual(defaults, {"sonnet": 1, "haiku": 1, "opus": 1})

    def test_discovery_matches_claude_desktop_pipeline_and_tier_env(self):
        body = self.discover()
        self.assertFalse(any(e["id"].endswith("[1m]") for e in body["data"]))
        picker, env = _client_discover_pipeline(body)
        self.assertEqual(len(picker), len(body["data"]))
        self.assertTrue(all("variantOf" not in m for m in picker))
        mapping = self.mapping()
        for k in ("ANTHROPIC_DEFAULT_SONNET_MODEL",
                  "ANTHROPIC_DEFAULT_HAIKU_MODEL",
                  "ANTHROPIC_DEFAULT_OPUS_MODEL"):
            self.assertIn(k, env)
        for k, v in env.items():
            self.assertIn(v, mapping, "%s=%s" % (k, v))
        probe_model = _client_nz([{"name": m["id"]} for m in picker])
        self.assertIn(probe_model, mapping)
        self.assertTrue(probe_model.startswith("haiku-"))

    def test_discovery_without_anthropic_header_keeps_normal_models(self):
        st, _, raw = self.req("GET", "/v1/models?limit=1000")
        self.assertEqual(st, 200, raw)
        plain = json.loads(raw)
        self.assertNotIn("claude_alias_view", plain)
        plain_ids = {m["id"] for m in plain["data"]}
        self.assertNotIn("sonnet-cn01", plain_ids)

        for q in ("?view=claude", "?claude_alias=1"):
            st, _, raw = self.req("GET", "/v1/models" + q)
            self.assertEqual(st, 200, raw)
            self.assertTrue(json.loads(raw).get("claude_alias_view"))

    def test_discovery_filters_disabled_catalog_only_banned_and_whitelist(self):
        mapping = self.mapping()
        targets = list(dict.fromkeys(mapping.values()))
        disabled_key, catalog_key, banned_key, keep_target, drop_target = targets[:5]
        for k, meta in self.rows:
            if k == disabled_key:
                meta["enabled"] = False
            if k == catalog_key:
                meta["catalog_only"] = True
        P._CLAUDE_CN_ROWS_CACHE["at"] = 0.0

        S.set_banned_models(self.dir, banned_key)
        body = self.discover()
        ids = {e["id"] for e in body["data"]}
        for alias, real_key in mapping.items():
            if real_key in (disabled_key, catalog_key, banned_key):
                self.assertNotIn(alias, ids, alias)

        S.set_banned_models(self.dir, "")
        S.set_claude_aliases(
            self.dir, {"sonnet-keepme": keep_target, "sonnet-dropme": drop_target})
        self.fake_key_entry = {"id": "k1", "models": ["sonnet-keepme"]}
        ids = {e["id"] for e in self.discover()["data"]}
        self.assertIn("sonnet-keepme", ids)
        self.assertNotIn("sonnet-dropme", ids)
        self.assertEqual(self.intl_fetches, [])

    # ---------------- /v1/messages 别名改写与安全边界 ----------------

    def _post_messages(self, model, stream=False, path="/v1/messages", headers=None):
        hdrs = {"anthropic-version": "2023-06-01"}
        hdrs.update(headers or {})
        payload = {
            "model": model, "max_tokens": 32, "stream": stream,
            "messages": [{"role": "user", "content": "hi"}],
        }
        return self.req("POST", path, body=payload, headers=hdrs)

    def test_messages_alias_rewrite_non_stream_and_stream(self):
        target = self.mapping()["sonnet-cn01"]
        for name in ("sonnet-cn01", "SONNET-CN01", "sonnet-cn01[1m]"):
            self.upstream_calls[:] = []
            st, rh, raw = self._post_messages(name, stream=False)
            self.assertEqual(st, 200, raw)
            obj = json.loads(raw)
            text = "".join(b.get("text", "") for b in obj.get("content", [])
                           if isinstance(b, dict))
            self.assertIn("hello", text)
            self.assertEqual(len(self.upstream_calls), 1, self.upstream_calls)
            call = self.upstream_calls[0]
            self.assertEqual(call["model"], target)
            self.assertEqual(call["target_realm"], "cn")
            self.assertEqual(
                rh.get("X-Trae-Realm") or rh.get("x-trae-realm"), "cn")

        self.upstream_calls[:] = []
        st, _, raw = self._post_messages("haiku-cn01", stream=True)
        self.assertEqual(st, 200, raw)
        self.assertIn("text_delta", raw)
        self.assertIn("hello", raw)
        self.assertEqual(self.upstream_calls[0]["model"],
                         self.mapping()["haiku-cn01"])
        self.assertEqual(self.upstream_calls[0]["target_realm"], "cn")
        self.assertEqual(self.intl_fetches, [])

    def test_messages_claude_and_unknown_alias_rejected_without_upstream(self):
        for bad in ("claude-sonnet-4-5", "claude-opus-4-1", "claude-haiku-4-5",
                    "CLAUDE-3-5-SONNET", "claude-sonnet-4-5[1m]",
                    "sonnet-does-not-exist", "opus-missing", "haiku-zzzz99"):
            for stream in (False, True):
                self.upstream_calls[:] = []
                st, _, raw = self._post_messages(bad, stream=stream)
                self.assertEqual(st, 400, "%s -> %s %s" % (bad, st, raw))
                self.assertEqual(self.upstream_calls, [], bad)
        self.assertEqual(self.intl_fetches, [])

    def test_messages_direct_cn_model_untouched(self):
        self.assertIn("glm-5.2", self.cn_keys)
        self.upstream_calls[:] = []
        orig_precheck = P.Handler._model_precheck
        precheck_calls = []

        def spy_precheck(handler_self, *args, **kwargs):
            precheck_calls.append((args, kwargs))
            return orig_precheck(handler_self, *args, **kwargs)

        with mock.patch.object(P.Handler, "_model_precheck", spy_precheck):
            st, _, raw = self._post_messages("glm-5.2", stream=False)
        self.assertEqual(st, 200, raw)
        self.assertEqual(self.upstream_calls[0]["model"], "glm-5.2")
        self.assertEqual(self.upstream_calls[0]["target_realm"], "cn")
        # 非别名请求保持 _model_precheck(model, realm) 原始位置参数签名，
        # 兼容测试/插件子类覆写旧签名 _model_precheck(self, model, realm)。
        self.assertTrue(precheck_calls)
        for args, kwargs in precheck_calls:
            self.assertEqual(kwargs, {}, kwargs)
            self.assertEqual(len(args), 2, args)

    def test_messages_alias_blocked_on_intl_bound_key_or_query(self):
        self.upstream_calls[:] = []
        st, _, raw = self._post_messages(
            "sonnet-cn01", path="/v1/messages?realm=intl")
        self.assertEqual(st, 400, raw)
        self.assertEqual(self.upstream_calls, [])

        self.fake_key_entry = {"id": "k-intl", "realm": "intl"}
        self.upstream_calls[:] = []
        st, _, raw = self._post_messages(
            "sonnet-cn01", headers={"Authorization": "Bearer sk-intl"})
        self.assertEqual(st, 400, raw)
        self.assertEqual(self.upstream_calls, [])

    def test_messages_alias_respects_key_whitelist(self):
        mapping = self.mapping()
        alias = "sonnet-cn02"
        target = mapping[alias]
        # Key 白名单填「真实 cn 模型名」或「别名」任一命中即可放行
        for patterns in ([target], [alias]):
            self.fake_key_entry = {"id": "k1", "models": patterns}
            self.upstream_calls[:] = []
            st, _, raw = self._post_messages(
                alias, headers={"Authorization": "Bearer x"})
            self.assertEqual(st, 200, "%r -> %s %s" % (patterns, st, raw))
            self.assertEqual(self.upstream_calls[0]["model"], target)

        # 白名单两者都不含 -> 400 且不打上游
        self.fake_key_entry = {"id": "k1", "models": ["nonexistent-allowed-only"]}
        self.upstream_calls[:] = []
        st, _, raw = self._post_messages(
            alias, headers={"Authorization": "Bearer x"})
        self.assertEqual(st, 400, raw)
        self.assertEqual(self.upstream_calls, [])

    # ---------------- 面板设置热生效 ----------------

    def _save_settings(self, payload):
        return self.req("POST", "/settings/save", body=payload,
                        headers={"X-Panel-Token": "panel-ok"})

    def test_custom_mapping_save_and_hot_apply_without_restart(self):
        custom = {"sonnet-custom": "glm-5.2", "haiku-fast": "DeepSeek-V4-Flash"}
        st, _, raw = self._save_settings({"claude_aliases": custom})
        self.assertEqual(st, 200, raw)
        reply = json.loads(raw)
        self.assertTrue(reply["claude_aliases_custom"])
        self.assertEqual(reply["claude_aliases"]["sonnet-custom"], "glm-5.2")
        self.assertEqual(
            reply["claude_aliases"]["haiku-fast"], "DeepSeek-V4-Flash-Official")
        self.assertIn("claude_aliases", S.load(self.dir))

        body = self.discover()
        ids = {e["id"] for e in body["data"]}
        self.assertEqual(ids, {"sonnet-custom", "haiku-fast"})
        sonnet_row = next(e for e in body["data"] if e["id"] == "sonnet-custom")
        self.assertTrue(sonnet_row["is_family_default"])

        self.upstream_calls[:] = []
        st, _, raw = self._post_messages("sonnet-custom")
        self.assertEqual(st, 200, raw)
        self.assertEqual(self.upstream_calls[0]["model"], "glm-5.2")

        st, _, _ = self._post_messages("sonnet-cn01")
        self.assertEqual(st, 400)

        # 显式 {} = 不暴露别名；传 null 恢复默认
        st, _, raw = self._save_settings({"claude_aliases": {}})
        self.assertEqual(st, 200, raw)
        self.assertEqual(self.discover()["data"], [])

        st, _, raw = self._save_settings({"claude_aliases": None})
        self.assertEqual(st, 200, raw)
        self.assertFalse(json.loads(raw)["claude_aliases_custom"])
        self.assertNotIn("claude_aliases", S.load(self.dir))
        self.assertIn("sonnet-cn01",
                      {e["id"] for e in self.discover()["data"]})
        self.assertEqual(self.intl_fetches, [])

    def test_invalid_custom_mapping_rejected_atomically(self):
        bad_payloads = [
            {"claude_aliases": ["sonnet-a"]},
            {"claude_aliases": 123},
            {"claude_aliases": {"deepseek-x": "glm-5.2"}},
            {"claude_aliases": {"claude-foo": "glm-5.2"}},
            {"claude_aliases": {"my-model": "glm-5.2"}},
            {"claude_aliases": {"sonnet-ok": "glm-5.2", "sonnet-bad": "gpt-5.5"}},
            {"claude_aliases": {"sonnet-bad": "claude-sonnet-4-5"}},
            {"claude_aliases": {"sonnet-bad": "aws_claude_4.6_sonnet"}},
            {"claude_aliases": {"sonnet-bad": "auto"}},
        ]
        for p in bad_payloads:
            full = dict(p)
            full["banned_models"] = "should-not-be-written"
            st, _, _ = self._save_settings(full)
            self.assertEqual(st, 400, "%r -> %s" % (p, st))
            saved = S.load(self.dir)
            self.assertIsNone(saved.get("banned_models"))
            self.assertNotIn("claude_aliases", saved)
            self.assertIn("sonnet-cn01", self.mapping())

        st, _, raw = self._save_settings({"claude_aliases": "default"})
        self.assertEqual(st, 200, raw)


if __name__ == "__main__":
    unittest.main()
