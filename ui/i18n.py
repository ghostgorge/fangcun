# -*- coding: utf-8 -*-
"""
Bilingual strings.

Layout rule that bit us before: the same sentence is noticeably wider in
English than in Chinese (a 211px Chinese line can reach 248px in English).
Anything positioned from a measured Chinese string will overflow the moment
the player switches language, so widths are reserved using whichever of the
two renders wider -- see ui.render.reserve().
"""

LANGS = ('zh', 'en')

S = {
    'title':        (u'\u65b9\u5bf8', 'FANGCUN'),
    'subtitle':     (u'\u63a8\u7bb1\u5b50\u7684\u673a\u5236\u91cd\u6784',
                     'Sokoban, reforged'),
    'start':        (u'\u5f00\u59cb', 'Play'),
    'chapters':     (u'\u7ae0\u8282', 'Chapters'),
    'settings':     (u'\u8bbe\u7f6e', 'Settings'),
    'quit':         (u'\u9000\u51fa', 'Quit'),
    'back':         (u'\u8fd4\u56de', 'Back'),
    'chapter':      (u'\u7b2c %d \u7ae0', 'Chapter %d'),
    'locked':       (u'\u672a\u89e3\u9501', 'Locked'),
    'unlock_hint':  (u'\u5b8c\u6210\u4e0a\u4e00\u7ae0 60%% \u7684\u5173\u5361\u89e3\u9501',
                     'Clear 60%% of the previous chapter to unlock'),
    'moves':        (u'\u6b65\u6570', 'Moves'),
    'par':          (u'\u6700\u4f18', 'Par'),
    'best':         (u'\u6700\u4f73', 'Best'),
    'undo':         (u'\u64a4\u9500', 'Undo'),
    'restart':      (u'\u91cd\u5f00', 'Restart'),
    'menu':         (u'\u83dc\u5355', 'Menu'),
    'hint':         (u'\u63d0\u793a', 'Hint'),
    'items':        (u'\u9053\u5177', 'Items'),
    'pull':         (u'\u62c9\u94a9', 'Hook'),
    'bomb':         (u'\u70b8\u836f', 'Bomb'),
    'anchor':       (u'\u951a\u70b9', 'Anchor'),
    'echo_rec':     (u'\u5f55\u5236\u4e2d  T \u7ed3\u675f', 'RECORDING  T to end'),
    'echo_left':    (u'\u5269\u4f59 %d', '%d left'),
    'deadlock':     (u'\u6b64\u5c40\u9762\u5df2\u65e0\u89e3', 'This position is lost'),
    'cleared':      (u'\u901a\u5173', 'Cleared'),
    'next':         (u'\u4e0b\u4e00\u5173', 'Next'),
    'retry':        (u'\u518d\u6765', 'Retry'),
    'lang':         (u'\u8bed\u8a00', 'Language'),
    'deadlock_on':  (u'\u6b7b\u5c40\u63d0\u793a', 'Deadlock warning'),
    'anim_on':      (u'\u52a8\u753b', 'Animation'),
    'on':           (u'\u5f00', 'On'),
    'off':          (u'\u5173', 'Off'),
    'cheat':        (u'\u4f5c\u5f0a', 'Cheat'),
    'cheat_skip':   (u'\u8df3\u8fc7\u672c\u5173', 'Skip level'),
    'cheat_all':    (u'\u89e3\u9501\u5168\u90e8\u7ae0\u8282', 'Unlock all chapters'),
    'cheat_dead':   (u'\u663e\u793a\u6b7b\u5c40\u683c', 'Show deadlock cells'),
    'cheat_close':  (u'\u5173\u95ed', 'Close'),
    'cheat_note':   (u'\u4f5c\u5f0a\u901a\u5173\u4e0d\u8ba1\u5165\u8bc4\u7ea7',
                     'Cheated clears are not rated'),
    'hint1':        (u'\u4e00\u7ea7\uff1a\u9ad8\u4eae\u8be5\u52a8\u7684\u7bb1\u5b50\uff08\u8bc4\u7ea7\u4e0a\u9650 2 \u661f\uff09',
                     'Tier 1: highlight the box to move (max 2 stars)'),
    'hint2':        (u'\u4e8c\u7ea7\uff1a\u663e\u793a\u5b83\u7684\u53bb\u5411\uff08\u8bc4\u7ea7\u4e0a\u9650 1 \u661f\uff09',
                     'Tier 2: show where it goes (max 1 star)'),
    'hint3':        (u'\u4e09\u7ea7\uff1a\u64ad\u653e\u5b8c\u6574\u89e3\u6cd5\uff08\u4e0d\u8ba1\u8bc4\u7ea7\uff09',
                     'Tier 3: play the full solution (unrated)'),
    'no_hint':      (u'\u672c\u5173\u65e0\u53ef\u7528\u63d0\u793a', 'No hint available'),
    'keys':         (u'\u65b9\u5411\u952e/WASD \u79fb\u52a8   Z \u64a4\u9500   R \u91cd\u5f00   Esc \u83dc\u5355',
                     'Arrows/WASD move   Z undo   R restart   Esc menu'),
    'keys_item':    (u'1/2/3 \u9053\u5177   T \u7ed3\u675f\u5f55\u5236',
                     '1/2/3 items   T end recording'),
    'cleared_pct':  (u'\u5b8c\u6210 %d/%d', '%d/%d cleared'),
    'codex':        (u'\u56fe\u9274', 'Codex'),
    'codex_hint':   (u'\u2190 \u2192 \u5207\u9875   Esc \u8fd4\u56de',
                     u'\u2190 \u2192 page   Esc back'),
    'cheat_demo':   (u'\u6f14\u793a\u5b8c\u6574\u89e3\u6cd5', 'Demo full solution'),
    'demo_solving': (u'\u6b63\u5728\u6c42\u89e3...', 'Solving...'),
    'demo_running': (u'\u6f14\u793a\u4e2d %d/%d', 'Demo %d/%d'),
    'demo_keys':    (u'\u7a7a\u683c \u6682\u505c   +/- \u901f\u5ea6   Esc \u505c\u6b62',
                     'Space pause   +/- speed   Esc stop'),
    'demo_paused':  (u'\u5df2\u6682\u505c', 'Paused'),
    'demo_fail':    (u'\u672c\u5173\u6c42\u89e3\u8d85\u65f6', 'Solver timed out'),
    'speed':        (u'\u901f\u5ea6 x%.1f', 'Speed x%.1f'),
    'c_wall':       (u'\u5899', 'Wall'),
    'c_wall_d':     (u'\u4e0d\u53ef\u901a\u884c', 'Impassable'),
    'c_goal':       (u'\u76ee\u6807\u70b9', 'Goal'),
    'c_goal_d':     (u'\u628a\u7bb1\u5b50\u63a8\u5230\u8fd9\u91cc\uff1b\u5168\u90e8\u5b8c\u6210\u5373\u8fc7\u5173',
                     'Push a box here; fill them all to clear'),
    'c_box':        (u'\u7bb1\u5b50', 'Box'),
    'c_box_d':      (u'\u53ea\u80fd\u63a8\u3001\u4e0d\u80fd\u62c9\uff1b\u4eba\u8981\u7ad9\u5728\u7bb1\u5b50\u6b63\u540e\u65b9',
                     'Push only, never pull; stand directly behind it'),
    'c_boxdone':    (u'\u7bb1\u5b50\u5df2\u5230\u4f4d', 'Box on goal'),
    'c_boxdone_d':  (u'\u5168\u573a\u552f\u4e00\u7684\u9ad8\u9971\u548c\u8272\uff0c\u626b\u4e00\u773c\u5c31\u77e5\u9053\u8fdb\u5ea6',
                     'The only saturated colour: read progress at a glance'),
    'c_player':     (u'\u73a9\u5bb6', 'You'),
    'c_player_d':   (u'\u56db\u5411\u79fb\u52a8\uff0c\u4e00\u6b21\u4e00\u683c',
                     'Four directions, one cell at a time'),
    'c_pit':        (u'\u6d45\u5751', 'Shallow pit'),
    'c_pit_d':      (u'\u7bb1\u5b50\u63a8\u8fdb\u53bb\u6c38\u4e45\u6d88\u5931\uff0c\u5751\u53d8\u6210\u8def\uff1b\u4eba\u4e0d\u80fd\u8e29\u7a7a\u5751',
                     'A box vanishes and the pit becomes floor; you cannot enter an open pit'),
    'c_deep':       (u'\u6df1\u5751', 'Deep pit'),
    'c_deep_d':     (u'\u8981\u8fde\u586b\u4e24\u4e2a\u7bb1\u5b50\u624d\u5e73\uff08\u6bd4\u6d45\u5751\u591a\u4e00\u5708\u5185\u6846\uff09',
                     'Needs two boxes (note the extra inner ring)'),
    'c_ice':        (u'\u51b0\u9762', 'Ice'),
    'c_ice_d':      (u'\u4eba\u548c\u7bb1\u5b50\u4e00\u76f4\u6ed1\u5230\u649e\u5899\u624d\u505c\u3002\u505c\u4f4d\u7531\u969c\u788d\u7269\u51b3\u5b9a\uff0c\u4e0d\u7531\u63a8\u529b\u51b3\u5b9a',
                     'You and boxes slide until something blocks. Layout decides where it stops, not you'),
    'c_plate':      (u'\u538b\u529b\u677f', 'Pressure plate'),
    'c_plate_d':    (u'\u677f\u4e0a\u6709\u7bb1\u5b50/\u4eba/\u56de\u54cd\u4f53\u65f6\u95e8\u5f00\uff0c\u79bb\u5f00\u5373\u5173',
                     'Doors open while a box, you, or an echo stands on it'),
    'c_door':       (u'\u95e8', 'Door'),
    'c_door_d':     (u'\u5b9e\u5fc3\uff1d\u5173\uff08\u4e0d\u53ef\u901a\uff09\uff0c\u53ea\u5269\u8fb9\u6846\uff1d\u5f00',
                     'Solid = shut; outline only = open'),
    'c_portal':     (u'\u4f20\u9001\u95e8', 'Portal'),
    'c_portal_d':   (u'\u540c\u8272\u4e00\u5bf9\uff1b\u4eba\u548c\u7bb1\u5b50\u90fd\u80fd\u8fc7\uff0c\u65b9\u5411\u4e0d\u53d8\uff1b\u51b0\u4e0a\u6ed1\u884c\u7a7f\u8fc7\u540e\u7ee7\u7eed\u6ed1',
                     'Same-colour pair; both you and boxes pass through keeping direction; a slide continues after it'),
    'c_pad':        (u'\u56de\u54cd\u70b9', 'Echo pad'),
    'c_pad_d':      (u'\u8e29\u4e0a\u53bb\u5f00\u59cb\u5f55\u5236\uff0c\u6309 T \u7ed3\u675f\uff1a\u573a\u666f\u56de\u9000\u5230\u8e29\u4e0a\u53bb\u90a3\u4e00\u523b',
                     'Step on it to record; press T to end and the world rewinds to that moment'),
    'c_echo':       (u'\u56de\u54cd\u4f53', 'Echo body'),
    'c_echo_d':     (u'\u91cd\u653e\u4f60\u521a\u624d\u7684\u52a8\u4f5c\uff1b\u80fd\u63a8\u7bb1\u3001\u80fd\u538b\u677f\u3001\u4f1a\u6321\u8def\uff0c\u8d70\u5b8c\u540e\u505c\u5728\u539f\u5730\u4e0d\u6d88\u5931',
                     'Replays your moves; pushes boxes, holds plates, blocks you, and STAYS where it ends'),
    'c_pull':       (u'\u62c9\u94a9 [1]', 'Hook [1]'),
    'c_pull_d':     (u'\u5411\u524d\u8d70\u7684\u540c\u65f6\u628a\u8eab\u540e\u7684\u7bb1\u5b50\u62d6\u8fc7\u6765\u3002\u5148\u6309 1 \u518d\u6309\u65b9\u5411',
                     'Step forward dragging the box behind you. Press 1 then a direction'),
    'c_bomb':       (u'\u70b8\u836f [2]', 'Bomb [2]'),
    'c_bomb_d':     (u'\u70b8\u6389\u76f8\u90bb\u7684\u4e00\u5835\u666e\u901a\u5899\uff08\u8fb9\u754c\u5899\u70b8\u4e0d\u52a8\uff09',
                     'Blow up one adjacent ordinary wall (border walls are immune)'),
    'c_anchor':     (u'\u951a\u70b9 [3]', 'Anchor [3]'),
    'c_anchor_d':   (u'\u6807\u8bb0\u4f4d\u7f6e\uff0c\u518d\u6309\u4e00\u6b21\u4f20\u9001\u56de\u53bb\u3002\u53ea\u4f20\u4eba\u4e0d\u4f20\u7bb1\u5b50\uff0c\u4e0d\u5f71\u54cd\u89e3\u6cd5',
                     'Drop a marker, press again to teleport back. Moves you only, never boxes'),
    'c_items_note': (u'\u9053\u5177\u6570\u91cf\u7531\u5173\u5361\u56fa\u5b9a\u7ed9\u5b9a\uff0c\u7528\u5b8c\u6ca1\u6709\u2014\u2014\u5b83\u4eec\u662f\u8c1c\u9898\u7684\u4e00\u90e8\u5206\uff0c\u4e0d\u662f\u9003\u751f\u8231',
                     'Item counts are fixed per level and never refill -- they are part of the puzzle, not an escape hatch'),

}


class Lang(object):
    def __init__(self, code='zh'):
        self.code = code if code in LANGS else 'zh'

    def toggle(self):
        self.code = 'en' if self.code == 'zh' else 'zh'

    def __call__(self, key, *args):
        pair = S.get(key)
        if pair is None:
            return key
        text = pair[0 if self.code == 'zh' else 1]
        if args:
            try:
                return text % args
            except Exception:
                return text
        return text

    def both(self, key):
        """Both variants -- used to reserve layout width."""
        pair = S.get(key)
        return pair if pair else (key, key)
