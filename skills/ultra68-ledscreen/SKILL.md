---
name: ultra68-ledscreen
description: 为达尔优 Dareu Ultra68 键盘的 335 颗 LED 点阵灯屏（模块化 Fn 区灯屏）设计内容：滚动/静态/闪烁文字、像素画、逐帧动画、图片/GIF 转换、频谱/雨滴/心跳等程序化灯效，以及用 JSON 描述的多图层场景动画（精灵、运动路径、射击、爆炸、闪屏），输出 UniHub 动画 JSON / 原生 GIF / 仿真预览，并能通过 USB HID 直接写入灯屏（不用开 UniHub）。用户提到 Ultra68、达尔优灯屏、点阵屏、键盘灯屏动画、UniHub 灯屏时使用。
---

# 达尔优 Ultra68 灯屏设计

## 屏幕事实（已在真机确认）

- Ultra68 的 Fn 区可以换成灯屏模块：**67 列 × 5 行 RGB，共 335 颗 LED**（UniHub 设备信息显示「灯屏规格 67 × 5 RGB」，灯屏固件 1.18）。
- 灯屏是**独立的 USB 设备**（VID 0C45 / PID 8009，名为 “Wire Gaming Keyboard”），和键盘本体（369B:02B1）分开。必须用数据线或 2.4G 接收器连接，蓝牙模式下识别不到。
- 固件里**一个动画只有一个统一的帧时长**（以 10 ms 为单位）。想让某一帧停留更久，就把这一帧重复几遍，`ultra68_write.py` 会自动处理。
- 只有 5 行高，**中文写不清楚**。文字只用英文、数字和 `info` 列出的符号（♥ ★ ♪ → ← ↑ ↓ ☺ °）。用户要中文时，建议换成拼音/英文，或者画成图标。

## 工具

下文的 `scripts/...` 路径都相对于本 skill 所在目录（加载 skill 时会显示 Base directory）。依赖：`pip install pillow hidapi`。

脚本：`scripts/ledscreen.py`。全局参数写在子命令**之前**：

```
python scripts/ledscreen.py [--width W --height H --fps N --scale S] [--write [--gain r,g,b]] -o <输出.gif> <子命令> ...
```

每次会输出 5 个文件：
| 文件 | 用途 |
|---|---|
| `X.unihub.json` | UniHub 动画格式（`gmkb-dot-matrix-animation`），可以导入 UniHub |
| `X.webp` | 分享用的 WebP 动图，804×60（每颗灯 12×12 像素），和 UniHub 自带的「分享 → WebP 动图」格式相同。可以直接发到聊天软件，别人也能在 UniHub 里导入 |
| `X.gif` | 原生分辨率（1 像素 = 1 颗灯） |
| `X_preview.gif` | 放大后仿真 LED 效果的动图，给用户看 |
| `X_preview.png` | 最多 8 帧的预览拼图，自己检查用（用 Read 看图） |
| `X.json` | 每帧的颜色矩阵（十六进制，`null` 表示灭）；直写工具读这个文件 |

### 子命令

- `text "TEXT"`：文字。`--mode auto|static|scroll|blink`（auto 时超宽就滚动），`--direction left|right`，`--speed`（每帧移动几像素），`--align`，`--spacing`，`--frames`（静态彩虹或闪烁时的帧数）。
- `art file.txt`：ASCII 像素画或逐帧动画。可选 `--hcenter --vcenter`。
- `image pic.png|gif`：图片或 GIF 缩放到屏幕尺寸。`--fit contain|cover|stretch`，`--threshold 0-255`，`--mono "#hex"`（单色化），`--invert`。
- `effect NAME`：程序化灯效：`spectrum`（频谱）、`rain`（雨滴）、`sparkle`（星闪）、`wave`（正弦波，可配 `--period`）、`progress`（进度条）、`heartbeat`（心电图）、`breath`（呼吸）。可配 `--frames`、`--seed`。
- `scene file.json`：**复杂动画用这个**。用 JSON 描述多图层场景，包括精灵、运动路径、自动瞄准射击、命中/血量/爆炸、闪屏和文字，由 skill 负责模拟和渲染，不需要写代码。格式见下文「场景描述格式」。
- `sheet X.json --at 4800,5000,7400`（或 `--every 500`）：把已生成的帧文件，按指定时刻拼成 LED 效果的检查图 `X_sheet.png`。**检查关键时刻（碰撞、爆炸、文字出现）一定要用这个**，`_preview.png` 只是均匀抽 8 帧，很容易漏掉。
- `info`：显示当前尺寸配置和可用字形。

