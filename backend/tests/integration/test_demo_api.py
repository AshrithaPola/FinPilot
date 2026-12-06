""""Try the demo" (POST /demo/sign-in) and the per-user daily question cap, on
real Postgres. Firebase is FakeDemoAccounts: its custom token "token:<uid>" is
what FakeTokenChecker accepts as that uid's ID token, so a minted token can be
used like a real session. Skipped without TEST_POSTGRES_URL."""
import json

import pytest
import sqlalchemy as sa

import demo
from bank import synthetic

DEMO = ("cust-0001", "cust-0002")


@pytest.fixture
def demo_bank(client, pg_url, demo_accounts, monkeypatch):
    """Two demo customers (the test bank has cust-0001..0003), a staff admin,
    and their Firebase accounts under the demo emails."""
    monkeypatch.setattr(demo, "DEMO_CUSTOMERS", DEMO)
    synthetic.load(pg_url, synthetic.generate(customers=3))
    owner = sa.create_engine(pg_url)
    with owner.begin() as conn:
        conn.execute(sa.text("""
            INSERT INTO users (firebase_uid, org_id, role, clearance, customer_id) VALUES
              ('uid-demo-1', :org, 'viewer', 0, 'cust-0001'),
              ('uid-demo-2', :org, 'admin', 2, NULL),
              ('uid-staff', :org, 'admin', 2, NULL)"""), {"org": synthetic.BANK_ORG})
    owner.dispose()
    demo_accounts.uids.update({"demo-cust-0001@finpilot.test": "uid-demo-1",
                               # misconfigured: cust-0002's demo email belongs to an admin row
                               "demo-cust-0002@finpilot.test": "uid-demo-2",
                               "demo-staff@finpilot.test": "uid-staff"})
    client.headers.pop("Authorization")  # a visitor isn't signed in
    return client


def test_a_demo_token_signs_in_as_that_read_only_customer(demo_bank, demo_accounts):
    response = demo_bank.post("/demo/sign-in", json={"customer_id": "cust-0001"})
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    me = demo_bank.get("/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["set_up"] and me["role"] == "viewer" and me["clearance"] == 0
    assert me["customer_id"] == "cust-0001"
    summary = demo_bank.get("/accounts/summary", headers={"Authorization": f"Bearer {token}"}).json()
    assert summary["balances"] and all(b["account_id"].startswith("cust-0001-") for b in summary["balances"])
    assert demo_accounts.minted == ["uid-demo-1"]


def test_no_token_for_staff_admin_or_any_non_demo_customer(demo_bank, demo_accounts):
    for customer in ("demo-staff", "staff", "cust-0003", "admin", "cust-0036"):
        response = demo_bank.post("/demo/sign-in", json={"customer_id": customer})
        assert response.status_code == 400, (customer, response.text)
    # A demo customer whose account is really an admin row: refused, not minted.
    response = demo_bank.post("/demo/sign-in", json={"customer_id": "cust-0002"})
    assert response.status_code == 503
    assert "token" not in response.json()
    assert demo_accounts.minted == []


def test_the_flag_turns_the_demo_sign_in_off(demo_bank, demo_accounts, monkeypatch):
    import config

    monkeypatch.setenv("DEMO_SIGNIN_ENABLED", "false")
    config.get_settings.cache_clear()
    response = demo_bank.post("/demo/sign-in", json={"customer_id": "cust-0001"})
    assert response.status_code == 404
    assert demo_accounts.minted == []


def test_demo_sign_ins_are_rate_limited(demo_bank, demo_accounts, monkeypatch):
    import config
    import deps

    monkeypatch.setenv("DEMO_SIGNIN_PER_CLIENT", "2")
    config.get_settings.cache_clear()
    deps.get_demo_limiter.cache_clear()
    visitor = {"X-Forwarded-For": "203.0.113.7"}
    codes = [demo_bank.post("/demo/sign-in", json={"customer_id": "cust-0001"}, headers=visitor).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]
    assert len(demo_accounts.minted) == 2
    # Another visitor still gets in.
    other = demo_bank.post("/demo/sign-in", json={"customer_id": "cust-0001"},
                           headers={"X-Forwarded-For": "198.51.100.4"})
    assert other.status_code == 200


def test_the_daily_question_cap_stops_ask_and_the_stream_with_a_friendly_message(demo_bank, monkeypatch):
    import config

    monkeypatch.setenv("DAILY_QUESTION_LIMIT", "2")
    config.get_settings.cache_clear()
    me = {"Authorization": "Bearer token:uid-demo-1"}
    for _ in range(2):
        assert demo_bank.post("/ask", json={"question": "hello"}, headers=me).status_code == 200
    over = demo_bank.post("/ask", json={"question": "hello"}, headers=me)
    assert over.status_code == 429
    assert over.json()["error"] == "daily_user_limit" and "limit of 2 questions" in over.json()["detail"]
    stream = demo_bank.post("/ask/stream", json={"question": "hello"}, headers=me)
    [event] = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")]
    assert event == {"type": "error", "kind": "daily_user_limit", "message": over.json()["detail"],
                     "retryable": False}
    # Another user's count is their own.
    assert demo_bank.post("/ask", json={"question": "hello"},
                          headers={"Authorization": "Bearer token:uid-staff"}).status_code == 200


def test_no_daily_cap_when_the_limit_is_zero(demo_bank, monkeypatch):
    import config

    monkeypatch.setenv("DAILY_QUESTION_LIMIT", "0")
    config.get_settings.cache_clear()
    me = {"Authorization": "Bearer token:uid-demo-1"}
    assert all(demo_bank.post("/ask", json={"question": "hello"}, headers=me).status_code == 200
               for _ in range(3))
