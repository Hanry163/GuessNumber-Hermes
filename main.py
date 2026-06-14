"""
main.py - 猜数字游戏 Kivy 主程序
Windows & Android 双版本
"""
import os
import sys
import socket
import threading
import json
import time

from kivy.utils import platform

# 设置 Kivy GL 后端 (仅 Windows 下用 glew，Android 使用默认的 sdl2)
if platform == 'win':
    os.environ['KIVY_GL_BACKEND'] = 'glew'

import kivy
kivy.require('2.1.0')

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.spinner import Spinner
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from game_core import (
    generate_secret, check_guess, is_surprise, format_hint,
    guess_from_list, validate_digit, validate_nickname
)

from rankings import (
    get_title, get_title_index, load_rankings, save_rankings,
    get_player, record_game, get_rankings, reset_rankings
)

from network_discovery import (
    GameServer, GameClient,
    NetworkDiscovery, DiscoveryServer,
    GAME_PORT
)

# 颜色主题
COLORS = {
    'bg_dark': (0.11, 0.11, 0.13, 1),
    'bg_card': (0.16, 0.16, 0.19, 1),
    'bg_input': (0.2, 0.2, 0.24, 1),
    'primary': (0.27, 0.55, 0.94, 1),
    'success': (0.18, 0.80, 0.44, 1),
    'danger': (0.94, 0.27, 0.27, 1),
    'warning': (0.94, 0.76, 0.20, 1),
    'secondary': (0.12, 0.24, 0.45, 1),
    'accent': (0.33, 0.20, 0.51, 1),
    'text': (0.93, 0.93, 0.95, 1),
    'text_dim': (0.6, 0.6, 0.65, 1),
    'digit_correct': (0.27, 0.94, 0.55, 1),
    'pos_correct': (0.27, 0.55, 0.94, 1),
}

IS_MOBILE = platform in ('android', 'ios')

# ── 中文字体设置 ────────────────────────────────────
_FONT_PATH = None

if platform == 'android':
    # Android 内置中文字体路径（按优先级）
    _android_fonts = [
        '/system/fonts/NotoSansSC-Regular.otf',
        '/system/fonts/DroidSansFallback.ttf',
        '/system/fonts/NotoSansCJK-Regular.ttc',
    ]
    for _f in _android_fonts:
        if os.path.exists(_f):
            _FONT_PATH = _f
            break
elif hasattr(sys, '_MEIPASS'):
    _exe_font = os.path.join(sys._MEIPASS, 'fonts', 'msyh.ttc')
    if os.path.exists(_exe_font):
        _FONT_PATH = _exe_font

if not _FONT_PATH and platform == 'win':
    # 优先用微软雅黑
    for _f in ['C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/simhei.ttf',
               'C:/Windows/Fonts/simsun.ttc']:
        if os.path.exists(_f):
            _FONT_PATH = _f
            break

if _FONT_PATH:
    from kivy.core.text import LabelBase
    LabelBase.register(name='ChineseFont', fn_regular=_FONT_PATH)


class ChineseLabel(Label):
    """支持中文显示的 Label"""
    def __init__(self, **kwargs):
        if _FONT_PATH:
            kwargs.setdefault('font_name', 'ChineseFont')
        super().__init__(**kwargs)


class ChineseButton(Button):
    """支持中文显示的 Button, 默认蓝底白字"""
    def __init__(self, **kwargs):
        if _FONT_PATH:
            kwargs.setdefault('font_name', 'ChineseFont')
        kwargs.setdefault('background_normal', '')
        kwargs.setdefault('background_down', '')
        kwargs.setdefault('background_color', COLORS['secondary'])
        kwargs.setdefault('color', COLORS['text'])
        super().__init__(**kwargs)


class ChineseToggleButton(ToggleButton):
    """支持中文显示的 ToggleButton"""
    def __init__(self, **kwargs):
        if _FONT_PATH:
            kwargs.setdefault('font_name', 'ChineseFont')
        kwargs.setdefault('background_normal', '')
        kwargs.setdefault('background_down', '')
        kwargs.setdefault('background_color', COLORS['bg_card'])
        kwargs.setdefault('color', COLORS['text'])
        super().__init__(**kwargs)
        self.color = COLORS['text']
        kwargs.setdefault('background_color', COLORS['primary'])
        kwargs.setdefault('color', COLORS['text'])
        super().__init__(**kwargs)