颜色参数（text、effect 可用）：`--color "#hex"`（写两次就是渐变的起点和终点），`--color-mode solid|rainbow|gradient|cycle|random`。

### ASCII 像素画格式

```
; 分号开头是注释
palette: Y=#ffd000 D=#ffffff     ; 自定义调色板字符
fps: 6
.YYY.
YYY..
YY.....D...D
YYY..
.YYY.
--- 300                           ; 分帧；数字表示下一帧持续多少毫秒
.YYY.
...
```
`.` 或空格表示灭。内置颜色：`# W` 白，`R` 红，`G` 绿，`B` 蓝，`Y` 黄，`C` 青，`M` 品红，`O` 橙，`P` 紫，`K` 粉。示例见 `examples/pacman.txt`。

### 场景描述格式（`scene`）

只要需求里有**多个元素同时出现、东西在移动、或者有互动（射击、爆炸）**，就用场景，不要逐帧手画，也不要自己写程序。完整示例：
- `examples/space_battle.scene.json`：星空、飞船追踪瞄准、8 只怪物、Boss 战、闪屏、彩虹文字。
- `examples/race.scene.json`：滚动路标线、三车道变道躲障碍、真实碰撞（车闪烁、障碍爆炸）、黑白格终点线、烟花、WIN!。
- `examples/cat_love.scene.json`：两只谈恋爱的小猫（猫头）。展示 `flip`（白猫是橘猫的镜像）、`pose`（普通眼 → 爱心眼 → 闭眼）、`frame_ms` 列表（眨眼）、跳动的爱心。
- `examples/anime_duel.scene.json`：动漫风剑士对决。速度线、两人冲锋拼刀（火花 + 闪光 + 击退）、蓄力光环（`flash_at` + 粒子）、三层能量光束（3 个 `gun` 用不同的 `muzzle`）、击败后 K.O. 闪烁、樱花飘落（粉色 `starfield`）。
- `examples/factory.scene.json`：滚动传送带、机械爪抓起货物并带走（`follow`）、被抓时闪白（`flash_at`）、激光光束击碎坏货物（`style: beam`）、DONE 闪三次（`blink_count`）。

```jsonc
{
  "duration": 12000,            // 总时长 ms（必填）。帧数 = duration/1000*fps，不要超过 255
  "fps": 20,                    // 场景默认 20（每帧 50 ms），会覆盖 screen.json 里的 fps
  "background": "#000000",      // 可选，默认不亮
  "seed": 1,                    // 随机种子（粒子、闪光）
  "sprites": {                  // 可复用的像素图案，写法同 ASCII 像素画
    "ship":  {"art": ["#..", "##W", "#.."], "palette": {"#": "#00dcff"}},
    "alien": {"frames": [[".#.", "###", "#.#"], [".#.", "###", ".#."]], "frame_ms": 200},
    "cat":   {"frames": [[".#.#.", ".###.", ".E#E."], [".#.#.", ".###.", ".###."]],
              "frame_ms": [1500, 150], "palette": {"E": "#000000"}}   // 每帧时长不同：睁眼 1.5 秒、闭眼 0.15 秒 = 眨眼
  },
  "layers": [ ... ]             // 按顺序从底往上画
}
```

文件路径：命令里的 `-o` 和输入文件路径，都相对于**当前工作目录**，不是脚本所在目录。最简单的做法是先 `cd` 到输出目录，再用绝对路径调用脚本。

坐标：x 取 0–66，从左到右；y 取 0–4，从上到下；精灵按左上角定位。时间都是**整个场景的绝对毫秒数**。坐标可以是小数，也可以在屏幕外（比如 x=68 表示从右边飞进来）。

- **`path` 关键帧**：`{t,x,y}` 中省略的 x 或 y，会沿用上一个关键帧的值，所以只改车道时写 `{"t":1450,"y":1}` 就行。第一个关键帧之前停在起点，最后一个之后停在终点。
- **`ease`**：`linear` 匀速；`smooth` 两头慢、中间快，适合变道；`step` 保持上一个值，到下一个关键帧时瞬间跳过去。
- **颜色**：LED 屏上「黑」就是不亮。像素画里用 `.` 表示，比如黑白格就写 `#.` 交错。
- **帧数**：帧数 = 时长(秒) × fps。10 秒 × 20 fps = 200 帧，上限 255，所以 20 fps 下最长大约 12 秒，更长就降低 fps。

