# ultra68-ledscreen

> 用 Claude 给 **达尔优 Dareu Ultra68** 的 335 颗 LED 灯屏设计动画，并通过 USB 直接写进键盘，不用打开浏览器。
>
> A Claude Code skill to design animations for the Dareu Ultra68 keyboard's 67×5 RGB LED matrix and write them straight to the device over USB HID. [English below](#english).

![场景动画：小猫恋爱](assets/cat_love_preview.gif)
![场景动画：动漫剑士对决](assets/anime_duel_preview.gif)
![场景动画：太空大战](assets/space_battle_preview.gif)
![滚动彩虹文字](assets/hello_preview.gif)
![频谱灯效](assets/spectrum_preview.gif)
![吃豆人像素动画](assets/pacman_preview.gif)

> ⚠️ **非官方项目**，与达尔优 / 东莞市铭冠电子科技有限公司无关。写入协议是通过观察官方网页驱动 UniHub 和自己设备之间的 USB 通信整理出来的，仅用于互操作。只在作者手里的一台设备上验证过，使用风险自负。

## 能做什么

- **滚动 / 静态 / 闪烁文字**：内置 3×5 点阵字体，支持英文、数字、常用符号和 ♥ ★ ♪ → ☺ 等图标；配色有纯色、渐变、彩虹、变色。
- **像素画和逐帧动画**：用 ASCII 文本绘制，可自定义调色板和每帧时长。
- **图片 / GIF 转换**：自动缩放到 67×5。
- **程序化灯效**：频谱、雨滴、星闪、正弦波、进度条、心电图、呼吸。
- **场景动画**：用一个 JSON 描述多图层场景，包括精灵、运动路径、自动瞄准射击、血量、爆炸粒子、闪屏和文字，由渲染器模拟互动。AI 不用写代码就能做出复杂动画，示例有：[太空大战](skills/ultra68-ledscreen/examples/space_battle.scene.json)、[动漫剑士对决](skills/ultra68-ledscreen/examples/anime_duel.scene.json)、[赛车](skills/ultra68-ledscreen/examples/race.scene.json)、[工厂流水线](skills/ultra68-ledscreen/examples/factory.scene.json)、[小猫恋爱](skills/ultra68-ledscreen/examples/cat_love.scene.json)。
- **三种用法**：
  1. **USB 直接写入**，不需要浏览器
  2. 导出 UniHub 动画 JSON（`gmkb-dot-matrix-animation`），在官方驱动里导入
  3. 原生分辨率 GIF 和仿真 LED 预览

在 Claude Code 里直接说话就行，例如：

> 给我的 Ultra68 灯屏做一个滚动的 “GG WP”，彩虹色，直接写进键盘
>
> 做一段 12 秒的太空大战：星空背景，飞船自动追着打怪，怪物被打中会爆炸，中间出来一个大 Boss，Boss 死了全屏闪光，最后彩虹色的 ULTRA68 从中间展开

## 安装

需要 Python 3.9+：

```bash
pip install pillow hidapi
```

**方式一：作为 Claude Code 插件安装**

```
/plugin marketplace add renwei0909/ultra68-ledscreen
/plugin install ultra68-ledscreen@ultra68-ledscreen
```

**方式二：手动复制 skill**

把 `skills/ultra68-ledscreen` 文件夹复制到 `~/.claude/skills/`（Windows 上是 `%USERPROFILE%\.claude\skills\`）。

## 不用 Claude，直接用命令行

```bash
cd skills/ultra68-ledscreen/scripts

# 生成彩虹滚动文字并直接写入灯屏
python ledscreen.py --write -o out/hello.gif text "HELLO ULTRA68 ♥" --mode scroll --color-mode rainbow

# 频谱灯效
python ledscreen.py -o out/spectrum.gif effect spectrum --color-mode rainbow

# 把已有的 JSON / GIF 写进灯屏
python ultra68_write.py out/spectrum.json
python ultra68_write.py my_unihub_animation.json

# 像素画
python ledscreen.py -o out/pacman.gif art ../examples/pacman.txt --vcenter

# 场景动画（太空大战）并直接写入
python ledscreen.py --write -o out/battle.gif scene ../examples/space_battle.scene.json
```

每次生成会输出：

| 文件 | 用途 |
|---|---|
| `X.json` | 帧数据，`ultra68_write.py` 读这个文件 |
| `X.unihub.json` | 可以导入官方 UniHub 的动画文件 |
| `X.webp` | 分享用 WebP 动图（804×60，和 UniHub 自带的分享格式相同），能直接发到聊天软件，也能在 UniHub「导入分享动画 → WebP 动图」里导入 |
| `X.gif` | 67×5 原生分辨率 GIF |
| `X_preview.gif` / `X_preview.png` | 仿真 LED 效果预览 |

## 硬件要求

- 达尔优 Ultra68，已装上灯屏模块
- 用 **USB 数据线或 2.4G 接收器** 连接（蓝牙模式下识别不到灯屏）
- 灯屏是一个独立的 USB HID 设备：`0C45:8009`，接口 usage page `0xFF67`
- 已测试环境：Windows 11、灯屏固件 1.18、UniHub v1.1.1
- macOS 理论上可用。Linux 需要给 hidraw 加 udev 权限规则：
  ```
  SUBSYSTEM=="hidraw", ATTRS{idVendor}=="0c45", ATTRS{idProduct}=="8009", MODE="0660", TAG+="uaccess"
  ```

## 已知限制

- 固件里一个动画只有一个统一的帧时长（以 10 ms 为单位）。想让某帧停留更久，就把这一帧重复几遍，脚本会自动处理。
- 真机上实测过 240 帧（12 秒、59 个数据包）可以完整播放。帧数字段只验证过小于 256 的值，所以默认最多 255 帧。
- 直写时不会套用 UniHub 的「灯屏校色」，颜色可能和官方驱动里看到的略有差别。可以用 `--gain r,g,b` 调整，例如 `--gain 0.75,0.7,1`。
- 只有 5 行高，中文显示不了。

## 协议

见 [docs/protocol.md](docs/protocol.md)。

---

## English

A Claude Code skill (plus standalone Python CLI) for the **Dareu Ultra68** keyboard's swappable 67×5 RGB LED matrix (335 LEDs).

- Generate scrolling/static/blinking text (built-in 3×5 font), ASCII pixel art and frame animations, image/GIF conversion, and procedural effects (spectrum, rain, sparkle, wave, progress, heartbeat, breath).
- **Declarative scenes**: describe layered animations in JSON (sprites, motion paths, auto-aiming guns, hit points, particle explosions, screen flashes, text). The renderer simulates the interactions, so an AI can build complex animations without writing code.
- Write animations **directly to the screen over USB HID**, no browser needed, or export UniHub-compatible `gmkb-dot-matrix-animation` JSON and a shareable 804×60 animated WebP (the same format as UniHub's own share export, importable back into UniHub).
- Install: `pip install pillow hidapi`, then add this repo as a Claude Code plugin marketplace or copy `skills/ultra68-ledscreen` into `~/.claude/skills/`.
- Protocol notes: [docs/protocol.md](docs/protocol.md).

**Unofficial**, not affiliated with Dareu. The protocol was documented by observing the USB traffic between the official web driver and the author's own device, for interoperability. Tested on one device only (Windows 11, screen firmware 1.18). Use at your own risk.

## License

[MIT](LICENSE)
