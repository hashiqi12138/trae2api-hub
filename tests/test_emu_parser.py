#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for the emu text-protocol tool-call parser.

Covers the three markups the v5 models answer with:
  * the canonical <tool_call>{json}</tool_call> contract,
  * the qwen-style <function=NAME><parameter=KEY>value</parameter> shape,
  * DeepSeek's <｜｜DSML｜｜ invoke name="..."> markup.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import trae_v5  # noqa: E402

OPEN = trae_v5._EMU_OPEN_TAG
CLOSE = trae_v5._EMU_CLOSE_TAG
BAR = "\uff5c\uff5c"

DSML_SAMPLE = (
    "<" + BAR + "DSML" + BAR + " calls>\n"
    "<" + BAR + "DSML" + BAR + " invoke name=\"run_code\">\n"
    "<" + BAR + "DSML" + BAR + " parameter name=\"code\" string=\"true\">const r = 1;\n"
    "return r;</" + BAR + "DSML" + BAR + " parameter>\n"
    "<" + BAR + "DSML" + BAR + " parameter name=\"count\" string=\"false\">3</" + BAR + "DSML" + BAR + " parameter>\n"
    "</" + BAR + "DSML" + BAR + " invoke>\n"
    "</" + BAR + "DSML" + BAR + " calls>"
)


def parse_text(text, schemas=None):
    """Run one whole reply through the streaming parser."""
    p = trae_v5.EmuToolCallParser(schemas)
    content = p.feed(text)
    content += p.flush()
    return content, p.calls


class EmuParserTest(unittest.TestCase):

    def test_json_contract(self):
        content, calls = parse_text(
            'hi\n' + OPEN + '{"name": "get_weather", "arguments": {"city": "\u5317\u4eac"}}' + CLOSE)
        self.assertEqual([n for n, _ in calls], ["get_weather"])
        self.assertEqual(json.loads(calls[0][1]), {"city": "\u5317\u4eac"})
        self.assertIn("hi", content)
        self.assertNotIn("tool_call", content)

    def test_qwen_xml_shape(self):
        body = (OPEN + "<function=run_code><parameter=code>const a = 1;</parameter>"
                "<parameter=description>read files</parameter></function>" + CLOSE)
        content, calls = parse_text("prefix " + body)
        self.assertEqual([n for n, _ in calls], ["run_code"])
        args = json.loads(calls[0][1])
        self.assertEqual(args["code"], "const a = 1;")
        self.assertEqual(args["description"], "read files")
        self.assertIn("prefix", content)

    def test_dsml_shape(self):
        content, calls = parse_text("\u4f60\u597d\n" + DSML_SAMPLE)
        self.assertEqual([n for n, _ in calls], ["run_code"])
        args = json.loads(calls[0][1])
        self.assertEqual(args["code"], "const r = 1;\nreturn r;")
        self.assertEqual(args["count"], "3")
        self.assertIn("\u4f60\u597d", content)

    def test_dsml_streamed_in_chunks(self):
        p = trae_v5.EmuToolCallParser()
        for ch in DSML_SAMPLE:
            p.feed(ch)
        p.flush()
        self.assertEqual([n for n, _ in p.calls], ["run_code"])

    def test_schema_typing(self):
        schemas = {"demo": {"properties": {"flag": {"type": "boolean"},
                                          "n": {"type": "integer"},
                                          "s": {"type": "string"}}}}
        body = (OPEN + "<function=demo><parameter=flag>false</parameter>"
                "<parameter=n>42</parameter><parameter=s>true</parameter></function>" + CLOSE)
        _, calls = parse_text(body, schemas)
        args = json.loads(calls[0][1])
        self.assertIs(args["flag"], False)
        self.assertEqual(args["n"], 42)
        self.assertEqual(args["s"], "true")

    def test_json_contract_unchanged(self):
        calls = trae_v5._parse_emu_call('{"name": "x", "arguments": {"a": 1}}')
        self.assertEqual(calls[0][0], "x")
        self.assertEqual(json.loads(calls[0][1]), {"a": 1})

    def test_emu_models_use_chat_agent(self):
        self.assertEqual(trae_v5.V5_CHAT_AGENT_TYPE, "chat_v3")
        for model in ("deepseek-v4.1-flash-1214", "kimi-k2.8-preview", "qwen3.8-flash"):
            self.assertTrue(trae_v5.emu_tools_enabled(model), model)


if __name__ == "__main__":
    unittest.main(verbosity=2)