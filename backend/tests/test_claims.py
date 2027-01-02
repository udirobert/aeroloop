"""Claims register integrity: the site may not use pre-truth strength phrases
beyond what the register supports. Proof-before-inference, applied to the
site itself (docs/design/review-2027-01.md, decision D2).

The scan renders the public pages offline and fails if a strength phrase
("scored on future data the correction never tuned on" etc.) appears anywhere
except pages whose job is to explain the register itself (claims, subnet
evidence — where the phrase describes the mechanism, pending evidence).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import claims as claims_mod  # noqa: E402

FRONTEND = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend")

# pages allowed to use strength phrases: they describe the mechanism itself,
# with the register labelling the evidence as pending/planned rather than proven
MECHANISM_PAGES = {"subnet-evidence.html", "llms.txt"}


def _frontend_pages():
    return [f for f in os.listdir(FRONTEND) if f.endswith((".html", ".txt"))]


def test_register_shape():
    reg = claims_mod.register()
    assert reg["claims"], "register must not be empty"
    ids = set()
    for c in reg["claims"]:
        assert c["id"] not in ids
        ids.add(c["id"])
        assert c["evidence_class"] in reg["evidence_classes"], c["id"]
        assert c["status"].split(" ")[0] in ("proven", "partial", "pending", "planned"), c["id"]
        assert c["claim"] and c["detail"], c["id"]


def test_register_page_renders_all_claims():
    import html as html_mod
    page = claims_mod.render_page()
    for c in claims_mod.register()["claims"]:
        assert html_mod.escape(c["claim"]) in page, f"claim {c['id']} missing from rendered page"


def test_strength_phrases_not_overclaimed_in_frontend():
    """No public page may claim pre-truth strength for the audit corpus.

    The honest retrospective phrasing is fine; the forbidden thing is the
    bare strength claim that the December 2026 review found unsupported."""
    violations = []
    for page in _frontend_pages():
        if page in MECHANISM_PAGES:
            continue
        text = open(os.path.join(FRONTEND, page), encoding="utf-8").read().lower()
        for phrase in claims_mod.STRENGTH_PHRASES:
            needle = phrase.rstrip("<")  # markup-variant phrases match on their text core
            if needle in text:
                violations.append(f"{page}: '{needle}'")
    assert not violations, (
        "pre-truth strength phrases found in pages the register does not back:\n  "
        + "\n  ".join(violations)
        + "\nfix the copy or earn the evidence — see docs/design/review-2027-01.md")


def test_pending_claims_have_checkable_dates():
    for c in claims_mod.register()["claims"]:
        if c["status"].startswith(("pending", "partial")):
            assert c.get("checkable_when"), f"{c['id']} is {c['status']} but has no checkable_when"
