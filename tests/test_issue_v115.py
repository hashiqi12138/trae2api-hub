# -*- coding: utf-8 -*-
"""Regression tests for v1.15.0: #40 v5 images, #42 agent-v3 4011 amplification."""
import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

import base64
import io
import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import trae_accounts as A
import trae_agent_v3 as V
import trae_proxy as P
import trae_v5 as V5

PNG_B64 = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
PNG_URL = "data:image/png;base64," + PNG_B64


def sse(event, obj):
    return ("event: " + event + "\n" + "data: " + json.dumps(obj) + "\n\n").encode()


class FakeStream:
    def __init__(self, events):
        self._raw = b"".join(sse(e, o) for e, o in events)
        self.closed = False

    def __iter__(self):
        return iter(self._raw.splitlines(keepends=True))

    def close(self):
        self.closed = True


class Issue40V5ImageTests(unittest.TestCase):
    def account(self):
        return {"uid": "1000000000000001", "realm": "cn", "token": "fixture-token",
                "extra": {"device_id": "123456789012345", "machine_id": "a" * 64}}

    def test_fresh_request_uploads_image_and_attaches_image_id(self):
        uploads = []

        def fake_upload(data, mime):
            uploads.append((data, mime))
            return "tos-cn/image-001"

        payload = {"model": "minimax-m4", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "what number is shown?"},
            {"type": "image_url", "image_url": {"url": PNG_URL}}]}]}
        store = V5.V5SessionStore()
        body, state, _map, meta = V5.build_v5_request(
            self.account(), payload, "minimax-m4", session_key="img-1",
            store=store, image_uploader=fake_upload)
        msgs = body["input"]["user_message"]["messages"]
        self.assertEqual([m["type"] for m in msgs], ["text", "image"])
        self.assertIn("what number is shown?", msgs[0]["text_content"])
        self.assertIn("[Image #1]", msgs[0]["text_content"])
        self.assertNotIn("[image attached]", msgs[0]["text_content"])
        self.assertEqual(msgs[1], {"type": "image", "image_id": "tos-cn/image-001"})
        self.assertEqual(len(uploads), 1)
        self.assertEqual(uploads[0][1], "image/png")
        self.assertEqual(meta["images"], 1)

    def test_historical_images_are_not_reuploaded(self):
        calls = []

        def fake_upload(data, mime):
            calls.append(mime)
            return "new-id"

        payload = {"model": "minimax-m4", "messages": [
            {"role": "user", "content": [
                {"type": "text", "text": "old picture"},
                {"type": "image_url", "image_url": {"url": PNG_URL}}]},
            {"role": "assistant", "content": "that was a red dot"},
            {"role": "user", "content": "now answer in one word: colour?"},
        ]}
        store = V5.V5SessionStore()
        body, _state, _m, meta = V5.build_v5_request(
            self.account(), payload, "minimax-m4", session_key="img-2",
            store=store, image_uploader=fake_upload)
        self.assertEqual(calls, [])
        msgs = body["input"]["user_message"]["messages"]
        self.assertEqual([m["type"] for m in msgs], ["text"])
        self.assertEqual(meta["images"], 0)
        self.assertNotIn("image_id", json.dumps(body))

    def test_remote_image_url_is_rejected_not_silently_dropped(self):
        payload = {"model": "minimax-m4", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "describe"},
            {"type": "image_url", "image_url": {"url": "https://example.invalid/a.png"}}]}]}
        with self.assertRaises(V.AgentV3ImageError):
            V5.build_v5_request(self.account(), payload, "minimax-m4",
                                session_key="img-3", store=V5.V5SessionStore(),
                                image_uploader=lambda d, m: "never")

    def test_multiple_images_keep_order(self):
        calls = []

        def fake_upload(data, mime):
            calls.append(mime)
            return "id-%d" % len(calls)

        jpg_url = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 32).decode()
        payload = {"model": "minimax-m4", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "compare"},
            {"type": "image_url", "image_url": {"url": PNG_URL}},
            {"type": "image_url", "image_url": {"url": jpg_url}}]}]}
        body, _s, _m, meta = V5.build_v5_request(
            self.account(), payload, "minimax-m4", session_key="img-4",
            store=V5.V5SessionStore(), image_uploader=fake_upload)
        msgs = body["input"]["user_message"]["messages"]
        self.assertEqual([m.get("image_id") for m in msgs if m["type"] == "image"],
                         ["id-1", "id-2"])
        self.assertIn("[Image #1]", msgs[0]["text_content"])
        self.assertIn("[Image #2]", msgs[0]["text_content"])
        self.assertEqual(meta["images"], 2)

    def test_no_image_request_never_calls_uploader(self):
        def boom(data, mime):
            raise AssertionError("uploader must not be called")

        payload = {"model": "minimax-m4", "messages": [{"role": "user", "content": "hi"}]}
        body, _s, _m, meta = V5.build_v5_request(
            self.account(), payload, "minimax-m4", session_key="img-5",
            store=V5.V5SessionStore(), image_uploader=boom)
        self.assertEqual(meta["images"], 0)
        self.assertEqual([m["type"] for m in body["input"]["user_message"]["messages"]], ["text"])


