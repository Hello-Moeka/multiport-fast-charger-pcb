"""Vectorized NumPy 4K/SSAA Z-Buffer Rasterizer + SSAO + Studio Lighting + Crease Edges.

Computes exact per-pixel float32 depth with:
  - 2x Supersampling Anti-Aliasing (SSAA) + Lanczos downsampling
  - Screen-Space Ambient Occlusion (SSAO) over exact Z-buffer depths
  - Three-point studio Blinn-Phong shading + subtle rim highlight
  - Cached crease-edge extraction + two-pass translucent blending
"""
from __future__ import annotations

import collections
import math
import numpy as np
from PIL import Image

_CREASE_CACHE: dict[int, np.ndarray] = {}


def _project_ortho(pts: np.ndarray, pivot, yaw_deg: float, pitch_deg: float):
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    x = pts[..., 0] - pivot[0]
    y = pts[..., 1] - pivot[1]
    z = pts[..., 2] - pivot[2]
    x1 = x * cy - y * sy
    y1 = x * sy + y * cy
    y2 = y1 * cp - z * sp   # depth into screen (more negative = closer to camera)
    z2 = y1 * sp + z * cp   # screen up
    return x1, z2, y2


def _view_dir(yaw_deg: float, pitch_deg: float):
    """Unit vector pointing FROM scene TOWARD camera."""
    cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    cp, sp = math.cos(math.radians(pitch_deg)), math.sin(math.radians(pitch_deg))
    v = np.array([-sy * cp, -cy * cp, sp], dtype=np.float64)
    return v / np.linalg.norm(v)


def _extract_crease_edges(arr: np.ndarray, normals: np.ndarray, cos_thresh: float = 0.88):
    """Find edges between adjacent triangles whose normals differ by > ~28 deg (plus boundary edges)."""
    edge_tris = collections.defaultdict(list)
    q = np.round(arr, 3)
    for ti in range(len(arr)):
        v0 = (float(q[ti, 0, 0]), float(q[ti, 0, 1]), float(q[ti, 0, 2]))
        v1 = (float(q[ti, 1, 0]), float(q[ti, 1, 1]), float(q[ti, 1, 2]))
        v2 = (float(q[ti, 2, 0]), float(q[ti, 2, 1]), float(q[ti, 2, 2]))
        for a, b in ((v0, v1), (v1, v2), (v2, v0)):
            key = (a, b) if a < b else (b, a)
            edge_tris[key].append(ti)

    segs = []
    for (a, b), tlist in edge_tris.items():
        if len(tlist) == 1:
            segs.append((a, b))
        elif len(tlist) >= 2:
            n0 = normals[tlist[0]]
            for ti in tlist[1:]:
                if float(np.dot(n0, normals[ti])) < cos_thresh:
                    segs.append((a, b))
                    break
    if not segs:
        return np.empty((0, 2, 3), dtype=np.float64)
    return np.asarray(segs, dtype=np.float64)


def _rasterize_triangles_zbuf(
    img_buf: np.ndarray,
    zbuf: np.ndarray,
    px_x: np.ndarray,
    px_y: np.ndarray,
    vz: np.ndarray,
    cols: np.ndarray,
    alphas: np.ndarray | None = None,
    write_depth: bool = True,
):
    """Bounding-box vectorized triangle rasterizer into float32 Z-buffer."""
    H, W, _ = img_buf.shape
    x0, x1, x2 = px_x[:, 0], px_x[:, 1], px_x[:, 2]
    y0, y1, y2 = px_y[:, 0], px_y[:, 1], px_y[:, 2]
    z0, z1, z2 = vz[:, 0], vz[:, 1], vz[:, 2]

    area2 = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    valid = np.abs(area2) > 1e-4

    bx0 = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)).astype(np.int32), 0, W - 1)
    bx1 = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)).astype(np.int32), 0, W - 1)
    by0 = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)).astype(np.int32), 0, H - 1)
    by1 = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)).astype(np.int32), 0, H - 1)

    valid &= (bx1 >= bx0) & (by1 >= by0)
    idxs = np.nonzero(valid)[0]

    for i in idxs:
        ix0, ix1, iy0, iy1 = int(bx0[i]), int(bx1[i]), int(by0[i]), int(by1[i])
        ax, ay, az = float(x0[i]), float(y0[i]), float(z0[i])
        bx, by, bz = float(x1[i]), float(y1[i]), float(z1[i])
        cx, cy, cz = float(x2[i]), float(y2[i]), float(z2[i])
        inv_a = 1.0 / float(area2[i])

        xs = np.arange(ix0, ix1 + 1, dtype=np.float32) + 0.5
        ys = np.arange(iy0, iy1 + 1, dtype=np.float32) + 0.5
        gx, gy = np.meshgrid(xs, ys)

        w0 = ((bx - gx) * (cy - gy) - (by - gy) * (cx - gx)) * inv_a
        w1 = ((cx - gx) * (ay - gy) - (cy - gy) * (ax - gx)) * inv_a
        w2 = 1.0 - w0 - w1

        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not np.any(inside):
            continue

        pz = w0 * az + w1 * bz + w2 * cz
        sub_z = zbuf[iy0:iy1 + 1, ix0:ix1 + 1]
        vis = inside & (pz < sub_z)
        if not np.any(vis):
            continue

        c = cols[i]
        if alphas is None or alphas[i] >= 254.5:
            sub_z[vis] = pz[vis]
            sub_img = img_buf[iy0:iy1 + 1, ix0:ix1 + 1]
            sub_img[vis] = c
        else:
            a = float(alphas[i]) / 255.0
            sub_img = img_buf[iy0:iy1 + 1, ix0:ix1 + 1]
            sub_img[vis] = sub_img[vis] * (1.0 - a) + c * a
            if write_depth:
                sub_z[vis] = pz[vis]


