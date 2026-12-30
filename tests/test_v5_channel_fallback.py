#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v5 channel fallback when upstream refuses the requested channel (2026-12-31).

Upstream answered HTTP 403 ``{"code":4011,"message":"access_rejected [U002]"}``
for every CN account on the ``solo_agent_lite`` channel while
``solo_agent_remote`` kept answering 200. The gateway used to treat that 403 as
an authentication failure, which opened a 300s auth breaker on every CN account
and turned every later request into "no usable account".

Covered here:
  * open_v5_chat retries once on the other channel and caches the winner;
  * the upstream body is not swallowed by a second read (detail stays real);
  * an access_rejected 403 does not open an auth breaker on the account;
  * the client-facing message names the channel rejection.
"""
import io
import json
import os
import sys
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import trae_proxy as P  # noqa: E402
import trae_v5 as V  # noqa: E402

ACCESS_REJECTED_BODY = b'{"code":4011,"message":"access_rejected [U002]"}'
MODEL = "DeepSeek-V4-Flash-Official"


class _FakeResp(object):
    """Minimal streaming response stand-in for urllib's HTTPResponse."""

    def __init__(self, payload=b"data: {}\n\n"):
        self._buf = io.BytesIO(payload)
        self.status = 200
        self.closed = False

    def read(self, n=-1):
        return self._buf.read(n)

    def readline(self):
        return self._buf.readline()

    def __iter__(self):
        return iter(self._buf)

    def close(self):
        self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _http_error(code, body):
    return urllib.error.HTTPError(
        "https://trae-api-cn.mchost.guru/api/agent/v5/generate", code,
        "Forbidden", {}, io.BytesIO(body))


class AccessRejectedDetectionTests(unittest.TestCase):

    def test_raw_body_is_recognised(self):
        self.assertTrue(V.is_access_rejected_error(ACCESS_REJECTED_BODY))
        self.assertTrue(V.is_access_rejected_error(
            ACCESS_REJECTED_BODY.decode("utf-8")))
        self.assertTrue(V.is_access_rejected_error(
            {"code": 4011, "message": "access_rejected [U002]"}))

    def test_other_upstream_errors_are_not_channel_rejections(self):
        self.assertFalse(V.is_access_rejected_error(b""))
        self.assertFalse(V.is_access_rejected_error(b"not json"))
        self.assertFalse(V.is_access_rejected_error(
            b'{"code": 4008, "message": "exceeded the quota"}'))
        self.assertFalse(V.is_access_rejected_error(
            b'{"code": 1005, "message": "plan not entitled"}'))

    def test_fallback_agent_type_switches_channel(self):
        self.assertEqual(V.fallback_agent_type("solo_agent_lite"),
                         "solo_agent_remote")
        self.assertEqual(V.fallback_agent_type("solo_agent_remote"),
                         "solo_agent_lite")
        # chat_v3 (the emu tool contract) has no sibling channel.
        self.assertEqual(V.fallback_agent_type(V.V5_CHAT_AGENT_TYPE), "")

    def test_proxy_detail_helper_reads_the_real_reason(self):
        exc = _http_error(403, ACCESS_REJECTED_BODY)
        # Simulate the transport layer consuming the body first.
        V._peek_http_error_body(exc)
        cached = getattr(exc, "_trae_raw_body", None)
        self.assertEqual(cached, ACCESS_REJECTED_BODY)
        self.assertTrue(P._is_access_rejected_detail(
            ACCESS_REJECTED_BODY.decode("utf-8")))
        self.assertFalse(P._is_access_rejected_detail(""))
        self.assertFalse(P._is_access_rejected_detail("upstream failed"))

    def test_client_message_names_the_channel_rejection(self):
        msg, kind = P.friendly_upstream_error(
            403, '{"code":4011,"message":"access_rejected [U002]"}')
        self.assertIn("access_rejected", msg)
        self.assertEqual(kind, "invalid_request_error")


class ChannelFallbackTests(unittest.TestCase):

    def setUp(self):
        V.clear_agent_type_cache()
        self.account = SimpleNamespace(uid="u1", token="t" * 32,
                                       realm="cn", extra={})
        self.payload = {"model": MODEL,
                        "messages": [{"role": "user", "content": "hi"}],
                        "max_tokens": 16}

    def tearDown(self):
        V.clear_agent_type_cache()

    def test_lite_refusal_retries_on_remote_and_caches_winner(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            body = json.loads(req.data.decode("utf-8"))
            agent = body["run_context"]["agent"]["agent_type"]
            calls.append(agent)
            if agent == "solo_agent_lite":
                raise _http_error(403, ACCESS_REJECTED_BODY)
            return _FakeResp()

        with mock.patch.object(V.urllib.request, "urlopen", fake_urlopen):
            resp = V.open_v5_chat(
                self.account, self.payload, MODEL,
                store=V.V5SessionStore())
        self.assertEqual(calls, ["solo_agent_lite", "solo_agent_remote"])
        self.assertIsNotNone(resp)
        # The winning channel is cached: later requests skip the refused one.
        self.assertEqual(V.resolve_v5_agent_type(MODEL), "solo_agent_remote")

    def test_refusal_without_a_sibling_channel_is_raised(self):
        def fake_urlopen(req, timeout=None):
            raise _http_error(403, ACCESS_REJECTED_BODY)

        with mock.patch.object(V.urllib.request, "urlopen", fake_urlopen):
            with mock.patch.object(V, "fallback_agent_type", lambda a: ""):
                with self.assertRaises(urllib.error.HTTPError):
                    V.open_v5_chat(self.account, self.payload, MODEL,
                                   store=V.V5SessionStore())

    def test_other_403_is_not_retried_on_another_channel(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            calls.append(1)
            raise _http_error(403, b'{"code":5100013,"message":"context scope"}')

        with mock.patch.object(V.urllib.request, "urlopen", fake_urlopen):
            with self.assertRaises(urllib.error.HTTPError):
                V.open_v5_chat(self.account, self.payload, MODEL,
                               store=V.V5SessionStore())
        self.assertEqual(len(calls), 1)


class BreakerTests(unittest.TestCase):
    """An access_rejected 403 must not open an auth breaker on the account."""

    def setUp(self):
        import tempfile
        self._tmp = tempfile.mkdtemp(prefix="trae_ch_fallback_")
        self.tempdir = self._tmp

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tempdir, ignore_errors=True)

    def test_note_error_with_code_none_does_not_set_breaker(self):
        import trae_accounts as A
        acct = A.Account({"uid": "u1", "token": "t", "realm": "cn",
                          "enabled": True}, path=None, directory=self.tempdir)
        before = acct.breaker_until
        acct.note_error("HTTP 403 upstream channel rejected", code=None,
                        model=MODEL, cooldown=0)
        self.assertEqual(acct.breaker_until, before)
        self.assertEqual(acct.cooldown_until, 0.0)

    def test_auth_failure_still_sets_breaker(self):
        import trae_accounts as A
        acct = A.Account({"uid": "u2", "token": "t", "realm": "cn",
                          "enabled": True}, path=None, directory=self.tempdir)
        acct.note_error("HTTP 403: session expired", code=403, model=MODEL)
        self.assertGreater(acct.breaker_until, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
