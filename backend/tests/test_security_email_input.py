"""
"Put a script in my username": the email address is the username.

Signup accepted <img/src=x/onerror=alert(1)>@x.co. The page shows emails with
textContent and the CSP blocks inline handlers, so it didn't run, but any
future screen, export or email that shows addresses would be one mistake away
from XSS. Signup now only accepts characters that real addresses use.
"""
import pytest

BAD_EMAILS = [
    "<img/src=x/onerror=alert(1)>@x.co",
    "<script>alert(1)</script>@x.co",
    "a@x.co<svg/onload=alert(1)>",
    "\"><b>hi</b>@x.co",
    "a'or'1'='1@x.co",
    "user@exa mple.com",
    "user@localhost",
    "user@x.c",
]
GOOD_EMAILS = ["jane.doe+hermes@example.com", "t_singh-12@msu.edu", "a@b.co"]


@pytest.mark.parametrize("email", BAD_EMAILS)
def test_signup_rejects_markup_and_malformed_emails(client, email):
    res = client.post("/api/auth/register", json={"email": email, "password": "password123"})
    assert res.status_code == 400, email


@pytest.mark.parametrize("email", GOOD_EMAILS)
def test_signup_accepts_normal_emails(client, email):
    res = client.post("/api/auth/register", json={"email": email, "password": "password123"})
    assert res.status_code == 201, email
