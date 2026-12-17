"""Decide whether the request needs one designated canvas, before planning.

The count, roles and order of reference files never select an edit target.
Preserving source information is handled independently by asset binding.
"""
import re


_IMAGE = (
    r"(?:原图|原照片|已有图片|现有图片|(?:已)?上传的(?:图片|照片)|"
    r"(?:这张|上一张|第[一二三四五六七八九十\d]+张)(?:图(?:片)?|照片|海报)?|图[一二三四五六七八九十\d]+)"
)
_PHOTO = (
    r"\b(?:(?:the|my|this|that)\s+)?(?:original|existing|previous|attached|uploaded|first|second|third)"
    r"\s+(?:image|photo|poster|picture)\b|\b(?:this|that) (?:image|photo|poster|picture)\b"
)
_CHANGE = r"(?:修改|改动|更改|调整|优化|编辑|替换|修正|校正|重绘|修复|删掉|去掉|移除|改)"
_RESULT = r"(?:改成|改为|换成|替换为|改小|改大|放大|缩小)"
_EDIT = r"\b(?:edit|adjust|improve|replace|retouch|change|remove|modify|resize|correct)\b"
_NEGATED = re.compile(
    r"(?:不要|无需|禁止|请别|(?<![\u4e00-\u9fff])别|不必|不用|不需要|\bdo not\b|\bdon't\b|\bnever\b)"
    r"[^，,。.;；!！?？\n]*", re.I,
)
# "Change A to B" edits A. B provides content even if B is an original.
_EDIT_TARGET = re.compile(
    rf"(?<!不){_CHANGE}(?:一下|下)?{_IMAGE}|"
    rf"(?:在|对){_IMAGE}(?:的?基础上|上|进行|里|中)(?:直接|仅|只)?{_CHANGE}|"
    rf"{_IMAGE}(?:作为|当作|做|为)底图|(?:{_PHOTO})\s+as\s+(?:(?:the|a)\s+)?base\b|"
    rf"{_IMAGE}[^，,。；;\n]{{0,12}}?{_RESULT}|"
    rf"{_EDIT}\s+(?:{_PHOTO})|{_EDIT}[^.,;!?\n]{{1,48}}\b(?:on|in|of)\s+(?:{_PHOTO})", re.I,
)
_NEW_FRAME = re.compile(
    r"从头|从零|生成|新建|合成|绘制|创作|制作|重新设计|按模板|"
    r"\b(?:create|design|generate|compose|combine|draw|make)\b", re.I,
)
_LOCAL_CHANGE = re.compile(
    rf"{_CHANGE}(?:一下|下)?(?:图片|照片|图)(?:中|里|内|上)的?(?:文字|文案|标题|字体)|"
    rf"(?:图片|照片|图)(?:中|里|内|上)的?(?:文字|文案|标题|字体).{{0,6}}{_CHANGE}"
)
# A preservation clause can describe a reference. Only link an immediately
# adjoining edit instruction, never a verb elsewhere in the brief.
_KEEP_AND_EDIT = re.compile(
    rf"(?:保持|保留|沿用){_IMAGE}(?:的?(?:内容|构图|版式|布局))?(?:不变)?[，,\s]*(?:并|但)?"
    rf"(?P<only_cn>(?:仅|只)(?:需|要)?)?{_CHANGE}|"
    rf"\b(?:keep|preserve)\s+(?:{_PHOTO})(?:\s+(?:unchanged|intact))?[,\s]+(?:(?:and|but)\s+)?"
    rf"(?P<only_en>only\s+)?{_EDIT}", re.I,
)


def requests_existing_image_edit(prompt: str, *, template_locked: bool = False) -> bool:
    """Explicit operations on a source outweigh an output-format request.

    A selected case or new composition owns the frame for ambiguous wording.
    Merely keeping colors, identity, text or other details never implies editing.
    """
    text = _NEGATED.sub(" ", prompt)
    if _EDIT_TARGET.search(text):
        return True
    paired = _KEEP_AND_EDIT.search(text)
    if paired and (paired["only_cn"] or paired["only_en"]):
        return True
    if template_locked or _NEW_FRAME.search(text):
        return False
    return bool(paired or _LOCAL_CHANGE.search(text))