def _apply_ssao(img_buf: np.ndarray, zbuf: np.ndarray, ssaa: int = 2, strength: float = 0.34):
    """Fast vectorized multi-radius Screen-Space Ambient Occlusion over float32 Z-buffer."""
    fg = zbuf < 1e7
    if not np.any(fg):
        return

    occ = np.zeros_like(zbuf, dtype=np.float32)
    weight_sum = 0.0
    dirs = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    radii_weights = [(2 * ssaa, 1.0), (5 * ssaa, 0.85), (10 * ssaa, 0.65), (18 * ssaa, 0.45)]

    for rad, w in radii_weights:
        for dx, dy in dirs:
            sx = int(round(dx * rad * (0.7071 if (dx and dy) else 1.0)))
            sy = int(round(dy * rad * (0.7071 if (dx and dy) else 1.0)))
            nbr_z = np.roll(np.roll(zbuf, sy, axis=0), sx, axis=1)
            nbr_fg = np.roll(np.roll(fg, sy, axis=0), sx, axis=1)
            # More negative = closer to camera; occluder is closer when nbr_z < zbuf
            dz = zbuf - nbr_z
            hit = fg & nbr_fg & (dz > 0.35) & (dz < 18.0)
            contrib = np.where(hit, np.clip((dz - 0.35) / (2.5 + 0.6 * rad / max(1, ssaa)), 0.0, 1.0), 0.0)
            occ += contrib * w
            weight_sum += w

    occ = np.clip(occ / max(1e-5, weight_sum * 0.42), 0.0, 1.0)
    ao_factor = np.where(fg, 1.0 - strength * occ, 1.0).astype(np.float32)
    img_buf *= ao_factor[:, :, None]


def _draw_edges_zbuf(
    img_buf: np.ndarray,
    zbuf: np.ndarray,
    seg_x: np.ndarray,
    seg_y: np.ndarray,
    seg_z: np.ndarray,
    edge_col: np.ndarray,
    alpha: float = 0.52,
    z_bias: float = 0.35,
    thickness: int = 1,
):
    """Draw crisp crease edges depth-tested against Z-buffer."""
    H, W, _ = img_buf.shape
    offsets = [(0, 0)] if thickness <= 1 else [(0, 0), (1, 0), (0, 1)]
    for i in range(len(seg_x)):
        x0, x1 = float(seg_x[i, 0]), float(seg_x[i, 1])
        y0, y1 = float(seg_y[i, 0]), float(seg_y[i, 1])
        z0, z1 = float(seg_z[i, 0]), float(seg_z[i, 1])
        dist = max(abs(x1 - x0), abs(y1 - y0))
        if dist < 0.8:
            continue
        if max(x0, x1) < 0 or min(x0, x1) >= W or max(y0, y1) < 0 or min(y0, y1) >= H:
            continue
        steps = int(math.ceil(dist * 1.35))
        t = np.linspace(0.0, 1.0, steps + 1, dtype=np.float32)
        px_base = np.rint(x0 + (x1 - x0) * t).astype(np.int32)
        py_base = np.rint(y0 + (y1 - y0) * t).astype(np.int32)
        pz_base = z0 + (z1 - z0) * t
        for ox, oy in offsets:
            px = px_base + ox
            py = py_base + oy
            ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
            if not np.any(ok):
                continue
            px_k, py_k, pz_k = px[ok], py[ok], pz_base[ok]
            vis = pz_k <= (zbuf[py_k, px_k] + z_bias)
            if np.any(vis):
                px_v, py_v = px_k[vis], py_k[vis]
                a = alpha if (ox == 0 and oy == 0) else alpha * 0.45
                img_buf[py_v, px_v] = img_buf[py_v, px_v] * (1.0 - a) + edge_col * a