| type | 用途 | 主要字段 |
|---|---|---|
| `starfield` | 向左飘的星空 | `count` `speed:[慢,快]`（像素/秒） `color` `start` `end` |
| `sprite` | 一个精灵实例 | `id` `sprite` `color`（替换 `#` 的颜色） `palette` `start` `end` `x` `y` 或 `path:[{t,x,y}]` `ease: linear/smooth/step` `wobble:{x,y,period}` `track:{targets,speed}` `hp` `die_at` `explosion:{colors,count,speed,life}` `death_flash`（ms） `blink`（ms） `blink_start` `blink_end` `blink_count` `collide:{with,self,other,flash_ms,screen_flash,flash_color}` `follow:{id,dx,dy,start,end}` `flash_at:[ms,...]` `flash_ms` `flip` `pose:[{t,sprite},...]` |
| `gun` | 自动射击（只向右，也就是 +x 方向） | `shooter`（精灵 id） `targets`（`"all"` 或 id 列表） `start` `end` `every`（ms） `damage` `color` `muzzle:[dx,dy]`（相对射手左上角，默认是射手右边缘的中间）；子弹模式：`speed`（像素/秒） `trail`（子弹后面拖几个渐暗的像素，默认 2）；光束模式：`style: "beam"` `beam_ms`（光束显示多久，默认 120） |
| `text` | 文字 | `text` `start` `end` `x`（数字或 `center`/`left`/`right`） `y` 或 `path` `color` `colors` `color_mode: solid/rainbow/gradient/cycle` `reveal: none/left/right/center` `reveal_ms` `blink` `blink_start` `blink_end` `blink_count` `sparkle`（0–1） |
| `burst` | 定时爆炸的粒子 | `t` `x` `y`，或者 `at:[{t,x,y},...]`；`colors` `count` `speed` `life` |
| `flash` | 全屏闪光 | `t` `duration` `color` `strength`（0–1） |
| `scroll` | 循环滚动的图案（路标线、传送带、背景） | `pattern`（字符串，或多行字符串的列表） `y` `speed`（像素/秒，和精灵的速度单位相同；货物要随传送带一起走，就用同样的速度） `direction: left`（默认）/`right` `color` `palette` `start` `end` |
| `rect` | 实心矩形 | `x` `y` `w` `h` `color` `start` `end` |
| `effect` | 叠加预设灯效 | `name`（spectrum/rain/sparkle/wave/progress/heartbeat/breath） `start` `end` `color_mode` `colors` |

所有图层都可以设 `blend: "over"`（默认，覆盖）或 `"add"`（叠加发光；星空默认用 add）。

