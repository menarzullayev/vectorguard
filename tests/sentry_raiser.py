"""A function that fails with a token, a user name and init data in its locals (Sentry test input).

It lives in its own module so the Sentry event carries this file's source lines and nothing else.
"""


def raise_with_locals(token: str, user_name: str, init_data: str, text: str) -> None:
    raise RuntimeError("handler failed")
