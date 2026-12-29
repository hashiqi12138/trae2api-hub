# -*- coding: utf-8 -*-
"""Claude Desktop 第三方网关（custom-3p, providerId=gateway）兼容别名视图。

背景（源码与离线证据）：
  Claude Desktop 对 gateway 发现的模型 id 跑白名单 r2：
      e2.test(t) ? false : (Zy.test(t) || $y.some(w => t.includes(w)))
  竞品黑名单 e2 覆盖 deepseek / glm / kimi / qwen / minimax / doubao / seed- 等，
  而网关 cn 模型的真实名称全部撞黑名单或不含 Anthropic 档位词 -> 通过数 0/32。
  同时网关把 `claude` 列在 INTL_EXCLUSIVE_PREFIXES，任何以 `claude` 开头的名字
  都会被 exclusive_realm 判到 intl（误触 intl 出口/凭证刷新）。

设计约定（方案 1）：
  - 别名命名空间只用 `sonnet-` / `opus-` / `haiku-` 前缀 + 编号/短标识（小写字母、
    数字、连字符），必须能通过 client_model_allowed（对齐 r2），绝不以 `claude`
    开头、不含竞品词、不含 `/`；
  - 映射目标只允许当前 cn chat 面中 key_realm_span == ("cn",) 且
    exclusive_realm == "cn" 的真实上游模型；
  - 映射存 settings.json 的 `claude_aliases` 键，每请求现读（热生效，无需重启网关）；
    未显式配置该键时按当前 cn 独占模型生成确定性默认映射（sonnet-cn01 ...）。

依赖方向：本模块只 import 标准库与 trae_catalog，不 import trae_proxy / trae_settings。
"""

import re

import trae_catalog

SETTINGS_KEY = "claude_aliases"
ALIAS_PREFIXES = ("sonnet-", "opus-", "haiku-")
ALIAS_RE = re.compile(r"^(?:sonnet|opus|haiku)-[a-z0-9][a-z0-9-]{0,62}$")

# 与 Claude Desktop managedConfigSchemas.js 中的 e2 / Zy / $y 完全一致（t 已 lower）。
_BLACKLIST_RE = re.compile(
    r"ark-code|astron|command-r|deepseek|doubao|gemini|gemma|glm|gpt|grok|hermes|"
    r"hy3|kimi|lfm|\bling\b|llama|longcat|mimo|minimax|mistral|mixtral|moonshot|"
    r"nemotron|openai|phi-|qianfan|qwen|tc-code|\bunic\b|yi-|stepfun|step-3|seed-|"
    r"bytedance|hunyuan|granite|amazon\.nova|nova-|devstral|ministral|ernie|codex|"
    r"arcee|trinity|abab|phi\d|\bk2\.|\bm2\.|jamba|arctic|solar|mercury|zamba|"
    r"kat-coder|\bds-|\bdpsk")
_TIER_RE = re.compile(r"^(sonnet|opus|haiku|fable|mythos)(-[\d.]+)?$")
_KEYWORDS = ("claude", "sonnet", "opus", "haiku", "fable", "mythos", "anthropic")


def client_model_allowed(model_id):
    """逐字对齐 Claude Desktop `wp("gateway", id)` -> r2(e) 的判定结果。"""
    t = str(model_id or "").lower()
    if _BLACKLIST_RE.search(t):
        return False
    return bool(_TIER_RE.match(t)) or any(w in t for w in _KEYWORDS)


def valid_alias(alias):
    """合法别名：命名空间内、纯小写字母数字连字符、过客户端白名单、不以 claude 开头。"""
    if not isinstance(alias, str):
        return False
    if alias != alias.strip() or not ALIAS_RE.match(alias):
        return False
    if "/" in alias or alias.startswith("claude"):
        return False
    return client_model_allowed(alias)


def in_alias_namespace(model_id):
    """是否属于本网关的别名命名空间（sonnet- / opus- / haiku- 前缀，大小写不敏感）。"""
    return str(model_id or "").strip().lower().startswith(ALIAS_PREFIXES)


def is_claude_name(model_id):
    return str(model_id or "").strip().lower().startswith("claude")


def needs_local_reject(model_id):
    """未命中别名表时必须本地 400、绝不放行上游的名字（别名命名空间或 claude*）。"""
    return in_alias_namespace(model_id) or is_claude_name(model_id)


def canonical_cn_target(target, cn_keys=None, exclusive_realm_fn=None):
    """把目标模型名解析成合法的 cn 独占上游 key；不满足条件返回 None。

    条件（全部离线判定，不发上游请求）：
      1) 在 cn 目录能解析出真实上游 key（resolve_upstream_key）；
      2) key_realm_span(key) == ("cn",)（仅出现在 cn chat 面）；
      3) exclusive_realm_fn(key) == "cn"（若调用方提供网关的 exclusive_realm）；
      4) 若给定 cn_keys（当前 /v1/models 的 cn chat 集合），key 必须在其中；
      5) key 本身不以 claude 开头、不含 `/`。
    """
    raw = str(target or "").strip()
    if not raw or "/" in raw or raw.lower().startswith("claude"):
        return None
    try:
        key = trae_catalog.resolve_upstream_key(raw, realm="cn")
    except Exception:
        return None
    if not key or key == "auto" or not isinstance(key, str):
        return None
    if key.lower().startswith("claude") or "/" in key:
        return None
    try:
        span = tuple(trae_catalog.key_realm_span(key))
    except Exception:
        return None
    if span != ("cn",):
        return None
    if exclusive_realm_fn is not None:
        try:
            if exclusive_realm_fn(key) != "cn":
                return None
        except Exception:
            return None
    if cn_keys is not None and key not in set(cn_keys):
        return None
    return key


