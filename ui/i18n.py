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
    4: ('风车', 'Pinwheels'),
    5: ('薄纸', 'Tissue'),
    6: ('机关', 'Gates'),
    7: ('月洞', 'Portals'),
    8: ('双色', 'Two Colours'),
    9: ('巧匠', 'Tools'),
    10: ('对影', 'Mirror Twin'),
    11: ('回响', 'Echo'),
    12: ('合卷', 'The Whole Scroll'),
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
    'restart':      ('重开', 'Restart'),
    'menu':         ('选关', 'Levels'),
    'hint':         ('提示', 'Hint'),
    'items':        ('道具', 'Items'),
    'pull':         ('红线', 'Thread'),
    'bomb':         ('剪刀', 'Scissors'),
    'anchor':       ('图钉', 'Pushpin'),
    'swap':         ('换位符', 'Swap'),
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
    'keys':         ('方向键/WASD 移动 · 鼠标点格子行走 · Z 撤销 · R 重开 · H 提示',
                     'Arrows/WASD move, click to walk, Z undo, R restart, H hint'),
    'keys_item':    ('1-4 使用道具 · T 录制回响 · F11 全屏 · Esc 返回',
                     '1-4 items, T record echo, F11 full screen, Esc back'),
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
    'c_wall':       ('墙', 'Wall'),
    'c_wall_d':     ('过不去。里侧的墙可以用剪刀剪开，最外圈剪不动',
                     'Impassable. Scissors cut inner walls, never the frame'),
    'c_goal':       ('花位', 'Goal'),
    'c_goal_d':     ('把箱子推到这里，全部点亮就过关',
                     'Push a box here; light them all to clear the level'),
    'c_box':        ('箱子', 'Box'),
    'c_box_d':      ('只能推、不能拉，一次只推得动一个。推进死角就回不来了，按 Z 撤销',
                     'Push only, never pull, one at a time. Stuck in a corner? Press Z to undo'),
    'c_boxdone':    ('点亮的箱子', 'Box on goal'),
    'c_boxdone_d':  ('全场唯一会发光的东西，扫一眼就知道进度',
                     'The only thing that glows: read your progress at a glance'),
    'c_player':     ('你', 'You'),
    'c_player_d':   ('四向移动，一次一格', 'Four directions, one cell at a time'),
    'c_pit':        ('坑', 'Pit'),
    'c_pit_d':      ('箱子推进去就补平了，箱子也没了。人跨不过空坑。牺牲哪一个？',
                     'A box fills it and is gone. You cannot cross an open pit. Which one goes?'),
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
    'c_plate':      ('压板与门', 'Plate and gate'),
    'c_plate_d':    ('板上有箱子或人时，所有的门打开；离开就关',
                     'While a box or a body is on a plate every gate is open'),
    'c_door':       ('门', 'Gate'),
    'c_door_d':     ('关着时谁也过不去。站在门洞里不会被夹住',
                     'Shut, it blocks everything. Standing in the opening keeps it open'),
    'c_portal':     ('月洞门', 'Portal'),
    'c_portal_d':   ('同色一对，人和箱子都能穿过。出口被占住时只能停在洞口',
                     'Same-colour pairs carry you and boxes. If the exit is taken you stop at the mouth'),
    'c_red':        ('红箱', 'Red box'),
    'c_red_d':      ('红箱只认红花位，青箱只认青花位。放错了不亮，箱角会标出被它盖住的花',
                     'Red boxes only light red goals, teal only teal. A badge shows the goal a wrong box covers'),
    'c_red_goal':   ('红花位', 'Red goal'),
    'c_red_goal_d': ('六瓣是红，四瓣是青。看不清颜色时数花瓣',
                     'Six petals for red, four for teal, in case colours are hard to tell'),
    'c_twin':       ('对影', 'Mirror twin'),
    'c_twin_d':     ('你动它也动，左右相反、上下相同。它能推箱、能踩板；让其中一个撞墙来错开位置',
                     'Moves when you do, left and right swapped. Lean one on a wall to shift the pair'),
    'c_pad':        ('回响点', 'Echo bell'),
    'c_pad_d':      ('站上去按 T 开始录制，走几步再按 T：时间倒回，分身会重演你刚才的脚步',
                     'Stand here, press T, walk, press T again: time rewinds and an echo repeats your steps'),
    'c_echo':       ('回响分身', 'Echo'),
    'c_echo_d':     ('你走一步它走一步。能推箱、能压板、会挡路，走完就留在原地',
                     'Steps when you step. Pushes boxes, holds plates, blocks you, and stays where it ends'),
    'c_pull':       ('红线 [1]', 'Thread [1]'),
    'c_pull_d':     ('往前走一步，同时把身后的箱子拖过来。先按 1，再按方向',
                     'Step forward and drag the box behind you. Press 1, then a direction'),
    'c_bomb':       ('剪刀 [2]', 'Scissors [2]'),
    'c_bomb_d':     ('剪掉身旁的一堵里墙。先按 2，再按方向',
                     'Cut away one inner wall next to you. Press 2, then a direction'),
    'c_anchor':     ('图钉 [3]', 'Pushpin [3]'),
    'c_anchor_d':   ('按 3 钉在脚下，再按 3 就回到那里。墙和门都拦不住',
                     'Press 3 to pin this spot, 3 again to jump back, walls and gates or not'),
    'c_swap':       ('换位符 [4]', 'Swap charm [4]'),
    'c_swap_d':     ('和直线上看到的第一个箱子互换位置，隔着坑也行。先按 4，再按方向',
                     'Trade places with the first box in line, even across pits. Press 4, then a direction'),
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