互动规则（由渲染器模拟）：
- `gun` 每隔 `every` 毫秒，朝最近一个可见、并且在射手右边（x 比枪口大）的目标开一枪。子弹会**自动追踪**目标，目标活着就一定能打中；`style: "beam"` 是激光光束：从枪口画一条直线到目标，当场命中。目前只能向右射击，所以射手要放在目标的左边。
- 每次命中，目标 `hp` 减 `damage`，精灵闪一下白光；`hp` 减到 0 就爆炸消失（爆炸颜色默认取精灵自己的颜色）；如果设了 `death_flash`，还会全屏闪一下。
- `die_at`：到这个时间如果目标还活着，就强制爆炸。**剧情要求某个东西必须在某个时间点死掉时（比如 Boss），一定要设这个字段**，因为命中次数很难精确预估。
- `track`：精灵会在 y 方向上自动对准最近的目标，x 方向仍然按 `path` 走。
- `collide`（写在会撞的那个精灵上）：和 `with` 里列出的精灵（或 `"all"`）的**外框矩形**（像素画的整个宽×高，`.` 也算在内）在格子上重叠时触发，每一对只触发一次。`self` 和 `other` 分别决定自己和对方的结果：`"flash"`（白光闪烁 `flash_ms` 毫秒，默认 600）、`"die"`（爆炸消失）或 `"none"`。默认自己闪、对方爆炸。`screen_flash`（ms）会再加一次全屏闪光，颜色由 `flash_color` 指定，默认橙色。只要两个精灵真的走到同一格就会撞上，不用自己算时间；想让它躲开，就让 `path` 在相遇之前换行。
- `blink`（精灵和文字都能用）：按 `blink` 毫秒的间隔先亮后灭，从 `blink_start` 开始（默认是该图层的 `start`），到 `blink_end` 结束（默认一直闪）。`blink_count: 3` 表示「闪 3 次后常亮」。间隔最好是帧时长（默认 50 ms）的整数倍，比如 100、150、200、300。
- `follow: {"id": "claw", "dx": 1, "dy": 2, "start": 4200}`：从 `start` 开始，这个精灵的位置 = 被跟随精灵的位置 + (dx, dy)，在这之前仍然按自己的 `path` 走。用于抓起、搭载、挂件等「跟着另一个东西走」的效果，不用手动对齐两条路径。
- `flip: true`：左右镜像，同一个精灵画成朝另一边。两个角色面对面时，只画一个朝右的，另一个加 `flip`。
- `pose: [{"t": 3600, "sprite": "cat_love"}, {"t": 6000, "sprite": "cat_happy"}]`：到时间就换成另一个精灵（换表情、换姿势，比如走路→坐下），位置、路径、`id` 都不变。每次切换后，新精灵的帧动画从第一帧重新开始。不用再为每个状态拆一个图层、手动对齐路径。
- 精灵的 `frame_ms` 可以是列表，给每一帧单独设时长，例如 `[1500, 150]` 就是眨眼，不用把同一帧复制好几遍。
- `flash_at: [4200]`：在指定时刻让精灵闪白光，持续 `flash_ms`（默认 300）。适合「被抓住、被选中时闪一下」这类有剧本的事件。
- 粒子（爆炸、`burst`）始终画在所有图层的最上面。它们在水平方向扩散约 `speed × life/1000` 像素，垂直方向只有水平的一半左右；放在文字附近的烟花要和文字错开位置或时间。
- 没写 `end` 的精灵会一直停在路径终点，飞出屏幕就看不见了。

写场景时的建议：
- 5 行高的精灵最多 3×3（小怪）或 7×5（Boss）；人物可以做成 4×5：头发 1–2 行、脸、身体、腿，再用两帧交替画腿，就能做出跑步动作。
- **动物和可爱角色，只画头最好认。**5 行全给脸：耳朵、眼睛、鼻子、腮红、胡须都放得下，还能做表情。实测：正脸全身的猫只有 5×6，看起来像一个方块；侧身全身的猫，靠尖耳朵、翘尾巴、四条腿也能认出来，但做不了表情。猫头参考（9×5）：`[".#.....#.", ".#######.", ".#E###E#.", "W#B#N#B#W", ".W#####W."]`，E 眼睛、N 鼻子、B 腮红、W 灰色胡须。
- 表情用 `pose` 切换：普通眼 → 爱心眼（眼睛换成粉色）→ 闭眼（眼睛位置画成脸的颜色）。眨眼用 `frame_ms` 列表。
- 黑色（`#000000`）的眼睛在 LED 上就是一个不亮的点，放在亮色的脸上很清楚；但脸是暗色时就看不见了，要换成亮色的眼睛。
- 深灰、深色的角色在黑背景上会发闷，看不清。主角用亮色（橘、白、亮蓝等）。
- 两个角色靠在一起时，中间至少留 1 列空隙，不然轮廓会连成一片。
- 动漫和战斗效果的做法：速度线用几条不同速度的暗色 `scroll`；冲击用 `burst` + 短而弱的 `flash`（strength 0.3）；粗光束用多个 `gun`，`style: "beam"`，`muzzle` 的 dy 各不相同；花瓣、雪花用彩色 `starfield`。
- 不要复刻现有动漫、游戏的角色或画面，用原创角色和通用的表现手法。
- 怪物错开出场时间和所在行（y），画面才热闹。
- 剧情分几段，用 `start`/`end` 和 `die_at` 卡住时间。结尾留 2 秒左右给文字。
- 先渲染、看 `_preview.png`。渲染时会先输出一行 `{"events": [...]}`，列出碰撞、命中、摧毁、闪光各自发生的时刻。**把这些时刻交给 `sheet --at` 生成检查图**，确认碰撞、爆炸、文字都在预期的时间和位置。`sheet` 默认输出 `X_sheet.png`，每次都会覆盖；想保留多张，就在 `sheet` 前面加全局参数 `-o 名字.png`（例如 `ledscreen.py -o grab.png sheet X.json --at 4200`）。
- 生成的 `X.json` 格式是：`{width, height, fps, durations_ms:[...], frames:[帧][行y][列x] = "#rrggbb" 或 null}`。

