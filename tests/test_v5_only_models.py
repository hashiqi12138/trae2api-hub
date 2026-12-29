#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test_v5_only_models.py —— 上游新增的 v5-only 模型接入 /v1/models。

背景（2026-12-28）：
  上游 GET /api/remote/v1/models 有 11 个模型不在本地快照（2026-10-17 客户端缓存）
  的 chat 面里：MiniMax-M4 / MiniMax-M4-Highspeed / MiniMax-M3.1-Flash /
  GLM-5.4 / Qwen4-Max / Kimi-K3.1-Pro / Kimi-K3.1-Pro-Highspeed /
  Seed-2.2-Turbo / Kimi-K3.2-Flash，以及只在 builder 组的 Qwen3.6-Plus /
  MiniMax-M2.7。这些模型只能走 native v5/generate 通道。

被测对象：
  trae_catalog.v5_only_entries / models_for_realm / all_models / resolve_upstream_key
  trae_proxy.V5_MODELS / V5_MODEL_ALIASES / _v5_enabled / fetch_models / model_entry

标准库 unittest，零依赖：
    python3 test_v5_only_models.py -v
退出码：0 全过；1 有失败。
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import trae_catalog as C  # noqa: E402
import trae_proxy as P  # noqa: E402

# 上游有、快照 chat 面没有的 9 个（合成条目）
SYNTHESIZED = {
    "minimax-m4": "MiniMax-M4",
    "minimax-m4-highspeed": "MiniMax-M4-Highspeed",
    "minimax-m3.1-flash": "MiniMax-M3.1-Flash",
    "glm-5.4": "GLM-5.4",
    "qwen4-max": "Qwen4-Max",
    "kimi-k3.1-pro": "Kimi-K3.1-Pro",
    "kimi-k3.1-pro-highspeed": "Kimi-K3.1-Pro-Highspeed",
    "doubao-seed-2.2-turbo": "Seed-2.2-Turbo",
    "kimi-k3.2-flash": "Kimi-K3.2-Flash",
}
# 快照里有、但只在 builder 组，上游已放进 chat 面的 2 个（提升进 chat 面）
PROMOTED = {
    "qwen-3.6-plus": "Qwen3.6-Plus",
    "minimax-m2.7": "MiniMax-M2.7",
}
ALL_V5 = dict(SYNTHESIZED)
ALL_V5.update(PROMOTED)


class TestV5OnlyEntries(unittest.TestCase):
    def test_entries_are_generated_for_synthesized_models(self):
        entries = {e["upstream_key"]: e for e in C.v5_only_entries("cn")}
        for key, display in SYNTHESIZED.items():
            self.assertIn(key, entries, key)
            self.assertEqual(entries[key]["display_name"], display)
            self.assertTrue(entries[key]["chat"])
            self.assertEqual(entries[key]["solo_transport"], "v5")
            self.assertTrue(entries[key]["enabled"])

    def test_promoted_models_keep_snapshot_metadata(self):
        entries = {e["upstream_key"]: e for e in C.v5_only_entries("cn")}
        for key in PROMOTED:
            self.assertIn(key, entries, key)
            self.assertTrue(entries[key]["chat"])
            self.assertEqual(entries[key]["solo_transport"], "v5")
            # 提升不能丢掉快照里的上下文窗口等真实字段
            self.assertTrue(entries[key].get("context_window"))

    def test_synthesized_entries_carry_upstream_metadata(self):
        """context_window / 思考档位 / 费率取自上游，不允许退化成兜底值。"""
        entries = {e["upstream_key"]: e for e in C.v5_only_entries("cn")}
        m4 = entries["minimax-m4"]
        self.assertEqual(m4["context_window"], 116000)
        self.assertEqual(m4["context_window_max"], 1000000)
        self.assertEqual(m4["thinking"]["options"], ["light", "high", "extra_high"])
        self.assertEqual(m4["thinking"]["default_level"], "extra_high")
        self.assertEqual(m4["consumption_rate"], 0.37)
        self.assertEqual(entries["kimi-k3.2-flash"]["context_window"], 200000)
        self.assertEqual(entries["qwen4-max"]["context_window"], 200000)

    def test_intl_gets_no_v5_entries(self):
        self.assertEqual(C.v5_only_entries("intl"), [])

    def test_chat_list_contains_all_v5_models(self):
        cn = {m["upstream_key"] for m in C.models_for_realm("cn")}
        for key in ALL_V5:
            self.assertIn(key, cn, key)

    def test_all_models_includes_v5_entries(self):
        keys = {m["upstream_key"] for m in C.all_models("cn")}
        for key in ALL_V5:
            self.assertIn(key, keys, key)

    def test_display_names_resolve_to_upstream_keys(self):
        for key, display in ALL_V5.items():
            self.assertEqual(C.resolve_upstream_key(display, "cn"), key, display)

    def test_v5_models_are_cn_only(self):
        for key in ALL_V5:
            self.assertEqual(C.key_realm_span(key), ("cn",), key)


class TestProxyRouting(unittest.TestCase):
    def test_v5_models_are_routable(self):
        for key in ALL_V5:
            self.assertIn(key, P.V5_MODELS, key)
            self.assertTrue(P._v5_enabled(key), key)

    def test_kimi_k32_flash_is_v5_only(self):
        """上游有、旧 llm_utils_chat 通道回 4001，必须走 v5。"""
        self.assertIn("kimi-k3.2-flash", P.V5_MODELS)

    def test_aliases_cover_upstream_spellings(self):
        self.assertEqual(P.V5_MODEL_ALIASES.get("Kimi-K3.2-Flash"), "kimi-k3.2-flash")
        self.assertEqual(P.V5_MODEL_ALIASES.get("MiniMax-M4-Highspeed"), "minimax-m4-highspeed")

    def test_models_endpoint_lists_v5_models(self):
        rows = P.fetch_models(realm="cn")
        by_key = {mid: P.model_entry(mid, meta, realm="cn") for mid, meta in rows}
        for key, display in ALL_V5.items():
            self.assertIn(key, by_key, key)
            item = by_key[key]
            self.assertEqual(item["id"], display)
            self.assertEqual(item.get("access"), "v5")
            self.assertTrue((item.get("capabilities") or {}).get("tool_calls"))
            self.assertFalse(item.get("catalog_only"))

    def test_snapshot_models_keep_solo_access(self):
        """已有模型不能被 v5 逻辑误标。"""
        rows = {mid: meta for mid, meta in P.fetch_models(realm="cn")}
        item = P.model_entry("deepseek-v4.1-flash", rows["deepseek-v4.1-flash"], realm="cn")
        self.assertEqual(item.get("access"), "solo")


if __name__ == "__main__":
    unittest.main(verbosity=2)
