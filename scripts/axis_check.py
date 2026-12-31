# -*- coding: utf-8 -*-
"""量化核验：以参考图为基准，检查动态范围、饱和度与局部对撞是否保住（只读，不改原图）。

v2 修复：删除 v1 的「暗部 25%–35%」跨题材硬阈值（已被两套实测案例证伪），
改为「参考图基准对比 + 局部暗块/亮块对撞比」，并保留无基准时的单图统计。

用法：
  python axis_check.py <参考图> [新图 ...]              # 首张自动作为基准
  python axis_check.py --ref <参考图> <新图 ...>        # 显式指定基准
输出每张图的亮度、饱和度、动态范围、暗部/亮部占比、主体区明暗标准差、局部对撞比，
并在基准模式下给出相对参考图的变化与风险提示。仅作校验，不用于事后逐像素找错。
"""
import os
import sys
import numpy as np
from PIL import Image, ImageFilter


def stats(path):
    im0 = Image.open(path).convert('RGB')
    im = im0.copy()
    im.thumbnail((600, 900), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32) / 255.0
    g = a.mean(axis=2)
    hsv = np.asarray(im0.convert('HSV').resize(im.size), dtype=np.float32) / 255.0
    s = hsv[:, :, 1]
    edge = np.asarray(im0.convert('L').resize(im.size).filter(ImageFilter.FIND_EDGES),
                      dtype=np.float32) / 255.0
    H, W = g.shape
    core = g[int(0.2 * H):int(0.75 * H), int(0.1 * W):int(0.9 * W)]
    p10, p90 = float(np.percentile(g, 10)), float(np.percentile(g, 90))

    # 局部对撞比：8x8 网格里最暗 10% 格与最亮 10% 格的平均亮度差
    # 用于识别「局部重墨托亮瓣」这类全图暗部占比很低但冲击力强的大片感
    gh, gw = 8, 8
    cells = []
    for r in range(gh):
        for c in range(gw):
            blk = g[r * H // gh:(r + 1) * H // gh, c * W // gw:(c + 1) * W // gw]
            cells.append(float(blk.mean()))
    cells = sorted(cells)
    k = max(1, int(len(cells) * 0.1))
    dark_cells = float(np.mean(cells[:k]))
    bright_cells = float(np.mean(cells[-k:]))
    local_clash = round(bright_cells - dark_cells, 3)

    return {
        'size': im0.size,
        'mean': round(float(g.mean()), 3),
        'sat': round(float(s.mean()), 3),
        'dr': round(p90 - p10, 3),
        'dark': round(float((g < 0.35).mean()), 3),
        'bright': round(float((g > 0.8).mean()), 3),
        'corestd': round(float(core.std()), 3),
        'edge': round(float(edge.mean()), 4),
        'local_clash': local_clash,
        'dark_cell': round(dark_cells, 3),
        'bright_cell': round(bright_cells, 3),
    }


def fmt(d):
    return (f"size={d['size']} 亮度={d['mean']:.3f} 饱和={d['sat']:.3f} "
            f"动态范围={d['dr']:.3f} 暗部={d['dark']:.3f} 亮部={d['bright']:.3f} "
            f"主体反差={d['corestd']:.3f} 局部对撞比={d['local_clash']:.3f} 边缘={d['edge']:.4f}")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    ref_path = None
    if args[0] == '--ref':
        if len(args) < 3:
            print('ERROR: --ref 需要一个基准图和至少一个待检图')
            return
        ref_path = args[1]
        paths = args[2:]
    else:
        paths = args
        ref_path = paths[0] if len(paths) > 1 else None

    ref = stats(ref_path) if ref_path and os.path.exists(ref_path) else None
    if ref_path and ref is None:
        print('MISSING REF:', ref_path)
        return
    if ref:
        print(f"[基准] {os.path.basename(ref_path):42s} {fmt(ref)}")

    for p in paths:
        if p == ref_path:
            continue
        if not os.path.exists(p):
            print('MISSING:', p)
            continue
        d = stats(p)
        line = f"[待检] {os.path.basename(p):42s} {fmt(d)}"
        if ref:
            dr_ratio = d['dr'] / max(ref['dr'], 1e-6)
            clash_delta = d['local_clash'] - ref['local_clash']
            sat_delta = d['sat'] - ref['sat']
            warns = []
            if dr_ratio < 0.85:
                warns.append('动态范围明显低于参考（可能发飘）')
            if clash_delta < -0.08:
                warns.append('局部对撞弱于参考（重锚可能没压住）')
            if sat_delta < -0.05:
                warns.append('饱和度明显低于参考（颜色不咬人）')
            tag = '；'.join(warns) if warns else '对撞强度与参考同量级'
            line += f"  | 相对基准 DR×{dr_ratio:.2f} 局部对撞{clash_delta:+.3f} 饱和{sat_delta:+.3f}  [{tag}]"
        else:
            line += '  [单图模式：无参考基准，不判暗部区间]'
        print(line)


if __name__ == '__main__':
    main()