### 直接写入灯屏：`scripts/ultra68_write.py`

依赖 `pip install hidapi`。

```
python scripts/ultra68_write.py X.json                # ledscreen 生成的帧文件
python scripts/ultra68_write.py anim.unihub.json      # UniHub 动画 JSON
python scripts/ultra68_write.py 67x5.gif              # 已经是 67x5 的 GIF/PNG
  --frame-ms 100        强制指定帧时长
  --max-frames 255      帧数上限（真机实测 240 帧可以完整播放；超过 255 帧没验证过）
  --gain 0.73,0.68,1    按 R,G,B 分别缩放亮度（直写时不会套用 UniHub 的校色）
  --dry-run out.bin     只生成数据包写到文件，不写设备
```
也可以在 `ledscreen.py` 生成时加全局参数 `--write`，生成完直接写入。

写入会**替换灯屏上当前的动画**。用户明确说要写入时再执行；否则只生成文件，并告诉用户写入命令。

### 导入 UniHub、分享给别人

先打开 unihub.dareu.com，连接键盘（数据线或 2.4G 接收器），进入「灯屏创作」，展开时间轴，点「导入分享动画」。然后二选一：

- **WebP**：选「WebP 动图」→「选择 WebP 文件」→ 选 `X.webp`。窗口会显示帧数和时长，确认无误后点「载入并播放」。
- **JSON**：点「其他文件」，选 `X.unihub.json`，再点「载入并播放」。

载入后点「写入设备并应用」，就会写入键盘。

分享给别人时，直接发 `X.webp`：在聊天软件里能直接看到动画，对方用上面的方法也能导入。

UniHub 没有让用户把作品上传到「热门动画」的功能（热门动画由官方服务器管理）。**不要尝试调用达尔优服务器的接口来上传或发布作品。**想上热门，请用户自己通过 UniHub 的「建议反馈」联系官方。

## 工作流程

1. 搞清用户想要什么：文字/图案/动画/灯效、配色、静态还是动态、速度。需求模糊时先按合理默认值做一版，不要反复追问。
2. 输出放在用户的工作目录（例如 `./ultra68/<名字>.gif`），不要放临时目录。
3. 选工具：单纯的文字或灯效用对应的子命令；有好几个元素、有运动或有互动时，写场景 JSON。像素画（单帧或少量帧）手写 ASCII 文件：每帧最多 5 行、67 列，多用剪影和高对比色。
4. 生成后**一定用 Read 看 `_preview.png`** 检查：有没有被裁掉、看不看得清、颜色对不对，有问题就改了再生成。
5. 把仿真预览发给用户。用户要上键盘时：如果说了直接写，就运行 `ultra68_write.py X.json`；否则告诉用户 UniHub 的导入方法。
6. 帧数不宜太多：滚动长文字时用 `--speed 2`，或者降低 `--fps`。

## 协议参考（从 UniHub v1.1.1 抓包得到）

- 接口：usage page 0xFF67（interface 3），每个输出报告 4104 字节，report id 为 0。另有一个 0xFF68 命令通道（64 字节），写动画时用不到。
- 包头：`AA 41 [包序号, 2 字节, 高位在前] [总包数, 2 字节, 高位在前] 00 00`。第 1 包额外有 `[帧数, 2 字节, 低位在前] [帧时长/10ms, 2 字节, 低位在前]`，像素从第 12 字节开始；后续包的像素从第 8 字节开始。
- 像素：每颗灯 3 字节，按 R,G,B 顺序逐行排列，索引 = (行−1)×67 + (列−1)；每帧 1005 字节，所有帧连续排列、按包拆分，最后补 0。
- 键盘对每个包回复 `55 41 00 01`。

## 设计建议

- 3×5 字体每个字符约 4 像素宽，67 宽的屏一屏大约放 16 个字符。超过就滚动。
- 滚动文字 `--speed 1 --fps 12~15` 比较顺滑；闪烁用 `--fps 4`。
- 灯屏上纯白太刺眼，彩色（青、品红、橙）在实物上效果更好；渐变和彩虹很适合这种长条屏。
- 灯效比文字耐看：频谱、雨滴、呼吸适合做待机动画。
