---
title: "TinyELF：execからmainまで：Linuxローダと動的リンカ"
type: chapter
topic: 情報・コンピュータ
source:
  - "https://codebrowser.dev/linux/linux/fs/binfmt_elf.c.html"
  - "https://man7.org/linux/man-pages/man8/ld.so.8.html"
  - "https://www.ucw.cz/~hubicka/papers/abi/"
created: 2026-10-23
updated: 2026-10-28
tags: [ELF, Linux, x86-64, リンカ, ローダ, 教材]
---

# execからmainまで：Linuxローダと動的リンカ

## この章の到達点と準備

**配置・参照・起動状態を結び付ける。** 第1章の静的リンクから一歩進み、動的リンクで残る仕事、初期スタック、GOT/PLT、PIEとASLRを観察する。`PT_INTERP` の具体的な読み方は、この章の後に第6章で確認する。

以下のコマンドはすべて `TinyELF/impl/` をカレントディレクトリとして実行する。Vaultルートからは `cd 22_Library/情報・コンピュータ/TinyELF/impl` で移動する。 macOSでは続けて `make shell` を実行し、開いたLinuxシェルで以後のコマンドを実行する。[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]も参照。

```bash
make all
```

## カーネルが準備すること

Linuxの `fs/binfmt_elf.c` にある `load_elf_binary`、`elf_map`、`create_elf_tables` が追跡の入口になる。細部はカーネル版・アーキテクチャで変わるが、一般的な動的リンクELFでは次の流れになる。

1. ELFヘッダ、対象アーキテクチャ、プログラムヘッダ等を検査する。
2. 新しいメモリマップへ実行ファイルのPT_LOADを配置する。PIEならload biasを決める。
3. PT_INTERPがあれば指定された動的リンカもELFとしてロードする。
4. 引数・環境変数・補助ベクトル（auxv）を初期スタックへ用意する。
5. スレッドの実行状態を設定し、INTERPありなら動的リンカの入口、なければ実行ファイルの入口へ制御を渡す。

これは概念順序。失敗処理やセキュリティ検査、マッピングの詳細を省略している。`PT_INTERP`のパス、動的リンカ自身の配置と具体例は[[22_Library/情報・コンピュータ/TinyELF/06_PT_INTERPと実行開始|第6章]]で扱う。ファイルが存在するのに実行時に「No such file or directory」となる場合、INTERPの指定先が存在しない可能性もある。

### 実行ファイルの配置を読む

`readelf -lW build/hello` の出力例から、配置と起動に関係する行を抜き出す。数値はこのビルドの例であり、ツールや環境によって変わる。

```text
Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1060
There are 13 program headers, starting at offset 64

Type     Offset   VirtAddr  FileSiz  MemSiz   Flg Align
PHDR     0x000040 0x000040  0x0002d8 0x0002d8 R   0x8
INTERP   0x000318 0x000318  0x00001c 0x00001c R   0x1
    [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
LOAD     0x000000 0x000000  0x000628 0x000628 R   0x1000
LOAD     0x001000 0x001000  0x0001ad 0x0001ad R E 0x1000
LOAD     0x002000 0x002000  0x000124 0x000124 R   0x1000
LOAD     0x002db8 0x003db8  0x00025c 0x000268 RW  0x1000
DYNAMIC  0x002dc8 0x003dc8  0x0001f0 0x0001f0 RW  0x8
GNU_STACK 0x000000 0x000000 0x000000 0x000000 RW  0x10
GNU_RELRO 0x002db8 0x003db8 0x000248 0x000248 R   0x1
```

`Offset` はファイル内の位置、`VirtAddr` はELFに記された仮想アドレス、`FileSiz` と `MemSiz` はファイルとメモリ上のサイズ、`Flg` は読み取り `R`・書込み `W`・実行 `E`、`Align` は配置の整列条件である。`PHDR` はプログラムヘッダ表を示す。`DYN` はELFの種別で、これだけでは共有ライブラリと区別できない。この例はPIEとしてリンクされた主実行ファイルであり、`INTERP` が動的リンカのパスを示す。入口 `0x1060` は主実行ファイルの `_start` で、動的リンカがある場合にカーネルが最初に渡す先ではない。

