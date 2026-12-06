import io
import json
import urllib.error

import pytest

from factflow.llm_providers import AllProvidersFailed, Provider, ProviderChain, default_providers


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _ok(text):
    return _Resp(json.dumps({"choices": [{"message": {"content": text}}]}).encode())


def test_default_order_and_keyless_ovh_available_without_secrets():
    names = [p.name for p in default_providers({})]
    assert names == ["groq", "ovhcloud"]
    assert [p.available() for p in default_providers({})] == [False, True]
    assert [p.name for p in default_providers({"CLOUDFLARE_ACCOUNT_ID": "a", "CLOUDFLARE_API_TOKEN": "t"})][-1] == "cloudflare"


def test_failover_on_rate_limit_then_success_and_usage_counted():
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        if "groq" in request.full_url:
            raise urllib.error.HTTPError(request.full_url, 429, "limit", {}, None)
        return _ok("hello")

    chain = ProviderChain(default_providers({"GROQ_API_KEY": "k"}), opener=opener, sleeper=lambda s: None)
    assert chain.complete("s", "u") == "hello"
    assert len(calls) == 5 and chain.usage == {"ovhcloud": 1}  # groq tried 4 times (waiting each time), then ovh


def test_provider_without_key_is_skipped_not_called():
    calls = []
    chain = ProviderChain(default_providers({}), opener=lambda r, timeout: calls.append(r.full_url) or _ok("x"))
    chain.complete("s", "u")
    assert all("groq" not in c for c in calls)


def test_all_fail_raises_with_each_reason():
    def opener(request, timeout):
        raise urllib.error.URLError("down")

    chain = ProviderChain([Provider("a", "http://a", "m", "k"), Provider("b", "http://b", "m", requires_key=False)], opener=opener)
    with pytest.raises(AllProvidersFailed) as exc:
        chain.complete("s", "u")
    assert set(exc.value.errors) == {"a", "b"}


def test_json_reply_with_code_fence_and_bad_json_falls_through():
    replies = iter(["no json here", "still no json", "```json\n{\"a\": 1}\n```"])
    chain = ProviderChain([Provider("a", "http://a", "m", "k"), Provider("b", "http://b", "m", "k")],
                          opener=lambda r, timeout: _ok(next(replies)))
    assert chain.complete_json("s", "u") == {"a": 1}
    assert chain.usage == {"b": 1}


def test_chain_records_why_each_provider_was_skipped():
    from factflow.llm_providers import Provider, ProviderChain

    class Boom:
        def __call__(self, *a, **k):
            import urllib.error
            raise urllib.error.HTTPError("u", 429, "rate", {}, None)

    chain = ProviderChain([Provider("a", "http://x", "m1", None), Provider("b", "http://x", "m2", "k")], opener=Boom(), sleeper=lambda s: None)
    try:
        chain.complete("s", "u")
    except Exception:
        pass
    assert chain.failures == ["a: no credentials configured", "b (m2) attempt 1: HTTP 429"]


def test_malformed_json_is_retried_once_on_the_same_provider():
    import io, json
    from factflow.llm_providers import Provider, ProviderChain

    replies = iter(["not json", '{"ok": 1}'])

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def opener(request, timeout=0):
        return Resp(json.dumps({"choices": [{"message": {"content": next(replies)}}]}).encode())

    chain = ProviderChain([Provider("a", "http://x", "m", "k")], opener=opener)
    assert chain.complete_json("s", "u") == {"ok": 1}
    assert len(chain.failures) == 1


def test_groq_default_uses_low_reasoning_and_room_to_answer():
    from factflow.llm_providers import default_providers

    groq = default_providers({"GROQ_API_KEY": "k"})[0]
    assert groq.model == "openai/gpt-oss-120b"
    assert groq.extra_payload == {"reasoning_effort": "low"} and groq.min_tokens >= 4000


def test_rate_limit_waits_and_retries_the_same_provider():
    import urllib.error
    from email.message import Message

    from factflow.llm_providers import Provider, ProviderChain

    headers = Message()
    headers["Retry-After"] = "7"
    state = {"n": 0}
    waits = []

    def opener(request, timeout):
        state["n"] += 1
        if state["n"] == 1:
            raise urllib.error.HTTPError("u", 429, "rate", headers, None)
        return _ok("fine")

    chain = ProviderChain([Provider("groq", "http://x", "m", "k")], opener=opener, sleeper=waits.append)
    assert chain.complete("s", "u") == "fine"
    assert waits == [7.0] and chain.usage == {"groq": 1}


def test_a_daily_quota_is_not_waited_for_but_a_minute_limit_is():
    import urllib.error
    from email.message import Message

    from factflow.llm_providers import Provider, ProviderChain

    def make(retry_after):
        headers = Message()
        headers["Retry-After"] = retry_after
        state = {"n": 0}

        def opener(request, timeout):
            state["n"] += 1
            if state["n"] == 1:
                raise urllib.error.HTTPError("u", 429, "rate", headers, None)
            return _ok("fine")
        return opener

    waits = []
    chain = ProviderChain([Provider("groq", "http://x", "m", "k")], opener=make("50"), sleeper=waits.append)
    assert chain.complete("s", "u") == "fine" and waits == [50.0]
    waits.clear()
    chain = ProviderChain([Provider("groq", "http://x", "m", "k"), Provider("b", "http://x", "m2", "k")], opener=make("7200"), sleeper=waits.append)
    assert chain.complete("s", "u") == "fine" and waits == [] and chain.usage == {"b": 1}
