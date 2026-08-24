# -*- coding: utf-8 -*-
"""
Export the harvested pool into the shipped level library.

Levels inside a chapter are ordered by the weighted difficulty score, with
one deliberate exception: the two tutorial levels are hand-written and
pinned to the front of chapter 1.

Why hand-write them.  Generated levels are tuned to be interesting, and an
interesting first level is a bad first level -- the player has learned
nothing yet.  1-1 has exactly one legal idea.  1-2 exists to let the player
push a box into a corner and discover Undo on their own.  That is the whole
tutorial; there is no third one, and not a word of instructional text.

Run:  python -m fangcun.tools.export_levels
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from fangcun.levels.loader import parse_level
from fangcun.solver.search import solve_board
from fangcun.solver.metrics import difficulty_score
from fangcun.tools.build_levels import CHAPTERS, CACHE, PER_CHAPTER

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'levels', 'data', 'chapters.xsb')

TUTORIAL = [
    # 1-1  one box, one goal, a corridor.  There is nothing else to do.
    u"""#########
#@$    .#
#########""",
    # 1-2  two boxes, and the left one dies if shoved into the corner.
    #      The player is meant to ruin it once and reach for Undo.
    u"""#########
#  .  . #
# $  $  #
#   @   #
#########""",
]

NAMES = {
    1: [u'一步', u'角落', u'并肩', u'绕行', u'错身', u'退路', u'夹缝', u'收束'],
    2: [u'第一次舍弃', u'填', u'算术', u'谁去', u'两难', u'替身', u'空缺', u'代价'],
    3: [u'滑', u'刹车', u'停在哪', u'借力', u'长滑', u'冰上舞步', u'不由己', u'定'],
    4: [u'开合', u'钥匙即货物', u'压住', u'交替', u'门后', u'轮值', u'两扇', u'守门'],
    5: [u'折叠', u'另一端', u'来回', u'捷径陷阱', u'穿墙', u'方向', u'对折', u'环'],
    6: [u'器物', u'唯一一次', u'逆着来', u'留给谁', u'破壁', u'取舍', u'工具箱', u'尽头'],
    7: [u'回响', u'过去的自己', u'两个人', u'铺路', u'同时', u'替我站着', u'重放', u'共谋'],
    8: [u'深坑', u'两个才够', u'沉', u'混流', u'层叠', u'算清', u'不够用', u'见底'],
    9: [u'方寸', u'乱', u'十五步之前', u'看不见的墙', u'一念', u'回不去', u'全局', u'寸'],
    10: [u'逆位', u'终', u'无路', u'倒数', u'最后一次', u'尽', u'极', u'方寸之间'],
}

NAMES_EN = {
    1: ['One Step', 'Corner', 'Abreast', 'Detour', 'Pass By', 'Retreat',
        'Crevice', 'Close'],
    2: ['First Sacrifice', 'Fill', 'Arithmetic', 'Who Goes', 'Dilemma',
        'Stand-in', 'Hollow', 'Cost'],
    3: ['Slick', 'Brake', 'Where It Stops', 'Leverage', 'Long Glide',
        'Ice Waltz', 'Not Yours', 'Rest'],
    4: ['Latch', 'Key Is Cargo', 'Hold It Down', 'Alternate', 'Behind',
        'Rotation', 'Two Doors', 'Gatekeeper'],
    5: ['Fold', 'Far Side', 'Round Trip', 'Shortcut Trap', 'Through',
        'Bearing', 'Halved', 'Loop'],
    6: ['Tools', 'Only Once', 'Against It', 'For Whom', 'Breach',
        'Trade-off', 'Toolbox', 'End'],
    7: ['Echo', 'Past Self', 'Two of You', 'Pave the Way', 'Simultaneous',
        'Stand for Me', 'Replay', 'Conspiracy'],
    8: ['Deepwell', 'Two Will Do', 'Sink', 'Confluence', 'Layered',
        'Count It', 'Not Enough', 'Bottom'],
    9: ['Fangcun', 'Disorder', 'Fifteen Moves Back', 'Invisible Wall',
        'One Thought', 'No Way Back', 'Whole Board', 'Inch'],
    10: ['Reversal', 'Final', 'No Road', 'Countdown', 'Last Time',
         'Exhausted', 'Extreme', 'Within an Inch'],
}


def normalise(pool):
    """Per-chapter min/max for the difficulty blend."""
    norms = {}
    for key in ('F', 'D', 'B', 'L'):
        vals = [p['metrics'].get(key, 0.0) for p in pool]
        if vals:
            norms[key] = (min(vals), max(vals))
    return norms


def main():
    store = json.load(open(CACHE, 'r'))
    blocks = []
    report = []

    for ch in CHAPTERS:
        pool = list(store.get(str(ch['n']), []))
        picks = []

        if ch['n'] == 1:
            for text in TUTORIAL:
                board = parse_level(text)
                sol, _ = solve_board(board, timeout=10.0)
                picks.append({'text': text, 'par': len(sol) if sol else 0,
                              'metrics': {'F': 0.0, 'R': 1.0, 'D': 0.0,
                                          'B': 0.0, 'L': len(sol) if sol else 0}})

        norms = normalise(pool)
        pool.sort(key=lambda p: difficulty_score(p['metrics'], norms))
        need = PER_CHAPTER - len(picks)
        picks.extend(pool[:need])

        if len(picks) < PER_CHAPTER:
            print('WARNING ch%d only %d levels' % (ch['n'], len(picks)))

        zh = NAMES.get(ch['n'], [])
        en = NAMES_EN.get(ch['n'], [])
        for i, p in enumerate(picks):
            body = '\n'.join(l for l in p['text'].split('\n')
                             if not l.strip().startswith(';'))
            head = [l for l in p['text'].split('\n')
                    if l.strip().startswith(';')]
            meta = ['; level: %d-%d' % (ch['n'], i + 1)]
            meta.append('; name: %s' % (zh[i] if i < len(zh) else ''))
            meta.append('; name_en: %s' % (en[i] if i < len(en) else ''))
            meta.append('; par: %d' % p['par'])
            meta.extend(h for h in head
                        if not h.lstrip().startswith(('; level', '; name',
                                                      '; par')))
            blocks.append('\n'.join(meta) + '\n' + body.strip('\n'))

        m = [p['metrics'] for p in picks]
        report.append((ch['n'], ch['key'], len(picks),
                       min(x['F'] for x in m), max(x['F'] for x in m),
                       max(x.get('R', 0) for x in m),
                       min(p['par'] for p in picks),
                       max(p['par'] for p in picks)))

    text = ('; FANGCUN level library -- generated, every level solver-verified\n'
            '; par values are MOVE-optimal (A*), used for the 3-star rating\n\n')
    text += '\n---\n'.join(blocks) + '\n'
    f = open(OUT, 'w', encoding='utf-8')
    f.write(text)
    f.close()

    print('%-4s %-7s %-4s %-12s %-6s %s' %
          ('ch', 'key', 'n', 'F range', 'R max', 'par range'))
    for r in report:
        print('%-4d %-7s %-4d %-12s %-6.2f %d-%d' %
              (r[0], r[1], r[2], '%.1f-%.1f' % (r[3], r[4]), r[5], r[6], r[7]))
    print('\nwrote %s (%d levels)' % (OUT, sum(r[2] for r in report)))


if __name__ == '__main__':
    main()
