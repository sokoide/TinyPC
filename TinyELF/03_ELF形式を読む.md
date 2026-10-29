---
title: "TinyELF：ELF形式：ファイルとメモリを結ぶ地図"
type: chapter
topic: 情報・コンピュータ
source:
  - "https://man7.org/linux/man-pages/man5/elf.5.html"
  - "https://www.ucw.cz/~hubicka/papers/abi/"
created: 2026-10-23
updated: 2026-10-28
tags: [ELF, Linux, x86-64, リンカ, ローダ, 教材]
---

# ELF形式：ファイルとメモリを結ぶ地図

## この章の到達点と準備

**ファイルの位置と実行時の位置を対応付ける。** ヘッダ、セクション、セグメントを読み、ある仮想アドレスのバイトがファイルのどこにあるか計算する。

以下のコマンドはすべて `TinyELF/impl/` をカレントディレクトリとして実行する。Vaultルートからは `cd 22_Library/情報・コンピュータ/TinyELF/impl` で移動する。 macOSでは続けて `make shell` を実行し、開いたLinuxシェルで以後のコマンドを実行する。[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]も参照。

```bash
make build/gnu-tiny build/hello build/hello.o
```

## 最初の64バイト

ELFはCPU命令だけでなく、その解釈と配置に必要な表を含むファイル形式である。

> [!note] 注: ELFは何の略か
> ELFは **Executable and Linkable Format** の略で、「実行可能ファイルとリンク可能なオブジェクトを表す形式」という意味である。EはExecutable、LはLinkable、FはFormatの頭文字から取る。Linux man-pagesではExecutable and Linking Formatという表記も使われる。実行ファイルだけでなく、リンク前の.o、共有ライブラリ、coreも同じELFの枠組みで表せる。名前にExecutableがあるからといって、すべてのELFをそのまま起動できるわけではない。

```bash
make all
od -Ax -tx1 -N64 build/hello
readelf -hW build/hello
```

先頭の `7f 45 4c 46` はELFマジック。続くclass=2は64ビット、data=1はlittle endianである。「ELF64だからx86-64」とは限らず、`e_machine=62`も確認する。

| 種別 | 値 | 主な用途 |
| :--- | :--- | :--- |
| ET_REL | 1 | `.o`。配置前のセクションと再配置 |
| ET_EXEC | 2 | 通常は固定仮想アドレスを持つ実行イメージ |
| ET_DYN | 3 | 共有オブジェクト、PIE実行ファイル |
| ET_CORE | 4 | プロセス状態の保存 |

主要フィールドは `e_entry`（入口の仮想アドレス）、`e_phoff/e_phnum`（プログラムヘッダ表の位置と件数）、`e_shoff/e_shnum`（セクションヘッダ表）、各表のエントリサイズ。`e_entry`はファイル内のオフセットではない。

## 二つの見方

```text
リンクの見方                          実行の見方
.text   命令    ─┐                    LOAD R E  命令等
.rodata 定数    ─┼─リンカがまとめる──> LOAD R    定数等
.data   初期値  ─┤                    LOAD RW   初期値+BSS
.bss    未初期化─┘
.symtab/.strtab/.rela.text             INTERP/DYNAMIC/NOTE等
```

**セクションはリンク用の意味のまとまり、セグメントはメモリへ配置するまとまり**。一対一対応ではない。`readelf -lW`末尾のSection to Segment mappingで、実物の対応を見る。上の図は概念図であり、LOADの分割順・個数はリンカの設定で変わる。

`.bss`は通常SHT_NOBITS。サイズを持つが初期値のバイト列をファイルに持たない。`.debug_*`はソース位置などのデバッグ情報で、通常は実行メモリへロードされない。`.symtab`とセクションヘッダ表を除いても、必要なプログラムヘッダや動的情報が保たれれば実行できる。第8章の出力には最初からセクションヘッダがない。

## PT_LOADの計算

| フィールド | 意味 |
| :--- | :--- |
| p_offset | 元データのファイル内位置 |
| p_vaddr | 配置先の仮想アドレス（PIE等ではload biasを加える） |
| p_filesz | ファイルから得るバイト数 |
| p_memsz | メモリ上で必要なバイト数 |
| p_flags | PF_R=4、PF_W=2、PF_X=1の組合せ |
| p_align | アラインメント。1より大きければ2の冪、offsetとvaddrが合同 |

