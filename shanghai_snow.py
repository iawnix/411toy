import random
import time
import math
import threading
from rich.live import Live
from rich.console import Console
from rich.text import Text
from pynput import keyboard

# === 全局状态控制 ===
class GlobalState:
    running = True
    wind_speed = 0.2

# === 配置区域 ===
LIGHTNING_CHANCE = 0.01
MAX_SNOW_HEIGHT = 4
MELT_CHANCE = 0.015

# === 资源库：致密型积雨云 ===
# 使用您提供的纹理，增加体积感
BIG_CLOUD_SHAPES = [
    [
        "      _______        ",
        "    _/#######\\_     ",
        "   /###########\\    ",
        "  (##############)   ",
        "  (++++++++++++++)   "
    ],
    [
        "         ___          ",
        "      __/##\\__       ",
        "    _/########\\_     ",
        "   (#############)    ",
        "   /############\\    ",
        "  (+++++++++++++++)   "
    ],
    [
        "      __    __        ",
        "     (##)  (##)       ",
        "   _(####)(####)_     ",
        "  (##############)    ",
        " (++++++++++++++++)   "
    ],
    [
        "        ____          ",
        "      _(####)_        ",
        "     (########)       ",
        "    (##########)      ",
        "     (++++++++)       "
    ]
]

# 冰蓝系雪花 (针对亮背景优化)
SNOWFLAKES = [
    {"char": "❄", "color": "deep_sky_blue1", "speed": 1.0}, # 深蓝，在亮背景显眼
    {"char": "❅", "color": "sky_blue2", "speed": 0.8},      
    {"char": "•", "color": "cornflower_blue", "speed": 0.6}, 
    {"char": ".", "color": "grey50", "speed": 0.4},          
]

# === 键盘控制逻辑 ===
def on_press(key):
    try:
        # 1. 风力控制
        if key == keyboard.Key.left:
            GlobalState.wind_speed = max(GlobalState.wind_speed - 0.5, -4.0)
        elif key == keyboard.Key.right:
            GlobalState.wind_speed = min(GlobalState.wind_speed + 0.5, 4.0)
        elif key == keyboard.Key.space:
            GlobalState.wind_speed = 0.0
        
        # 2. 退出控制 (q)
        elif hasattr(key, 'char') and key.char == 'q':
            GlobalState.running = False
            return False # 停止监听器
            
        # 3. 退出控制 (Ctrl+D)
        # Ctrl+D 的 ASCII 码是 \x04
        elif hasattr(key, 'char') and key.char == '\x04':
            GlobalState.running = False
            return False

    except AttributeError:
        pass

def start_keyboard_listener():
    listener = keyboard.Listener(on_press=on_press)
    listener.daemon = True # 守护线程，主程序退出时自动结束
    listener.start()

# === 核心类定义 ===

class Cloud:
    def __init__(self, screen_width, shape_data):
        self.shape = shape_data
        self.width = len(shape_data[0])
        self.height = len(shape_data)
        self.x = float(random.randint(0, screen_width))
        
        # 悬浮参数
        self.base_y = float(random.randint(1, 4))
        self.y = self.base_y
        self.float_phase = random.uniform(0, 2 * math.pi)
        self.float_speed = random.uniform(0.05, 0.1)
        self.float_amp = random.uniform(0.3, 0.8)
        
        self.speed = random.uniform(0.02, 0.06)

    def move(self, screen_width):
        # 水平移动
        actual_speed = self.speed + (GlobalState.wind_speed * 0.02)
        self.x += actual_speed
        
        # 垂直悬浮 (呼吸感)
        self.float_phase += self.float_speed
        self.y = self.base_y + math.sin(self.float_phase) * self.float_amp

        # 循环屏幕
        if self.x > screen_width: self.x = -self.width
        elif self.x < -self.width: self.x = screen_width

