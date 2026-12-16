from __future__ import annotations

from app.repositories import repository
from app.schemas import CreateImageJobRequest, CreateSessionRequest, MessageRequest, MessageResponse, Session
from app.services.utils import make_id, now_iso


VIDEO_PLATFORM_MIGRATION_NOTICE = "视频生成已迁移到 aiself 首页的独立平台，请前往 aiself 首页使用；Alchemy 仅支持图片生成。"


def create_session(request: CreateSessionRequest, *, veyra_user_id: int | None = None, session_id: str | None = None) -> Session:
    return repository.save_session(
        Session(
            id=session_id or make_id("ses"),
            project_id=request.project_id,
            title=request.title,
            orchestration_mode=request.orchestration_mode,
            created_at=now_iso(),
            veyra_user_id=veyra_user_id,
        ),
        create_only=session_id is not None,
    )


def message_image_request(session_id: str, request: MessageRequest) -> CreateImageJobRequest | None:
    """Only the caller's explicit target authorizes a paid submission."""
    if request.target != "image":
        return None
    # Never allow preferences to redirect the session, change assets or replace the order key.
    options = ("count", "size", "size_mode", "quality", "output_format", "background",
               "moderation", "output_compression", "provider_preference", "work_intensity")
    return CreateImageJobRequest(
        session_id=session_id, prompt=request.text, asset_ids=request.asset_ids,
        idempotency_key=request.idempotency_key,
        **{name: request.preferences[name] for name in options if name in request.preferences},
    )


def message_response(request: MessageRequest, job_id: str | None, *, english: bool) -> MessageResponse:
    if job_id:
        text = "Image task accepted. Check its status using job_ids[0]." if english else "已受理图片生成任务，请按返回的任务编号查询进度。"
    elif request.target == "video" or (request.target == "auto" and
                                       ("视频" in request.text or "video" in request.text.lower())):
        text = "Video generation has moved to aiself." if english else VIDEO_PLATFORM_MIGRATION_NOTICE
    elif request.target == "revise":
        text = ("No job created. Use /v1/image/jobs/{job_id}/revise with the original output ID."
                if english else "未创建任务。请用原图编号调用 /v1/image/jobs/{job_id}/revise 改图。")
    elif request.target == "batch":
        text = ("No job created. Confirm the image count, then use /v1/image/jobs with count."
                if english else "未创建任务。请先确认张数，再通过 /v1/image/jobs 的 count 指定数量。")
    else:
        text = ('No job created. Only send target="image" after the user confirms paid generation.'
                if english else '未创建任务。如需生图，请先确认付费，再明确传入 target="image"。')
    return MessageResponse(message_id=make_id("msg"), assistant_text=text, job_ids=[job_id] if job_id else [])