class Issue42AgentV3Tests(unittest.TestCase):
    def test_interrupt_task_posts_task_id(self):
        seen = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return b"{}"

        def fake_open(req, timeout=None):
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data.decode())
            seen["auth"] = req.headers.get("Authorization")
            return Resp()

        ok = V.interrupt_task({"uid": "1000000000000001", "token": "fixture-token",
                               "realm": "cn", "extra": {}}, "task-abc", opener=fake_open)
        self.assertTrue(ok)
        self.assertTrue(seen["url"].endswith("/api/agent/v3/interrupt"))
        self.assertEqual(seen["body"], {"task_id": "task-abc"})
        self.assertTrue(str(seen["auth"]).startswith("Cloud-IDE-JWT "))

    def make_turn(self):
        turn = V.ToolTurn()
        turn.account = {"uid": "1000000000000001", "token": "fixture-token", "realm": "cn", "extra": {}}
        return turn

    def test_4011_before_output_interrupts_old_task_and_retries_once(self):
        turn = self.make_turn()
        first = FakeStream([("task_created", {"task_id": "old-task"}),
                            ("error", {"code": 4011, "message": "rate limit"})])
        second = FakeStream([("task_created", {"task_id": "new-task"}),
                             ("thought", {"thought": "hello after rotate"}),
                             ("token_usage", {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}),
                             ("turn_completion", {"task_completion": True})])
        first.agent_v3_turn = turn
        reopened = []

        def opener():
            reopened.append(1)
            second.agent_v3_turn = turn
            turn.task_id = None
            return second

        turn._retry_4011_open = opener
        interrupts = []
        with mock.patch.object(V, "interrupt_task", side_effect=lambda acc, tid: interrupts.append(tid) or True):
            deltas = list(V.iter_deltas(first))
        content = "".join((d or {}).get("content", "") for d, _r, _u in deltas)
        self.assertEqual(content, "hello after rotate")
        self.assertEqual(len(reopened), 1)
        self.assertEqual(interrupts, ["old-task"])
        self.assertEqual(turn.task_id, "new-task")
        self.assertTrue(turn.finished)

    def test_4011_after_visible_output_is_not_retried(self):
        turn = self.make_turn()
        stream = FakeStream([("task_created", {"task_id": "task-live"}),
                             ("thought", {"thought": "partial answer"}),
                             ("error", {"code": 4011, "message": "rate limit"})])
        stream.agent_v3_turn = turn
        turn._retry_4011_open = mock.Mock(side_effect=AssertionError("must not reopen"))
        interrupts = []
        got = []
        with mock.patch.object(V, "interrupt_task", side_effect=lambda acc, tid: interrupts.append(tid) or True):
            with self.assertRaises(V.AgentV3RemoteError) as caught:
                for delta, _r, _u in V.iter_deltas(stream):
                    got.append(delta.get("content"))
        self.assertEqual(got, ["partial answer"])
        self.assertEqual(str(caught.exception.code), "4011")
        turn._retry_4011_open.assert_not_called()
        # abandoned/failed task is interrupted so the account is freed
        self.assertEqual(interrupts, ["task-live"])

    def test_early_close_interrupts_unfinished_task(self):
        turn = self.make_turn()
        stream = FakeStream([("task_created", {"task_id": "task-partial"}),
                             ("thought", {"thought": "piece one"}),
                             ("thought", {"thought": "piece two"}),
                             ("turn_completion", {"task_completion": True})])
        stream.agent_v3_turn = turn
        interrupts = []
        with mock.patch.object(V, "interrupt_task", side_effect=lambda acc, tid: interrupts.append(tid) or True):
            gen = V.iter_deltas(stream)
            first = next(gen)
            self.assertEqual(first[0]["content"], "piece one")
            gen.close()
        self.assertEqual(interrupts, ["task-partial"])

    def test_completed_task_is_not_interrupted(self):
        turn = self.make_turn()
        stream = FakeStream([("task_created", {"task_id": "task-done"}),
                             ("thought", {"thought": "ok"}),
                             ("turn_completion", {"task_completion": True})])
        stream.agent_v3_turn = turn
        with mock.patch.object(V, "interrupt_task") as interrupt:
            list(V.iter_deltas(stream))
        interrupt.assert_not_called()

    def test_repeated_4011_escalates_account_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            acc = A.Account({"uid": "1000000000000001", "realm": "cn", "token": "t"}, directory=tmp)
            acc.fails = 0
            with mock.patch.object(P, "log"):
                P._note_provider_terminal(acc, P.ProviderRateLimit(), "glm-5.3")
                first_cd = acc.cooldown_until - time.time()
                self.assertGreater(first_cd, 50)
                self.assertLess(first_cd, 70)
                acc.cooldown_until = 0.0
                P._note_provider_terminal(acc, P.ProviderRateLimit(), "glm-5.3")
                second_cd = acc.cooldown_until - time.time()
                self.assertGreater(second_cd, 100)
                self.assertLess(second_cd, 140)
            self.assertEqual(acc.fails, 2)


