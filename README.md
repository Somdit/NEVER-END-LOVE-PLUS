# NEVER END LOVE PLUS

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/logo_dark.webp">
  <img src="images/logo_light.webp" width="480" alt="NEVER END LOVE PLUS">
</picture>

[日本語](README_ja.md) | [中文](README_zh.md)

> [!CAUTION]
> **The mod's save is separate from the game's, and your game save still works after you remove the mod, but values that have changed (such as Rich coins and boyfriend power) are not restored. Always back up your SD card and your save before use. You can back up the save with Checkpoint (both Save and Extdata).**

A free mod for the Nintendo 3DS game NEW LovePlus+ (Japanese version). It brings in content from the smartphone game
LovePlus EVERY, whose service has ended, and from the arcade game LovePlus Arcade Colorful Clip. All three girlfriends,
Manaka, Rinko and Nene, are supported.

<details>
<summary><h2>New in 1.0</h2></summary>

The new menus are on page 2 of the home screen in Real Time Mode. Tap the arrow at the right edge to turn the page.

### Girlfriend Cards

111 cards can be drawn from the gacha. Look through them in the album, raise them, and hear the voices recorded for each
card.

### School

Missions change every week and progress as you carry out your Schedule (予定入力). The daily Growth Challenge (成長チャレンジ) gives the materials needed to
raise your cards.

### Date Plan

When an after-school or weekend date begins, the Date Plan (デートプラン) screen opens. The cards you choose here become the commands for that date. Fashion
Tickets are awarded according to how the date went.

### Fashion

Exchange Fashion Tickets at the shop for new outfits, then dress her in them from Change (着替え).

### Faces and hairstyles

The girlfriends appear with their LovePlus EVERY faces and hairstyles in the scenes of NEW LovePlus+.

### From the arcade

In What Day Is Today (今日は何の日), she tells you what is special about today. On dates, she has new things to talk about on the way.

</details>

For everything in detail, see the *NEVER END LOVE PLUS Perfect Guide*, available on [Discord](https://discord.gg/2EFuPv5Efe).

## Requirements

<table>
<tr><td>PC</td><td>Windows 10 / 11 (64-bit), 16 GB of memory, 30 GB of free space on an SSD</td></tr>
<tr><td>NEW LovePlus+</td><td>Japanese version, dumped from your own copy and decrypted (<code>.3ds</code>, <code>.cia</code> or <code>.cxi</code>)</td></tr>
<tr><td>LovePlus EVERY</td><td>Version 2.0.0 (XAPK, or APK with its OBB files in the same folder)</td></tr>
<tr><td>LovePlus Arcade Colorful Clip</td><td>The folder that contains <code>data</code></td></tr>
<tr><td>Card images and videos</td><td>Optional. A card without an image shows its back</td></tr>
<tr><td>Nintendo 3DS</td><td>Luma3DS 13.4 or later, 1.5 GB of free space on the SD card</td></tr>
<tr><td>Emulator</td><td>Azahar can be used in place of a console</td></tr>
</table>

* The package contains no game data. The mod is built on your PC from the games listed above.
* The mod works with the original Japanese game only. It cannot be combined with a translation patch.

## Building the mod

1. Download the package from the Releases page on GitHub and extract it to a folder with a short name at the top of a drive, such as `C:\lpe`.
2. Run `builder.bat`. Answer the questions on the screen and select your files and your SD card (for Azahar, its user folder).
   If Windows shows a warning, choose "More info", then "Run anyway".

All the programs used for building are in the package. Nothing has to be installed, and the build works offline.

The first build takes about an hour and a half on a fast PC, and longer on others. If you close the builder, it continues
from the same step the next time.

If the mod is already installed, download `update.bat` from the Releases page, put it into the builder folder and start
it. No rebuild is needed.

## Starting the game

1. Back up the `Nintendo 3DS` folder on your SD card.
2. Turn on the console while holding Select to open the Luma3DS configuration, check "Enable game patching", and press
   Start to save. This is not needed in Azahar.
3. Hold L and Down and press Select to open the Rosalina menu, then enable the plugin loader. In Azahar, enable the 3GX
   plugin loader in the settings.
4. Start NEW LovePlus+. The upper screen turns blue for a moment while Luma3DS loads the plugin. The mod is running if
   its staff screen appears after the KONAMI logo.

## Save data and removal

Progress in the new features is saved in `/lpdlc/save.bin` on the SD card, separately from the game's own save data.

To remove the mod, delete `/luma/plugins/00040000000F4E00` and `/luma/titles/00040000000F4E00`. Delete `/lpdlc` as well if you do
not need your progress.

## Contributing

To make NEVER END LOVE PLUS a reality, please keep the following in mind when contributing.

### Building on the mod

Feel free to build on this mod. New features and bug fixes are both welcome. Please don't use any part of it in other
projects.

### Using AI

Feel free to use AI as an assistant, but take responsibility for your own work and check it before you submit it.
[AI slop](https://en.wikipedia.org/wiki/AI_slop) is not welcome here.

### Game assets

Please don't include assets from the original games in the public code. Let players extract them from the
original games themselves with the builder.

## Contributors

Squall_P: planning, programming, design, testing  
Claude: programming

## License

The mod is free for your own play, and you may change it for yourself or for this project. Selling it, using any part of it
in other projects and uploading it elsewhere are not allowed. The full terms are in [LICENSE.md](LICENSE.md).
For third-party software, see [NOTICE.md](NOTICE.md).

This is an unofficial work and is not affiliated with Konami. Do not distribute the files made by the builder. To share the mod, please link to this page.

## Side Notes

- Made it out on Christmas Day, somehow.
- I've played LovePlus for years, but I never got that deep into EVERY. The new features were worked out and rebuilt bit by bit from what I could find online.
- So some of the mechanics may still change in later versions. Stay tuned!
- I tested it a lot, and I'm still nervous... For the devices I don't have, all I could do was get as close to the real thing as possible. Fingers crossed.
- If something goes wrong, please tell me soon.

[Discord](https://discord.gg/2EFuPv5Efe): guidebook, questions and bug reports  
[bilibili](https://space.bilibili.com/36139708): trailer (Squall_P)
