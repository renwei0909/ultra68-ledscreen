---
name: ultra68-ledscreen
description: 为达尔优 Dareu Ultra68 键盘的 335 颗 LED 点阵灯屏（模块化 Fn 区灯屏）设计内容：滚动/静态/闪烁文字、像素画、逐帧动画、图片/GIF 转换、频谱/雨滴/心跳等程序化灯效，输出 UniHub 动画 JSON / 原生 GIF / 仿真预览，并能通过 USB HID 直接写入灯屏（不用开 UniHub）。用户提到 Ultra68、达尔优灯屏、点阵屏、键盘灯屏动画、UniHub 灯屏时使用。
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
| `X.gif` | 原生分辨率（1 像素 = 1 颗灯） |
| `X_preview.gif` | 放大后仿真 LED 效果的动图，给用户看 |
| `X_preview.png` | 最多 8 帧的预览拼图，自己检查用（用 Read 看图） |
| `X.json` | 每帧的颜色矩阵（十六进制，`null` 表示灭）；直写工具读这个文件 |

### 子命令

- `text "TEXT"`：文字。`--mode auto|static|scroll|blink`（auto 时超宽就滚动），`--direction left|right`，`--speed`（每帧移动几像素），`--align`，`--spacing`，`--frames`（静态彩虹或闪烁时的帧数）。
- `art file.txt`：ASCII 像素画或逐帧动画。可选 `--hcenter --vcenter`。
- `image pic.png|gif`：图片或 GIF 缩放到屏幕尺寸。`--fit contain|cover|stretch`，`--threshold 0-255`，`--mono "#hex"`（单色化），`--invert`。
- `effect NAME`：程序化灯效：`spectrum`（频谱）、`rain`（雨滴）、`sparkle`（星闪）、`wave`（正弦波，可配 `--period`）、`progress`（进度条）、`heartbeat`（心电图）、`breath`（呼吸）。可配 `--frames`、`--seed`。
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

### 直接写入灯屏：`scripts/ultra68_write.py`

依赖 `pip install hidapi`。

```
python scripts/ultra68_write.py X.json                # ledscreen 生成的帧文件
python scripts/ultra68_write.py anim.unihub.json      # UniHub 动画 JSON
python scripts/ultra68_write.py 67x5.gif              # 已经是 67x5 的 GIF/PNG
  --frame-ms 100        强制指定帧时长
  --max-frames 255      帧数上限（只在真机上验证过 255 帧以内）
  --gain 0.73,0.68,1    按 R,G,B 分别缩放亮度（直写时不会套用 UniHub 的校色）
  --dry-run out.bin     只生成数据包写到文件，不写设备
```
也可以在 `ledscreen.py` 生成时加全局参数 `--write`，生成完直接写入。

写入会**替换灯屏上当前的动画**。用户明确说要写入时再执行；否则只生成文件，并告诉用户写入命令。

### UniHub 导入方法

打开 unihub.dareu.com → 选择 Ultra68 → 「灯屏创作」→ 点「连接灯屏」（授权两个接口）→ 展开时间轴，点「导入分享动画」→「其他文件」，选择 `X.unihub.json` →「载入并播放」→「写入设备并应用」。

## 工作流程

1. 搞清用户想要什么：文字/图案/动画/灯效、配色、静态还是动态、速度。需求模糊时先按合理默认值做一版，不要反复追问。
2. 输出放在用户的工作目录（例如 `./ultra68/<名字>.gif`），不要放临时目录。
3. 像素画要自己手写 ASCII 文件：每帧最多 5 行、67 列；要在 5 行内画清楚，就多用剪影和高对比色。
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
