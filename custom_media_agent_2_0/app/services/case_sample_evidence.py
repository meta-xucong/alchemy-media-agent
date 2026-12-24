"""Offline evidence from the actual published sample, independent of its search description."""
from __future__ import annotations

import numpy as np
from PIL import Image

from app.services import case_vectors as vectors
from app.services.evolink_search_terms import SUBJECT_LABELS


def _profile(pixels):
    """Look for repeated seams or gutters spanning the perpendicular axis.

    Work in fractions of a cell, allowing outer whitespace, captions and thin
    separators. A high-texture patch is not a cut unless it stands out from
    nearby columns. Likewise a flat sky alone cannot prove multiple cells.
    """
    # Adjacent and two-pixel differences also pick up a narrow divider
    # separating similar colours. Measure support along the *whole* line.
    step = np.abs(np.diff(pixels, axis=1)).mean(axis=2)
    across = np.abs(pixels[:, 2:] - pixels[:, :-2]).mean(axis=2)
    edge = np.maximum(across, np.maximum(step[:, :-1], step[:, 1:]))
    line = np.minimum(edge / 36, 1).mean(axis=0)
    spread = pixels.std(axis=0).mean(axis=1)[1:-1]
    return line, spread


def _cuts(profile, count):
    line, spread = profile
    size = (line.size + 2) / count
    scores = []
    for k in range(1, count):
        pos = round(k * size) - 1
        radius = round(size * .14)
        cut = slice(pos-radius, pos+radius+1)
        region = slice(pos-3*radius, pos+3*radius+1)
        # Edge contrast relative to the available headroom, and a blank
        # gutter relative to the typical variation inside the adjacent cells.
        floor = np.median(line[region])
        seam = (line[cut].max() - floor) / max(.2, 1 - floor)
        typical = np.median(spread[region])
        gutter = (typical - spread[cut].min()) / max(24, typical)
        scores.append(max(seam, gutter))
    return min(scores), np.mean(scores)


def _repeated(pixels, count):
    # Panels can share a continuous-looking background. Check whether the
    # same geometry repeats after one cell, rather than at arbitrary shifts.
    step = pixels.shape[1] / count

    def delta(fraction):
        shift = round(step * fraction)
        return np.abs(pixels[:, shift:] - pixels[:, :-shift]).mean()

    return delta(1) < .8 * min(delta(.5), delta(1.5))


def _main_block(frame):
    """Isolate a dominant photo block surrounded by page margins / UI.

    Sparse text can sit above or below it. A small detail inside a busy
    photograph or an arbitrary crop of a larger collage is not a block.
    """
    border = np.vstack((frame[0], frame[-1], frame[:, 0], frame[:, -1]))
    background = np.median(border, axis=0)
    if (np.abs(border - background).max(axis=1) < 24).mean() < .6:
        return None
    foreground = np.abs(frame - background).max(axis=2) > 24

    def dominant(profile):
        active = np.flatnonzero(profile > .5)
        if not active.size:
            return slice(0, 0)
        groups = np.split(active, np.flatnonzero(np.diff(active) > len(profile) * .04) + 1)
        region = max(groups, key=len)
        return slice(region[0], region[-1] + 1)

    rows = dominant(foreground.mean(axis=1))
    if rows.stop - rows.start < .35 * len(frame):
        return None
    cols = dominant(foreground[rows].mean(axis=0))
    if cols.stop - cols.start < .6 * frame.shape[1]:
        return None
    return frame[rows, cols]


def _subdivided(axis, count):
    # A 4-column sheet also has a centre seam. Supporting all four
    # subdivisions rules out a standalone two-column layout.
    return any(other > count and other % count == 0 and weakest >= .7
               for other, (weakest, _) in axis.items())


def _unambiguous(axis, count):
    # A single middle cut can coexist with other repeated dividers, e.g.
    # captions running across each panel. Do not infer an unspecified
    # count if multiple plausible readings exist.
    return all(count % other == 0 or weakest < min(.7, axis[count][1])
               for other, (weakest, _) in axis.items())


