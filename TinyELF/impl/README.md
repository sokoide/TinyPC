---
title: TinyELF実装の実行手順
type: reference
created: 2026-10-23
updated: 2026-10-23
tags: [ELF, Linux, x86-64, 教材]
---

# TinyELFの実装

本文の入口は [[22_Library/情報・コンピュータ/TinyELF/00_はじめに]]。

## ビルドと検証

Linux x86-64、4096バイトページ、GCC/GNU binutils、make、Python 3を使う。core実験はGDB、動的リンクの追跡はstraceも必要。macOSではOrbStackのamd64 Linux VM `x64-linux-env` を使う。VMを作成する場合は `orbctl create -a amd64 ubuntu:24.04 x64-linux-env` を実行し、VM内に必要なツールをインストールする。別のVM名は `LINUX_MACHINE=名前` で指定できる。

```bash
cd impl
make all
make verify
make core
```

すでにimplにいればcdは不要。`make verify`は表示出力、終了状態、GNU ldとのtext一致、破損ELFや未対応入力の拒否を検証する。`make core`はGDBでSIGSEGV停止後にcoreを保存し、別のGDBで再度読む。カーネルによる自動core生成を確認するものではない。

macOSの `make` は個別ターゲットも含めVM内で実行し、生成物は共有ディレクトリの `build/` に保存する。教材の実験は `make shell` で同じディレクトリのLinuxシェルに入り、コマンドと `echo $?` をそのシェルで続けて実行する。終了は `exit`。Apple Silicon上のx86変換層ではGDBやstraceに制限があり、`make core` が失敗する場合がある。代替手順は[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]を参照。

## 静的リンクとの比較

```bash
make build/hello-static
./build/hello-static
readelf -lW build/hello-static
```

`make all` にも含まれ、静的Cライブラリ等の開発ファイルが必要。不足時は静的版のビルドでエラーになる。実験全体の順序と期待値は[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]を参照。

## 対象

| 出力 | 用途 |
| :--- | :--- |
| build/hello-static | 静的リンク・非PIEの比較用 |
| build/hello-dynamic | 第6章の動的リンク・PIEの比較用 |
| build/hello | glibc等を使う通常のPIE Cプログラム |
| build/hello-nopie | 非PIEとの比較用 |
| build/hello.o | セクション・シンボル・再配置の観察 |
| build/gnu-tiny | GNU ldで作ったsyscallだけの実行ファイル |
| build/tiny | 自作リンカで作ったsyscallだけの実行ファイル |
| build/loader | 自作の関数ペイロード用ローダ |
| build/payload.elf | 自作ローダ専用。直接起動せずloaderに渡す |
| build/crash | core実験用の意図的な保護違反 |

`tiny`と`gnu-tiny`の終了状態42は意図どおり。`payload.elf`のロード成功時もloaderは42で終了する。シェルスクリプトで非ゼロを自動的に失敗にする場合は明示的に取り扱う。

## 配布範囲

`minild.py`は実際のET_RELを扱うが非空の割当対象は.textだけ。PC32/PLT32以外は拒否する。`loader.c`は固定範囲のET_EXECを扱うがint(void)関数の起動契約だけを実装する。任意のCプログラムや未知のELFの実行には使わない。

生成物はbuild/に集約しGit管理外。`make clean`で削除できる。検証環境と未確認範囲は [[22_Library/情報・コンピュータ/TinyELF/impl/VERIFICATION|VERIFICATION]] を参照。
