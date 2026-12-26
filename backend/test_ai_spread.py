"""Both AI keys are used at the same time: requests rotate across every configured provider, a failing provider falls through to the next,
failover mode keeps the old behaviour, and concurrent users each get their own answer. The provider calls are fakes."""
import threading
import ai_providers as ap


def _setup(monkeypatch, strategy="spread", fail=()):
    monkeypatch.setenv("GROQ_API_KEY", "g"); monkeypatch.setenv("GEMINI_API_KEY", "m")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False); monkeypatch.delenv("AI_PROVIDERS", raising=False)
    monkeypatch.setenv("AI_STRATEGY", strategy)
    monkeypatch.setattr(ap, "_turn", 0); ap._served.clear()
    def mk(name):
        def f(system, messages, max_tokens):
            if name in fail: raise ap.ProviderError("down")
            return name + ":" + messages[-1]["content"]
        return f
    monkeypatch.setattr(ap, "_CALL", {"groq": mk("groq"), "gemini": mk("gemini"), "anthropic": mk("anthropic")})


def test_spread_uses_both(monkeypatch):
    _setup(monkeypatch)
    used = [ap.generate("s", [{"role": "user", "content": "q"}])[1] for _ in range(10)]
    assert set(used) == {"groq", "gemini"} and used.count("groq") == 5 and used.count("gemini") == 5, used
    assert ap.served() == {"groq": 5, "gemini": 5}


def test_spread_falls_through_when_one_is_down(monkeypatch):
    _setup(monkeypatch, fail=("groq",))
    assert {ap.generate("s", [{"role": "user", "content": "q"}])[1] for _ in range(6)} == {"gemini"}
    _setup(monkeypatch, fail=("groq", "gemini"))
    try:
        ap.generate("s", [{"role": "user", "content": "q"}]); assert False
    except ap.AllFailed:
        pass


def test_failover_mode_keeps_first_choice(monkeypatch):
    _setup(monkeypatch, strategy="failover")
    assert {ap.generate("s", [{"role": "user", "content": "q"}])[1] for _ in range(6)} == {"groq"}
    _setup(monkeypatch, strategy="failover", fail=("groq",))
    assert ap.generate("s", [{"role": "user", "content": "q"}])[1] == "gemini"


def test_concurrent_users_each_get_their_own_answer(monkeypatch):
    _setup(monkeypatch)
    out, lock = {}, threading.Lock()
    def user(i):
        text, prov = ap.generate("s", [{"role": "user", "content": "user%d" % i}])
        with lock: out[i] = (text, prov)
    ts = [threading.Thread(target=user, args=(i,)) for i in range(40)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert all(out[i][0].endswith(":user%d" % i) for i in range(40))      # nobody gets someone else's reply
    assert ap.served()["groq"] + ap.served()["gemini"] == 40 and abs(ap.served()["groq"] - ap.served()["gemini"]) <= 1


def test_vision_spreads_over_gemini_and_anthropic(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "m"); monkeypatch.setenv("ANTHROPIC_API_KEY", "a"); monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("AI_STRATEGY", "spread"); monkeypatch.setattr(ap, "_turn", 0); ap._served.clear()
    monkeypatch.setattr(ap, "_VISION", {"gemini": lambda *a: "g", "anthropic": lambda *a: "a"})
    assert {ap.generate_vision("s", "p", b"x", "image/jpeg")[1] for _ in range(4)} == {"gemini", "anthropic"}