4つの `LOAD` は読み取り専用、実行可能、読み取り専用、読み書き可能な領域に分かれる。最後の領域はファイルの `0x2db8` から、ELF仮想アドレス `0x3db8` へ対応する。`MemSiz - FileSiz = 0x268 - 0x25c = 0xc` バイトはファイル内容を持たず、メモリ上でゼロ初期化される。`.bss` を含むこの領域は、ページ単位の配置や境界を考慮して扱われる。

同じ出力の `Section to Segment mapping` は、たとえば実行可能な `LOAD` に `.text` や `.plt.sec`、最後の `LOAD` に `.dynamic`、`.got`、`.data`、`.bss` が入ることを示す。`DYNAMIC` はそのロード領域内の動的リンク情報を指す。`GNU_STACK` はスタックに要求する属性を示し、この例は `RW` で実行権限を要求しない。`GNU_RELRO` は動的リンカが再配置後に読み取り専用へ保護する対象領域を示す。この例では `.got` も含まれる。セクションとセグメントは一対一ではなく、同じ領域が複数のプログラムヘッダに記述されることもある。

## 初期スタックは関数のスタックではない

```text
rsp → argc
      argv[0]へのポインタ
      ...
      NULL
      envp[0]へのポインタ
      ...
      NULL
      auxvの(type, value)ペア
      ...
      AT_NULL, 0
```

このほか文字列やランダムバイト等が配置される。図はポインタ配列の関係を示すもので、文字列の位置や余白を省略する。

| auxvの例 | 用途 |
| :--- | :--- |
| AT_PHDR / AT_PHNUM | 実行ファイルのプログラムヘッダ表のアドレスと件数 |
| AT_ENTRY | 主実行ファイルの入口アドレス |
| AT_BASE | 動的リンカのロード基底 |
| AT_PAGESZ | ページサイズ |
| AT_RANDOM | 起動時のランダムバイトへのポインタ |

`_start`をCの `main` と同じように `call` しても、この状態は再現されない。

## 動的リンカが残りの参照を解決する

動的リンカはPT_DYNAMICからDT_NEEDED、文字列表、動的シンボル表、再配置表等をたどる。`.dynamic`等のセクション名を探すことが実行の本質ではない。セクションヘッダ表なしでも、必要な実行時情報をプログラムヘッダからたどれる。

`readelf -dW build/hello` の出力例では、次の項目を結び付けて読める。

```text
(NEEDED)    Shared library: [libc.so.6]
(INIT)      0x1000                 (FINI)      0x11a0
(INIT_ARRAY) 0x3db8                (INIT_ARRAYSZ) 8 (bytes)
(FINI_ARRAY) 0x3dc0                (FINI_ARRAYSZ) 8 (bytes)
(STRTAB)    0x480                  (SYMTAB)    0x3d8
(STRSZ)     143 (bytes)            (SYMENT)    24 (bytes)
(PLTGOT)    0x3fb8                 (PLTRELSZ)  24 (bytes)
(PLTREL)    RELA                   (JMPREL)    0x610
(RELA)      0x550                  (RELASZ)    192 (bytes)
(RELAENT)   24 (bytes)
(FLAGS)     BIND_NOW               (FLAGS_1)   Flags: NOW PIE
(NULL)      0x0
```

`NEEDED` は必要な共有ライブラリを示し、この例では `libc.so.6` がある。`SYMTAB` と `STRTAB` は動的シンボル表と文字列表、`RELA` と `JMPREL` は再配置情報を指す。`192 / 24 = 8` 件の通常のRELAと、`24 / 24 = 1` 件のPLT用RELAがあることを後の `readelf -rW` と照合できる。`INIT` / `FINI` と各配列は初期化・終了処理に関する情報である。`PLTGOT` はPLT/GOTに関する位置、`NULL` は表の終端を示す。これらの位置は実行時にはPIEのload biasを考慮する。元の出力にある `GNU_HASH` や `VERNEED`、`VERSYM` はシンボル検索やバージョン照合に使われる。