例として `offset=0x2000, vaddr=0x402000, filesz=0x180, memsz=0x200` なら：

- ファイル `[0x2000, 0x2180)` → メモリ `[0x402000, 0x402180)`。
- メモリ `[0x402180, 0x402200)` の0x80バイトはゼロ。
- メモリ `0x402050` の元バイトはファイル `0x2050`。

実際のマッピングはページ単位。ページサイズをGとすれば `floor(vaddr/G)*G`まで切り下げ、末尾を切り上げる。Linuxではファイルページと匿名ゼロページ等を使って実現する。全ファイルを最初にRAMへコピーする必要はなく、ページフォールトに応じて実体化できる。

## 実例1：gnu-tinyのヘッダから入口を探す

以下は`build/gnu-tiny`について取得した出力例である。ビルド環境によって配置は変わるので、手元では同じコマンドを実行して値を照合する。これはlibcを使わず、`answer`の42をexitシステムコールへ渡す第2章のプログラムである。

```text
$ readelf -hW build/gnu-tiny
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              EXEC (Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x401000
  Start of program headers:          64 (bytes into file)
  Start of section headers:          4336 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         3
  Size of section headers:           64 (bytes)
  Number of section headers:         5
  Section header string table index: 4
```

まず、このヘッダが「どのCPU向けの、どんな種類のファイルで、表と入口はどこか」を案内していると考える。

| 表示 | この例で分かること |
| :--- | :--- |
| Magic / Class / Data | ELF64形式で、多バイトの数値はlittle endian。最初の16バイトは識別情報 |
| Machine | x86-64向け。AMDという表示はアーキテクチャ名であり、AMD製CPUに限定する意味ではない |
| Type: EXEC | ELF種別はET_EXEC。通常は指定された仮想アドレスへ配置する |
| Entry point | 最初に実行する主実行ファイルの命令の仮想アドレスは0x401000 |
| Start of program headers | 配置等を指示する表はファイル先頭から64バイト目（0x40） |
| Size / Number of program headers | 1項目56バイト、3項目。表全体は168バイト（0xA8） |
| Start of section headers | セクションの表は4336バイト目（0x10F0） |
| Size / Number of section headers | 1項目64バイト、5項目。表全体は320バイト |
| Section header string table index | セクション名の文字列表を収めるセクションは番号4。ファイル位置4ではない |

`Version`の二つの表示は、識別情報の版とELFヘッダ内の版をそれぞれ示し、どちらも現在の形式の値1である。`Flags: 0x0`はCPU依存のELFヘッダフラグであり、後に出るセグメントのR/W/X権限とは別の欄である。

> [!note] 注: OS/ABIとABI Version
> ABIは **Application Binary Interface**、コンパイル済みコード間のデータ表現・呼出し・起動状態などの約束を指す。この例の`UNIX - System V`はELFのOS/ABI識別値であり、「Linuxでは実行できない」という意味ではない。`ABI Version: 0`はその識別の版の値で、Linuxカーネルのバージョンではない。

### プログラムヘッダは配置の指示

```text
$ readelf -lW build/gnu-tiny

Elf file type is EXEC (Executable file)
Entry point 0x401000
There are 3 program headers, starting at offset 64

Program Headers:
  Type           Offset   VirtAddr           PhysAddr           FileSiz  MemSiz   Flg Align
  LOAD           0x000000 0x0000000000400000 0x0000000000400000 0x0000e8 0x0000e8 R   0x1000
  LOAD           0x001000 0x0000000000401000 0x0000000000401000 0x000014 0x000014 R E 0x1000
  GNU_STACK      0x000000 0x0000000000000000 0x0000000000000000 0x000000 0x000000 RW  0x10

 Section to Segment mapping:
  Segment Sections...
   00
   01     .text
   02
```

最初のLOADはファイルの`[0, 0xE8)`を仮想アドレス`[0x400000, 0x4000E8)`に対応付ける。サイズ232バイトは、ELFヘッダ64バイトとプログラムヘッダ表`56 × 3 = 168`バイトの合計に一致する。権限は読取りのみで、実行権限はない。

二つ目のLOADはファイルの`[0x1000, 0x1014)`の20バイトを、仮想アドレス`[0x401000, 0x401014)`へ対応付ける。`R E`は読取り・実行を許可する。ここに`.text`が入り、ヘッダの入口0x401000もこの範囲内にある。