class Issue41FallbackWrapperTests(unittest.TestCase):
    def test_open_upstream_wrapper_switches_legacy_4011_to_agent_v3(self):
        turn = Issue42AgentV3Tests().make_turn()
        legacy = io.BytesIO(b'data: {"code":4011,"message":"rate limit"}\n\n')
        fresh = FakeStream([("task_created", {"task_id": "task-fb"}),
                            ("thought", {"thought": "fallback ok"}),
                            ("turn_completion", {"task_completion": True})])
        fresh.agent_v3_turn = turn
        calls = []

        def fallback():
            calls.append(1)
            return fresh, turn

        wrapper = P._SoloV3FallbackResponse(legacy, fallback)
        frames = []
        # Legacy llm_utils_chat stream: the CN chat models ride v5/generate
        # now, so the v5 transport is switched off for this legacy envelope test.
        with mock.patch.object(P, "_v5_enabled", return_value=False):
            with wrapper as resp:
                for frame in P.iter_inner_sse(resp, holder={"solo_model": "glm-5.3"}):
                    frames.append(json.loads(frame.decode().split("data: ", 1)[1]))
        text = "".join((f.get("choices") or [{}])[0].get("delta", {}).get("content", "")
                       for f in frames if f.get("choices"))
        self.assertEqual(text, "fallback ok")
        self.assertEqual(calls, [1])
        self.assertTrue(wrapper.agent_v3_transport)
        self.assertIs(wrapper.agent_v3_turn, turn)

    def test_wrapper_passes_non_4011_stream_through(self):
        legacy = io.BytesIO(b'data: {"response":"normal","finish_reason":"stop"}\n\ndata: [DONE]\n\n')
        wrapper = P._SoloV3FallbackResponse(legacy, lambda: self.fail("must not fallback"))
        with mock.patch.object(P, "_v5_enabled", return_value=False):
            frames = [json.loads(f.decode().split("data: ", 1)[1]) for f in
                      P.iter_inner_sse(wrapper, holder={"solo_model": "glm-5.3"})
                      if b"data: " in f and b"[DONE]" not in f]
        text = "".join((f.get("choices") or [{}])[0].get("delta", {}).get("content", "")
                       for f in frames if f.get("choices"))
        self.assertEqual(text, "normal")
        self.assertFalse(wrapper.agent_v3_transport)

    def test_4011_envelope_is_not_reopened_automatically(self):
        exc = P.ProviderRateLimit()
        self.assertFalse(P.should_retry_envelope(exc, False, 0))
        self.assertFalse(P.should_retry_envelope(exc, False, 1))
        self.assertFalse(P.should_retry_envelope(exc, True, 0))