class LightningBolt:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.active = False
        self.flash_timer = 0
        self.path = []

    def trigger(self):
        self.active = True
        self.flash_timer = 4 
        start_x = random.randint(5, self.width - 5)
        curr_x = start_x
        self.path = []
        for y in range(2, self.height):
            self.path.append((y, curr_x))
            curr_x += random.choice([-2, -1, 0, 1, 2])
            curr_x = max(0, min(curr_x, self.width - 1))

    def update(self):
        if self.flash_timer > 0: self.flash_timer -= 1
        else: self.active = False

class SnowDrop:
    def __init__(self, width, height):
        self.reset(width, height, initial=True)

    def reset(self, width, height, initial=False):
        self.x = float(random.randint(0, width - 1))
        self.y = float(random.randint(-height, 0)) if initial else 0.0
        self.style = random.choice(SNOWFLAKES)
        self.speed = self.style["speed"] * random.uniform(0.8, 1.3)
        self.landed = False

    def move(self, height, width, ground_data):
        if self.landed: return
        self.y += self.speed
        wind_offset = (random.random() - 0.5) * 0.5 + (GlobalState.wind_speed * self.speed)
        self.x += wind_offset
        if self.x >= width: self.x = 0
        elif self.x < 0: self.x = width - 1

        col = int(self.x)
        current_pile_height = len(ground_data.get(col, []))
        ground_y = (height - 1) - 1 - current_pile_height
        
        if self.y >= ground_y:
            self.y = ground_y
            self.landed = True