```text
ファイル内                                   仮想アドレス空間
0x0000 ELFヘッダ・プログラムヘッダ ── R ──> 0x400000
0x00E8 ... 次のLOADまでの隙間
0x1000 .textの20バイト             ── RX ─> 0x401000 ← 入口
0x1014 ... シンボル等の情報
0x10F0 セクションヘッダ表（5項目）
```

図はLOADが指定するバイト範囲を示す。実際のメモリマッピングはページ境界へ丸められる。セクション表をファイルに持つことと、その表を実行用LOADへ含めることも別である。

`GNU_STACK`は新しいファイル範囲をコピーするLOADではなく、スタックの権限を伝えるGNU拡張である。この例の`RW`は読書き可能・実行不可を要求する。サイズ0は「実行時のスタックが0バイト」という意味ではない。

> [!note] 注: PhysAddrとAlign
> 通常のLinuxユーザープロセスでは`VirtAddr`を読み、`PhysAddr`の数値を物理RAMへの直接の配置先と解釈しない。`Align 0x1000`は4096バイトの配置整列条件で、ファイル位置と仮想アドレスのページ内位置を揃える。この値だけで実行環境のページサイズを検出したことにはならない。

`Section to Segment mapping`の00・01・02は、上から順のプログラムヘッダ番号である。00が空でも、そのLOADにバイトがないわけではない。ELFヘッダ等はこの表示で名前付きセクションとして列挙されていない。01には`.text`、02にはセクションが対応していない。

この例にはINTERPがないため、カーネルは外部の動的リンカを先に起動せず、主実行ファイルの入口へ制御を渡す。EXECという種別だけから静的リンクと判断するのではなく、プログラムヘッダの内容も確認する。

### 入口を逆アセンブルの命令へ結び付ける

```text
$ objdump -d -Mintel build/gnu-tiny

build/gnu-tiny:     file format elf64-x86-64


Disassembly of section .text:

0000000000401000 <_start>:
  401000: e8 09 00 00 00        call   40100e <answer>
  401005: 89 c7                 mov    edi,eax
  401007: b8 3c 00 00 00        mov    eax,0x3c
  40100c: 0f 05                 syscall

000000000040100e <answer>:
  40100e: b8 2a 00 00 00        mov    eax,0x2a
  401013: c3                    ret
```

左端は仮想アドレス、中央は機械語のバイト、右側はその命令の読み方である。入口0x401000には`call answer`がある。そのバイトはファイルの`0x1000 + (0x401000 - 0x401000) = 0x1000`にある。

1. `call`は5バイト。次の命令0x401005に変位9を加え、0x40100Eのanswerへ進む。同時に戻り先0x401005をスタックへ保存する。
2. answerは`eax`へ`0x2A = 42`を入れ、`ret`で0x401005へ戻る。
3. `mov edi,eax`が42をexitの第1引数へ移し、`mov eax,0x3C`がシステムコール番号`0x3C = 60`を設定する。
4. `syscall`で終了を依頼する。`./build/gnu-tiny`の直後に`echo $?`を実行すると42を確認できる。

最後のretは0x401013の1バイトなので、命令列全体は`[0x401000, 0x401014)`の20バイトに収まる。プログラムヘッダのFileSiz 0x14と一致する。機械語の変位9をリンク時にどう求めるかは[第4章](<04_シンボルと再配置.md>)で扱う。

## 実例2：helloの先頭64バイトをヘッダとして読む

次は動的リンクPIEの`build/hello`を見た出力である。`gnu-tiny`とは別のバイナリなので、入口や表の数を混ぜない。

```text
$ od -Ax -tx1 -N64 build/hello
000000 7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00
000010 03 00 3e 00 01 00 00 00 60 10 00 00 00 00 00 00
000020 40 00 00 00 00 00 00 00 30 3b 00 00 00 00 00 00
000030 00 00 00 00 40 00 38 00 0d 00 40 00 25 00 24 00
000040
```

`od`はファイルのバイトを表示する。`-Ax`は左端のファイル位置を16進表示、`-tx1`は1バイトずつ16進表示、`-N64`は先頭64バイトに限定する指定である。1行は16バイトなので、000010は16バイト目、最後の000040は64バイトまで読み終えた位置であり、追加のデータ行ではない。