class DigitInput(TextInput):
    """单个数字输入框，最多1位，支持方向键和退格键导航"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.input_filter = 'int'
        self.font_size = dp(28) if IS_MOBILE else dp(24)
        self.size_hint = (1, None)
        self.height = dp(60) if IS_MOBILE else dp(50)
        self.halign = 'center'
        self.multiline = False
        self.background_color = COLORS['bg_input']
        self.foreground_color = COLORS['text']
        self.cursor_color = COLORS['primary']
        self.padding = (0, dp(10))
        if _FONT_PATH:
            self.font_name = 'ChineseFont'
        self.max_length = 1
        self.bind(text=self._on_text_change)

    def keyboard_on_key_down(self, window, keycode, text, modifiers):
        """拦截方向键/退格键导航，以及单数字替换"""
        scancode = keycode[0]
        parent = self.parent

        if parent and hasattr(parent, 'on_input_key'):
            if scancode == 8 or scancode == 127:  # Backspace
                if self.text:
                    self.text = ''
                else:
                    parent.on_input_key(self, 'prev')
                return True

            elif scancode == 275:  # Right arrow
                parent.on_input_key(self, 'next')
                return True

            elif scancode == 276:  # Left arrow
                parent.on_input_key(self, 'prev')
                return True

        # 拦截所有数字键，只保留最后1位（不让父类处理，避免 input_filter 叠加字符）
        if (48 <= scancode <= 57) or (96 <= scancode <= 105):
            digit = chr(scancode - 48) if scancode <= 57 else chr(scancode - 96)
            self.text = digit
            Clock.schedule_once(lambda dt: self._notify_parent(), 0)
            return True

        return super().keyboard_on_key_down(window, keycode, text, modifiers)

    def _on_text_change(self, instance, value):
        if not value:
            return
        # 兜底：只保留最后1个数字
        digits = ''.join(c for c in value if c.isdigit())
        if len(digits) > 1 or digits != value:
            instance.text = digits
            return
        # 数字输入完毕，通知父级跳转
        Clock.schedule_once(lambda dt: self._notify_parent(), 0)

    def _notify_parent(self):
        if self.text:
            parent = self.parent
            if parent and hasattr(parent, 'on_input_filled'):
                parent.on_input_filled(self)


class GuessRow(BoxLayout):
    """一行猜测历史记录"""
    def __init__(self, guess, digit_correct, pos_correct, is_highlight=False, **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = dp(40) if IS_MOBILE else dp(36)
        self.spacing = dp(5)
        self.padding = [dp(5), dp(2)]

        digits_str = ' '.join(str(d) for d in guess)
        digit_label = ChineseLabel(
            text=digits_str,
            font_size=dp(18) if IS_MOBILE else dp(16),
            color=COLORS['text'],
            size_hint_x=0.6,
            halign='center',
            valign='middle'
        )
        digit_label.bind(size=digit_label.setter('text_size'))

        result_str = f"D{digit_correct}  P{pos_correct}"
        color = COLORS['success'] if digit_correct == 4 and pos_correct == 4 else COLORS['text']
        result_label = ChineseLabel(
            text=result_str,
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=color,
            size_hint_x=0.4,
            halign='center',
            valign='middle'
        )
        result_label.bind(size=result_label.setter('text_size'))

        self.add_widget(digit_label)
        self.add_widget(result_label)


class PlayerGuessRow(BoxLayout):
    """一行带玩家名的猜测记录"""
    def __init__(self, player_name, guess, digit_correct, pos_correct, **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = dp(36) if IS_MOBILE else dp(32)
        self.spacing = dp(3)
        self.padding = [dp(5), dp(2)]

        name_label = ChineseLabel(
            text=player_name,
            font_size=dp(12) if IS_MOBILE else dp(11),
            
            size_hint_x=0.25,
            halign='left',
            valign='middle',
            text_size=(None, None)
        )
        self.add_widget(name_label)

        digits_str = ''.join(str(d) for d in guess)
        digit_label = ChineseLabel(
            text=digits_str,
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text'],
            size_hint_x=0.4,
            halign='center',
            valign='middle'
        )
        self.add_widget(digit_label)

        result_label = ChineseLabel(
            text=f"D{digit_correct} P{pos_correct}",
            font_size=dp(14) if IS_MOBILE else dp(12),
            color=COLORS['text'],
            size_hint_x=0.35,
            halign='right',
            valign='middle'
        )
        self.add_widget(result_label)


class GuessInputRow(BoxLayout):
    """四个数字输入框 + 提交按钮"""
    def __init__(self, on_submit, disabled=False, **kwargs):
        super().__init__(**kwargs)
        self.on_submit_callback = on_submit
        self.size_hint_y = None
        self.height = dp(75) if IS_MOBILE else dp(65)
        self.spacing = dp(8)
        self.padding = [dp(10), dp(5)]

        self.inputs = []
        for i in range(4):
            inp = DigitInput()
            inp.bind(text=self._on_input_change)
            self.inputs.append(inp)
            self.add_widget(inp)

        # 第4个输入框回车时触发提交
        self.inputs[3].bind(on_text_validate=self._submit_guess)

        self.submit_btn = ChineseButton(
            text='确定',
            font_size=dp(16) if IS_MOBILE else dp(14),
            size_hint=(0.7, 1),
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text'],
            disabled=disabled
        )
        self.submit_btn.bind(on_press=self._submit_guess)
        self.add_widget(self.submit_btn)

    def on_input_filled(self, instance):
        """DigitInput 数字输入完毕后调用，负责跳转到下一个输入框"""
        if instance not in self.inputs:
            return
        idx = self.inputs.index(instance)
        if idx < 3:
            nxt = self.inputs[idx + 1]
            Clock.schedule_once(lambda dt: setattr(nxt, 'focus', True), 0)
        else:
            Clock.schedule_once(lambda dt: setattr(self.submit_btn, 'focus', True), 0)

    def on_input_key(self, instance, direction):
        """DigitInput 方向键/退格键导航：direction='prev' 或 'next'"""
        if instance not in self.inputs:
            return
        idx = self.inputs.index(instance)
        if direction == 'prev':
            target_idx = idx - 1
            if target_idx >= 0:
                Clock.schedule_once(lambda dt: setattr(self.inputs[target_idx], 'focus', True), 0)
        elif direction == 'next':
            target_idx = idx + 1
            if target_idx <= 3:
                Clock.schedule_once(lambda dt: setattr(self.inputs[target_idx], 'focus', True), 0)
            elif target_idx == 4:
                Clock.schedule_once(lambda dt: setattr(self.submit_btn, 'focus', True), 0)

    def _on_input_change(self, instance, value):
        all_filled = all(inp.text for inp in self.inputs)
        self.submit_btn.disabled = not all_filled

    def _submit_guess(self, *args):
        if self.submit_btn.disabled:
            return
        guess_values = [inp.text for inp in self.inputs]
        if any(not v or len(v) != 1 or not v.isdigit() for v in guess_values):
            return
        guess = [int(v) for v in guess_values]
        self.on_submit_callback(guess)

    def clear(self):
        for inp in self.inputs:
            inp.text = ''
        self.submit_btn.disabled = True
        Clock.schedule_once(lambda dt: setattr(self.inputs[0], 'focus', True), 0.1)

    def set_disabled(self, disabled):
        for inp in self.inputs:
            inp.disabled = disabled
        if disabled:
            self.submit_btn.disabled = True


class HistoryScroll(ScrollView):
    """历史记录滚动区域"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.do_scroll_x = False
        self.do_scroll_y = True
        self.bar_width = dp(8)
        self.layout = BoxLayout(
            orientation='vertical',
            size_hint_y=None,
            spacing=dp(2),
            padding=[dp(5), dp(5)]
        )
        self.layout.bind(minimum_height=self.layout.setter('height'))
        self.add_widget(self.layout)

    def add_row(self, guess, digit_correct, pos_correct):
        row = GuessRow(guess, digit_correct, pos_correct)
        # 插入到最前面（索引0），最新记录始终在最上面
        self.layout.add_widget(row, index=0)
        # 下一帧滚动到顶部
        Clock.schedule_once(self._scroll_to_top, 0.05)

    def add_player_row(self, player_name, guess, digit_correct, pos_correct):
        row = PlayerGuessRow(player_name, guess, digit_correct, pos_correct)
        self.layout.add_widget(row, index=0)
        Clock.schedule_once(self._scroll_to_top, 0.05)

    def add_surprise_row(self, guess, digit_correct, pos_correct):
        row = GuessRow(guess, digit_correct, pos_correct, is_highlight=True)
        self.layout.add_widget(row, index=0)
        Clock.schedule_once(self._scroll_to_top, 0.05)

    def clear(self):
        self.layout.clear_widgets()

    def _scroll_to_top(self, dt):
        self.scroll_y = 1


class ConnectedClientWidget(BoxLayout):
    """已连接客户端显示组件"""
    def __init__(self, client_id, name, is_accepted=False, **kwargs):
        super().__init__(**kwargs)
        self.client_id = client_id
        self.size_hint_y = None
        self.height = dp(40) if IS_MOBILE else dp(36)
        self.spacing = dp(5)
        self.padding = [dp(10), dp(5)]

        self.toggle = ToggleButton(
            text=name,
            font_size=dp(14),
            size_hint_x=0.7,
            background_color=COLORS['bg_card'],
            background_normal='',
            color=COLORS['text'],
            state='down' if is_accepted else 'normal'
        )
        if _FONT_PATH:
            self.toggle.font_name = 'ChineseFont'
        self.add_widget(self.toggle)

        id_label = ChineseLabel(
            text=f'#{client_id}',
            font_size=dp(12),
            color=COLORS['text_dim'],
            size_hint_x=0.3,
            halign='right'
        )
        self.add_widget(id_label)

    @property
    def is_accepted(self):
        return self.toggle.state == 'down'


# ==============================
# 各种 Popup
# ==============================

class InfoPopup(Popup):
    """信息提示对话框"""
    def __init__(self, title, message, size_hint=None, **kwargs):
        super().__init__(**kwargs)
        self.title = title
        self.size_hint = size_hint or (0.8, 0.35)
        self.auto_dismiss = True

        layout = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(15))

        msg_label = ChineseLabel(
            text=message,
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text'],
            halign='center',
            valign='middle',
            text_size=(Window.width * 0.7, None)
        )
        layout.add_widget(msg_label)

        ok_btn = ChineseButton(
            text='确定',
            font_size=dp(14),
            size_hint_y=None,
            height=dp(50),
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text']
        )
        ok_btn.bind(on_press=lambda x: self.dismiss())
        layout.add_widget(ok_btn)
        self.add_widget(layout)