依存する共有ライブラリをロードし、シンボル検索と再配置を行う。GOT（Global Offset Table）は実行時に確定するアドレス等を置く表。PLT（Procedure Linkage Table）は外部関数呼出しのための命令列である。

典型的な遅延束縛では、最初のPLT経由の呼出しで動的リンカへ入り、解決した関数のアドレスをGOTへ保存する。以後はその値を使う。ただし、全ての呼出しがこの形とは限らない。`-fno-plt`、即時束縛、リンカ最適化等で変わる。

### ハンズオン：printfへの参照を追う

```bash
readelf --dyn-syms -W build/hello
readelf -rW build/hello
objdump -d -Mintel build/hello
```

動的シンボル表で `printf` を探し、再配置表でその名前を参照する項目を探す。典型的なビルドでは `JUMP_SLOT` とPLT経由の呼出しが見える。再配置表の `Offset` は書換え対象の仮想アドレスであり、ファイル内位置ではない。PIEでは実行時にload biasを加える。

次の抜粋では、動的シンボル表の番号3が `printf` である。`UND` はこの実行ファイルに定義がないという意味で、値0は実際の関数アドレスではない。`@GLIBC_2.2.5` は必要なシンボルバージョンを示す。

```text
$ readelf --dyn-syms -W build/hello
Num: Value            Size Type Bind   Vis     Ndx Name
  1: 0000000000000000    0 FUNC GLOBAL DEFAULT UND __libc_start_main@GLIBC_2.34 (2)
  3: 0000000000000000    0 FUNC GLOBAL DEFAULT UND printf@GLIBC_2.2.5 (3)

$ readelf -rW build/hello
Relocation section '.rela.dyn' at offset 0x550 contains 8 entries:
Offset             Info             Type                  Symbol's Name + Addend
0000000000003db8  0000000000000008 R_X86_64_RELATIVE     1140
0000000000003dc0  0000000000000008 R_X86_64_RELATIVE     1100
0000000000004008  0000000000000008 R_X86_64_RELATIVE     4008
0000000000003fd8  0000000100000006 R_X86_64_GLOB_DAT     __libc_start_main@GLIBC_2.34 + 0
0000000000003fe8  0000000400000006 R_X86_64_GLOB_DAT     __gmon_start__ + 0
0000000000003ff8  0000000600000006 R_X86_64_GLOB_DAT     __cxa_finalize@GLIBC_2.2.5 + 0

Relocation section '.rela.plt' at offset 0x610 contains 1 entry:
0000000000003fd0  0000000300000007 R_X86_64_JUMP_SLOT    printf@GLIBC_2.2.5 + 0
```

`.rela.dyn` の8件のうち一部を表示した。`RELATIVE` はシンボル検索を必要とせず、load bias `B` とaddend `A` を使って `B + A` を書く。たとえば最初の行では、実行時の `B + 0x3db8` に `B + 0x1140` を書く。これは先ほどの `INIT_ARRAY` の位置と一致し、`0x1140` は以下の逆アセンブル例の `frame_dummy` に対応する。`GLOB_DAT` はシンボルを解決して対象位置へアドレスを設定する。`WEAK` の未定義シンボルもあり、必ず定義が見つかるとは限らない。

`.rela.plt` の `Info` 上位32ビット `3` は動的シンボル表の `printf` を指し、`JUMP_SLOT` は解決結果を書き込む位置を `0x3fd0` と指定する。続いて命令の参照先を追う。

