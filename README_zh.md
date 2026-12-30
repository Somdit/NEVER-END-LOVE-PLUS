# NEVER END LOVE PLUS

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/logo_dark.webp">
  <img src="images/logo_light.webp" width="480" alt="NEVER END LOVE PLUS">
</picture>

[English](README.md) | [日本語](README_ja.md)

> [!CAUTION]
> **插件存档和游戏存档分开，删除插件后原存档仍可正常使用，但已改变的数值（如 Rich 币、彼氏力）不会还原。使用前请务必先备份 SD 卡文件和存档，存档可使用 Checkpoint 进行备份（Save 和 Extdata 都要备份）。**

Nintendo 3DS 游戏《NEW LovePlus+》（日版）的免费 mod。收录了已停止运营的手机游戏《LovePlus EVERY》和街机《LovePlus Arcade Colorful Clip》的部分内容，爱花、凛子、宁宁三位女友均可体验。

<details>
<summary><h2>1.0 新增内容</h2></summary>

新菜单位于实时模式主页的第 2 页。点击画面右端的箭头即可翻页。

### 女友卡片（カノジョカード）

通过扭蛋（ガチャ）可获得 111 张卡片。获得的卡片可在相册中欣赏，也可进行成长，并聆听各张卡片的专属语音。

### 学校

每周更换任务，执行日程安排（予定入力）即可推进。每日的成长挑战（成長チャレンジ）可获得卡片成长所需的素材。

### 约会计划（デートプラン）

放课后约会或周末约会开始时，进入约会计划画面。在此选择的卡片，将成为本次约会可使用的指令。约会结束后，根据结果获得时装票。

### 时装

在商店可用时装票交换新服装。交换后的服装可通过「换装（着替え）」让女友换上。

### 脸部与发型

女友们将以《LovePlus EVERY》的脸部与发型，出现在《NEW LovePlus+》的各个场景中。

### 街机版内容

「今天是什么日子（今日は何の日）」中，女友会介绍当天是什么日子。约会途中也会出现新的对话。

</details>

详细玩法请看《NEVER END LOVE PLUS 完全指南》，可在 [Discord](https://discord.gg/2EFuPv5Efe) 获取。

## 准备事项

<table>
<tr><td>电脑</td><td>Windows 10 / 11（64 位），内存 16 GB，固态硬盘剩余空间 30 GB</td></tr>
<tr><td>NEW LovePlus+</td><td>日版，从自己的游戏中提取并已解密（<code>.3ds</code>、<code>.cia</code> 或 <code>.cxi</code>）</td></tr>
<tr><td>LovePlus EVERY</td><td>2.0.0 版（XAPK，或放在同一文件夹的 APK 与 OBB）</td></tr>
<tr><td>LovePlus Arcade Colorful Clip</td><td>包含 <code>data</code> 的文件夹</td></tr>
<tr><td>卡片图片与视频</td><td>可选。没有图片的卡片显示为卡背</td></tr>
<tr><td>Nintendo 3DS</td><td>Luma3DS 13.4 以上，SD 卡剩余空间 1.5 GB</td></tr>
<tr><td>模拟器</td><td>可使用 Azahar 代替主机</td></tr>
</table>

※ 本包不含任何游戏数据。mod 由上述游戏在您的电脑上制作而成。

※ 本 mod 仅支持未经修改的日版游戏，不能与翻译补丁同时使用。

## 制作步骤

1. 从 GitHub 的 Releases 页面下载本包，解压到磁盘根目录下名称较短的文件夹，例如 `C:\lpe`。
2. 运行 `builder.bat`，按照画面上的提问，依次选择各游戏文件和 SD 卡（使用 Azahar 时选择其 user 文件夹）。Windows 弹出警告时，请选择「更多信息」，再选择「仍要运行」。

制作所需的程序均已包含在本包中，无需另行安装，也不需要联网。

首次制作在性能较高的电脑上约需一个半小时，其他电脑需要更久。中途关闭后，下次将从中断的步骤继续。

已经装好的，从 Releases 页面下载 `update.bat`，放进 builder 文件夹后打开，不需要重新制作。

## 启动游戏

1. 备份 SD 卡中的 `Nintendo 3DS` 文件夹。
2. 按住 Select 开机，打开 Luma3DS 设置画面，勾选「Enable game patching」，按 Start 保存。使用 Azahar 时无需此步骤。
3. 按住 L 与下方向键，再按 Select 打开 Rosalina 菜单，启用插件加载器。使用 Azahar 时，在设置中启用 3GX 插件加载器。
4. 启动《NEW LovePlus+》。Luma3DS 加载插件时，上屏会蓝一下。KONAMI 标志之后出现本 mod 的制作人员画面，即表示启动成功。

## 存档与卸载

新增内容的进度保存在 SD 卡的 `/lpdlc/save.bin`，与游戏本身的存档分开。

卸载时，删除 `/luma/plugins/00040000000F4E00` 和 `/luma/titles/00040000000F4E00`。不需要保留进度时，请一并删除 `/lpdlc`。

## 参与制作

为了能够实现 NEVER END LOVE PLUS，参与制作时请注意以下几点。

### 关于改动

本 mod 可以自由改动，加新玩法、修 bug 都很欢迎。不过，请不要拿去用在别的项目里。

### 关于 AI

可以用 AI 帮忙，但自己做的东西要自己负责，提交前请先检查一遍。不接受 [AI 垃圾（AI slop）](https://zh.wikipedia.org/wiki/AI%E5%9E%83%E5%9C%BE)。

### 关于游戏素材

请不要把原作游戏的素材放进公开的代码。请让玩家自行用工具从原游戏提取素材。

## 贡献者

Squall_P：企划、程序、设计、测试  
Claude：程序

## 许可

可免费自用，也可以为自己或为本项目修改。禁止销售、用于其他项目、另行上传。完整条款见 [LICENSE.md](LICENSE.md)。所使用的第三方软件见 [NOTICE.md](NOTICE.md)。

本 mod 为非官方作品，与 Konami 无关。请勿传播制作完成的文件。转发时请直接分享本页链接，不要把安装包传到其他网站或网盘。

## 附言

- 总算赶在圣诞节当天发布了。
- LovePlus 本体我玩了很多年，但 EVERY 其实没怎么深入玩过。新增的玩法都是根据网上能找到的资料，一点点分析、还原出来的。
- 所以现在的机制，以后的版本里可能还会再调整。敬请期待！
- 测试做了很多，但还是不放心啊……手上没有的设备，只能尽量模拟实际环境。希望没有问题吧。
- 如果有问题，请尽快告诉我。

[Discord](https://discord.gg/2EFuPv5Efe)：公式书、提问与反馈问题  
[bilibili](https://space.bilibili.com/36139708)：宣传片（Squall_P）