class SurprisePopup(Popup):
    """猜中惊喜弹窗"""
    def __init__(self, guess_count, winner_name=None, on_new_game=None,
                 total_wins=0, title='', best=None, **kwargs):
        super().__init__(**kwargs)
        self.title = ' '  # 空标题避免Kivy默认字体渲染中文为方框
        self.size_hint = (0.85, 0.55)
        self.auto_dismiss = False

        if winner_name:
            msg = f'{winner_name} 猜中了!\n恭喜！共用了 {guess_count} 次'
        else:
            msg = f' 猜中了！\n一共用了 {guess_count} 次'

        layout = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(20))
        layout.add_widget(ChineseLabel(
            text=msg,
            font_size=dp(22) if IS_MOBILE else dp(18),
            color=COLORS['text'],
            halign='center', valign='middle',
            size_hint_y=None, height=dp(65)
        ))

        if title:
            win_msg = f'段位: {title}  |  共 {total_wins} 胜'
            layout.add_widget(ChineseLabel(
                text=win_msg,
                font_size=dp(16) if IS_MOBILE else dp(14),
                color=COLORS['warning'],
                halign='center', valign='middle',
                size_hint_y=None, height=dp(35)
            ))

        if best:
            layout.add_widget(ChineseLabel(
                text=f'最佳: 最少 {best["guesses"]} 次 / {best["time"]:.1f}s',
                font_size=dp(13) if IS_MOBILE else dp(12),
                color=COLORS['text_dim'],
                halign='center', valign='middle',
                size_hint_y=None, height=dp(25)
            ))

        ok_btn = ChineseButton(
            text='太棒了！',
            font_size=dp(18),
            size_hint_y=None, height=dp(55),
            background_color=COLORS['primary'],
            background_normal='', color=COLORS['text']
        )
        ok_btn.bind(on_press=lambda x: (self.dismiss(), on_new_game() if on_new_game else None))
        layout.add_widget(ok_btn)
        self.add_widget(layout)

class ModeSelectScreen(BoxLayout):
    """模式选择画面"""
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.spacing = dp(20)
        self.padding = [dp(30), dp(40)]

        title = ChineseLabel(
            text='猜数字',
            font_size=dp(48) if IS_MOBILE else dp(40),
            color=COLORS['text'],
            size_hint_y=0.2,
            halign='center',
            valign='middle'
        )
        title.bind(size=title.setter('text_size'))
        self.add_widget(title)

        subtitle = ChineseLabel(
            text='数字不重复 • 四位数 • 多人对战',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text_dim'],
            size_hint_y=0.08,
            halign='center',
            valign='middle'
        )
        subtitle.bind(size=subtitle.setter('text_size'))
        self.add_widget(subtitle)

        # 战绩面板
        data = app.player_data or {}
        name = app.player_name or ''
        wins = data.get('total_wins', 0)
        total = data.get('total_wins', 0)
        title_name = get_title(total)
        win_rate = f'{wins*100//total}%' if total > 0 else '-'
        avg_guesses = f'{data.get("total_guesses",0)/total:.1f}' if total > 0 else '-'
        best = data.get('best_game', None)
        if best and isinstance(best, dict):
            best_str = f'最少 {best.get("guesses", "?")} 次 / {best.get("time", "?"):.0f}s'
        else:
            best_str = '无'

        info_box = BoxLayout(orientation='vertical', size_hint_y=None,
                             height=dp(110), spacing=dp(3),
                             padding=[dp(10), dp(6)])
        info_box.add_widget(ChineseLabel(
            text=f'{name} | {title_name} | {wins}胜 / {total}局',
            font_size=dp(13), color=COLORS['text'], size_hint_y=None, height=dp(26)))
        info_box.add_widget(ChineseLabel(
            text=f'胜率 {win_rate} | 均 {avg_guesses} 次',
            font_size=dp(12), color=COLORS['text_dim'], size_hint_y=None, height=dp(24)))
        info_box.add_widget(ChineseLabel(
            text=f'最佳战绩: {best_str}',
            font_size=dp(12), color=COLORS['primary'], size_hint_y=None, height=dp(24)))
        self.add_widget(info_box)

        btn_layout = BoxLayout(
            orientation='vertical',
            spacing=dp(12),
            size_hint_y=0.45,
            pos_hint={'center_x': 0.5}
        )

        single_btn = ChineseButton(
            text='单机模式',
            font_size=dp(22) if IS_MOBILE else dp(18),
            size_hint=(0.7, None),
            height=dp(55) if IS_MOBILE else dp(50),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text']
        )
        single_btn.bind(on_press=lambda x: self._start_single())
        btn_layout.add_widget(single_btn)

        rank_btn = ChineseButton(
            text='查看排行榜',
            font_size=dp(18),
            size_hint=(0.7, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['secondary'],
            background_normal='',
            color=COLORS['text']
        )
        rank_btn.bind(on_press=lambda x: app.show_ranking_screen())
        btn_layout.add_widget(rank_btn)

        online_btn = ChineseButton(
            text='联网模式',
            font_size=dp(22) if IS_MOBILE else dp(18),
            size_hint=(0.7, None),
            height=dp(55) if IS_MOBILE else dp(50),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['accent'],
            background_normal='',
            color=COLORS['text']
        )
        online_btn.bind(on_press=lambda x: self._start_online())
        btn_layout.add_widget(online_btn)

        self.add_widget(btn_layout)

        switch_btn = ChineseButton(text='切换用户', font_size=dp(12),
                                   size_hint=(0.3, None), height=dp(32),
                                   pos_hint={'center_x': 0.5},
                                   background_color=COLORS['bg_card'])
        switch_btn.bind(on_press=lambda x: app.show_nickname_screen())
        self.add_widget(switch_btn)

    def _start_single(self):
        self.app.show_single_player_screen()

    def _start_online(self):
        self.app.show_network_select_screen()



# ==============================
# 昵称输入界面
# ==============================

class NicknameScreen(BoxLayout):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.spacing = dp(20)
        self.padding = [dp(30), dp(60)]

        title = ChineseLabel(
            text='猜数字',
            font_size=dp(42) if IS_MOBILE else dp(36),
            color=COLORS['text'],
            size_hint_y=0.25, halign='center', valign='middle'
        )
        title.bind(size=title.setter('text_size'))
        self.add_widget(title)

        input_area = BoxLayout(orientation='vertical', spacing=dp(10),
                               size_hint_y=None, height=dp(200),
                               pos_hint={'center_x': 0.5, 'center_y': 0.5})
        input_area.add_widget(ChineseLabel(
            text='请输入你的昵称',
            font_size=dp(20) if IS_MOBILE else dp(17),
            color=COLORS['text'], halign='center',
            size_hint_y=None, height=dp(35)))

        self.name_input = TextInput(
            text='', font_size=dp(28) if IS_MOBILE else dp(24),
            size_hint=(0.8, None), height=dp(55) if IS_MOBILE else dp(48),
            pos_hint={'center_x': 0.5}, halign='center',
            background_color=COLORS['bg_input'],
            foreground_color=COLORS['text'],
            cursor_color=COLORS['primary'],
            padding=(0, dp(12)), write_tab=False, multiline=False)
        if _FONT_PATH:
            self.name_input.font_name = 'ChineseFont'
        input_area.add_widget(self.name_input)

        self.error_label = ChineseLabel(
            text='', font_size=dp(13) if IS_MOBILE else dp(11),
            color=COLORS['danger'], halign='center',
            size_hint_y=None, height=dp(25))
        input_area.add_widget(self.error_label)

        input_area.add_widget(ChineseLabel(
            text='规则: 中文不超过8字 / 英文不超过16字符',
            font_size=dp(12) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'], halign='center',
            size_hint_y=None, height=dp(25)))
        self.add_widget(input_area)

        btn_layout = BoxLayout(orientation='vertical', spacing=dp(12),
                               size_hint_y=None, height=dp(120),
                               pos_hint={'center_x': 0.5})
        confirm_btn = ChineseButton(
            text='确定', font_size=dp(20) if IS_MOBILE else dp(17),
            size_hint=(0.6, None), height=dp(52) if IS_MOBILE else dp(46),
            pos_hint={'center_x': 0.5}, background_color=COLORS['primary'],
            background_normal='', color=COLORS['text'])
        confirm_btn.bind(on_press=lambda x: self._confirm())
        btn_layout.add_widget(confirm_btn)
        self.add_widget(btn_layout)

    def _confirm(self):
        name = self.name_input.text.strip()
        if not name:
            self.error_label.text = '昵称不能为空'
            return
        valid, msg = validate_nickname(name)
        if not valid:
            self.error_label.text = msg
            return
        self.app.player_name = name
        self.app.player_data = load_rankings().get('players', {}).get(name, None)
        self.app.show_mode_select()

# ==============================
# 排行榜界面
# ==============================

class RankingScreen(BoxLayout):
    TAB_NAMES = ['胜局榜', '次数榜', '用时榜']
    TAB_KEYS  = ['wins', 'avg_guesses', 'avg_time']

    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.spacing = dp(8)
        self.padding = [dp(10), dp(15)]

        # 顶部栏
        top = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(10))
        back_btn = ChineseButton(text='返回', font_size=dp(14), size_hint_x=0.2,
                                 background_color=COLORS['secondary'])
        back_btn.bind(on_press=lambda x: app.show_mode_select())
        top.add_widget(back_btn)
        top.add_widget(ChineseLabel(text='排行榜', font_size=dp(18),
                                    color=COLORS['text'], halign='center'))
        self.add_widget(top)

        # Tab 标签页
        tab_bar = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        self.tab_btns = []
        for i, name in enumerate(self.TAB_NAMES):
            btn = ChineseToggleButton(text=name, group='rank_tab', font_size=dp(14),
                                      state='down' if i == 0 else 'normal')
            btn.bind(on_press=lambda x, idx=i: self._switch_tab(idx))
            tab_bar.add_widget(btn)
            self.tab_btns.append(btn)
        self.add_widget(tab_bar)

        # 内容区
        self.list_layout = BoxLayout(orientation='vertical', size_hint_y=1, spacing=dp(3))
        self.add_widget(self.list_layout)

        # 重置按钮
        reset_btn = ChineseButton(text='重置排行榜', font_size=dp(13),
                                  size_hint=(0.4, None), height=dp(38),
                                  pos_hint={'center_x': 0.5},
                                  background_color=COLORS['danger'])
        reset_btn.bind(on_press=lambda x: self._confirm_reset())
        self.add_widget(reset_btn)

        self._switch_tab(0)

    def _switch_tab(self, idx):
        self.list_layout.clear_widgets()
        key = self.TAB_KEYS[idx]
        all_rankings = get_rankings()
        rankings = all_rankings.get(key, [])

        if not rankings:
            self.list_layout.add_widget(ChineseLabel(
                text='暂无数据', font_size=dp(16), color=COLORS['text_dim'],
                size_hint_y=None, height=dp(50)))
            return

        for rank_num, name, entry in rankings:
            row = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
            medal = ''
            if rank_num == 1:    medal = '#1 '
            elif rank_num == 2:  medal = '#2 '
            elif rank_num == 3:  medal = '#3 '

            if key == 'wins':
                wins = entry.get('wins', 0)
                display = f'{medal}{name}  {wins}胜 ({get_title(wins)})'
            elif key == 'avg_guesses':
                display = f'{medal}{name}  均 {entry["avg_guesses"]:.1f}次'
            elif key == 'avg_time':
                display = f'{medal}{name}  均 {entry["avg_time"]:.1f}秒'

            row.add_widget(ChineseLabel(text=display, font_size=dp(12),
                                        color=COLORS['text'], halign='left'))
            self.list_layout.add_widget(row)

    def _confirm_reset(self):
        content = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(10))
        content.add_widget(ChineseLabel(text='确定要清除全部排行榜数据?',
                                        font_size=dp(16), color=COLORS['text']))
        btn_box = BoxLayout(size_hint_y=None, height=dp(45), spacing=dp(10))
        yes_btn = ChineseButton(text='确定', background_color=COLORS['danger'])
        yes_btn.bind(on_press=lambda x: self._do_reset(x))
        btn_box.add_widget(yes_btn)
        no_btn = ChineseButton(text='取消', background_color=COLORS['bg_card'], background_normal='', color=COLORS['text'])
        no_btn.bind(on_press=lambda x: self._dismiss_popup(x))
        btn_box.add_widget(no_btn)
        content.add_widget(btn_box)
        popup = Popup(title='警告', content=content,
                      size_hint=(0.6, 0.35), auto_dismiss=False)
        self._reset_popup = popup
        popup.open()

    def _do_reset(self, btn):
        reset_rankings()
        self._reset_popup.dismiss()
        self._switch_tab(0)

    def _dismiss_popup(self, btn):
        if hasattr(self, '_reset_popup'):
            self._reset_popup.dismiss()