```text
$ objdump -d -Mintel build/hello
0000000000001050 <printf@plt>:
    1050: f3 0f 1e fa          endbr64
    1054: ff 25 76 2f 00 00    jmp QWORD PTR [rip+0x2f76] # 3fd0

0000000000001060 <_start>:
    1078: 48 8d 3d dc 00 00 00 lea rdi,[rip+0xdc]  # 115b <main>
    107f: ff 15 53 2f 00 00    call QWORD PTR [rip+0x2f53] # 3fd8 <__libc_start_main@GLIBC_2.34>

0000000000001140 <frame_dummy>:
    1140: f3 0f 1e fa          endbr64

000000000000115b <main>:
    1168: 8b 1d aa 2e 00 00    mov ebx,DWORD PTR [rip+0x2eaa] # 4018 <zeroed>
    116e: 8b 05 9c 2e 00 00    mov eax,DWORD PTR [rip+0x2e9c] # 4010 <initialized>
    1176: e8 ce ff ff ff       call 1149 <twice>
    118e: e8 bd fe ff ff       call 1050 <printf@plt>
```

これは全逆アセンブルの抜粋で、途中の命令を省略している。`_start` は `main` のアドレスを用意し、`0x3fd8` のGOTスロットを介して `__libc_start_main` を呼ぶ。この位置は上の `GLOB_DAT` と一致する。`main` は `initialized` と `zeroed` を参照し、同じ実行ファイル内の `twice` を直接呼ぶ。一方、`printf` は `0x1050` のPLTを呼び、そこから `0x3fd0` のスロットに入ったアドレスへ間接ジャンプする。`jmp` の次の命令の位置 `0x105a` に `0x2f76` を足すと `0x3fd0` になる。

この出力には `BIND_NOW` と `NOW` があるため、`printf` の `JUMP_SLOT` は初回呼出しを待たず起動時に解決される。PLT内に遅延束縛用の命令が見えても、この実行例が遅延束縛で動く証拠にはならない。解決された関数本体は共有ライブラリ内にあり、その実行時アドレスはこの `objdump` の主実行ファイルのアドレスとは別である。

その後、下の `LD_DEBUG` で同じ名前の解決ログを探す。静的リンカが実行時用の参照情報を残し、動的リンカが実際の定義を選ぶというつながりを確認する。最適化・コンパイラのオプションで呼出し形式が変わるため、表と命令を両方読む。

> [!note] 注: 再配置は一種類ではない
> 第4章の `PC32` / `PLT32` は主にビルド時の命令の修正、この節の `JUMP_SLOT` 等は動的リンク時の修正である。どちらも参照先と配置に応じて値を埋めるが、処理する主体・時期・式が異なる。

## 観察する

`impl/`で `make all` により配布版 `build/hello` を作ってから実行する。第1章の静的版 `hello` とは別の、動的リンクを観察する例である。

```bash
readelf -lW build/hello
readelf -dW build/hello
readelf --dyn-syms -W build/hello
readelf -rW build/hello
objdump -d -Mintel build/hello
LD_DEBUG=libs,reloc,bindings ./build/hello 2> build/ld-debug.txt
LD_BIND_NOW=1 ./build/hello
strace -f -e trace=execve,openat,mmap,mprotect,brk ./build/hello
```

`LD_DEBUG`等の例はglibc系を想定する。secure-executionでは環境変数の扱いも異なる。自分で作ったプログラムを観察対象にする。表示されるライブラリパス、順序、件数は環境依存である。

`strace`はシステムコールを追うため、ユーザー空間の全関数呼出しを表示するものではない。また、exec内部でカーネルが行うELFのマッピングは、ユーザー空間が発行したmmapとして一つずつ表示されるわけではない。exec後のmmapの多くは動的リンカ等による追加の処理である。

