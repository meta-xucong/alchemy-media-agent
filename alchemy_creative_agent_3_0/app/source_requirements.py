"""Separate input-dependent edits from continuity between new outputs."""
from __future__ import annotations

import re
from typing import Any

SOURCE_IMAGE_REQUIRED = "source_image_required"


def has_bound_source(summary: dict[str, Any] | None, *, legacy_inputs: bool) -> bool:
    """A frozen standard job supersedes suggestions and stale project history."""
    if isinstance(summary, dict):
        if summary.get("project_mode") == "standard" and "has_direct_reference_inputs" in summary:
            return summary["has_direct_reference_inputs"] is True or summary.get("has_explicit_continuity_anchor") is True
        if any(type(summary.get(k)) is int and summary[k] > 0 for k in (
            "logical_continuity_reference_count", "logical_mode_input_count", "physical_provider_reference_count",
        )):
            return True
    return legacy_inputs


# Only unambiguous edit commands are decided before planning. Format names,
# image counts, shared subjects and stylistic references alone imply no input.
_ARTIFACT = r"(?:图像|图片|原图|原稿|原片|照片|相片|插画|海报|设计稿|画稿|封面|素材|参考图|图)"
_ORIGINAL = rf"(?:原图|原稿|原片|源文件|(?:这张|该|这份|已有的?|(?:我|已)?上传的?|所附的?|原始的?|原){_ARTIFACT})"
_EN_ARTIFACT = r"(?:artwork|design|poster|photo(?:graph)?|image|illustration|file|attachment|cover|logo)\b"
_EDIT = re.compile(
    rf"^(?:请|帮我|请帮我)?\s*(?:(?:把|将|对)\s*(?:{_ORIGINAL}|(?:正?方形|横版|竖版)?{_ARTIFACT})"
    r"[^。！？\n]{0,32}?(?:适配|转成|改成|修改|改为|重新设计|裁剪|裁切|调整|替换|换成|去掉|去除|修复|抠图|扩图|重排|改尺寸)"
    rf"|(?:编辑|修改|裁剪|裁切|修复|放大|重排|调整|适配|基于|按(?:照)?|在|使用|沿用|保留)\s*{_ORIGINAL})"
    r"|^(?:please\s+)?(?:(?:adapt|edit|resize|reformat|retouch|crop|convert|rework|restore|modify)\s+"
    r"(?:(?:the|this|my|our|attached|uploaded|existing|original|source|provided|previous)\s+)+"
    r"|(?:use|using|based on)\s+(?:(?:the|my|our)\s+)?(?:this|attached|uploaded|existing|original|provided|previous)\s+)"
    rf"(?:(?:square|portrait|landscape)\s+)?{_EN_ARTIFACT}",
    re.I,
)
_CREATE_FIRST = re.compile(
    r"从零|从头(?:画|做|设计|创作)|无需(?:原图|原稿|参考图)|(?:先|独立)(?:创作|生成|设计|绘制)|"
    r"\bfrom scratch\b|\bwithout (?:an? |the )?(?:reference|source|original)\b", re.I,
)
_QUOTED = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"')


def requests_existing_source(text: str) -> bool:
    command = _QUOTED.sub("", text).strip()
    return bool(_EDIT.search(command) and not _CREATE_FIRST.search(command))


# Compatibility for signed plans that deferred rendering in prose instead
# of reporting the missing input in the existing semantic profile.
_DEFERRED = re.compile(
    r"(?:尚未|未|没有)(?:收到|提供|上传|附上)(?:所需的?|对应的?)?"
    rf"(?:原图|原稿|源文件|原始(?:正?方形|横版|竖版)?{_ARTIFACT})"
    r"|(?:须待|需先|必须先|请先)(?:提供|取得|上传)?(?:原图|原稿|源文件|参考图)"
    r"|\b(?:the )?(?:source|original|reference|input) (?:image|photo|design|artwork|file|poster) "
    r"(?:(?:is|was|has been) (?:not provided|not supplied|missing|unavailable)|has not been (?:provided|uploaded))\b"
    r"|\b(?:wait for|please upload) (?:the )?(?:original|source|reference) (?:image|file|artwork|photo)\b", re.I,
)


def defers_to_missing_source(text: str) -> bool:
    body = _QUOTED.sub("", text)
    return bool(_DEFERRED.search(body) and not _CREATE_FIRST.search(body))