# ==============================
# 单机游戏界面
# ==============================

class SinglePlayerScreen(BoxLayout):
    """单机游戏画面"""
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.padding = [dp(10), dp(10)]
        self.spacing = dp(5)

        self.secret = generate_secret()
        self.guess_count = 0
        self.start_time = time.time()

        # 顶部栏
        top_bar = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        back_btn = ChineseButton(
            text='返回',
            font_size=dp(14),
            size_hint_x=0.18,
            background_color=COLORS['secondary'],
            background_normal='',
            color=COLORS['text']
        )
        back_btn.bind(on_press=lambda x: self._go_back())
        top_bar.add_widget(back_btn)

        top_bar.add_widget(ChineseLabel(
            text='猜数字 - 单机',
            font_size=dp(18) if IS_MOBILE else dp(16),
            color=COLORS['text']
        ))

        new_game_btn = ChineseButton(
            text='新局',
            font_size=dp(14),
            size_hint_x=0.18,
            background_color=COLORS['secondary'],
            background_normal='',
            color=COLORS['text']
        )
        new_game_btn.bind(on_press=lambda x: self._new_game())
        top_bar.add_widget(new_game_btn)

        hint_btn = ChineseButton(
            text='提示',
            font_size=dp(14),
            size_hint_x=0.18,
            background_color=COLORS['warning'],
            background_normal=''
        )
        hint_btn.bind(on_press=lambda x: self._show_hint())
        top_bar.add_widget(hint_btn)
        self.add_widget(top_bar)

        # 提示说明
        guide = BoxLayout(size_hint_y=None, height=dp(28))
        guide.add_widget(ChineseLabel(
            text='反馈:  数字正确=D  位置正确=P',
            font_size=dp(13) if IS_MOBILE else dp(12),
            color=COLORS['text_dim'],
            halign='center'
        ))

        # 回合计数
        self.count_label = ChineseLabel(
            text='第 0 次',
            font_size=dp(13) if IS_MOBILE else dp(12),
            color=COLORS['text_dim'],
            size_hint_x=0.4,
            halign='right'
        )
        guide.add_widget(self.count_label)
        self.add_widget(guide)

        # 输入行
        self.input_row = GuessInputRow(on_submit=self._on_guess)
        self.add_widget(self.input_row)

        # 历史记录
        self.add_widget(ChineseLabel(
            text='历史记录',
            font_size=dp(14),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(25),
            halign='left'
        ))

        self.history = HistoryScroll()
        self.add_widget(self.history)

        # 状态栏
        self.status_label = ChineseLabel(
            text='输入4位数字开始游戏！',
            font_size=dp(14) if IS_MOBILE else dp(12),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(30),
            halign='center'
        )
        self.add_widget(self.status_label)

    def _on_guess(self, guess):
        dc, pc = check_guess(self.secret, guess)
        self.guess_count += 1
        self.count_label.text = f'第 {self.guess_count} 次'

        if is_surprise(dc, pc):
            self.history.add_surprise_row(guess, dc, pc)
            self.input_row.set_disabled(True)
            elapsed = time.time() - self.start_time
            result = record_game(self.app.player_name, self.guess_count, elapsed)
            title_name = result.get('title', get_title(result['total_wins']))
            self.status_label.text = f'全部猜对！！共用了 {self.guess_count} 次！'
            self.status_label.color = COLORS['success']
            SurprisePopup(guess_count=self.guess_count, total_wins=result['total_wins'],
                          title=title_name, best=result.get('best_game'),
                          on_new_game=self._new_game).open()
        else:
            self.history.add_row(guess, dc, pc)
            self.status_label.text = f'D: {dc}  P: {pc}'
            self.status_label.color = COLORS['text']
            self.input_row.clear()

    def _show_hint(self):
        hint = ''.join(str(d) for d in self.secret)
        InfoPopup(title='提示 提示', message=f'秘密数字是: {hint}').open()

    def _new_game(self):
        self.secret = generate_secret()
        self.guess_count = 0
        self.start_time = time.time()
        self.count_label.text = '第 0 次'
        self.history.clear()
        self.input_row.clear()
        self.input_row.set_disabled(False)
        self.status_label.text = '新游戏已开始！输入4位数字开始！'
        self.status_label.color = COLORS['text_dim']

    def _go_back(self):
        self.app.show_mode_select()