def grid_geometry(image: Image.Image) -> tuple[str, bool]:
    """Return columns × rows and whether they stand alone without a stated count."""
    frame = np.asarray(image.resize((320, 320), Image.Resampling.BILINEAR), dtype=np.float32)

    def inspect(region, *, inset=False):
        axes = [{n: _cuts(profile, n) for n in (2, 3, 4, 5, 6)}
                for profile in (_profile(region), _profile(region.transpose(1, 0, 2)))]
        choices = []
        for cols, rows in ((2, 2), (2, 3), (3, 2), (3, 3), (4, 4)):
            x_min, x = axes[0][cols]
            y_min, y = axes[1][rows]
            if _subdivided(axes[0], cols) or _subdivided(axes[1], rows):
                continue
            # Require evidence on both axes, including the weakest interior
            # boundary. Prefer a complete lattice to one of its sub-divisions.
            if min(x_min, y_min) >= .34 and min(x, y) >= .45 and (x + y) / 2 >= (.8 if inset else .64):
                unique = (not inset and max(cols, rows) > 2 and _unambiguous(axes[0], cols)
                          and _unambiguous(axes[1], rows))
                choices.append((x + y + .08 * (cols + rows), f"{cols}x{rows}", unique))
            elif not inset and max(x, y) > .5 and min(x, y) > .15:
                small = region[::4, ::4]
                if _repeated(small, cols) and _repeated(small.transpose(1, 0, 2), rows):
                    choices.append((1.5, f"{cols}x{rows}", False))
        return max(choices, default=(0, "", False))

    best, shape, unique = inspect(frame)
    # A repeated panel block may have one separate heading / hero band.
    # Only consider an inset below a strong divider, never arbitrary crops.
    horizontal = _profile(frame.transpose(1, 0, 2))
    for start in (80, 160):
        if start == 160 and _cuts(horizontal, 2)[0] < .6:
            continue
        line, spread = horizontal
        band = slice(start-10, start+10)
        if line[band].max() < .8 and spread[band].min() > .25 * np.median(spread):
            continue
        score, candidate, _ = inspect(frame[start:], inset=True)
        if score > best + .1:
            best, shape, unique = score, candidate, False
    block = _main_block(frame)
    if block is not None and block.shape != frame.shape:
        score, candidate, _ = inspect(block, inset=True)
        if score > best + .1:
            shape, unique = candidate, False
    return shape, bool(unique)


def _encode(texts):
    batches = []
    for start in range(0, len(texts), 24):
        batch = vectors.encode_text(texts[start:start + 24], labels=True)
        if batch is None:
            return None
        batches.append(batch)
    return np.vstack(batches)


def _standardize(scores):
    # Remove the photo's general affinity for text, then account for each
    # phrase's baseline across the catalog. Generic words often score highly
    # on almost every photo. The floor bounds small/near-uniform catalogs.
    scores = scores - scores.mean(axis=1, keepdims=True)
    return (scores - scores.mean(axis=0)) / np.maximum(.01, scores.std(axis=0))


def calibrate(vision, captions):
    """Compare real images to concept labels and their own short English title.

    Run only at publication. Keep a sparse set of corroborated concepts and a
    scalar for caption comparison. No subject inferred here creates a new
    literal match. Equal bitmaps receive the same concept evidence.
    """
    terms = list(SUBJECT_LABELS)
    labels = [template.format(SUBJECT_LABELS[t])
              for template in ("{}", "a photo of {}", "a design featuring {}") for t in terms]
    phrases = _encode(labels)
    if phrases is None:
        return None
    probes = vectors.unit(phrases.reshape(3, len(terms), -1).sum(axis=0))
    support = _standardize(vision @ probes.T)
    # Calculate only the diagonal of the standardized image/title matrix.
    # Bounded memory even when the number of catalog entries grows.
    titles = _encode(captions)
    if titles is None:
        return None
    titles -= titles.mean(axis=0)
    centered = vision - vision.mean(axis=0)
    covariance = centered.T @ centered / len(vision)
    variance = np.sum((titles @ covariance) * titles, axis=1)
    fit = np.sum(centered * titles, axis=1) / np.sqrt(np.maximum(.0001, variance))
    return [(frozenset(terms[j] for j in np.flatnonzero(scores >= 1.5)), float(value))
            for scores, value in zip(support, fit, strict=True)]