class _FakeV5Upstream:
    """Minimal v5 SSE line iterator for exercising the real iter_inner_sse path."""

    def __init__(self, events):
        raw = b""
        for ev, obj in events:
            raw += ("event: " + ev + "\ndata: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")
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


class PlanRestricted1005Tests(unittest.TestCase):
    def test_format_1005_extracts_plan_from_extra(self):
        msg = V5.format_upstream_error_message(
            {"code": 1005, "message": "", "extra": '{"plan":5}'}, default_msg="v5 error")
        self.assertIn("套餐", msg)
        self.assertIn("plan=5", msg)
        self.assertNotEqual(msg, "v5 error")
        # malformed / missing extra still yields a readable message
        for extra in ("not-json", "", None, {"plan": 3}):
            m = V5.format_upstream_error_message(
                {"code": 1005, "message": "", "extra": extra})
            self.assertIn("套餐", m)
        # non-empty upstream message is preserved alongside the hint
        m2 = V5.format_upstream_error_message(
            {"code": 1005, "message": "plan denied", "extra": "{\"plan\":5}"})
        self.assertIn("plan denied", m2)
        self.assertIn("plan=5", m2)

    def test_error_map_and_no_retry_no_cooldown(self):
        st, detail, kind = P.trae_error_status(1005, "当前账号套餐不支持该模型")
        self.assertEqual(st, 400)
        self.assertEqual(kind, "subscription_required")
        self.assertIn("trae 1005", detail)

        msg, etype = P.friendly_upstream_error(400, "v5 error 1005: 当前账号套餐不支持该模型")
        self.assertEqual(etype, "invalid_request_error")
        self.assertIn("套餐", msg)
        self.assertNotIn("瞬时故障", msg)

        for exc in (P.UpstreamStatus(400, "v5 error 1005: plan"),
                    P.UpstreamStatus(502, "v5 error 1005: plan"),
                    P.UpstreamStatus(502, "trae 1005 subscription_required: plan")):
            self.assertFalse(P.should_retry_envelope(exc, False, 0))
            acct = mock.Mock()
            acct.uid = "u1005"
            acct.realm = "cn"
            fake_pool = SimpleNamespace(affinity=SimpleNamespace(unbind=mock.Mock()))
            with mock.patch.object(P, "POOL", fake_pool):
                P._handle_envelope_account_cooldown(
                    acct, exc, model="glm-5.4", session_key="sess-1")
            acct.note_error.assert_not_called()
            fake_pool.affinity.unbind.assert_not_called()

    def _run_anthropic(self, opener, stream=False):
        import http.client
        import threading
        from http.server import ThreadingHTTPServer
        from types import SimpleNamespace as NS

        account = NS(uid="acct1005", token="tok", realm="cn", extra={}, enabled=True,
                     note_error=mock.Mock(), note_success=mock.Mock())

        class Quiet(P.Handler):
            def log_message(self, *args, **kwargs):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
        t = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        t.start()
        pool = NS(affinity=NS(unbind=mock.Mock()), count_ready=lambda *a, **k: 1)
        def _open3(payload, **kwargs):
            return opener(payload, **kwargs), account, b""

        try:
            with mock.patch.multiple(
                    P, auth_required=lambda: False, identify_key=lambda _k: None,
                    API_KEY=None, POOL=pool, record_usage=mock.Mock(),
                    record_error=mock.Mock(), open_upstream=mock.Mock(side_effect=_open3)), \
                 mock.patch.object(P.Handler, "_model_precheck", return_value=None), \
                 mock.patch.object(P.Handler, "_prepare_degrade", return_value=None), \
                 mock.patch.object(P.Handler, "_effective_realm", return_value="cn"), \
                 mock.patch.object(P.Handler, "_key_id_for_usage", return_value=None), \
                 mock.patch.object(P.time, "sleep", return_value=None):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
                try:
                    payload = {"model": "glm-5.4", "max_tokens": 32,
                               "messages": [{"role": "user", "content": "hi"}],
                               "stream": stream}
                    conn.request("POST", "/v1/messages", json.dumps(payload),
                                 {"Content-Type": "application/json"})
                    resp = conn.getresponse()
                    body = resp.read().decode("utf-8")
                    status = resp.status
                finally:
                    conn.close()
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=2)
        return status, body, account, pool

    def test_anthropic_non_stream_1005_returns_400_without_reopen(self):
        calls = []

        def opener(payload, **kwargs):
            calls.append(kwargs.get("solo_model"))
            if len(calls) == 1:
                return _FakeV5Upstream([
                    ("error", {"code": 1005, "message": "", "extra": '{"plan":5}'}),
                ])
            # if the buggy code reopens, emulate the legacy 4001 envelope
            return _FakeV5Upstream([
                ("error", {"code": 4001, "message": "We're sorry, the param is invalid."}),
            ])

        status, body, account, pool = self._run_anthropic(opener, stream=False)
        self.assertEqual(status, 400, body)
        self.assertIn("套餐", body)
        self.assertIn("plan=5", body)
        self.assertNotIn("4001", body)
        self.assertNotIn("瞬时故障", body)
        self.assertEqual(calls, ["glm-5.4"])
        account.note_error.assert_not_called()
        pool.affinity.unbind.assert_not_called()

    def test_anthropic_stream_1005_reports_error_without_cooldown(self):
        calls = []

        def opener(payload, **kwargs):
            calls.append(kwargs.get("solo_model"))
            return _FakeV5Upstream([
                ("error", {"code": 1005, "message": "", "extra": '{"plan":5}'}),
            ])

        status, body, account, pool = self._run_anthropic(opener, stream=True)
        self.assertEqual(status, 200, body)
        self.assertIn("error", body)
        self.assertIn("套餐", body)
        self.assertEqual(calls, ["glm-5.4"])
        account.note_error.assert_not_called()
        pool.affinity.unbind.assert_not_called()

    def test_anthropic_non_stream_transient_reopen_keeps_solo_model(self):
        calls = []

        def opener(payload, **kwargs):
            sm = kwargs.get("solo_model")
            calls.append(sm)
            if len(calls) == 1:
                # genuinely transient upstream fault on v5 -> worth one reopen
                return _FakeV5Upstream([
                    ("error", {"code": 418, "message": "provider_error: temporary glitch"}),
                ])
            if sm is None:
                # legacy raw transport when solo_model is lost on reopen
                return _FakeV5Upstream([
                    ("error", {"code": 4001, "message": "raw channel param invalid"}),
                ])
            return _FakeV5Upstream([
                ("output_text_delta", {"delta": "hello from v5"}),
                ("request_completion", {"finish_reason": "stop"}),
            ])

        status, body, _, _ = self._run_anthropic(opener, stream=False)
        self.assertEqual(status, 200, body)
        self.assertEqual(len(calls), 2, body)
        self.assertEqual(calls, ["glm-5.4", "glm-5.4"])
        obj = json.loads(body)
        text = (obj["content"][0]["text"] if isinstance(obj.get("content"), list)
                else obj["choices"][0]["message"]["content"])
        self.assertEqual(text, "hello from v5")

if __name__ == "__main__":
    unittest.main()
