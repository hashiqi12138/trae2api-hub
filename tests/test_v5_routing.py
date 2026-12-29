#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Routing contract for the v5/generate transport (2026-12-28).

The CN chat models all ride v5/generate now: the legacy llm_utils_chat and
agent-v3 channels answer 403 "4011 access_rejected" for every CN account.
Models whose MCP tools never mount upstream additionally ride the v5 chat_v3
agent and carry the client-tool contract inside the user message.
"""
import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import trae_proxy as P  # noqa: E402
import trae_v5 as V  # noqa: E402

CHAT_MODELS = (
    "Doubao-Seed-Code", "DeepSeek-V4-Flash-Official", "DeepSeek-V4-Pro-Official",
    "deepseek-v4.1-flash", "deepseek-v4.1-flash-1214", "glm-5.2", "glm-5.3",
    "glm-5.3-flash", "glm-5.3-flashx", "kimi-k2.8-preview", "kimi-k3",
    "mimo-v2.6-flash", "mimo-v2.6-pro", "minimax-m3", "qwen-3.7-plus",
    "qwen3.8-flash", "qwen3.8-max", "Doubao-Seed-2.1-Pro", "Doubao-Seed-2.1-Turbo",
    "Doubao-Seed-Evolving", "step-5-preview",
)

EMU_MODELS = ("deepseek-v4.1-flash-1214", "kimi-k2.8-preview", "qwen3.8-flash")

TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "weather",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}},
                   "required": ["city"]}}}]


class V5RoutingTests(unittest.TestCase):

    def test_every_cn_chat_model_rides_v5(self):
        for model in CHAT_MODELS:
            with self.subTest(model=model):
                self.assertTrue(P._v5_enabled(model), model)

    def test_models_outside_the_tables_keep_the_raw_transport(self):
        for model in ("glm-4.7", "kimi-k2.6", "deepseek-V3.1"):
            with self.subTest(model=model):
                self.assertFalse(P._v5_enabled(model), model)

    def test_emu_models_use_the_chat_agent_and_user_message_contract(self):
        for model in EMU_MODELS:
            with self.subTest(model=model):
                payload = {"model": model, "tools": TOOLS, "messages": [
                    {"role": "system", "content": "sys"},
                    {"role": "user", "content": "hi"}]}
                body, state, f2o, meta = V.build_v5_request(
                    SimpleNamespace(uid="u1"), payload, model,
                    store=V.V5SessionStore(), force_fresh=True)
                agent = body["run_context"]["agent"]
                self.assertEqual(agent["agent_type"], V.V5_CHAT_AGENT_TYPE)
                self.assertEqual(agent["config_name"], model)
                # No MCP capabilities and no raw_rules: upstream drops the
                # oversized entries, so the contract rides the user message.
                self.assertNotIn("capabilities", body["run_context"])
                self.assertNotIn("base_render_context", body["run_context"])
                text = body["input"]["user_message"]["messages"][0]["text_content"]
                self.assertIn('"name": "get_weather"', text)
                self.assertIn("<system_instructions>", text)
                self.assertTrue(meta["emu_tools"])
                self.assertTrue(state.emu_tools)
                self.assertIn("get_weather", state.tool_schemas)

    def test_regular_v5_models_keep_capabilities_and_agent_type(self):
        payload = {"model": "minimax-m4", "tools": TOOLS,
                   "messages": [{"role": "user", "content": "hi"}]}
        body, state, f2o, meta = V.build_v5_request(
            SimpleNamespace(uid="u1"), payload, "minimax-m4",
            store=V.V5SessionStore(), force_fresh=True)
        self.assertIn("capabilities", body["run_context"])
        self.assertNotEqual(body["run_context"]["agent"]["agent_type"],
                            V.V5_CHAT_AGENT_TYPE)
        self.assertFalse(meta["emu_tools"])


if __name__ == "__main__":
    unittest.main(verbosity=2)