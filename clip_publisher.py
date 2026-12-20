"""Destination-aware publishing adapter for verified clip exports.

The adapter never guesses an upload outcome. A destination is called "published"
only when the platform returns an ID and the durable publication order is shipped.
"""

from pathlib import Path

import clip_publication as publication


DESTINATIONS = {"youtube", "instagram"}
EXPORT_SCOPE = "publish_youtube"
POLICY_SCOPE = "publish_auto_clips"
SCOPES = {EXPORT_SCOPE, POLICY_SCOPE}


def _result(destination, status, platform_id="", reason=""):
    return {"destination": destination, "status": status,
            "platform_id": str(platform_id or "")[:128], "reason": str(reason or "")[:1000]}


def _policy(value, channel, source):
    """A standing owner decision, never an approval invented by the pipeline."""
    if not isinstance(value, dict):
        return None
    if value.get("authorized") is not True or value.get("scope") != POLICY_SCOPE:
        return None
    if str(value.get("channel_id") or "").strip() != channel:
        return None
    if str(value.get("source_sha256") or "") != source:
        return None
    actor = str(value.get("actor") or "").strip()
    if not actor:
        return None
    return {"actor": actor[:128], "scope": POLICY_SCOPE, "channel_id": channel,
            "source_sha256": source, "authorized_at": str(value.get("authorized_at") or "")[:64]}


def build_approvals(export_paths, policy, channel_id):
    """Bind a standing owner policy to the exact export bytes that exist right now."""
    channel = str(channel_id or "").strip()
    if not channel:
        raise publication.PublicationError("Set the exact YouTube channel ID before publishing")
    approvals = {}
    for export_path in export_paths:
        path = Path(export_path).expanduser().resolve()
        _receipt, source, export_digest = publication.verify_export_receipt(path)
        consent = _policy(policy, channel, source)
        if consent is None:
            raise publication.PublicationError(
                "The standing publish policy does not cover this export's channel and source")
        approvals[str(path)] = {**consent, "approved": True, "export_sha256": export_digest,
                                "basis": "standing_owner_policy"}
    return approvals


def _consent(approval, channel, source, export_digest):
    if not isinstance(approval, dict):
        return {"approved": False, "actor": "", "scope": ""}
    if approval.get("channel_id") != channel or approval.get("source_sha256") != source:
        return {"approved": False, "actor": "", "scope": ""}
    if approval.get("export_sha256") != export_digest:
        return {"approved": False, "actor": "", "scope": ""}
    return {
        "approved": approval.get("approved") is True and approval.get("scope") in SCOPES,
        "channel_id": channel,
        "source_sha256": source,
        "export_sha256": export_digest,
        "actor": approval.get("actor", ""),
        "scope": approval.get("scope", ""),
        "basis": str(approval.get("basis") or "per_export_approval")[:64],
        "approved_at": approval.get("approved_at") or approval.get("authorized_at") or "",
    }


def _youtube(export_path, approvals, channel, service, uploader):
    receipt, source, export_digest = publication.verify_export_receipt(export_path)
    if not channel:
        return _result("youtube", "blocked", reason="Set the exact YouTube channel ID before publishing")
    consent = _consent(approvals.get(str(export_path)), channel, source, export_digest)
    if not consent["approved"]:
        return _result("youtube", "refused", reason="This exact export was not approved for YouTube publication")
    order = publication.create_order(channel, source, export_digest, consent=consent,
                                     export_path=str(export_path), title=receipt["edit"]["title"])
    if order["state"] == "shipped":
        return _result("youtube", "published", order.get("video_id", ""), "Durable proof already exists")
    if order["state"] == "uncertain":
        return _result("youtube", "uncertain", order.get("video_id", ""), "Reconcile the prior attempt before publishing again")
    claim = publication.claim_export(channel, export_path)
    try:
        publication.verify_claim(claim, export_path)
        video_id = uploader(service, str(export_path), receipt, claim)
        shipped = publication.get_order(channel, source, export_digest) or {}
        if shipped.get("state") != "shipped":
            shipped = publication.complete_export(claim, video_id)
        elif video_id and str(video_id) != str(shipped.get("video_id") or ""):
            return _result("youtube", "uncertain", shipped.get("video_id", ""),
                           f"Uploader returned {video_id} but the ledger ships {shipped.get('video_id')}")
    except Exception as exc:
        try:
            order = publication.fail_export(claim, error=f"{type(exc).__name__}: {exc}")
        except Exception:
            order = {"state": "uncertain"}
        status = "uncertain" if order.get("state") == "uncertain" else "failed"
        return _result("youtube", status, order.get("video_id", ""), f"{type(exc).__name__}: {exc}")
    return _result("youtube", "published", shipped.get("video_id", "") or video_id)


def publish(export_paths, approvals, channel_id, destinations=("youtube",), *,
            youtube_service=None, youtube_uploader=None):
    """Publish each verified export independently to each requested destination."""
    destinations = list(dict.fromkeys(destinations))
    if not isinstance(export_paths, list) or not 1 <= len(export_paths) <= 10:
        raise publication.PublicationError("Choose between one and ten exports")
    if not isinstance(approvals, dict):
        raise publication.PublicationError("Byte-bound export approvals are required")
    if not destinations or any(item not in DESTINATIONS for item in destinations):
        raise publication.PublicationError("Only youtube and instagram destinations are defined")
    if "instagram" in destinations:
        raise publication.PublicationError("Instagram publication is not wired; no Reel was created")
    if "youtube" in destinations:
        if youtube_uploader is None:
            import upload_engine
            youtube_service = youtube_service or upload_engine.get_authenticated_service()
            youtube_uploader = lambda service, path, receipt, claim: upload_engine.upload_video(
                service, path, receipt["edit"]["title"][:100],
                "Auto-clipped from the approved source in this project.\n"
                f"Source SHA256: {receipt['source_id']}\n"
                f"Export SHA256: {receipt['output_sha256'][receipt['files'][0]]}",
                tags=None, publication_claim=claim)
    normalized_approvals = {str(Path(key).expanduser().resolve()): value for key, value in approvals.items()}
    results = []
    for export_path in export_paths:
        path = Path(export_path).expanduser().resolve()
        if path.suffix.lower() != ".mp4":
            raise publication.PublicationError("Publication requires the video file, not a sidecar")
        try:
            result = _youtube(path, normalized_approvals, str(channel_id or "").strip(),
                              youtube_service, youtube_uploader)
        except publication.PublicationError as exc:
            result = _result("youtube", "blocked", reason=str(exc))
        results.append({"export": str(path), "destinations": [result]})
    return results


def status(export_path, channel_id):
    """Read the durable YouTube state for one export without contacting the network."""
    try:
        receipt, source, export_digest = publication.verify_export_receipt(export_path)
    except publication.PublicationError as exc:
        return _result("youtube", "blocked", reason=str(exc))
    try:
        order = publication.get_order(channel_id, source, export_digest)
    except publication.PublicationError as exc:
        return _result("youtube", "unrecorded", reason=str(exc))
    if order is None:
        return _result("youtube", "unrecorded")
    status = {"shipped": "published", "intent": "waiting", "uncertain": "uncertain"}.get(order["state"], order["state"])
    return _result("youtube", status, order.get("video_id", ""), order.get("reason", ""))
