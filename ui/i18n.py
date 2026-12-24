# -*- coding: utf-8 -*-
"""
Bilingual strings.

Layout rule that bit us before: the same sentence is noticeably wider in
English than in Chinese (a 211px Chinese line can reach 248px in English).
Anything positioned from a measured Chinese string will overflow the moment
the player switches language, so text boxes are sized for whichever of the
two renders wider, or wrapped by measured width.
"""

LANGS = ('zh', 'en')

CHAPTERS = {
    1: ('起剪', 'First Cuts'),
    2: ('补天', 'Mending Holes'),
    3: ('冰纹', 'Ice'),
    4: ('双色', 'Two Colours'),
    5: ('月洞', 'Portals'),
    6: ('薄纸', 'Tissue'),
    7: ('巧匠', 'Tools'),
    8: ('对影', 'Mirror Twin'),
    9: ('锦囊', 'Silk Pouch'),
    10: ('风车', 'Pinwheels'),
    11: ('机关', 'Gates'),
    12: ('回响', 'Echo'),
    13: ('翻板', 'Flaps'),
    14: ('交织', 'Interwoven'),
    15: ('合卷', 'The Whole Scroll'),
}


S = {
    'title':        ('方寸', 'FANGCUN'),
    'subtitle':     ('一方剪纸 · 一寸心思', 'A paper-cut Sokoban'),
    'start':        ('开始', 'Play'),
    'continue':     ('继续', 'Continue'),
    'chapters':     ('章节', 'Chapters'),
    'settings':     ('设置', 'Settings'),
    'quit':         ('退出', 'Quit'),
    'back':         ('返回', 'Back'),
    'chapter':      ('第 %d 章', 'Chapter %d'),
    'locked':       ('未解锁', 'Locked'),
    'unlock_hint':  ('完成上一章 60%% 的关卡即可解锁',
                     'Clear 60%% of the previous chapter to unlock'),
    'moves':        ('步数', 'Moves'),
    'par':          ('最优', 'Par'),
    'best':         ('最佳', 'Best'),
    'new_best':     ('新纪录', 'New best'),
    'undo':         ('撤销', 'Undo'),
    'redo':         ('重做', 'Redo'),
    'explain':      ('讲解', 'Explain'),
    'stars_total':  ('共 %d/%d 星', '%d/%d stars'),
    'unfinished':   ('未完待续', 'in progress'),
    'resumed':      ('接着上次的第 %d 步 · R 重开',
                     'Resumed at move %d, R restarts'),
    'over_par':     ('离最优还差 %d 步', '%d over par'),
    'new_thing':    ('新机制', 'New'),
    'lesson_next':  ('下一个 (%d)', 'Next (%d)'),
    'lesson_go':    ('明白了', 'Got it'),
    'sound_on':     ('音效', 'Sound'),
    'soft':         ('轻', 'Soft'),
    'restart':      ('重开', 'Restart'),
    'menu':         ('选关', 'Levels'),
    'hint':         ('提示', 'Hint'),
    'items':        ('道具', 'Items'),
    'pull':         ('红线', 'Thread'),
    'bomb':         ('剪刀', 'Scissors'),
    'anchor':       ('图钉', 'Pushpin'),
    'swap':         ('换位符', 'Swap'),
    'fan':          ('蒲扇', 'Fan'),
    'dye':          ('染料', 'Dye'),
    'patch':        ('补丁', 'Patch'),
    'aim':          ('选一个方向使用', 'Pick a direction'),
    'no_target':    ('这里用不上', 'Nothing to use it on here'),
    'rec_start':    ('开始录制', 'Record'),
    'rec_stop':     ('结束录制', 'Stop'),
    'rec_where':    ('站到回响点上录制', 'Stand on the bell to record'),
    'rec_done':     ('分身已就位', 'Echo is out'),
    'deadlock':     ('此局面已无解', 'This position is lost'),
    'cleared':      ('通关', 'Cleared'),
    'perfect':      ('一刀不多', 'Not a cut wasted'),
    'next':         ('下一关', 'Next'),
    'retry':        ('再来', 'Retry'),
    'lang':         ('语言', 'Language'),
    'lang_name':    ('中文', 'English'),
    'deadlock_on':  ('死局提示', 'Lost-position mark'),
    'anim_on':      ('动画', 'Animation'),
    'full_on':      ('全屏', 'Full screen'),
    'on':           ('开', 'On'),
    'off':          ('关', 'Off'),
    'cheat':        ('作弊', 'Cheat'),
    'cheat_demo':   ('演示完整解法', 'Demo full solution'),
    'cheat_skip':   ('跳过本关', 'Skip level'),
    'cheat_all':    ('解锁全部章节', 'Unlock all chapters'),
    'cheat_dead':   ('显示死局格', 'Show dead cells'),
    'cheat_close':  ('关闭', 'Close'),
    'cheat_note':   ('作弊通关不计入评级', 'Cheated clears are not rated'),
    'hint_max':     ('提示 %d 级 · 最高 %d 星', 'Hint %d, max %d stars'),
    'hint_none':    ('已看解法 · 不计评级', 'Solution shown, unrated'),
    'no_hint':      ('这一步算不出来，先撤销几步试试',
                     'No hint from here, try undoing a little'),
    'hint_lost':    ('此局面已无解，请先撤销', 'This position is lost, undo first'),
    'thinking':     ('思考中...', 'Thinking...'),
    'keys':         ('方向键/WASD 移动 · 点格子行走 · Z 撤销 · Y 重做 · R 重开 · H 提示',
                     'Arrows/WASD move, click to walk, Z undo, Y redo, R restart, H hint'),
    'keys_item':    ('数字键 使用道具 · T 录制回响 · I 机制讲解 · F11 全屏 · Esc 返回',
                     'Digits use items, T record echo, I explain, F11 full screen, Esc back'),
    'cheat_key':    ('连按两次 Shift 打开作弊窗口', 'Shift twice opens cheats'),
    'cleared_pct':  ('完成 %d/%d', '%d/%d cleared'),
    'codex':        ('图鉴', 'Codex'),
    'demo_running': ('演示 %d/%d', 'Demo %d/%d'),
    'demo_keys':    ('空格 暂停   +/- 速度   Esc 停止',
                     'Space pause   +/- speed   Esc stop'),
    'demo_paused':  ('已暂停', 'Paused'),
    'demo_fail':    ('本关求解超时', 'Solver timed out'),
    'speed':        ('速度 x%.1f', 'Speed x%.1f'),
    'migrated':     ('关卡已全部重做，旧成绩已另存',
                     'All levels are new; old records were set aside'),

    # codex ---------------------------------------------------------------
    'p_basic':      ('基础', 'Basics'),
    'p_terrain':    ('地形', 'Terrain'),
    'p_mech':       ('机关', 'Mechanisms'),
    'p_people':     ('颜色与分身', 'Colours and doubles'),
    'p_items':      ('道具', 'Items'),
    'c_box':        ('推箱子', 'Boxes'),
    'c_box_d':      ('把箱子推上花位，全部点亮就过关。只能推、不能拉，一次只推得动一个。推进死角就回不来了，按 Z 撤销',
                     'Push every box onto a goal. Push only, never pull, one at a time. Stuck in a corner? Press Z to undo'),
    'c_pit':        ('坑', 'Pit'),
    'c_pit_d':      ('箱子推进去就补平了，箱子也没了。人跨不过空坑。牺牲哪一个？',
                     'A box fills it and is gone. You cannot cross an open pit. Which box goes?'),
    'c_deep':       ('深坑', 'Deep pit'),
    'c_deep_d':     ('两个红点，要连填两个箱子才平',
                     'Two red dots: it takes two boxes'),
    'c_ice':        ('冰面', 'Ice'),
    'c_ice_d':      ('人和箱子都会一路滑到撞上东西为止。用墙和别的箱子来刹车',
                     'You and boxes slide until something blocks. Use walls and boxes as brakes'),
    'c_thin':       ('薄纸', 'Tissue'),
    'c_thin_d':     ('踩得住，但离开的那一刻会破成坑。箱子压过也一样',
                     'It holds once, and tears into a pit when you or a box leaves'),
    'c_wind':       ('风车', 'Pinwheel'),
    'c_wind_d':     ('谁站上去就被吹向箭头方向。顶着风进不来，所以它也是单行道',
                     'Blows whatever lands on it along the arrows. Nothing enters against the wind'),
    'c_plate':      ('压板与门', 'Plate, gate'),
    'c_plate_d':    ('板上有箱子或人时，所有的门打开；离开就关。站在门洞里不会被夹住',
                     'While a box or a body is on a plate every gate is open. Standing in the opening is safe'),
    'c_flap':       ('翻板', 'Flaps'),
    'c_flap_d':     ('每踩一次按钮，所有翻板一起翻面：立着的躺平，躺平的立起来。箱子压上去也算一次，压着不动不算',
                     'Each press of a button turns every flap over: standing ones lie down, flat ones stand up. Boxes press too; resting on it does nothing more'),
    'c_portal':     ('月洞门', 'Portal'),
    'c_portal_d':   ('同色一对，人和箱子都能穿过。出口被占住时只能停在洞口',
                     'Same-colour pairs carry you and boxes. If the exit is taken you stop at the mouth'),
    'c_red':        ('红与青', 'Colours'),
    'c_red_d':      ('红箱只认红花位（六瓣），青箱只认青花位（四瓣）。放错了不亮，箱角会标出被它盖住的花',
                     'Red boxes only light red goals (six petals), teal only teal (four). A badge shows the goal a wrong box covers'),
    'c_twin':       ('对影', 'Twin'),
    'c_twin_d':     ('你动它也动，左右相反、上下相同。它能推箱、能踩板；让其中一个撞墙来错开位置',
                     'Moves when you do, left and right swapped. Lean one on a wall to shift the pair'),
    'c_pad':        ('回响', 'Echo'),
    'c_pad_d':      ('站在铃上按 T 开始录制，走几步再按 T：时间倒回。之后你走一步，分身就重演一步，走完留在原地',
                     'On the bell press T, walk, press T again: time rewinds. Then an echo repeats one step for each of yours, and stays where it ends'),
    'c_pull':       ('红线', 'Thread'),
    'c_pull_d':     ('往前走一步，同时把身后的箱子拖过来。先点道具（或按数字键），再选方向',
                     'Step forward and drag the box behind you. Pick the item, then a direction'),
    'c_bomb':       ('剪刀', 'Scissors'),
    'c_bomb_d':     ('剪掉身旁的一堵里墙，最外圈剪不动。先点道具，再选方向',
                     'Cut away one inner wall next to you, never the frame. Pick it, then a direction'),
    'c_anchor':     ('图钉', 'Pushpin'),
    'c_anchor_d':   ('用一次钉在脚下，再用一次就回到那里。墙、门和破掉的纸都拦不住',
                     'Use it to pin this spot, use it again to jump back, whatever is in the way'),
    'c_swap':       ('换位符', 'Swap'),
    'c_swap_d':     ('和直线上看到的第一个箱子互换位置，隔着坑也行。先点道具，再选方向',
                     'Trade places with the first box in line, even across pits. Pick it, then a direction'),
    'c_fan':        ('蒲扇', 'Fan'),
    'c_fan_d':      ('扇飞直线上的第一个箱子，一路滑到撞上东西为止；路过坑会掉进去，遇到风车会转弯。选中时会显示落点',
                     'Blows the first box in line until something stops it. Pits swallow it, pinwheels turn it. The landing spot is shown while you aim'),
    'c_dye':        ('染料', 'Dye'),
    'c_dye_d':      ('让身旁的一个箱子换成另一种颜色。染哪一个，什么时候染？',
                     'The box next to you changes to the other colour. Which one, and when?'),
    'c_patch':      ('补丁', 'Patch'),
    'c_patch_d':    ('补平身旁的一个坑，省下一个箱子。深坑只能补一层',
                     'Papers over a pit next to you and saves a box. A deep pit takes one layer of it'),
    'c_items_note': ('道具数量由关卡给定，也可能放在地上等你去拿。它们是谜题的一部分，不是逃生舱',
                     'Items are fixed per level or lie on the floor. They are part of the puzzle, not a way out of it'),
}


class Lang(object):
    def __init__(self, code='zh'):
        self.code = code if code in LANGS else 'zh'

    def toggle(self):
        self.code = 'en' if self.code == 'zh' else 'zh'

    def pick(self, pair):
        return pair[0 if self.code == 'zh' else 1]

    def __call__(self, key, *args):
        pair = S.get(key)
        if pair is None:
            return key
        text = self.pick(pair)
        if '%' in text:
            text = text % args
        return text

    def chapter(self, n):
        return self.pick(CHAPTERS.get(n, ('', '')))

    def level(self, board):
        if self.code == 'en' and board.name_en:
            return board.name_en
        return board.name