little endianでは多バイト整数の下位バイトから格納する。例えば`60 10 00 00 00 00 00 00`を64ビット整数として読むと0x1060になる。数字の桁を逆順にするのではなく、バイトの重みを`0x60 + 0x10 × 256`のように考える。

| ファイル内位置 | 長さ | バイト列・値 | フィールドと意味 |
| :--- | :--- | :--- | :--- |
| 0x00 | 16 | 7f 45 4c 46 02 01 01 ... | e_ident。ELF識別、64ビット、little endian、形式の版 |
| 0x10 | 2 | 03 00 → 3 | e_type。ET_DYN |
| 0x12 | 2 | 3e 00 → 62 | e_machine。x86-64 |
| 0x14 | 4 | 01 00 00 00 → 1 | e_version |
| 0x18 | 8 | 60 10 ... → 0x1060 | e_entry。入口のELF仮想アドレス |
| 0x20 | 8 | 40 00 ... → 0x40 | e_phoff。プログラムヘッダ表のファイル位置 |
| 0x28 | 8 | 30 3b ... → 0x3B30 | e_shoff。セクションヘッダ表のファイル位置 |
| 0x30 | 4 | 00 00 00 00 → 0 | e_flags。CPU依存フラグ |
| 0x34 | 2 | 40 00 → 64 | e_ehsize。ELFヘッダのバイト数 |
| 0x36 | 2 | 38 00 → 56 | e_phentsize。プログラムヘッダ1項目のバイト数 |
| 0x38 | 2 | 0d 00 → 13 | e_phnum。プログラムヘッダ数 |
| 0x3A | 2 | 40 00 → 64 | e_shentsize。セクションヘッダ1項目のバイト数 |
| 0x3C | 2 | 25 00 → 37 | e_shnum。セクションヘッダ数 |
| 0x3E | 2 | 24 00 → 36 | e_shstrndx。セクション名文字列表のセクション番号 |

同じバイトを`readelf`に解釈させると、次の表示になる。

```text
$ readelf -hW build/hello
ELF Header:
  Magic:   7f 45 4c 46 02 01 01 00 00 00 00 00 00 00 00 00
  Class:                             ELF64
  Data:                              2's complement, little endian
  Version:                           1 (current)
  OS/ABI:                            UNIX - System V
  ABI Version:                       0
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Version:                           0x1
  Entry point address:               0x1060
  Start of program headers:          64 (bytes into file)
  Start of section headers:          15152 (bytes into file)
  Flags:                             0x0
  Size of this header:               64 (bytes)
  Size of program headers:           56 (bytes)
  Number of program headers:         13
  Size of section headers:           64 (bytes)
  Number of section headers:         37
  Section header string table index: 36
```

`0x3B30 = 15152`なので、生のバイトと表示が一致する。プログラムヘッダ表は`0x40`から`56 × 13 = 0x2D8`バイト、終端は0x318。セクション表は0x3B30から`64 × 37 = 0x940`バイトで、終端は0x4470になる。表の終端は半開区間の終わりであり、最後のバイト自体はその一つ前である。

`DYN`はET_DYNを表す。これはPIEにも共有ライブラリにも用いる種類であり、今回のファイルはPIE実行ファイルである。入口0x1060は実行時の絶対アドレスとは限らず、PIEではload biasを加える。さらにINTERPがある場合、カーネルが最初に制御を渡す先は動的リンカである。

## 実例3：elf64.pyの数値を名前へ戻す

`elf64.py`は同じヘッダをPythonの`struct`で読み、定数を数値のまま表示する。PHは **Program Header（プログラムヘッダ）**、SHは **Section Header（セクションヘッダ）** の略として使っている。

