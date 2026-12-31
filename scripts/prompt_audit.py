# -*- coding: utf-8 -*-
"""交付前文档体检：按参考图文字模式自适应校验（只读，不改文件）。

v2.1：不再强制「有字版＋无字底图版＋文案清单」三件套。
文字有无由参考图决定，本脚本先识别文档实际模式，再检查对应项。

用法：
  python prompt_audit.py --root <项目目录> [--pattern "**/Seedream5.5反向提示词-*.md"]
  python prompt_audit.py <单个或多个 md 文件>
  python prompt_audit.py --root <项目目录> --strict   # 有问题时退出码为 1

检查项：
  1. 识别模式：纯无字 / 仅有字 / 双版本（有字＋无字底图）
  2. 纯无字：不得出现文字排版段或具体文案，不要求文字清单
  3. 仅有字：要求画面文字清单表（| 位置 |），并扫合规前置
  4. 双版本：画幅三处一致（头部建议 / 有字版 / 无字版）＋文字清单＋合规前置
  5. 所有模式均扫合规词；字体写死单一具体字体名只作「建议」，不算错误
"""
import argparse
import glob
import os
import re

# 只在可直出的提示词代码块内扫描；清单章的「待核实/备选」不算违规
RISK_WORDS = [
    '富硒', '长寿之乡', '非遗', '人类非遗', 'UNESCO', '老字号', '地理标志',
    '百年', 'SHU', '驰名', '100%', 'NFC', '天然电解质', '毗邻',
    '2027', '2028', '2029', '2030', '治疗', '保健功效',
]

# 写死的具体字体名（仅提示，供按海报气质多选适配）
FIXED_FONTS = ['Georgia', '宋体', '黑体', '楷体', '微软雅黑', '思源宋体', '思源黑体',
               '方正', '华文', 'Arial', 'Times New Roman', 'Helvetica']


def section(text, num):
    m = re.search(r'##\s*' + num + r'[^\n]*\n([\s\S]*?)(?=\n##\s)', text)
    return m.group(1) if m else ''


def code_blocks(sec_text):
    return re.findall(r'```(?:text)?\s*\n(.*?)```', sec_text, re.S)


def first_prompt_line(block):
    for line in block.splitlines():
        s = line.strip()
        if s and not s.startswith('```'):
            return s
    return ''


def ratio(s):
    m = re.search(r'(\d+)\s*[:：]\s*(\d+)', s)
    return (int(m.group(1)), int(m.group(2))) if m else None


def fmt_ratio(r):
    return '%d:%d' % r if r else '未标注'


def is_text_block(block):
    """判断该提示词块是否为有字直出版。"""
    if re.search(r'无任何文字|无字底图|纯画面|不要.{0,4}文字', block):
        return False
    if re.search(r'【文字排版|【背景与文字排版|文字排版[｜|]', block):
        return True
    # 有中文引号包裹的具体文案，且不是负面排除段
    body = block.split('严禁出现')[0]
    if '「' in body and '」' in body and re.search(r'文字|标题|角标|印章|副标', body):
        return True
    return False


def audit(path):
    text = open(path, encoding='utf-8').read()
    name = os.path.basename(path)
    s1, s2, s3, s4 = (section(text, k) for k in ('一', '二', '三', '四'))
    b2, b3 = code_blocks(s2), code_blocks(s3)
    issues, tips = [], []

    if not b2 and not b3:
        return name, ['缺可直出提示词代码块'], [], '未知'

    primary = b2[0] if b2 else b3[0]
    has_text = is_text_block(primary)
    alt = b3[0] if b3 else (b2[0] if len(b2) > 1 else '')
    has_alt = bool(alt.strip())
    alt_is_text = is_text_block(alt) if has_alt else False

    # 模式识别
    if not has_text and has_alt and alt_is_text:
        mode = '双版本（无字主版＋有字备用）'
    elif has_text and has_alt and not alt_is_text:
        mode = '双版本（有字主版＋无字底图）'
    elif has_text:
        mode = '仅有字'
    else:
        mode = '纯无字'

    # 画幅一致性：仅多版本时比对
    m_head = re.search(r'建议画幅[：:][^\n]*', text[:1600])
    r_head = ratio(m_head.group(0)) if m_head else None
    ratios = [('头部建议', r_head), ('主版', ratio(first_prompt_line(primary)))]
    if has_alt:
        ratios.append(('备用版', ratio(first_prompt_line(alt))))
    seen = [(lbl, r) for lbl, r in ratios if r]
    uniq = set(r for _, r in seen)
    if len(uniq) > 1:
        issues.append('画幅冲突：' + ' / '.join('%s %s' % (l, fmt_ratio(r)) for l, r in seen))

    # 有字模式校验
    text_blocks = [b for b in ([primary] + ([alt] if has_alt else [])) if is_text_block(b)]
    if text_blocks:
        if '| 位置 |' not in s4:
            issues.append('有字模式但画面文字清单表缺失（应有「位置｜文案｜样式」表格）')
        for idx, b in enumerate(text_blocks, 1):
            hits = [w for w in RISK_WORDS if w in b]
            if hits:
                issues.append('有字提示词%d 含待核实表述：' % idx + ','.join(hits))
    else:
        # 纯无字：不应出现文字排版段或具体文案
        if re.search(r'【文字排版|【背景与文字排版', primary):
            issues.append('声明纯无字，但提示词内仍保留【文字排版】段')
        hits = [w for w in RISK_WORDS if w in primary]
        if hits:
            # 纯无字图不产出文字，待核实词只作建议，不构成硬告警
            tips.append('纯无字提示词出现待核实表述(%s)；若无出字意图可忽略，若后续要加字须先核实' % ','.join(hits))

    # 字体建议（非硬错）：字体按海报气质多选适配，不写死单一字体名
    if text_blocks:
        all_tb = '\n'.join(text_blocks)
        fixed = [f for f in FIXED_FONTS if f in all_tb]
        if fixed:
            tips.append('字体写死具体名称(%s)，建议按海报气质从候选池多选适配' % ','.join(fixed))

    return name, issues, tips, mode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='*', help='一个或多个 md 文件')
    ap.add_argument('--root', help='项目根目录，递归扫描')
    ap.add_argument('--pattern', default='**/Seedream5.5反向提示词-*.md')
    ap.add_argument('--strict', action='store_true', help='有问题时退出码 1')
    ap.add_argument('--tips', action='store_true', help='同时输出字体等非硬性建议')
    args = ap.parse_args()

    files = list(args.files)
    if args.root:
        files += glob.glob(os.path.join(args.root, args.pattern), recursive=True)
    files = sorted(set(os.path.abspath(f) for f in files if f.lower().endswith('.md')))
    if not files:
        print('未找到 md 文件')
        return 2 if args.strict else 0

    bad = 0
    for f in files:
        name, issues, tips, mode = audit(f)
        if issues:
            bad += 1
            print('[告警] %s (%s) | %s' % (name, mode, ' ; '.join(issues)))
        else:
            print('[通过] %s (%s)' % (name, mode))
        if args.tips and tips:
            print('       [建议] %s' % ' ; '.join(tips))
    print('--- 共 %d 份，通过 %d，告警 %d ---' % (len(files), len(files) - bad, bad))
    return 1 if (args.strict and bad) else 0


if __name__ == '__main__':
    raise SystemExit(main())
