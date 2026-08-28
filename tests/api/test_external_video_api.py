"""EXT-1: registering an asset rendered outside this system.

The behaviours pinned here are the ones whose absence would be silent: a
duplicate row per replay, a truncated URL written to the DB, and a
registration that arrives already publishable.
"""

VALID_SHA = "a" * 64
OTHER_SHA = "b" * 64


def _payload(**overrides):
    body = {
        "asset_url": "https://example.invalid/media/autoreel/2026-08-28/1/reel.reel.mp4",
        "sha256": VALID_SHA,
        "duration_s": 31.5,
        "external_source": "auto-reel",
    }
    body.update(overrides)
    return body


def test_register_external_video_creates_rendered_row(client):
    resp = client.post("/videos/external", json=_payload())
    assert resp.status_code == 201
    body = resp.json()
    assert body["origin"] == "external"
    assert body["script_id"] is None
    assert body["clip_id"] is None
    assert body["asset_url"] == _payload()["asset_url"]
    assert body["duration_s"] == 31.5
    # RENDERED, not APPROVED — registration is not approval.
    assert body["status"] == "rendered"
    assert body["render_status"] == "completed"


def test_replay_of_same_digest_returns_existing_row_with_200(client):
    """The producing workflow retries. A retry must converge on the same
    Video, not create a second one that could be published as a duplicate
    post."""
    first = client.post("/videos/external", json=_payload())
    assert first.status_code == 201

    second = client.post("/videos/external", json=_payload())
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


def test_replay_at_a_different_url_still_returns_the_same_row(client):
    """A re-run writes identical bytes to a fresh key (keys carry the run
    id), so the same digest legitimately arrives at a new URL."""
    first = client.post("/videos/external", json=_payload())
    second = client.post(
        "/videos/external",
        json=_payload(asset_url="https://example.invalid/media/autoreel/2026-08-28/2/reel.reel.mp4"),
    )
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    # The first URL is kept — it is the one anything downstream already holds.
    assert second.json()["asset_url"] == first.json()["asset_url"]


def test_distinct_digests_create_distinct_rows(client):
    first = client.post("/videos/external", json=_payload())
    second = client.post("/videos/external", json=_payload(sha256=OTHER_SHA))
    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]


def test_local_path_asset_url_is_rejected_at_registration(client):
    """publishing_service raises AssetNotPubliclyHosted for this, but only
    at publish time. Rejecting here makes the failure land on the step that
    caused it."""
    resp = client.post("/videos/external", json=_payload(asset_url="/app/var/media/reel.mp4"))
    assert resp.status_code == 422


def test_asset_url_longer_than_the_column_is_rejected_not_truncated(client):
    """videos.asset_url is String(500). Without this bound the DB truncates
    on write and the row holds a URL that resolves to nothing, with nothing
    raised anywhere."""
    too_long = "https://example.invalid/" + ("x" * 500)
    resp = client.post("/videos/external", json=_payload(asset_url=too_long))
    assert resp.status_code == 422


def test_malformed_digest_is_rejected(client):
    """A truncated or upper-case digest would miss the dedup lookup and
    create a second row for one asset."""
    assert client.post("/videos/external", json=_payload(sha256="a" * 63)).status_code == 422
    assert client.post("/videos/external", json=_payload(sha256=("A" * 64))).status_code == 422
    assert client.post("/videos/external", json=_payload(sha256="zz" + "a" * 62)).status_code == 422


def test_non_positive_duration_is_rejected(client):
    assert client.post("/videos/external", json=_payload(duration_s=0)).status_code == 422
    assert client.post("/videos/external", json=_payload(duration_s=-1.0)).status_code == 422


def test_registration_requires_auth(unauthenticated_client):
    resp = unauthenticated_client.post("/videos/external", json=_payload())
    assert resp.status_code == 401


def test_registered_video_cannot_be_published_before_review(client):
    """The registration credential must not be equivalent to a publish
    credential — the human review gate is what stands between them."""
    video = client.post("/videos/external", json=_payload()).json()

    account = client.post(
        "/accounts",
        json={"platform": "instagram", "handle": "test_account"},
    )
    assert account.status_code in (200, 201)

    resp = client.post(
        f"/videos/{video['id']}/publish",
        json={
            "account_id": account.json()["id"],
            "title": "t",
            "description": "d",
            "hashtags": [],
        },
    )
    assert resp.status_code == 409
    assert "approved" in resp.json()["detail"].lower()
