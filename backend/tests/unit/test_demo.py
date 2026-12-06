"""demo.py's pure parts: who may get a demo token, the sign-in rate limiter
and the client key. The endpoint itself: tests/integration/test_demo_api.py."""
from demo import DEMO_CUSTOMERS, RateLimiter, client_key, refusal

CUSTOMER = {"active": True, "org_id": "bank", "role": "viewer", "clearance": 0, "customer_id": "cust-0036"}


def test_a_token_only_for_an_active_read_only_demo_customer_row():
    assert refusal("cust-0036", CUSTOMER) is None
    assert refusal("cust-0001", {**CUSTOMER, "customer_id": "cust-0001"}) == "not a demo customer"
    assert refusal("demo-staff", CUSTOMER) == "not a demo customer"
    assert refusal("cust-0036", None) == "no user row"
    assert refusal("cust-0036", {**CUSTOMER, "active": False}) == "not set up"
    assert refusal("cust-0036", {**CUSTOMER, "org_id": None}) == "not set up"
    # The demo email pointed at a staff or admin row: never minted.
    assert refusal("cust-0036", {**CUSTOMER, "role": "admin", "customer_id": None})
    assert refusal("cust-0036", {**CUSTOMER, "role": "editor"})
    assert refusal("cust-0036", {**CUSTOMER, "clearance": 2})
    assert refusal("cust-0036", {**CUSTOMER, "customer_id": "cust-0019"}) == "a different customer"


def test_the_demo_customers_are_customers_only():
    assert DEMO_CUSTOMERS == ("cust-0036", "cust-0019", "cust-0011")
    assert all(c.startswith("cust-") for c in DEMO_CUSTOMERS)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_the_rate_limiter_caps_each_client_per_window_and_the_instance_per_hour():
    clock = Clock()
    limiter = RateLimiter(per_client=2, window_s=600, per_instance=3, clock=clock)
    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")  # the client's window is full
    assert limiter.allow("b")
    assert not limiter.allow("c")  # the instance's hour is full
    clock.now += 601
    assert not limiter.allow("a")  # the client's window cleared, the instance's hour hasn't
    clock.now += 3000
    assert limiter.allow("a") and limiter.allow("c")


def test_the_client_key_is_the_first_forwarded_address():
    assert client_key("203.0.113.7, 10.0.0.1", "10.0.0.9") == "203.0.113.7"
    assert client_key(None, "10.0.0.9") == "10.0.0.9"
    assert client_key("", None) == "unknown"
