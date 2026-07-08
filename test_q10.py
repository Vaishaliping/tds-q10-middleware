"""Run from GA5_Q10 directory: python run_tests.py"""
import asyncio, sys
sys.stdout.reconfigure(encoding='utf-8')
import httpx
from main import app

transport = httpx.ASGITransport(app=app)

async def run():
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:

        # Test 1: X-Request-ID echoed back in body AND response header
        r = await c.get("/ping", headers={"X-Request-ID": "my-fixed-id"})
        assert r.status_code == 200
        body = r.json()
        assert body["request_id"] == "my-fixed-id", f"body mismatch: {body}"
        assert r.headers["x-request-id"] == "my-fixed-id", "header mismatch"
        print("PASS Test 1: X-Request-ID echoed in body and header")

        # Test 2: Fresh UUID generated when no X-Request-ID sent
        r = await c.get("/ping")
        assert r.status_code == 200
        body = r.json()
        rid = body["request_id"]
        assert rid == r.headers["x-request-id"], "body/header mismatch"
        assert len(rid) == 36, f"not a UUID: {rid}"
        print(f"PASS Test 2: Fresh UUID generated: {rid}")

        # Test 3: Allowed CORS origin gets ACAO header
        r = await c.get("/ping", headers={"origin": "https://app-ekwn7f.example.com"})
        acao = r.headers.get("access-control-allow-origin")
        assert acao == "https://app-ekwn7f.example.com", f"ACAO was: {acao}"
        print("PASS Test 3: Allowed origin gets ACAO header")

        # Test 4: Other origin does NOT get ACAO header
        r = await c.get("/ping", headers={"origin": "https://evil.com"})
        assert "access-control-allow-origin" not in r.headers, "should have no ACAO"
        print("PASS Test 4: Disallowed origin gets no ACAO header")

        # Test 5: CORS preflight succeeds for allowed origin
        r = await c.options("/ping", headers={"origin": "https://app-ekwn7f.example.com"})
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == "https://app-ekwn7f.example.com"
        print("PASS Test 5: OPTIONS preflight succeeds for allowed origin")

        # Test 6: Rate limiting — 12 OK, 13th returns 429
        cid = "test-client-rate-limit"
        for i in range(12):
            r = await c.get("/ping", headers={"X-Client-Id": cid})
            assert r.status_code == 200, f"Request {i+1} should be 200, got {r.status_code}"
        r = await c.get("/ping", headers={"X-Client-Id": cid})
        assert r.status_code == 429, f"13th request should be 429, got {r.status_code}"
        print("PASS Test 6: 13th request from same client returns 429")

        # Test 7: Different client still accepted after first is rate-limited
        r = await c.get("/ping", headers={"X-Client-Id": "fresh-client-abc"})
        assert r.status_code == 200
        print("PASS Test 7: Different client succeeds after first is rate-limited")

    print()
    print("All 7 tests passed!")

asyncio.run(run())