```text
$ python3 elf64.py build/hello
type=3 machine=62 entry=0x1060
PH type=6 flags=0x4 off=0x40 vaddr=0x40 filesz=0x2d8 memsz=0x2d8
PH type=3 flags=0x4 off=0x318 vaddr=0x318 filesz=0x1c memsz=0x1c
PH type=1 flags=0x4 off=0x0 vaddr=0x0 filesz=0x628 memsz=0x628
PH type=1 flags=0x5 off=0x1000 vaddr=0x1000 filesz=0x1ad memsz=0x1ad
PH type=1 flags=0x4 off=0x2000 vaddr=0x2000 filesz=0x124 memsz=0x124
PH type=1 flags=0x6 off=0x2db8 vaddr=0x3db8 filesz=0x25c memsz=0x268
PH type=2 flags=0x6 off=0x2dc8 vaddr=0x3dc8 filesz=0x1f0 memsz=0x1f0
PH type=4 flags=0x4 off=0x338 vaddr=0x338 filesz=0x30 memsz=0x30
PH type=4 flags=0x4 off=0x368 vaddr=0x368 filesz=0x44 memsz=0x44
PH type=1685382483 flags=0x4 off=0x338 vaddr=0x338 filesz=0x30 memsz=0x30
PH type=1685382480 flags=0x4 off=0x2018 vaddr=0x2018 filesz=0x3c memsz=0x3c
PH type=1685382481 flags=0x6 off=0x0 vaddr=0x0 filesz=0x0 memsz=0x0
PH type=1685382482 flags=0x4 off=0x2db8 vaddr=0x3db8 filesz=0x248 memsz=0x248
SH 0  type=0 off=0x0 size=0x0
SH 1 .interp type=1 off=0x318 size=0x1c
SH 2 .note.gnu.property type=7 off=0x338 size=0x30
SH 3 .note.gnu.build-id type=7 off=0x368 size=0x24
SH 4 .note.ABI-tag type=7 off=0x38c size=0x20
SH 5 .gnu.hash type=1879048182 off=0x3b0 size=0x24
SH 6 .dynsym type=11 off=0x3d8 size=0xa8
SH 7 .dynstr type=3 off=0x480 size=0x8f
SH 8 .gnu.version type=1879048191 off=0x510 size=0xe
SH 9 .gnu.version_r type=1879048190 off=0x520 size=0x30
SH 10 .rela.dyn type=4 off=0x550 size=0xc0
SH 11 .rela.plt type=4 off=0x610 size=0x18
SH 12 .init type=1 off=0x1000 size=0x1b
SH 13 .plt type=1 off=0x1020 size=0x20
SH 14 .plt.got type=1 off=0x1040 size=0x10
SH 15 .plt.sec type=1 off=0x1050 size=0x10
SH 16 .text type=1 off=0x1060 size=0x13e
SH 17 .fini type=1 off=0x11a0 size=0xd
SH 18 .rodata type=1 off=0x2000 size=0x16
SH 19 .eh_frame_hdr type=1 off=0x2018 size=0x3c
SH 20 .eh_frame type=1 off=0x2058 size=0xcc
SH 21 .init_array type=14 off=0x2db8 size=0x8
SH 22 .fini_array type=15 off=0x2dc0 size=0x8
SH 23 .dynamic type=6 off=0x2dc8 size=0x1f0
SH 24 .got type=1 off=0x2fb8 size=0x48
SH 25 .data type=1 off=0x3000 size=0x14
SH 26 .bss type=8 off=0x3014 size=0xc
SH 27 .comment type=1 off=0x3014 size=0x2d
SH 28 .debug_aranges type=1 off=0x3041 size=0x30
SH 29 .debug_info type=1 off=0x3071 size=0x103
SH 30 .debug_abbrev type=1 off=0x3174 size=0xb7
SH 31 .debug_line type=1 off=0x322b size=0x6d
SH 32 .debug_str type=1 off=0x3298 size=0x11b
SH 33 .debug_line_str type=1 off=0x33b3 size=0x74
SH 34 .symtab type=2 off=0x3428 size=0x3a8
SH 35 .strtab type=3 off=0x37d0 size=0x1f6
SH 36 .shstrtab type=3 off=0x39c6 size=0x16a
```

先頭行のtype=3はファイルのET_DYN。PHのtypeとSHのtypeはそれぞれ別の定数群なので、同じ数字を同じ意味に読み替えない。

| PHのtype | 名前 | この出力の読み方 |
| :--- | :--- | :--- |
| 1 | PT_LOAD | 4行あり、それぞれR・RX・R・RWのロード範囲を示す |
| 2 | PT_DYNAMIC | 依存ライブラリや再配置情報の表を指す |
| 3 | PT_INTERP | 動的リンカのパス文字列を指す。ここでは0x318から28バイト |
| 4 | PT_NOTE | 識別やABI等の補助情報 |
| 6 | PT_PHDR | プログラムヘッダ表自身の位置と大きさ |
| 1685382480（0x6474E550） | PT_GNU_EH_FRAME | 例外処理等で使うフレーム情報の索引 |
| 1685382481（0x6474E551） | PT_GNU_STACK | スタックの権限要求 |
| 1685382482（0x6474E552） | PT_GNU_RELRO | 再配置後に読取り専用にする範囲 |
| 1685382483（0x6474E553） | PT_GNU_PROPERTY | GNUの属性情報 |