def _sorted_keys(cn_keys):
    return sorted({str(k) for k in (cn_keys or ()) if k}, key=lambda s: (s.lower(), s))


# 默认 haiku / opus 档位优先挑本机套餐实测可用且上下文不带 [1m] 后缀的 cn key，
# 不在当前 cn 集合内时回退到排序后的第一个合法 cn key。
HAIKU_PREFERRED_TARGETS = (
    "DeepSeek-V4-Flash-Official", "deepseek-v4.1-flash", "deepseek-v4.1-flash-1214")
OPUS_PREFERRED_TARGETS = (
    "DeepSeek-V4-Pro-Official", "qwen3.8-max", "DeepSeek-V4-Flash-Official")


def _pick_preferred(valid_keys, preferred):
    lowered = {k.lower(): k for k in valid_keys}
    for cand in preferred:
        if cand in valid_keys:
            return cand
        if cand.lower() in lowered:
            return lowered[cand.lower()]
    return valid_keys[0] if valid_keys else None


def default_aliases(cn_keys):
    """生成确定性默认映射，同时覆盖 sonnet / haiku / opus 三个客户端档位。

    - sonnet-cn01..NN：每个合法 cn key 一个别名（sonnet-cn01 为首）；
    - haiku-cn01 / opus-cn01：档位默认别名，指向实测可用的 cn 模型。
    客户端 shortnameIdentityOverrides() 会按 anthropic_family_tier +
    is_family_default 把 ANTHROPIC_DEFAULT_{SONNET,HAIKU,OPUS}_MODEL 分别
    指到这三个别名，避免 Claude Code 后台 haiku/opus 调用回退成 claude-* 真名。
    """
    valid_keys = []
    for key in _sorted_keys(cn_keys):
        if key and key not in valid_keys:
            valid_keys.append(key)
    out = {}
    seq = 0
    for key in valid_keys:
        seq += 1
        alias = "sonnet-cn%02d" % seq
        while not valid_alias(alias):
            seq += 1
            alias = "sonnet-cn%02d" % seq
        out[alias] = key
    if valid_keys:
        out["haiku-cn01"] = _pick_preferred(valid_keys, HAIKU_PREFERRED_TARGETS)
        out["opus-cn01"] = _pick_preferred(valid_keys, OPUS_PREFERRED_TARGETS)
    return out


def validate_alias_map(mapping, cn_keys=None, exclusive_realm_fn=None):
    """校验并清洗用户提交的映射，返回 (cleaned, errors)。

    errors 非空时调用方应拒绝落盘（400），不得部分写入。
    """
    if not isinstance(mapping, dict):
        return {}, ["claude_aliases 必须是 {别名: 目标模型} 的对象"]
    cleaned = {}
    errors = []
    for raw_alias, target in mapping.items():
        norm_alias = str(raw_alias or "").strip().lower()
        if not valid_alias(norm_alias):
            errors.append(
                "别名 %r 不合法：须为 sonnet-/opus-/haiku- 前缀 + 小写字母/数字/连字符，"
                "不含竞品词、不以 claude 开头" % str(raw_alias)[:60])
            continue
        if norm_alias in cleaned:
            errors.append("别名重复（大小写归一后冲突）：%s" % norm_alias)
            continue
        key = canonical_cn_target(
            target, cn_keys=cn_keys, exclusive_realm_fn=exclusive_realm_fn)
        if not key:
            errors.append(
                "别名 %s 的目标 %r 不是当前 cn 独占 chat 模型"
                % (norm_alias, str(target)[:60]))
            continue
        cleaned[norm_alias] = key
    return cleaned, errors


def effective_aliases(settings_data, cn_keys, exclusive_realm_fn=None):
    """计算当前生效的 {alias_lower: real_key}。

    settings_data 含 `claude_aliases` 键（值为 dict）时用用户表并逐项离线校验；
    否则用默认表。两种情况下都只保留当前 cn_keys 内且满足 cn 独占的目标。
    """
    data = settings_data if isinstance(settings_data, dict) else {}
    raw = data.get(SETTINGS_KEY)
    if SETTINGS_KEY in data and isinstance(raw, dict):
        cleaned, _errors = validate_alias_map(
            raw, cn_keys=cn_keys, exclusive_realm_fn=exclusive_realm_fn)
        return cleaned
    valid_keys = []
    for key in _sorted_keys(cn_keys):
        ck = canonical_cn_target(
            key, cn_keys=cn_keys, exclusive_realm_fn=exclusive_realm_fn)
        if ck and ck not in valid_keys:
            valid_keys.append(ck)
    return default_aliases(valid_keys)


def lookup_alias(model_id, mapping):
    """按别名查真实上游 key（大小写不敏感，兼容剥掉 [1m] 后缀）；未命中返回 None。"""
    name = str(model_id or "").strip().lower()
    if name.endswith("[1m]"):
        name = name[:-4].strip()
    if not name or not isinstance(mapping, dict):
        return None
    hit = mapping.get(name)
    if hit:
        return hit
    for k, v in mapping.items():
        if str(k).lower() == name:
            return v
    return None