class SnowStorm:
    def __init__(self):
        self.console = Console()
        self.width = self.console.width
        self.height = self.console.height
        self.clouds = [Cloud(self.width, random.choice(BIG_CLOUD_SHAPES)) for _ in range(3)]
        self.lightning = LightningBolt(self.width, self.height)
        density = int(self.width * self.height * 0.05)
        self.drops = [SnowDrop(self.width, self.height) for _ in range(density)]
        self.ground_data = {} 

    def apply_melting(self):
        for col in list(self.ground_data.keys()):
            stack = self.ground_data[col]
            if len(stack) > 0:
                if random.random() < MELT_CHANCE:
                    stack.pop(0)

    def apply_physics(self):
        wind = GlobalState.wind_speed
        cols = list(range(self.width))
        random.shuffle(cols)

        for col in cols:
            if col not in self.ground_data or not self.ground_data[col]: continue
            current_h = len(self.ground_data[col])
            left_col = (col - 1) % self.width
            right_col = (col + 1) % self.width
            h_left = len(self.ground_data.get(left_col, []))
            h_right = len(self.ground_data.get(right_col, []))
            
            target_col = None
            if current_h > h_left + 1: target_col = left_col
            elif current_h > h_right + 1: target_col = right_col
            if target_col is None and abs(wind) > 1.5 and random.random() < 0.3:
                if wind > 0 and current_h > h_right: target_col = right_col
                elif wind < 0 and current_h > h_left: target_col = left_col

            if target_col is not None:
                target_h = len(self.ground_data.get(target_col, []))
                if target_h < MAX_SNOW_HEIGHT:
                    snow_block = self.ground_data[col].pop()
                    if target_col not in self.ground_data: self.ground_data[target_col] = []
                    self.ground_data[target_col].append(snow_block)

    def update(self):
        if self.console.width != self.width or self.console.height != self.height:
            self.width = self.console.width
            self.height = self.console.height
            self.ground_data = {}

        if not self.lightning.active and random.random() < LIGHTNING_CHANCE:
            self.lightning.trigger()
        self.lightning.update()

        for cloud in self.clouds: cloud.move(self.width)
        self.apply_melting()
        self.apply_physics()

        for drop in self.drops:
            if drop.landed:
                col = int(drop.x)
                if 0 <= col < self.width:
                    if col not in self.ground_data: self.ground_data[col] = []
                    if len(self.ground_data[col]) < MAX_SNOW_HEIGHT:
                        self.ground_data[col].append(drop.style)
                drop.reset(self.width, self.height)
            else:
                drop.move(self.height, self.width, self.ground_data)

    def __rich__(self):
        self.update()
        
        # 背景色：灰白 (Snow White / Grey90)
        bg_color = "grey90" 
        # 闪电时变成亮青，模拟高亮过曝
        if self.lightning.active and self.lightning.flash_timer > 2:
             bg_color = "light_cyan1" 
        
        canvas = Text(style=f"on {bg_color}")
        screen_grid = {}
        render_bottom = self.height - 1

        # 1. 绘制云朵
        for cloud in self.clouds:
            start_y, start_x = int(cloud.y), int(cloud.x)
            for r, line in enumerate(cloud.shape):
                
                # 云朵颜色逻辑
                # 顶部(受光面)
                if "#" in line: cloud_color = "white"
                # 底部(阴影面 + 纹理)
                elif "+" in line: cloud_color = "sky_blue2"
                # 中间部分
                else: cloud_color = "light_cyan1"

                for c, char in enumerate(line):
                    if char != " ":
                        draw_x = (start_x + c) % self.width
                        draw_y = start_y + r
                        if 0 <= draw_y < self.height:
                            # 稍微加深一点云朵颜色以在亮背景显示
                            final_color = "grey50" if cloud_color == "white" else "cornflower_blue"
                            screen_grid[(draw_y, draw_x)] = {"char": char, "color": final_color}

        # 2. 积雪渲染 (冰蓝分层)
        for col, stack in self.ground_data.items():
            for i, style in enumerate(stack):
                row = render_bottom - 1 - i
                if 0 <= row < self.height:
                    display_style = style.copy()
                    if i == len(stack) - 1: display_style["color"] = "deep_sky_blue1" # 顶层深蓝轮廓
                    elif i == len(stack) - 2: display_style["color"] = "sky_blue2"
                    else: display_style["color"] = "grey74" # 底层淡化
                    screen_grid[(row, col)] = display_style

        # 3. 飘雪
        for drop in self.drops:
            r, c = int(drop.y), int(drop.x)
            if 0 <= r < render_bottom and 0 <= c < self.width:
                if (r, c) not in screen_grid:
                    screen_grid[(r, c)] = drop.style

        # 4. 闪电
        if self.lightning.active:
            for (r, c) in self.lightning.path:
                if 0 <= r < render_bottom and 0 <= c < self.width:
                    # 橙色闪电，增加对比度
                    screen_grid[(r, c)] = {"char": "⚡", "color": "orange1 bold"}

        # 渲染
        main_view_height = self.height - 1
        for row in range(main_view_height):
            line = Text()
            current_col = 0
            row_pixels = sorted([c for r, c in screen_grid.keys() if r == row])
            for col in row_pixels:
                if col > current_col: line.append(" " * (col - current_col))
                pixel = screen_grid[(row, col)]
                line.append(pixel["char"], style=pixel["color"])
                current_col = col + 1
            if current_col < self.width: line.append(" " * (self.width - current_col))
            line.append("\n")
            canvas.append(line)

        # 状态栏
        status_bar = Text(f" 风力: {GlobalState.wind_speed:.1f} | [q]退出 | [Ctrl+C/D]强制退出 ", style="white on #005f87", justify="center")
        status_bar.pad_right(self.width - len(status_bar))
        canvas.append(status_bar)
        
        return canvas

def main():
    start_keyboard_listener()
    console = Console()
    console.show_cursor(False)
    console.clear()
    
    try:
        storm = SnowStorm()
        # auto_refresh=False 配合手动控制，或者使用默认
        # 使用 vertical_overflow="crop" 防止滚动闪烁
        with Live(storm, refresh_per_second=24, screen=True, vertical_overflow="crop") as live:
            while GlobalState.running:
                time.sleep(0.04)
                
    except KeyboardInterrupt:
        # 捕获 Ctrl+C，不做任何报错，直接退出
        pass
    finally:
        console.show_cursor(True)
        # 打印结束语，确认程序已彻底退出
        print("❄ 模拟结束，再见！")

if __name__ == "__main__":
    main()