`flags`はビットの組合せで、4=R、2=W、1=X。したがって0x5はR+X、0x6はR+Wである。`elf64.py`のPH行は一部のフィールドだけを表示し、`PhysAddr`や`Align`は省略している。必要なら`readelf -lW build/hello`と照合する。

### 同じファイル位置が異なる目的で現れる

`PH type=6`の`off=0x40, filesz=0x2D8`は、先ほどヘッダから計算したプログラムヘッダ表そのものである。INTERPの`off=0x318`はSH 1の`.interp`と一致し、DYNAMICの`off=0x2DC8`はSH 23の`.dynamic`と一致する。一つのバイト範囲を、セクションとプログラムヘッダの両方が別の目的で説明している。

`.interp`は最初のRのLOAD範囲`[0, 0x628)`に含まれる。`.text`はRXのLOADに含まれ、ファイル内0x1060は`0x1000 + (0x1060 - 0x1000)`、ELF仮想アドレスも0x1060になる。今回のコード領域ではoffとvaddrが同じだが、これは一般則ではない。

### RWのLOADでアドレス差とBSSを確かめる

最後のLOADは`off=0x2DB8`、`vaddr=0x3DB8`なので、ファイル位置とELF仮想アドレスの差が0x1000ある。例えば`.data`のファイル内位置0x3000に対応するELF仮想アドレスは次のようになる。

```text
0x3DB8 + (0x3000 - 0x2DB8) = 0x4000
```

実行時にはさらにload biasを加える。仮にB=0x555500000000なら`.data`のこの位置は0x555500004000で見える。このBは計算用の仮の値であり、提示出力から実測した値ではない。

```text
ファイル由来の領域:
  file [0x2DB8, 0x3014) → ELF仮想アドレス [0x3DB8, 0x4014)
ゼロ初期化領域:
  ELF仮想アドレス [0x4014, 0x4020)  長さ0xC = 12バイト
```

差は`0x268 - 0x25C = 0xC`で、SH 26の`.bss size=0xC`と一致する。ここで`.bss`と`.comment`の両方に`off=0x3014`が出ていても、同じファイルのバイトをBSSの初期値として使うわけではない。

> [!note] 注: NOBITSにはファイルのバイト列がない
> `.bss`のtype=8はSHT_NOBITSで、sizeは要求するメモリ量を表す。offが表示されても、その位置からsize分をBSSの内容として読んではいけない。一方、`.comment`はファイルに文字列を持つが、この例のLOADに含まれず、実行時のBSSへロードされない。

`.dynsym` / `.dynstr`は動的リンク用のシンボル・名前、`.rela.dyn` / `.rela.plt`は再配置情報、`.symtab` / `.strtab`は通常のシンボルと名前、`.shstrtab`はセクション名の文字列表である。ヘッダの番号36は、最後のSH 36 `.shstrtab`を指している。名前の解決と再配置の中身は第4・5章、INTERPとDYNAMICの読み方は第6章で詳しく扱う。

## 実例4：リンク前のhello.oを読む

`hello.o`はコンパイル後・実行ファイルへリンクする前のオブジェクトである。