# ==============================
# 联网模式 - 选择角色
# ==============================

class NetworkSelectScreen(BoxLayout):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.spacing = dp(20)
        self.padding = [dp(30), dp(40)]

        title = ChineseLabel(
            text='联网模式',
            font_size=dp(36) if IS_MOBILE else dp(30),
            color=COLORS['text'],
            size_hint_y=0.15,
            halign='center',
            valign='middle'
        )
        title.bind(size=title.setter('text_size'))
        self.add_widget(title)

        desc = ChineseLabel(
            text='选择设备角色',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text_dim'],
            size_hint_y=0.08,
            halign='center',
            valign='middle'
        )
        desc.bind(size=desc.setter('text_size'))
        self.add_widget(desc)

        # 本机IP信息
        ip_label = ChineseLabel(
            text=self._get_local_ip(),
            font_size=dp(12) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'],
            halign='center', valign='middle',
            size_hint_y=None, height=dp(24)
        )
        self.add_widget(ip_label)

        btn_layout = BoxLayout(orientation='vertical', spacing=dp(12), size_hint_y=0.45)
        btn_layout.add_widget(ChineseButton(
            text='作为服务器',
            font_size=dp(20) if IS_MOBILE else dp(18),
            size_hint=(0.7, None),
            height=dp(60) if IS_MOBILE else dp(55),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text'],
            on_press=lambda x: self._start_as_server()
        ))
        btn_layout.add_widget(ChineseButton(
            text='搜索并加入',
            font_size=dp(20) if IS_MOBILE else dp(18),
            size_hint=(0.7, None),
            height=dp(55) if IS_MOBILE else dp(50),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['secondary'],
            background_normal='',
            color=COLORS['text'],
            on_press=lambda x: self._start_as_client()
        ))
        btn_layout.add_widget(ChineseButton(
            text='返回',
            font_size=dp(16),
            size_hint=(0.5, None),
            height=dp(46),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['bg_card'],
            background_normal='',
            color=COLORS['text_dim'],
            on_press=lambda x: self.app.show_mode_select()
        ))
        self.add_widget(btn_layout)

    def _get_local_ip(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(1)
            s.connect(('10.254.254.254', 1))
            ip = s.getsockname()[0]
            s.close()
            return f'本机IP: {ip}'
        except:
            return ''

    def _start_as_server(self):
        self.app.show_server_lobby()

    def _start_as_client(self):
        self.app.show_client_search()


# ==============================
# 服务器端游戏主界面 - 服务端同时也参与游戏
# ==============================

class ServerGameScreen(BoxLayout):
    """服务端界面 - 支持大厅和游戏两种模式"""
    def __init__(self, app, server, accepted_ids, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.server = server
        self.accepted_ids = accepted_ids
        self.orientation = 'vertical'
        self.padding = [dp(10), dp(10)]
        self.spacing = dp(3)

        self.guess_count = 0
        self.is_lobby_mode = True  # 大厅模式不出现在游戏界面
        self.temp_server = None  # 大厅模式下存储临时server
        self.client_widgets = {}  # 存储客户端组件

        # 顶部栏
        top_bar = BoxLayout(size_hint_y=None, height=dp(45), spacing=dp(5))
        self.leave_btn = ChineseButton(
            text='退出',
            font_size=dp(13),
            size_hint_x=0.15,
            background_color=COLORS['danger'],
            background_normal='',
            color=COLORS['text']
        )
        self.leave_btn.bind(on_press=lambda x: self._leave())
        top_bar.add_widget(self.leave_btn)

        self.title_label = ChineseLabel(
            text='服务器大厅',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text']
        )
        top_bar.add_widget(self.title_label)

        self.end_btn = ChineseButton(
            text='结束',
            font_size=dp(13),
            size_hint_x=0.15,
            background_color=COLORS['danger'],
            background_normal='',
            color=COLORS['text']
        )
        self.end_btn.bind(on_press=lambda x: self._end_game())
        top_bar.add_widget(self.end_btn)

        self.transfer_btn = ChineseButton(
            text='移交',
            font_size=dp(12),
            size_hint_x=0.13,
            background_color=COLORS['accent'],
            background_normal='',
            color=COLORS['text']
        )
        self.transfer_btn.bind(on_press=lambda x: self._transfer_server())
        top_bar.add_widget(self.transfer_btn)
        self.add_widget(top_bar)

        # 玩家/参与者信息
        self.players_label = ChineseLabel(
            text='等待客户端连接...',
            font_size=dp(13) if IS_MOBILE else dp(12),
            
            size_hint_y=None,
            height=dp(22)
        )
        self.add_widget(self.players_label)

        # 客户端列表滚动区（大厅模式下显示）
        self.client_list_label = ChineseLabel(
            text='已连接设备:',
            font_size=dp(13),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(22),
            halign='left'
        )
        self.add_widget(self.client_list_label)

        self.client_scroll = ScrollView(do_scroll_x=False, size_hint_y=None)
        self.client_scroll.height = dp(200) if IS_MOBILE else dp(160)
        self.client_layout = BoxLayout(
            orientation='vertical',
            size_hint_y=None,
            spacing=dp(2)
        )
        self.client_layout.bind(minimum_height=self.client_layout.setter('height'))
        self.client_scroll.add_widget(self.client_layout)
        self.add_widget(self.client_scroll)

        # 开始游戏按钮（大厅模式）
        self.start_btn = ChineseButton(
            text='开始游戏',
            font_size=dp(18) if IS_MOBILE else dp(16),
            size_hint_y=None,
            height=dp(50),
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text'],
            disabled=True
        )
        self.start_btn.bind(on_press=lambda x: self._start_game_action())
        self.add_widget(self.start_btn)

        # 游戏说明（非大厅模式下显示）
        self.guide = BoxLayout(size_hint_y=None, height=dp(25))
        self.guide.add_widget(ChineseLabel(
            text='反馈: 数字正确=D  位置正确=P',
            font_size=dp(12) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'],
            halign='center'
        ))
        self.count_label = ChineseLabel(
            text='0次',
            font_size=dp(12),
            color=COLORS['text_dim'],
            size_hint_x=0.3,
            halign='right'
        )
        self.guide.add_widget(self.count_label)
        self.add_widget(self.guide)

        # 输入行
        self.input_row = GuessInputRow(on_submit=self._on_guess, disabled=True)
        self.add_widget(self.input_row)

        # 历史记录
        self.add_widget(ChineseLabel(
            text='猜数字记录',
            font_size=dp(13),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(22),
            halign='left'
        ))
        self.history = HistoryScroll()
        self.add_widget(self.history)

        # 状态栏
        self.status_label = ChineseLabel(
            text='等待游戏开始...',
            font_size=dp(13) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(25),
            halign='center'
        )
        self.add_widget(self.status_label)

        # 默认隐藏游戏元素
        self._set_lobby_visible(True)

    def _set_lobby_visible(self, is_lobby):
        """切换大厅/游戏显示"""
        self.client_list_label.opacity = 1.0 if is_lobby else 0.0
        self.client_list_label.disabled = not is_lobby
        self.client_scroll.opacity = 1.0 if is_lobby else 0.0
        self.client_scroll.disabled = not is_lobby
        self.start_btn.opacity = 1.0 if is_lobby else 0.0
        self.start_btn.disabled = not is_lobby
        self.end_btn.opacity = 1.0 if is_lobby else 0.0
        self.end_btn.disabled = not is_lobby

    def _init_lobby_server(self):
        """大厅模式：启动服务器"""
        device_name = f"服务器-{self.app.player_name}"
        self.temp_server = GameServer(
            device_name=device_name,
            on_event=self._server_event_handler
        )
        self.temp_server.start()
        self.server = self.temp_server

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('10.255.255.255', 1))
            local_ip = s.getsockname()[0]
        except:
            local_ip = '127.0.0.1'
        finally:
            s.close()

        self.players_label.text = f'本机: {local_ip}:{GAME_PORT}  等待客户端...'
        self.server.on_event = self._server_event_handler
        Clock.schedule_interval(lambda dt: self._update_lobby_ui(), 1.0)

    def _update_lobby_ui(self):
        if self.server:
            clist = self.server.client_list
            count = len(clist)
            # 更新客户端列表显示
            self.client_layout.clear_widgets()
            for cid, name in clist.items():
                widget = ConnectedClientWidget(cid, name, is_accepted=True)
                self.client_layout.add_widget(widget)
            self.players_label.text = f'已连接: {count} 台设备'
            self.start_btn.disabled = count == 0

    def _start_game_action(self):
        """大厅模式：开始游戏"""
        accepted = []
        for cid in self.server.client_list:
            accepted.append(cid)

        self.server.set_accept_list(accepted)
        self.server.start_game()
        self.is_lobby_mode = False
        self._setup_game_mode()

    def _setup_game_mode(self):
        """切换到游戏模式"""
        self.title_label.text = '服务器游戏中'
        self.leave_btn.text = '退出'
        self._set_lobby_visible(False)
        self.input_row.set_disabled(False)
        self.input_row.clear()
        self.status_label.text = '游戏已开始！输入4位数字参与！'
        self.status_label.color = COLORS['text_dim']
        self.players_label.text = f'参与者: {len(self.accepted_ids)} 人'

    def _server_event_handler(self, event, data):
        Clock.schedule_once(lambda dt: self._handle_server_event(event, data))

    def _handle_server_event(self, event, data):
        if self.is_lobby_mode:
            # 大厅模式只刷新UI
            pass
        elif event == 'game_won':
            self.input_row.set_disabled(True)
            name = data.get('name', '某玩家')
            gc = data.get('guess_count', 0)
            self.status_label.text = f'{name} 获胜！'
            self.status_label.color = COLORS['success']
            SurprisePopup(
                guess_count=gc, winner_name=name,
                on_new_game=self._ask_new_round
            ).open()
    def _on_guess(self, guess):
        """服务器端自己猜"""
        if not self.server or not self.server._game_active:
            return
        from game_core import check_guess, is_surprise
        dc, pc = check_guess(self.server._secret, guess)
        self.guess_count += 1
        self.count_label.text = f'{self.guess_count}次'

        self.history.add_player_row('[我]', guess, dc, pc)

        if is_surprise(dc, pc):
            self.server._game_active = False
            self.server._winner = (-1, '[服务器]')
            self.input_row.set_disabled(True)
            self.status_label.text = ' 你赢了！'
            self.status_label.color = COLORS['success']
            self.server._broadcast_to_clients({
                'type': 'game_over',
                'winner_id': -1,
                'winner_name': '[服务器]'
            })
            SurprisePopup(
                guess_count=self.guess_count, winner_name='[服务器]',
                on_new_game=self._ask_new_round
            ).open()
        else:
            self.input_row.clear()

    def _end_game(self):
        if self.server:
            self.server.end_game()
        self.input_row.set_disabled(True)
        self.status_label.text = '游戏已结束'
        self.status_label.color = COLORS['text_dim']

    def _ask_new_round(self):
        popup = Popup(
            title='继续游戏？',
            size_hint=(0.8, 0.35),
            auto_dismiss=False
        )
        layout = BoxLayout(orientation='vertical', spacing=dp(15), padding=dp(20))
        layout.add_widget(ChineseLabel(
            text='是否开始新一轮游戏？',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text']
        ))
        btn_row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(50))
        y_btn = ChineseButton(
            text='开始新游戏',
            font_size=dp(14),
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text']
        )
        y_btn.bind(on_press=lambda x: (popup.dismiss(), self._start_new_round()))
        n_btn = ChineseButton(
            text='退出',
            font_size=dp(14),
            background_color=COLORS['danger'],
            background_normal='',
            color=COLORS['text']
        )
        n_btn.bind(on_press=lambda x: (popup.dismiss(), self._leave()))
        btn_row.add_widget(y_btn)
        btn_row.add_widget(n_btn)
        layout.add_widget(btn_row)
        popup.add_widget(layout)
        popup.open()

    def _start_new_round(self):
        self.guess_count = 0
        self.count_label.text = '0次'
        self.history.clear()
        self.input_row.clear()
        self.input_row.set_disabled(False)
        self.status_label.text = '新一轮游戏已开始！'
        self.status_label.color = COLORS['text_dim']
        self.server.start_game()

    def _transfer_server(self):
        client_list = self.server.client_list if self.server else {}
        if not client_list:
            InfoPopup(title='提示', message='没有其他客户端可移交服务器').open()
            return

        popup = Popup(title='选择新服务器', size_hint=(0.7, 0.5), auto_dismiss=True)
        layout = BoxLayout(orientation='vertical', spacing=dp(10), padding=dp(10))
        layout.add_widget(ChineseLabel(
            text='选择移交服务器的目标设备:',
            font_size=dp(14),
            color=COLORS['text'],
            size_hint_y=None,
            height=dp(30)
        ))

        for cid, name in client_list.items():
            btn = ChineseButton(
                text=name,
                font_size=dp(14),
                size_hint_y=None,
                height=dp(45),
                background_color=COLORS['bg_card'],
                background_normal='',
                color=COLORS['text']
            )
            btn.bind(on_press=lambda x, c=cid: self._do_transfer(c))
            layout.add_widget(btn)

        popup.add_widget(layout)
        popup.open()

    def _do_transfer(self, new_cid):
        client_list = self.server.client_list
        name = client_list.get(new_cid, '未知')
        self.server._broadcast_to_clients({
            'type': 'server_transfer',
            'new_server_cid': new_cid,
            'new_server_name': f'新服务器-{name}'
        })
        InfoPopup(title='提示', message=f'服务器已移交给 {name}').open()
        self._leave()

    def _leave(self):
        if self.server:
            self.server.stop()
        if self.temp_server:
            self.temp_server.stop()
        self.app.show_mode_select()


