---
title: TinyELFの検証記録
type: reference
created: 2026-10-23
updated: 2026-10-23
tags: [ELF, Linux, x86-64, verification]
---

# 検証記録

## 2026-10-28：macOSからのOrbStack実行

macOSから既存のOrbStack `x64-linux-env` を使い、日本語を含む共有パスで `make build/gnu-tiny`、`make build/hello-static`、`make verify` を実行した。ビルドと検証は成功し、verifyは全チェックに合格した。`make shell` の対話端末で `./build/gnu-tiny` の直後の `echo $?` が42、`uname -m` がx86_64であることを確認した。loaderの終了状態も42だった。

通常の `make core` はGDBのレジスタ取得エラーで失敗し、straceも対象のシステムコールを表示しなかった。代替として `qemu-x86_64 -strace` でopenat・mmapなど、QEMU GDBリモート接続でauxv・レジスタ・mainへのbreakを確認した。QEMU生成coreは8秒で強制終了後に存在を確認し、readelfとGDBでSIGSEGV、failとmainのスタック、レジスタ、引数、停止命令を読めたが、GDBはobject imageに関する警告を出した。通常のGDB生成core、全マッピング、全章の全手順、ネイティブLinuxは今回未検証。

## 2026-10-28：教材の学習手順と静的版ターゲットの整備

全章を見直し、学習ガイド、章ごとの準備・到達点、LOADのアドレス計算、callの再配置、動的シンボルの観察手順を追加した。任意ターゲット `build/hello-static` を追加し、既存の動的版と比較できるようにした。

対象Markdownのリンクstrict監査は0警告。静的版の `make -n build/hello-static` でコンパイル指定を確認した。今回のLinux実行検証は、既存OrbStack VMへの実行要求で応答を得られず未実施。以下の2026-10-23の実行結果を、今回追加した手順の実行証拠として扱わない。GDB・strace・実Obsidian表示も今回は未検証。

## 環境

2026-10-23、macOS arm64上のOrbStack `x64-linux-env`（Ubuntu noble、x86変換層あり）へ実装を転送し、`/tmp/tinyelf-lab` で実行。

```text
Linux 7.2.9-orbstack-00391-g2b298d05fbd4 x86_64
GCC 13.3.0
GNU binutils 2.42
Python 3.12.3
GDB 15.1
QEMU user x86_64 8.2.2
```

## ビルド・通常実行・異常入力

`make all`、`make verify`が成功。Cの配布実装は `-Wall -Wextra -Werror` でビルド。検証スクリプトは、通常Cプログラムの出力、自作/GNUリンカ出力の終了状態42、簡易ローダのdata/BSS、PIE・動的ELF・破損入力の拒否、GNU ldとのtext一致を確認する。

追加の入力順逆転では `_start` がtext先頭でなくなり、answerへの変位が負になる場合も確認する。

payloadのプログラムヘッダ実測：

```text
Entry point 0x40001000
LOAD off=0x1000 vaddr=0x40001000 filesz=0x16 memsz=0x16 R E
LOAD off=0x2000 vaddr=0x40002000 filesz=0x04 memsz=0x08 RW
```

後者の差4バイトがBSS。`loader`が `payload returned 42` を出し42で終了することを確認した。`start.o`には `offset=1, R_X86_64_PLT32, answer, addend=-4` があった。

`LD_DEBUG=libs,reloc,bindings`で通常Cプログラムの実行とライブラリ・再配置ログを確認した。`strace`はこの変換環境で終了行だけを出し、教材にあるmmap等の観察には使えなかった。システムコール列の教材手順の再現は、この環境では未確認。

## core解析：成功と環境制限を分ける

通常の `make core` は、変換層上のptraceで `Couldn't get registers: Input/output error` となり失敗。GDBからの `generate-core-file` はこの環境で成功していない。

代替としてQEMU userのGDB接続でSIGSEGV停止を観測し、同じクラッシュをQEMUのゲストcore生成でも実行した。GDBのremote接続からは `Can't create a corefile` となるため、そこでのcore生成は成功していない。

QEMUの自動ダンプは約11MiBの `qemu_crash_20261023-211006_1622.core` を生成した。ただしQEMU実行は15秒でタイムアウトし、呼出側が終了させた。生成プロセスの正常終了を確認した実験とは扱わない。

その生成物について `readelf -hW` がELF64/ET_CORE/x86-64、プログラムヘッダ23件と表示し、GDBで次を取得できた。

```text
Program terminated with signal SIGSEGV
#0  0x401146 in fail (p=0x2aaaab505000) at crash.c:4
#1  0x40119e in main () at crash.c:9
rip  0x401146 <fail+16>
rsp  0x2aaaab2ab880
rbp  0x2aaaab2ab880
=> movl $0x7b,(%rax)
```

アドレスはこの実験固有。GDBは `Failed to read a valid object file image from memory` も警告したが、上記のソース位置、スタック、レジスタ、引数、命令は読めた。全マッピングや全共有ライブラリの復元を確認したわけではない。coreと生成バイナリは配布しない。

## 文書と導線

教材・対象索引のstrict監査は0警告、markdownlintは成功。Projectノートまで含めると既存の曖昧リンク `要確認リスト` が1件あり、HEADにも存在することを確認した。今回追加したリンクには警告なし。対象外の既存文書は修正していない。

## 配布実装の限界

- 簡易リンカはtextのみ、LOCAL/GLOBAL、PC32/PLT32。一般のGCCオブジェクトや共有ライブラリは対象外。
- 簡易ローダは固定範囲のET_EXEC関数payload用。execveの代替ではない。
- ネイティブx86-64 LinuxでのGDBによるcore生成、カーネルによるcore収集、ASLR・auxvの対話観察は未検証。
- 学習者による演習の試行、学習効果、全ての不正ELFに対する安全性は未検証。

戻る：[[22_Library/情報・コンピュータ/TinyELF/00_はじめに|教材入口]]。