```text
$ python3 elf64.py build/hello.o
type=1 machine=62 entry=0x0
SH 0  type=0 off=0x0 size=0x0
SH 1 .text type=1 off=0x40 size=0x50
SH 2 .rela.text type=4 off=0x740 size=0x60
SH 3 .data type=1 off=0x90 size=0x4
SH 4 .bss type=8 off=0x94 size=0x4
SH 5 .rodata type=1 off=0x94 size=0x12
SH 6 .debug_info type=1 off=0xa6 size=0x103
SH 7 .rela.debug_info type=4 off=0x7a0 size=0x228
SH 8 .debug_abbrev type=1 off=0x1a9 size=0xb7
SH 9 .debug_aranges type=1 off=0x260 size=0x30
SH 10 .rela.debug_aranges type=4 off=0x9c8 size=0x30
SH 11 .debug_line type=1 off=0x290 size=0x6d
SH 12 .rela.debug_line type=4 off=0x9f8 size=0x90
SH 13 .debug_str type=1 off=0x2fd size=0x13c
SH 14 .debug_line_str type=1 off=0x439 size=0xdb
SH 15 .comment type=1 off=0x514 size=0x2e
SH 16 .note.GNU-stack type=1 off=0x542 size=0x0
SH 17 .note.gnu.property type=7 off=0x548 size=0x20
SH 18 .eh_frame type=1 off=0x568 size=0x58
SH 19 .rela.eh_frame type=4 off=0xa88 size=0x30
SH 20 .symtab type=2 off=0x5c0 size=0x150
SH 21 .strtab type=3 off=0x710 size=0x2e
SH 22 .shstrtab type=3 off=0xab8 size=0xd3
```

先頭のtype=1はET_RELであり、「ロードするセグメントのtype=1」とは異なる。PH行がなく、入口も0なので、これをプロセスの実行ファイルとして直接起動することはできない。リンク時に、各セクションの位置と未解決の参照を処理するための入力である。

`.text`は0x40から0x50=80バイト、`.data`は0x90から4バイト、`.bss`は4バイトの要求、`.rodata`は0x94から0x12=18バイトである。`.bss`と`.rodata`のoffが同じなのは、BSSがファイルのバイトを消費しないからである。リンク後のhelloのBSSが12バイトなのは、自分のオブジェクト以外の起動用コード等もリンクした結果であり、hello.oの4バイトと同じ大きさになる必要はない。

### readelfでセクションの属性と参照関係を読む

```text
$ readelf -SW build/hello.o
There are 23 section headers, starting at offset 0xb90:

Section Headers:
  [Nr] Name              Type            Address          Off    Size   ES Flg Lk Inf Al
  [ 0]                   NULL            0000000000000000 000000 000000 00      0   0  0
  [ 1] .text             PROGBITS        0000000000000000 000040 000050 00  AX  0   0  1
  [ 2] .rela.text        RELA            0000000000000000 000740 000060 18   I 20   1  8
  [ 3] .data             PROGBITS        0000000000000000 000090 000004 00  WA  0   0  4
  [ 4] .bss              NOBITS          0000000000000000 000094 000004 00  WA  0   0  4
  [ 5] .rodata           PROGBITS        0000000000000000 000094 000012 00   A  0   0  1
  [ 6] .debug_info       PROGBITS        0000000000000000 0000a6 000103 00      0   0  1
  [ 7] .rela.debug_info  RELA            0000000000000000 0007a0 000228 18   I 20   6  8
  [ 8] .debug_abbrev     PROGBITS        0000000000000000 0001a9 0000b7 00      0   0  1
  [ 9] .debug_aranges   PROGBITS        0000000000000000 000260 000030 00      0   0  1
  [10] .rela.debug_aranges RELA          0000000000000000 0009c8 000030 18   I 20   9  8
  [11] .debug_line      PROGBITS        0000000000000000 000290 00006d 00      0   0  1
  [12] .rela.debug_line RELA            0000000000000000 0009f8 000090 18   I 20  11  8
  [13] .debug_str       PROGBITS        0000000000000000 0002fd 00013c 01  MS  0   0  1
  [14] .debug_line_str  PROGBITS        0000000000000000 000439 0000db 01  MS  0   0  1
  [15] .comment         PROGBITS        0000000000000000 000514 00002e 01  MS  0   0  1
  [16] .note.GNU-stack  PROGBITS        0000000000000000 000542 000000 00      0   0  1
  [17] .note.gnu.property NOTE          0000000000000000 000548 000020 00   A  0   0  8
  [18] .eh_frame        PROGBITS        0000000000000000 000568 000058 00   A  0   0  8
  [19] .rela.eh_frame   RELA            0000000000000000 000a88 000030 18   I 20  18  8
  [20] .symtab          SYMTAB          0000000000000000 0005c0 000150 18     21  10  8
  [21] .strtab          STRTAB          0000000000000000 000710 00002e 00      0   0  1
  [22] .shstrtab        STRTAB          0000000000000000 000ab8 0000d3 00      0   0  1
Key to Flags:
  W (write), A (alloc), X (execute), M (merge), S (strings), I (info),
  L (link order), O (extra OS processing required), G (group), T (TLS),
  C (compressed), x (unknown), o (OS specific), E (exclude),
  D (mbind), l (large), p (processor specific)
```