def _make_studio_backdrop(W: int, H: int, center_x: float, center_y: float) -> np.ndarray:
    """Subtle dark studio vignette matching the (14, 19, 26) canvas."""
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    cx = center_x / max(1, W)
    cy = center_y / max(1, H)
    d2 = (xs - cx) ** 2 + (ys - cy) ** 2
    glow = np.exp(-d2 * 3.8).astype(np.float32)
    base = np.array([12.0, 17.0, 24.0], dtype=np.float32)[None, None, :]
    hi = np.array([13.0, 17.0, 23.0], dtype=np.float32)[None, None, :]
    return base + hi * glow[:, :, None]


def render_meshes_zbuffer(
    canvas_img: Image.Image,
    meshes: list,
    center_px: tuple[int, int],
    scale: float,
    pivot: tuple[float, float, float],
    yaw_deg: float = -38.0,
    pitch_deg: float = 24.0,
    clip_box: tuple[float, float, float] | None = None,
    region_box: tuple[int, int, int, int] | None = None,
    ssaa: int = 2,
    use_ssao: bool = True,
    studio_bg: bool = True,
):
    """Render meshes into canvas_img using exact pixel Z-buffer, SSAO, Blinn-Phong & SSAA."""
    W_full, H_full = canvas_img.size
    if region_box is None:
        rx0, ry0, rx1, ry1 = 0, 0, W_full, H_full
    else:
        rx0, ry0, rx1, ry1 = region_box

    W_out, H_out = rx1 - rx0, ry1 - ry0
    W, H = W_out * ssaa, H_out * ssaa
    loc_cx = (center_px[0] - rx0) * ssaa
    loc_cy = (center_px[1] - ry0) * ssaa
    s_eff = scale * ssaa

    if studio_bg:
        bg_arr = _make_studio_backdrop(W, H, loc_cx, loc_cy)
    else:
        crop = canvas_img.crop((rx0, ry0, rx1, ry1))
        if ssaa > 1:
            crop = crop.resize((W, H), Image.Resampling.BILINEAR)
        bg_arr = np.asarray(crop, dtype=np.float32).copy()

    zbuf = np.full((H, W), 1e9, dtype=np.float32)

    view = _view_dir(yaw_deg, pitch_deg)
    light_key = np.array([-0.42, -0.58, -0.70 if pitch_deg < 0 else 0.70], dtype=np.float64)
    light_key /= np.linalg.norm(light_key)
    light_fill = np.array([0.58, 0.32, -0.45 if pitch_deg < 0 else 0.45], dtype=np.float64)
    light_fill /= np.linalg.norm(light_fill)
    light_rim = np.array([0.45, 0.75, -0.30 if pitch_deg < 0 else 0.30], dtype=np.float64)
    light_rim /= np.linalg.norm(light_rim)
    half_vec = light_key + view
    half_vec /= np.linalg.norm(half_vec)

    opaque_batches = []
    trans_tris = []

    for tris, base_col, alpha, offset_xyz in meshes:
        arr = np.asarray(tris, dtype=np.float64)
        if len(arr) == 0:
            continue

        can_cache = (clip_box is None) and (alpha >= 254)
        cache_key = id(tris) if can_cache else None

        if offset_xyz != (0.0, 0.0, 0.0):
            arr = arr.copy()
            arr[..., 0] += offset_xyz[0]
            arr[..., 1] += offset_xyz[1]
            arr[..., 2] += offset_xyz[2]
        if clip_box is not None:
            cent = arr.mean(axis=1)
            mask = ~((cent[:, 0] > clip_box[0]) & (cent[:, 1] < clip_box[1]) & (cent[:, 2] > clip_box[2]))
            arr = arr[mask]
        if len(arr) == 0:
            continue

        v1 = arr[:, 1] - arr[:, 0]
        v2 = arr[:, 2] - arr[:, 0]
        normals = np.cross(v1, v2)
        nlen = np.linalg.norm(normals, axis=1, keepdims=True)
        keep_nz = (nlen[:, 0] > 1e-8)
        arr = arr[keep_nz]
        normals = normals[keep_nz] / nlen[keep_nz]
        if len(arr) == 0:
            continue

        ndv = normals @ view
        if alpha >= 254 and clip_box is None:
            front = ndv > -1e-4
            arr_vis = arr[front]
            norm_vis = normals[front]
            ndv_vis = ndv[front]
        else:
            arr_vis = arr
            norm_vis = normals
            ndv_vis = ndv

        if len(arr_vis) == 0:
            continue

        # Three-point studio shading + subtle matte Blinn-Phong highlight
        n_eff = np.where(ndv_vis[:, None] < 0, -norm_vis, norm_vis)
        k_diff = np.clip(n_eff @ light_key, 0.0, 1.0)
        f_diff = np.clip(n_eff @ light_fill, 0.0, 1.0)
        r_diff = np.clip(n_eff @ light_rim, 0.0, 1.0)
        spec = np.power(np.clip(n_eff @ half_vec, 0.0, 1.0), 24.0)

        base_rgb = np.asarray(base_col, dtype=np.float32)[None, :]
        # Warm key + cool fill + soft rim + matte highlight
        lit = (
            base_rgb * (0.32 + 0.54 * k_diff[:, None])
            + base_rgb * np.array([[0.90, 0.98, 1.12]], dtype=np.float32) * (0.20 * f_diff[:, None])
            + np.array([[150.0, 185.0, 220.0]], dtype=np.float32) * (0.09 * r_diff[:, None])
            + np.array([[220.0, 232.0, 245.0]], dtype=np.float32) * (0.14 * spec[:, None])
        )
        cols = np.clip(lit, 0.0, 255.0)

        sx, sy, vz = _project_ortho(arr_vis, pivot, yaw_deg, pitch_deg)
        px_x = loc_cx + sx * s_eff
        px_y = loc_cy - sy * s_eff

        if alpha >= 254:
            _rasterize_triangles_zbuf(bg_arr, zbuf, px_x, px_y, vz, cols)
            if cache_key is not None and cache_key in _CREASE_CACHE:
                segs = _CREASE_CACHE[cache_key]
                if len(segs) > 0 and offset_xyz != (0.0, 0.0, 0.0):
                    segs = segs + np.asarray(offset_xyz, dtype=np.float64)[None, None, :]
            else:
                segs = _extract_crease_edges(arr, normals)
                if cache_key is not None:
                    base_segs = segs - np.asarray(offset_xyz, dtype=np.float64)[None, None, :] if (len(segs) > 0 and offset_xyz != (0.0, 0.0, 0.0)) else segs
                    _CREASE_CACHE[cache_key] = base_segs
            if len(segs) > 0:
                opaque_batches.append((segs, base_col))
        else:
            z_mean = vz.mean(axis=1)
            for ti in range(len(arr_vis)):
                trans_tris.append((float(z_mean[ti]), px_x[ti], px_y[ti], vz[ti], cols[ti], float(alpha)))

    # Apply Screen-Space Ambient Occlusion over opaque Z-buffer before drawing crisp edges & translucent layer
    if use_ssao:
        _apply_ssao(bg_arr, zbuf, ssaa=ssaa, strength=0.34)

    for segs, base_col in opaque_batches:
        sx, sy, sz = _project_ortho(segs, pivot, yaw_deg, pitch_deg)
        ex = loc_cx + sx * s_eff
        ey = loc_cy - sy * s_eff
        lum = 0.299 * base_col[0] + 0.587 * base_col[1] + 0.114 * base_col[2]
        ecol = np.array([175.0, 198.0, 222.0], dtype=np.float32) if lum < 55 else np.array([16.0, 22.0, 30.0], dtype=np.float32)
        _draw_edges_zbuf(bg_arr, zbuf, ex, ey, sz, ecol, alpha=0.48, z_bias=0.35, thickness=max(1, ssaa))

    if trans_tris:
        trans_tris.sort(key=lambda t: -t[0])
        tx = np.array([t[1] for t in trans_tris], dtype=np.float32)
        ty = np.array([t[2] for t in trans_tris], dtype=np.float32)
        tz = np.array([t[3] for t in trans_tris], dtype=np.float32)
        tc = np.array([t[4] for t in trans_tris], dtype=np.float32)
        ta = np.array([t[5] for t in trans_tris], dtype=np.float32)
        _rasterize_triangles_zbuf(bg_arr, zbuf, tx, ty, tz, tc, alphas=ta, write_depth=False)

    patch = Image.fromarray(np.clip(np.rint(bg_arr), 0, 255).astype(np.uint8), mode="RGB")
    if ssaa > 1:
        patch = patch.resize((W_out, H_out), Image.Resampling.LANCZOS)
    canvas_img.paste(patch, (rx0, ry0))