Apple SiliconのOrbStackでstraceの表示が不足する場合は、[[22_Library/情報・コンピュータ/TinyELF/学習ガイド#Apple SiliconのOrbStackで観察できない場合|QEMUによる代替手順]]を使える。GDBの以下の実験にも同じ制限がある。

## PIEとASLR

PIEは **Position Independent Executable（位置独立実行ファイル）** の略である。`-fPIE` はコンパイル時に実行ファイル向けの位置独立コードを生成し、`-pie` はリンク時にPIE実行ファイルを作る。ここでは動的リンクの例を扱う。両方を指定すると、GCCドライバがコンパイラとリンカへ各指定を渡す。オプションの定義は[GCCのコード生成](https://gcc.gnu.org/onlinedocs/gcc/Code-Gen-Options.html)・[リンク](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)の説明を参照。

| 作りたいもの | コンパイル時 | リンク時 | このLinux x86-64教材での典型 |
| :--- | :--- | :--- | :--- |
| 非PIE実行ファイル | `-fno-pie` | `-no-pie` | `ET_EXEC`。固定アドレスへ配置する前提。コードに絶対アドレスを含められる |
| PIE実行ファイル | `-fPIE` | `-pie` | `ET_DYN`。位置独立コードを使う主実行ファイル |
| 共有ライブラリ（`.so`） | `-fPIC` | `-shared` | 通常`ET_DYN`。他の実行ファイルへ読み込む位置独立な部品 |

これは明示指定する場合の組合せである。GCCが既定でPIEを有効にしている環境もあるため、フラグを書かないことは「非PIE」の指定にならない。PICは **Position Independent Code（位置独立コード）** の略。`.so`向けの `-fPIC` とPIE実行ファイル向けの `-fPIE` はどちらも位置独立コードを生成するが、GCCでは用途が異なる。`-fPIE` のコードは実行ファイル向けであり、共有ライブラリには通常 `-fPIC` を使う。

`-pie` の結果、Linux x86-64向けのこの例はELFヘッダが `ET_DYN` になる。ただし、これは共有ライブラリになるという意味ではない。リンク時に決めたセグメント間の配置関係を保ったまま、ロード時にカーネルが主実行ファイル全体の基準位置（load bias）を選べる実行ファイルになる。実行ファイルには入口（`e_entry`）があり、この例のような動的リンク形式では `PT_INTERP` も持つ。`execve`で起動されるとカーネルはこれをプロセスの主実行ファイルとして配置し、`PT_INTERP`が示す動的リンカへ制御を渡す。動的リンカが共有ライブラリを読み込み、必要な動的再配置を処理した後、主実行ファイルの入口へ実行を進める。`readelf -hW`の `DYN` と `readelf -lW`の `INTERP` は、その形式を観察する手掛かりになる。

つまり `-pie` は、`-fPIE` が生成したコードを「共有ライブラリ」にする指定ではなく、位置独立な**主実行ファイル**としてリンクする指定である。絶対アドレス前提のコードを自動で位置独立コードへ書き換えるわけではないため、コンパイル時とリンク時で対応する指定を揃える。

位置独立性は、参照先との相対距離を利用してコードやデータを別のアドレスへ移しても参照できる性質である。たとえば、命令の次のRIPを `A`、参照先を `T` とするとRIP相対変位は `T - A`。両方にload bias `B` が加わっても `(T + B) - (A + B) = T - A` で変位は変わらない。絶対アドレスを含むデータなどは、ロード時の動的再配置が必要になることがある。外部シンボル等の実行時アドレスを扱う仕組みの一つがGOTである。

相対参照は無制限ではない。x86-64の `jmp rel32` は命令の次のRIPから符号付き32ビット変位を加え、およそ±2 GiBの範囲へ分岐する。短形式の `jmp rel8` は±128バイト。±32 KiBは符号付き16ビット変位の範囲だが、`jmp rel16` は64ビットモードでは使えない（[Intel SDMのJMP仕様](https://www.intel.com/content/dam/www/public/us/en/documents/manuals/64-ia-32-architectures-software-developer-vol-2a-manual.pdf)）。距離や配置が制約を超えると、命令形式・コードモデルによってはリンクエラーになる。したがって「PIEならどこへでも置ける」わけではない。

ASLRは実行時にロード位置をランダム化する仕組みで、PIEは主実行ファイルをその対象にできる形式である。実際にランダム化されるかはOS・実行環境の設定にも依存する。

ASLRが有効な環境では起動ごとにロード位置が変わる。ET_EXECの主実行ファイルが固定配置でも、スタックや共有ライブラリ等はランダム化されうる。

### ビルド指定を省略する場合と非PIE版

フラグを外す場合は、次の二つを区別する。

- **指定を省略するだけ**：`gcc hello.c -o hello` の結果は環境の既定値による。GCCは[構築時の設定](https://gcc.gnu.org/install/configure.html)でPIEを既定にできるため、指定を外してもPIEのままである場合がある。教材では実行ファイルの形式を揃えるため、両方を明示する。
- **明示的に非PIEにする**：コンパイル時に `-fno-pie`、リンク時に `-no-pie` を使う。通常は `ET_EXEC` となり、主実行ファイルをリンク時に決めた仮想アドレスへ配置する。PIEと比べて、同じ主実行ファイルの命令や大域変数のアドレスが起動ごとに変わるようには作られない。ただし、スタックや共有ライブラリのアドレスは別途ランダム化されうる。

```bash
gcc -O0 -g -fPIE -pie hello.c -o hello-pie
gcc -O0 -g -fno-pie -c hello.c -o hello-nopie.o
gcc -fno-pie -no-pie hello-nopie.o -o hello-nopie
readelf -hW hello-pie         # 明示したPIE版はTypeがDYN
readelf -hW hello-nopie       # 非PIE版はTypeがEXEC
```

`-fPIE`だけを外して `-pie` を残すのも、非PIE版を作る指定にはならない。コンパイラの既定がPIEなら同じ結果になり、既定が非PIEなら生成コードによってはPIEに使えない再配置が含まれてリンクに失敗する。小さなコードではリンクできることもあるため、結果をフラグ一つの有無だけで決めつけず、コンパイルとリンクの指定を揃える（[GCCのリンクオプション](https://gcc.gnu.org/onlinedocs/gcc/Link-Options.html)）。

また、非PIEでも相対参照命令が使われることはあり、PIEでもデータ中のアドレス等にロード時の再配置が必要な場合がある。PIEの有無は「絶対アドレスが一切あるかどうか」だけでは判定しない。非PIEは静的リンクと同義でもなく、上の `hello-nopie` も通常はC標準ライブラリを動的リンクする。PIE版と非PIE版は同じ計算結果を表示し、主にコード生成・ELF種別・主実行ファイルの配置方法が変わる。アドレスの観察はこの節の後半で行う。

### 動的リンク版の起動で違いが出る場所

比較するのは、指定を揃えて作った **PIE版（`-fPIE -pie`）** と **非PIE版（`-fno-pie -no-pie`）** である。どちらも通常の動的リンク実行ファイルとして正常に作成できた場合を考える。

> [!note] 注: load biasは「配置先のずれ」
> load biasは、ELFに書かれた仮想アドレスへ一律に加える「配置先のずれ」である。`実行時アドレス = ELFに書かれた仮想アドレス + load bias` と計算する。ファイル先頭からの位置を表すファイルオフセットとは別の値である。

| 動的リンク版の手順 | PIE版 | 非PIE版 |
| :--- | :--- | :--- |
| 1. コンパイルとリンク | 移動を考慮したコードや再配置を作り、`ET_DYN`の実行ファイルにまとめる | 固定配置を前提にしたコードを使え、`ET_EXEC`の実行ファイルにまとめる。命令列はPIE版と一部同じ場合もある |
| 2. シェルがfork | 子を作る。子はまだシェルの実行イメージ | 同じ。起動対象のhelloがPIEかどうかは、子の作成方法を変えない |
| 3. 子がexecve | 古い子側の実行イメージを置き換える処理に入る | 同じ。execveの呼び方や親子の関係は変わらない |
| 4. カーネルが配置 | 主実行ファイルの基準位置を選び、各セグメントへ同じload biasを加えて配置する | 主実行ファイルは通常、ELFに指定された仮想アドレスへ配置する |
| 5. 動的リンカが準備 | 選ばれた基準位置を反映する再配置や、共有ライブラリの参照を処理する | 主実行ファイルの配置は固定でも、共有ライブラリのロードや参照の解決は必要。両版で再配置の種類・件数が同じとは限らない |
| 6. mainを実行 | 配置された実行時アドレスで同じ計算を行う | 同じ計算を行い、同じ表示になる。主実行ファイルの命令・大域変数のアドレスはPIE版と異なる |
| 7. 終了と親の待機 | 終了状態を親が回収する | 同じ |

つまり、**ファイルとしての違いは手順1で作られ、実行時の配置の違いが現れるのは手順3のexecve内部、特に手順4・5である**。`fork`がPIE版専用の子を作ったり、非PIE版なら`execve`を使わなかったりするわけではない。

入口のアドレスを数値で考えると分かりやすい。説明用に、PIE版の `e_entry` が `0x1050` だとする。カーネルが選んだload biasが `0x555500000000` なら、主実行ファイルの入口は `0x555500001050` になる。次の起動でload biasが `0x555600000000` なら、入口も `0x555600001050` へ移る。非PIE版の `e_entry` が `0x401050` なら、通常はその `0x401050` を入口として使う。これらは配置の計算を示す仮の数値で、掲載コードの実測値ではない。動的リンク例では、カーネルが最初に実行するのは動的リンカの入口であり、ここで計算した主実行ファイルの入口へはその準備後に進む。

非PIE版に絶対アドレス `0x404020` のデータを参照する命令が含まれている場合、そのデータを固定の `0x404020` へ配置すれば参照は成立する。しかし、そのコードとデータを勝手に別の場所へ移すだけでは、命令が古い `0x404020` を参照し続け、誤ったデータを読んだり、メモリアクセス違反になったりする。PIEではその移動を考慮するコード生成と再配置を組み合わせる。このため、非PIE前提で作ったコードを `-pie` だけでリンクしようとすると、そもそも手順1で再配置の不適合を検出して失敗する場合がある。

ここで比較した正しくビルドされた非PIE版は、固定位置へ置くことで正常に動く。PIEにしないことが、そのまま実行エラーを意味するわけではない。ELF種別と配置の関係は[GNUリンカのPIE指定](https://sourceware.org/binutils/docs/ld.html#index-pie)も参照。

```bash
gdb -q ./build/hello
```

```text
(gdb) set disable-randomization off
(gdb) starti
(gdb) info auxv
(gdb) info proc mappings
(gdb) info files
(gdb) break main
(gdb) continue
```

通常のglibc動的リンクではstartiは動的リンカの入口で止まりうる。そこでのPCが主実行ファイルのe_entryと違う理由を説明する。GDBは通常ASLRを無効にしようとするので、比較では上の設定を明示する。実験を繰り返し、配布版 `build/hello` と上で作った `hello-nopie` の主実行ファイル・スタック・共有ライブラリを別々に比較する。`hello-nopie` は `gdb -q ./hello-nopie` で開く。

## mainの前後

glibcの通常の起動では、動的リンカとCランタイムが初期化を分担し、実行ファイルの `_start` が `__libc_start_main` などへ接続し、mainの呼出しと終了処理につながる。コンストラクタの呼出し担当や順序の細部は実装・リンク形態に依存する。全てをカーネルが行うわけではない。

次は[[22_Library/情報・コンピュータ/TinyELF/06_PT_INTERPと実行開始|第6章]]で `INTERP` と実際の依存関係を読む。その後[[22_Library/情報・コンピュータ/TinyELF/07_簡易ローダを作る|第7章]]で配置処理を実装する。