`-S`はセクションヘッダの表示、`-W`は長い行を折り返さない指定である。23項目はSH 0〜22に対応する。主なSHのtypeは、0=NULL、1=PROGBITS、2=SYMTAB、3=STRTAB、4=RELA、7=NOTE、8=NOBITS、11=DYNSYMである。

| 列 | 読み方 |
| :--- | :--- |
| Nr / Name | セクション番号と名前 |
| Type | 格納する内容の種類。PROGBITSはファイルに実体のバイト列を持つ |
| Address | セクションの仮想アドレス。このET_RELでは最終配置前なので0 |
| Off / Size | ファイル内位置とサイズ。表示は16進数 |
| ES | 表の場合の1項目の大きさ。18は16進数0x18=24バイト |
| Flg | Aは実行時メモリへ配置する対象、Wは書込み、Xは実行。PHの数値flagsとは別のビット定義 |
| Lk / Inf | 他の表や対象セクションの番号等。意味はTypeによって変わる |
| Al | セクションに要求するアラインメント |

`.text`のAXは配置対象かつ実行可能、`.data`と`.bss`のWAは配置対象かつ書込み可能。`.rodata`はAのみで、`.debug_*`や`.comment`にはAがない。Aがないからファイルに存在しないのではなく、通常の実行用マッピングへ入れる必要がないという意味である。

`.rela.text`を一行だけ詳しく読む。

```text
Size=0x60、ES=0x18  → 96 / 24 = 4項目の再配置要求
Lk=20              → SH 20の.symtabで参照シンボルを調べる
Inf=1              → 修正対象はSH 1の.text
```

`.symtab`は`Size=0x150, ES=0x18`なので14項目。`Lk=21`はシンボル名を探す文字列表`.strtab`、`Inf=10`は最初の非ローカルシンボルの番号を表す。同じInf列でも、RELAのときと意味が異なる。再配置の具体的なシンボル名・式はこの一覧には出ないので、`readelf -rW build/hello.o`と`readelf -sW build/hello.o`で次章につなぐ。

### 三つのバイナリを整理する

| 対象 | 種別・入口 | 今回読むべき表 |
| :--- | :--- | :--- |
| gnu-tiny | ET_EXEC、0x401000、INTERPなし | LOADと.textを対応させ、入口の命令を確認する |
| hello | ET_DYN、0x1060、INTERPあり | LOADの配置差・BSS・動的リンク用情報を確認する |
| hello.o | ET_REL、入口0、PHなし | セクション・シンボル・再配置をリンク前の入力として読む |

## 確認問題

1. helloの`od`から、入口0x1060を示す8バイトを選ぶ。
2. gnu-tinyのanswer（0x40100E）に対応するファイル位置を求める。答えは0x100E。
3. helloの`.data`先頭がファイル位置0x3000なのに、ELF仮想アドレスは0x4000になる理由を説明する。
4. hello.oの`.bss`と`.rodata`が同じoffでも衝突しない理由を説明する。
5. `.rela.text`のLkとInfから、参照する表と修正するセクションを名前で答える。

## まずヘッダを読むツールを作る

`impl/elf64.py`はPython標準ライブラリの `struct` だけを使う。`<` はlittle endian、`H/I/Q`はそれぞれ2/4/8バイト。

```python
EH = struct.Struct('<16sHHIQQQIHHHHHH')  # ELF64 header: 64 bytes
PH = struct.Struct('<IIQQQQQQ')         # program header: 56 bytes
SH = struct.Struct('<IIQQQQIIQQ')       # section header: 64 bytes
```

```bash
python3 elf64.py build/hello
python3 elf64.py build/hello.o
readelf -SW build/hello.o
```

制作順は「マジックとクラスの確認」→「ELFヘッダ」→「表の範囲検査」→「プログラムヘッダ」→「セクション名」。ファイル由来の件数・位置・長さを信用せず、`size <= file_size - offset`を確認する。配布版は拡張番号方式を未対応として停止する。全てのELFを受け入れる汎用ライブラリではない。

次：[[22_Library/情報・コンピュータ/TinyELF/04_シンボルと再配置|04_シンボルと再配置]]。