# ==============================
# 客户端大厅（等待游戏开始）
# ==============================

class ClientLobbyScreen(BoxLayout):
    """客户端等待大厅"""
    def __init__(self, app, client, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.client = client
        self.orientation = 'vertical'
        self.spacing = dp(15)
        self.padding = [dp(20), dp(30)]

        self.title = ChineseLabel(
            text='已连接到服务器',
            font_size=dp(28) if IS_MOBILE else dp(24),
            color=COLORS['success'],
            size_hint_y=0.1,
            halign='center',
            valign='middle'
        )
        self.title.bind(size=self.title.setter('text_size'))
        self.add_widget(self.title)

        self.info = ChineseLabel(
            text=f'服务器: {client.server_name}\n等待游戏开始...',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text_dim'],
            size_hint_y=0.2,
            halign='center',
            valign='middle'
        )
        self.info.bind(size=self.info.setter('text_size'))
        self.add_widget(self.info)

        self.players_label = ChineseLabel(
            text='在线玩家:',
            font_size=dp(14),
            color=COLORS['text'],
            size_hint_y=0.2,
            halign='center',
            valign='middle'
        )
        self.players_label.bind(size=self.players_label.setter('text_size'))
        self.add_widget(self.players_label)

        self.player_list = ChineseLabel(
            text='',
            font_size=dp(14),
            color=COLORS['text_dim'],
            size_hint_y=0.3,
            halign='center',
            valign='top'
        )
        self.player_list.bind(size=self.player_list.setter('text_size'))
        self.add_widget(self.player_list)

        leave_btn = ChineseButton(
            text='← 断开连接',
            font_size=dp(16) if IS_MOBILE else dp(14),
            size_hint=(0.5, None),
            height=dp(50),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['danger'],
            background_normal='',
            color=COLORS['text'],
            on_press=lambda x: self._leave()
        )
        self.add_widget(leave_btn)

        # 注册客户端事件
        client.on_event = lambda e, d: Clock.schedule_once(lambda dt: self._handle_event(e, d))

        Clock.schedule_interval(lambda dt: self._update_players(), 2.0)

    def _handle_event(self, event, data):
        if event == 'game_start':
            accepted = data.get('accepted_ids', [])
            my_id = self.client.client_id
            if my_id in accepted:
                self.app.show_client_game_screen(self.client)
        elif event == 'disconnected':
            InfoPopup(title='提示', message='连接已断开').open()
            Clock.schedule_once(lambda dt: self.app.show_mode_select(), 0.5)

    def _update_players(self):
        clist = self.client.client_list
        if clist:
            text = '\n'.join(f'• {v} (ID:{k})' for k, v in clist.items())
            self.players_label.text = f'在线玩家 ({len(clist)}):'
            self.player_list.text = text
        else:
            self.players_label.text = '在线玩家:'
            self.player_list.text = '暂无'

    def _leave(self):
        self.client.disconnect()
        self.app.show_mode_select()


# ==============================
# 客户端游戏主界面
# ==============================

class ClientGameScreen(BoxLayout):
    """客户端游戏画面"""
    def __init__(self, app, client, game_active=False, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.client = client
        self.orientation = 'vertical'
        self.padding = [dp(10), dp(10)]
        self.spacing = dp(5)

        self.guess_count = 0
        self.game_active = game_active

        # 顶部栏
        top_bar = BoxLayout(size_hint_y=None, height=dp(45), spacing=dp(5))
        leave_btn = ChineseButton(
            text='退出',
            font_size=dp(13),
            size_hint_x=0.15,
            background_color=COLORS['danger'],
            background_normal='',
            color=COLORS['text'],
            on_press=lambda x: self._leave()
        )
        top_bar.add_widget(leave_btn)

        top_bar.add_widget(ChineseLabel(
            text=f'{client.server_name}',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text']
        ))
        self.add_widget(top_bar)

        # 提示说明
        guide = BoxLayout(size_hint_y=None, height=dp(25))
        guide.add_widget(ChineseLabel(
            text='反馈: 数字正确=D  位置正确=P',
            font_size=dp(12) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'],
            halign='center'
        ))
        self.count_label = ChineseLabel(
            text='0次',
            font_size=dp(12),
            color=COLORS['text_dim'],
            size_hint_x=0.3,
            halign='right'
        )
        guide.add_widget(self.count_label)
        self.add_widget(guide)

        # 输入行 - 根据 game_active 决定是否启用
        self.input_row = GuessInputRow(on_submit=self._on_guess, disabled=not self.game_active)
        self.add_widget(self.input_row)

        # 历史记录
        self.add_widget(ChineseLabel(
            text='所有玩家猜数字记录',
            font_size=dp(13),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(22),
            halign='left'
        ))
        self.history = HistoryScroll()
        self.add_widget(self.history)

        # 状态栏
        init_text = '游戏已开始！输入4位数字参与！' if self.game_active else '等待游戏开始...'
        self.status_label = ChineseLabel(
            text=init_text,
            font_size=dp(13) if IS_MOBILE else dp(11),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(25),
            halign='center'
        )
        self.add_widget(self.status_label)

        # 注册客户端事件（直接监听，不需要连锁回调）
        self.client.on_event = lambda e, d: Clock.schedule_once(
            lambda dt: self._handle_client_event(e, d)
        )

    def _handle_client_event(self, event, data):
        if event == 'game_start':
            accepted = data.get('accepted_ids', [])
            my_id = self.client.client_id
            if my_id in accepted:
                self.game_active = True
                self.guess_count = 0
                self.count_label.text = '0次'
                self.input_row.set_disabled(False)
                self.input_row.clear()
                self.status_label.text = '游戏已开始！输入4位数字参与！'
                self.status_label.color = COLORS['text_dim']
            else:
                self.status_label.text = '你未参与本轮游戏'
                self.status_label.color = COLORS['text_dim']

        elif event == 'guess_result':
            if 'error' in data:
                self.status_label.text = f'错误: {data["error"]}'
                self.status_label.color = COLORS['danger']
            else:
                dc = data.get('digit_correct', 0)
                pc = data.get('position_correct', 0)
                self.history.add_player_row('[我]', data.get('guess', []), dc, pc)
                self.status_label.text = f'反馈: D{dc} P{pc}'
                self.status_label.color = COLORS['text']

        elif event == 'game_over':
            self.game_active = False
            self.input_row.set_disabled(True)
            winner = data.get('winner_name', '某玩家')
            gc = data.get('guess_count', 0)
            self.status_label.text = f'{winner} 获胜！'
            self.status_label.color = COLORS['success']
            SurprisePopup(
                guess_count=gc, winner_name=winner
            ).open()

        elif event == 'new_round':
            self.game_active = False
            self.status_label.text = '等待服务器开始新游戏'
            self.status_label.color = COLORS['text_dim']

        elif event == 'server_transfer':
            new_name = data.get('new_server_name', '新服务器')
            InfoPopup(title='服务器转移', message=f'服务器已移交给 {new_name}').open()

        elif event == 'disconnected':
            self.game_active = False
            self.input_row.set_disabled(True)
            InfoPopup(title='提示', message='与服务器的连接已断开').open()

    def _on_guess(self, guess):
        if not self.game_active:
            return
        self.guess_count += 1
        self.count_label.text = f'{self.guess_count}次'
        self.client.send_guess(guess)
        self.input_row.clear()
        self.status_label.text = f'已发送第 {self.guess_count} 次猜测'
        self.status_label.color = COLORS['text']

    def _leave(self):
        self.client.disconnect()
        self.app.show_mode_select()


# ==============================
# 主应用
# ==============================

class GuessNumberApp(App):
    """猜数字游戏主应用"""
    title = '猜数字'
    icon = ''

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.root_screen = None
        self.device_name = '玩家'
        self.player_name = ''
        self.player_data = None
        self._screen_stack = []

    def build(self):
        self.root_screen = BoxLayout(orientation='vertical')
        self.show_nickname_screen()

        # 窗口尺寸初始化（延迟到 GUI 框架就绪后）
        from kivy.clock import Clock
        Clock.schedule_once(self._setup_window, 0)

        # Android 返回键处理
        if platform == 'android':
            Window.bind(on_keyboard=self._android_back)

        return self.root_screen

    def _android_back(self, window, key, scancode, codepoint, modifier):
        """Android 返回键：返回上一页"""
        if key == 27:  # Escape / Back
            if len(self._screen_stack) >= 2:
                self._screen_stack.pop()
                prev = self._screen_stack[-1]
                self.clear_screen()
                self.root_screen.add_widget(prev)
            else:
                # 在首页按返回键弹出确认退出
                popup = Popup(
                    title=' ',
                    size_hint=(0.7, 0.35),
                    auto_dismiss=True
                )
                layout = BoxLayout(orientation='vertical', spacing=dp(15), padding=dp(20))
                layout.add_widget(Label(
                    text='确定退出游戏？',
                    font_size=dp(18),
                    color=COLORS['text'],
                    halign='center', valign='middle'
                ))
                btn_layout = BoxLayout(spacing=dp(15), size_hint_y=None, height=dp(50))
                btn_yes = Button(
                    text='退出',
                    background_color=COLORS['danger'],
                    background_normal='',
                    color=COLORS['text']
                )
                btn_yes.bind(on_press=lambda x: (popup.dismiss(), self.stop()))
                btn_no = Button(
                    text='取消',
                    background_color=COLORS['bg_card'],
                    background_normal='',
                    color=COLORS['text']
                )
                btn_no.bind(on_press=lambda x: popup.dismiss())
                btn_layout.add_widget(btn_no)
                btn_layout.add_widget(btn_yes)
                layout.add_widget(btn_layout)
                popup.add_widget(layout)
                popup.open()
            return True
        return False

    def _push_screen(self, screen):
        """记录当前页面到栈，供返回键使用"""
        if self.root_screen and self.root_screen.children:
            current = self.root_screen.children[0]
            if current != screen:
                self._screen_stack.append(current)

    def _setup_window(self, dt):
        from kivy.core.window import Window
        if not IS_MOBILE:
            Window.size = (420, 750)
        else:
            Window.maximize()
        Window.clearcolor = COLORS['bg_dark']

    def clear_screen(self):
        self.root_screen.clear_widgets()

    def show_nickname_screen(self):
        self.clear_screen()
        screen = NicknameScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_mode_select(self):
        self.clear_screen()
        screen = ModeSelectScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_ranking_screen(self):
        self.clear_screen()
        screen = RankingScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_single_player_screen(self):
        self.clear_screen()
        screen = SinglePlayerScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_network_select_screen(self):
        self.clear_screen()
        screen = NetworkSelectScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_server_lobby(self):
        """服务器大厅 - 带等待、管理功能"""
        self.clear_screen()
        # 服务器开在大厅里
        server_screen = ServerGameScreen(app=self, server=None, accepted_ids=[])
        server_screen.is_lobby_mode = True
        # 大厅模式启动服务器
        server_screen._init_lobby_server()
        self.root_screen.add_widget(server_screen)

    def show_server_game_screen(self, server, accepted_ids):
        self.clear_screen()
        screen = ServerGameScreen(app=self, server=server, accepted_ids=accepted_ids)
        screen.is_lobby_mode = False
        screen._setup_game_mode()
        self.root_screen.add_widget(screen)

    def show_client_search(self):
        self.clear_screen()
        screen = ClientSearchScreen(app=self)
        self.root_screen.add_widget(screen)

    def show_client_lobby(self, client):
        self.clear_screen()
        client.on_event = lambda e, d: None
        screen = ClientLobbyScreen(app=self, client=client)
        self.root_screen.add_widget(screen)

    def show_client_game_screen(self, client):
        self.clear_screen()
        client.on_event = lambda e, d: None
        screen = ClientGameScreen(app=self, client=client, game_active=True)
        self.root_screen.add_widget(screen)


# ==============================
# 客户端搜索界面（补充完整方法）
# ==============================

class ClientSearchScreen(BoxLayout):
    """客户端搜索服务器"""
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.orientation = 'vertical'
        self.spacing = dp(20)
        self.padding = [dp(30), dp(40)]

        self.client = None
        self._searching = False

        title = ChineseLabel(
            text='搜索服务器...',
            font_size=dp(28) if IS_MOBILE else dp(24),
            color=COLORS['text'],
            size_hint_y=0.15,
            halign='center',
            valign='middle'
        )
        title.bind(size=title.setter('text_size'))
        self.add_widget(title)

        self.status = ChineseLabel(
            text='正在扫描局域网...',
            font_size=dp(16) if IS_MOBILE else dp(14),
            color=COLORS['text_dim'],
            size_hint_y=0.1,
            halign='center',
            valign='middle'
        )
        self.status.bind(size=self.status.setter('text_size'))
        self.add_widget(self.status)

        self.add_widget(ChineseLabel())

        self.cancel_btn = ChineseButton(
            text='取消',
            font_size=dp(18) if IS_MOBILE else dp(16),
            size_hint=(0.5, None),
            height=dp(55),
            pos_hint={'center_x': 0.5},
            background_color=COLORS['bg_card'],
            background_normal='',
            color=COLORS['text']
        )
        self.cancel_btn.bind(on_press=lambda x: self._cancel())
        self.add_widget(self.cancel_btn)

        # 手动输入IP
        self.manual_box = BoxLayout(
            orientation='vertical',
            spacing=dp(10),
            size_hint_y=None,
            height=dp(120)
        )
        self.manual_box.add_widget(ChineseLabel(
            text='或手动输入服务器IP:',
            font_size=dp(14),
            color=COLORS['text_dim'],
            size_hint_y=None,
            height=dp(25)
        ))
        ip_row = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(50))
        self.ip_input = TextInput(
            text='192.168.',
            font_size=dp(16),
            size_hint_x=0.7,
            background_color=COLORS['bg_input'],
            foreground_color=COLORS['text'],
            multiline=False
        )
        if _FONT_PATH:
            self.ip_input.font_name = 'ChineseFont'
        ip_row.add_widget(self.ip_input)
        connect_btn = ChineseButton(
            text='连接',
            font_size=dp(14),
            size_hint_x=0.3,
            background_color=COLORS['primary'],
            background_normal='',
            color=COLORS['text']
        )
        connect_btn.bind(on_press=lambda x: self._manual_connect())
        ip_row.add_widget(connect_btn)
        self.manual_box.add_widget(ip_row)
        self.add_widget(self.manual_box)

        Clock.schedule_once(lambda dt: self._start_search(), 0.1)

    def _start_search(self):
        self.cancel_btn.text = '取消搜索'
        self._searching = True
        threading.Thread(target=self._search_thread, daemon=True).start()

    def _search_thread(self):
        discovery = NetworkDiscovery()
        addr = discovery.start_discovery(timeout=3.0)
        if addr:
            Clock.schedule_once(lambda dt: self._connect_to(addr[0]))
        else:
            Clock.schedule_once(lambda dt: self._search_failed())

    def _connect_to(self, host):
        self.client = GameClient(
            device_name=self.app.player_name,
            on_event=lambda e, d: None
        )
        self.status.text = f'正在连接 {host}...'

        def connect_thread():
            if self.client.connect(host):
                Clock.schedule_once(lambda dt: self._connected())
            else:
                Clock.schedule_once(lambda dt: self._search_failed())

        threading.Thread(target=connect_thread, daemon=True).start()

    def _connected(self):
        self.app.show_client_lobby(self.client)

    def _search_failed(self):
        self.status.text = '未找到服务器，请确保服务器已开启'
        self.cancel_btn.text = '返回'
        self.cancel_btn.bind(on_press=lambda x: self.app.show_mode_select())

    def _manual_connect(self):
        ip = self.ip_input.text.strip()
        if not ip:
            return
        self.status.text = f'正在连接 {ip}...'
        self._connect_to(ip)

    def _cancel(self):
        self._searching = False
        self.app.show_mode_select()


if __name__ == '__main__':
    GuessNumberApp().run()
