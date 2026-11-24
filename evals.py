from agent import fetch_page
CASES = [
    ("https://paulgraham.com/startupideas.html", "startup"),
    ("https://x.com/AmitSha77280075/status/2119724012758863961", "Anthropic"),
    ("https://github.com/anthropics/anthropic-sdk-python", "SDK"),
]
for url, must_contain in CASES:
    out = fetch_page(url)
    print("PASS" if must_contain.lower() in out.lower() else "FAIL", url)
