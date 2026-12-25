# NEVER END LOVE PLUS
# Copyright 2026 Squall_P (https://github.com/Somdit). All rights reserved.
# The terms of use are in LICENSE.md.
# DO NOT REMOVE THIS COPYRIGHT NOTICE

"""The words of the builder's window in Japanese, Chinese and English, said as the game and Konami's own ラブプラスTOOLS say them."""

LANGUAGES = (("ja", "日本語"), ("zh", "中文"), ("en", "English"))

T = {
    "start": ("はじめる", "开始", "Start"),
    "back": ("もどる", "返回", "Back"),
    "next": ("つぎへ", "下一步", "Next"),
    "yes": ("はい", "是", "Yes"),
    "no": ("いいえ", "否", "No"),
    "ok": ("OK", "OK", "OK"),
    "stop": ("中断する", "中断", "Stop"),
    "skip": ("選択しない", "跳过", "Skip"),
    "select": ("選択する", "选择", "Select"),
    "change": ("選びなおす", "重新选择", "Select Again"),
    "log": ("記録を見る", "查看记录", "Show Log"),
    "intro": ("お持ちのゲームのデータからMODを作成し、\nSDカードに書き込みます。",
              "用您持有的游戏数据制作 MOD，\n并写入 SD 卡。",
              "The mod is made from the data of your games\nand written to your SD card."),
    "ask_nlpp": ("『NEWラブプラス＋』のファイルを\n選択してください。", "请选择\n《NEW LovePlus+》的文件。", "Please select the file of\nNEW LovePlus+."),
    "ask_every": ("『ラブプラス EVERY』のファイルを\n選択してください。", "请选择\n《LovePlus EVERY》的文件。", "Please select the file of\nLovePlus EVERY."),
    "ask_arcade": ("『ラブプラス アーケード カラフルClip』の\nフォルダを選択してください。", "请选择《LovePlus Arcade Colorful Clip》的\n文件夹。",
                   "Please select the folder of\nLovePlus Arcade Colorful Clip."),
    "ask_cards": ("カードの画像と動画のフォルダを\n選択してください。", "请选择\n卡片图片与视频的文件夹。", "Please select the folder with the\ncard images and videos."),
    "ask_target": ("MODを書き込む場所を\n選択してください。", "请选择 MOD 的写入位置。", "Please select where the mod is written."),
    "hint_nlpp": ("日本版　3ds・cia・cxi（復号したもの）", "日版　3ds・cia・cxi（已解密）", "Japanese version, .3ds .cia .cxi, decrypted"),
    "hint_every": ("バージョン2.0.0　xapk・apk", "2.0.0 版　xapk・apk", "Version 2.0.0, .xapk .apk"),
    "hint_arcade": ("「data」の入ったフォルダ", "包含「data」的文件夹", "The folder that contains \"data\""),
    "hint_cards": ("選択しない場合、カードは裏面で表示されます。", "不选择时，卡片显示为背面。", "Without them, the cards show their backs."),
    "checking": ("確認しています……　%d%%", "正在确认……　%d%%", "Checking...  %d%%"),
    "good": ("確認しました。", "已确认。", "Confirmed."),
    "found_cards": ("画像 %d枚　動画 %d本", "图片 %d 张　视频 %d 个", "%d images, %d videos"),
    "name_nlpp": ("NEWラブプラス＋", "NEW LovePlus+", "NEW LovePlus+"),
    "name_every": ("ラブプラス EVERY", "LovePlus EVERY", "LovePlus EVERY"),
    "name_arcade": ("ラブプラス アーケード カラフルClip", "LovePlus Arcade Colorful Clip", "LovePlus Arcade Colorful Clip"),
    "name_cards": ("カードの画像と動画", "卡片图片与视频", "Card images and videos"),
    "cards": ("カード", "卡片", "Cards"),
    "girl_0": ("マナカ", "爱花", "Manaka"),
    "girl_1": ("リンコ", "凛子", "Rinko"),
    "girl_2": ("ネネ", "宁宁", "Nene"),
    "free": ("%s　空き容量 %d GB", "%s　剩余 %d GB", "%s  %d GB free"),
    "bad_version": ("このバージョンは使用できません。\n2.0.0を選択してください。", "无法使用这个版本。\n请选择 2.0.0。", "This version cannot be used.\nPlease select 2.0.0."),
    "bad_encrypted": ("暗号化されているため、使用できません。", "文件已加密，无法使用。", "This file is encrypted and cannot be used."),
    "bad_file": ("このファイルは使用できません。", "无法使用这个文件。", "This file cannot be used."),
    "bad_folder": ("このフォルダは使用できません。", "无法使用这个文件夹。", "This folder cannot be used."),
    "bad_azahar": ("Azaharのユーザーフォルダを\n選択してください。", "请选择 Azahar 的用户文件夹。", "Please select the user folder of Azahar."),
    "bad_space": ("空き容量が足りません。", "剩余空间不足。", "There is not enough free space."),
    "confirm": ("MODを作成し、%sに書き込みます。\nよろしいですか？", "即将制作 MOD，并写入%s。\n是否开始？",
                "The mod will be made and written to %s.\nIs this all right?"),
    "to_sd": ("SDカード（%s）", " SD 卡（%s）", "the SD card (%s)"),
    "to_azahar": ("Azahar", " Azahar", "Azahar"),
    "to_folder": ("フォルダ「%s」", "文件夹「%s」", "the folder \"%s\""),
    "confirm_note": ("1時間30分ほどかかります。\n途中で中断しても、続きから再開できます。",
                     "大约需要 1 小时 30 分钟。\n中途中断后，可以从中断处继续。",
                     "This takes about an hour and a half.\nIf you stop partway, you can continue from there."),
    "left": ("のこり約%d分", "剩余约 %d 分钟", "About %d minutes left"),
    "ask_stop": ("作成を中断します。よろしいですか？", "确定要中断制作吗？", "The work will be stopped.\nIs this all right?"),
    "ask_stop_note": ("次回は続きから再開できます。", "下次可以从中断处继续。", "You can continue from here next time."),
    "done": ("MODの作成が完了しました。", "MOD 制作完成。", "The mod is complete."),
    "kept_info": ("他のMODのファイルは「%s」に\n移動しました。", "其他 MOD 的文件已移到\n「%s」。", "Files of another mod were moved to\n\"%s\"."),
    "done_note": ("SDカードをニンテンドー3DSに戻し、\n『NEWラブプラス＋』を起動してください。", "请将 SD 卡放回 Nintendo 3DS，\n启动《NEW LovePlus+》。",
                  "Please put the SD card back into your Nintendo 3DS\nand start NEW LovePlus+."),
    "done_folder": ("フォルダの「luma」と「lpdlc」を\nSDカードにコピーしてください。", "请将文件夹中的「luma」和「lpdlc」\n复制到 SD 卡。",
                    "Please copy \"luma\" and \"lpdlc\" from the folder\nto your SD card."),
    "done_azahar": ("『NEWラブプラス＋』を起動してください。", "请启动《NEW LovePlus+》。", "Please start NEW LovePlus+."),
    "failed": ("作成を中断しました。", "制作已中断。", "The work has stopped."),
    "failed_note": ("もう一度お試しください。\n続きから再開します。", "请再试一次。\n将从中断处继续。", "Please try again.\nThe work continues from there."),
    "failed_space": ("%d GB以上の空き容量が必要です。（%s）", "需要 %d GB 以上的剩余空间。（%s）", "At least %d GB of free space is needed (%s)."),
    "failed_target": ("SDカードが見つかりません。\nPCに接続してから、もう一度お試しください。", "找不到 SD 卡。\n请连接到电脑后，再试一次。",
                      "The SD card was not found.\nPlease connect it to the PC and try again."),
    "failed_start": ("ファイルが足りません。\nもう一度展開してください。", "文件不完整。\n请重新解压。", "Files are missing.\nPlease unpack the package again."),
    "folder_letters": ("このフォルダでは作成できません。\nドライブの直下に移動してください。", "无法在这个文件夹中制作。\n请移动到磁盘的根目录下。",
                       "The mod cannot be made in this folder.\nPlease move it to the top of a drive."),
    "folder_long": ("フォルダの場所が深すぎます。\nドライブの直下に移動してください。", "文件夹的路径太长。\n请移动到磁盘的根目录下。",
                    "The path of this folder is too long.\nPlease move it to the top of a drive."),
    "folder_locked": ("このフォルダには書き込めません。\nドライブの直下に移動してください。", "无法写入这个文件夹。\n请移动到磁盘的根目录下。",
                      "Nothing can be written to this folder.\nPlease move it to the top of a drive."),
    "folder_info": ("例　C:\\lpe\n現在　%s", "例　C:\\lpe\n现在　%s", "For example C:\\lpe\nNow: %s"),
    "retry": ("もう一度", "再试一次", "Try Again"),
    "w_read_nlpp": ("『NEWラブプラス＋』のデータを読み込んでいます", "正在读取《NEW LovePlus+》的数据", "Reading the data of NEW LovePlus+"),
    "w_read_every": ("『ラブプラス EVERY』のデータを読み込んでいます", "正在读取《LovePlus EVERY》的数据", "Reading the data of LovePlus EVERY"),
    "w_heads": ("カノジョの顔と髪型を用意しています", "正在准备カノジョ的脸部与发型", "Preparing her faces and hairstyles"),
    "w_outfits": ("新しい服を用意しています", "正在准备新的服装", "Preparing new outfits"),
    "w_cards": ("カノジョカードを用意しています", "正在准备カノジョカード", "Preparing the Girlfriend Cards"),
    "w_voices": ("ボイスを用意しています", "正在准备语音", "Preparing the voices"),
    "w_school": ("スクールの画面を用意しています", "正在准备スクール的画面", "Preparing the school screens"),
    "w_today": ("「今日は何の日」を用意しています", "正在准备「今日は何の日」", "Preparing 今日は何の日"),
    "w_other": ("データを作成しています", "正在制作数据", "Making the data"),
    "w_write": ("SDカードに書き込んでいます", "正在写入 SD 卡", "Writing to the SD card"),
}
LANG = {"now": 0}


def set_language(code):
    LANG["now"] = [c for c, _ in LANGUAGES].index(code)


def t(key, *args):
    s = T[key][LANG["now"]]
    return s % args if args else s
