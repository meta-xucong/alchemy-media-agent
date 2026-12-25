"""Local V2 retrieval encoders. No network or user image storage on the request path."""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import os
from functools import lru_cache
from pathlib import Path
from threading import BoundedSemaphore

import numpy as np
from PIL import Image, ImageOps

from app.config import settings
from app.services.case_search_timing import mark

CLIP = "clip-vit-base-patch32"
MINILM = "paraphrase-multilingual-MiniLM-L12-v2"
# Xenova ONNX exports. Only the offline index builder needs the CLIP text tower.
REVISIONS = {CLIP: "6b7c523703ae26e39be4b03774966f8571c7f523", MINILM: "2c4055b12046f11709e9df2c122e59ffbdc2f900"}
WEIGHTS = {
    "vision": (CLIP, "vision_model_quantized.onnx", "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"),
    "labels": (CLIP, "text_model_quantized.onnx", "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a"),
    "language": (MINILM, "model_quantized.onnx", "66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc"),
    "tokenizer": (MINILM, "tokenizer.json", "b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441"),
    "label_tokenizer": (CLIP, "tokenizer.json", "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd"),
}
_ENCODER_SLOT = BoundedSemaphore(1)


def model_root() -> Path:
    return Path(os.getenv("V2_SEARCH_MODELS") or settings.data_dir / "case_search_models")


def unit(array):
    return array / np.maximum(np.linalg.norm(array, axis=-1, keepdims=True), 1e-8)


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@lru_cache(maxsize=5)
def _load(root: Path, kind: str):
    model, name, checksum = WEIGHTS[kind]
    path = root / model / name
    if not path.is_file():
        return None
    if digest(path) != checksum:
        raise ValueError(f"Incorrect V2 search file: {name}")
    if name.endswith(".json"):
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(path))
        tokenizer.enable_truncation(max_length=77 if model == CLIP else 96)
        tokenizer.enable_padding(pad_id=1 if model == MINILM else 49407)
        return tokenizer
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def encode_text(texts: list[str], *, labels=False) -> np.ndarray | None:
    with _ENCODER_SLOT:
        mark("queue")
        root = model_root()
        tokenizer = _load(root, "label_tokenizer" if labels else "tokenizer")
        if tokenizer is None:
            return None
        encoder = _load(root, "labels" if labels else "language")
        if encoder is None:
            return None
        tokens = tokenizer.encode_batch(texts, is_pretokenized=False)
        ids = np.array([row.ids for row in tokens], dtype=np.int64)
        mask = np.array([row.attention_mask for row in tokens], dtype=np.int64)
        values = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        output = encoder.run(None, {item.name: values[item.name] for item in encoder.get_inputs()})[0]
        if output.ndim == 3:
            output = (output * mask[:, :, None].astype(np.float32)).sum(axis=1)
        return unit(output)


def encode_vision(image: Image.Image) -> np.ndarray | None:
    with _ENCODER_SLOT:
        mark("queue")
        encoder = _load(model_root(), "vision")
        if encoder is None:
            return None
        square = ImageOps.fit(image, (224, 224), method=Image.Resampling.BICUBIC)
        pixels = np.asarray(square, dtype=np.float32) / 255
        pixels = (pixels - np.array([.48145466, .4578275, .40821073], np.float32)) / np.array(
            [.26862954, .26130258, .27577711], np.float32)
        return unit(encoder.run(["image_embeds"], {"pixel_values": pixels.transpose(2, 0, 1)[None]})[0][0])


class InvalidSearchImage(ValueError):
    pass


def decode_image(data: bytes, *, sample: bool = False) -> Image.Image:
    try:
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as src:
            if src.width * src.height > (40_000_000 if sample else 4_194_304) or getattr(src, "is_animated", False):
                raise InvalidSearchImage()
            src.draft("RGB", (640, 640))
            src.thumbnail((640, 640))
            return ImageOps.exif_transpose(src).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise InvalidSearchImage() from error


def query_image(encoded: str) -> Image.Image:
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise InvalidSearchImage() from None
    if len(data) > 512 * 1024:
        raise InvalidSearchImage()
    return decode_image(data)


def color_grid(image: Image.Image) -> np.ndarray:
    """Keep absolute color by position, lost in the normalized histogram and edge tiles."""
    return np.asarray(image.resize((16, 16), Image.Resampling.BILINEAR), dtype=np.uint8)


def matches_colors(query: np.ndarray, sample: np.ndarray) -> bool:
    # Accept small recompression errors, not just the same palette. Require
    # both global and local agreement, with enough contrast to be distinctive.
    error = query.astype(np.float32) - sample
    return bool(np.abs(error).max() <= 16 and np.mean(error ** 2) <= 2.55 ** 2
                and np.mean(sample.var(axis=(0, 1))) >= 8 ** 2)


def appearance(image: Image.Image) -> tuple[np.ndarray, set[str]]:
    """Whole-frame palette and spatial ink distribution complement CLIP's center crop."""
    frame = image.resize((64, 64), Image.Resampling.BILINEAR)
    hsv = np.asarray(frame.convert("HSV"), dtype=np.int32)
    hue, sat, val = hsv.transpose(2, 0, 1)
    chroma = (sat > 43) & (val > 45)
    bins = np.where(chroma, ((hue + 11) * 12 // 256) % 12, 12 + val // 64)
    hist = np.bincount(bins.ravel(), minlength=16) / bins.size
    gray = np.asarray(frame.convert("L"), dtype=np.float32) / 255
    ink = np.abs(np.diff(gray, axis=0, prepend=gray[:1])) + np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    def tiles(x):
        return x.reshape(8, 8, 8, 8).mean(axis=(1, 3)).ravel()
    descriptor = np.concatenate((np.sqrt(hist), .55 * unit(tiles(gray) - .5), .65 * unit(tiles(ink))))
    tags = set()
    for color, positions in {"red": [0, 11], "orange": [1], "yellow": [2], "green": [3, 4, 5],
                             "blue": [6, 7, 8], "purple": [9, 10]}.items():
        if hist[positions].sum() >= .2:
            tags.add(color)
    if sat.mean() < 49:
        tags.add("muted")
    if gray.mean() > .72:
        tags.add("light")
    if gray.mean() < .33:
        tags.add("dark")
    if np.mean((hue >= 13) & (hue <= 38) & (sat >= 15) & (sat < 75) & (val > 198)) > .23:
        tags.add("cream")
    return unit(descriptor).astype(np.float32), tags
