---
title: "TinyELF：PT_INTERPと実行開始"
type: chapter
topic: 情報・コンピュータ
source:
  - "https://man7.org/linux/man-pages/man5/elf.5.html"
  - "https://man7.org/linux/man-pages/man2/execve.2.html"
  - "https://codebrowser.dev/linux/linux/fs/binfmt_elf.c.html"
  - "https://sourceware.org/binutils/docs/ld/Options.html"
  - "https://codebrowser.dev/glibc/glibc/elf/dl-reloc-static-pie.c.html"
created: 2026-10-28
updated: 2026-10-28
tags: [ELF, Linux, x86-64, リンカ, ローダ, 教材]
---

# PT_INTERPと実行開始

第1章の静的リンク例と対比し、動的リンクで実行を始める仕組みを詳しく見る。対象はLinux x86-64の通常のELF実行ファイルである。

コマンドは `TinyELF/impl/` で実行する。macOSでは `make shell` でLinuxシェルに入る。詳細は[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]を参照。

ここで `hello` を動的リンクの例として扱う場合は、0章の `hello.c` から次のように別名で作る。第1章の静的版とは別のファイルである。

```bash
gcc -O0 -g -fPIE -pie hello.c -o hello-dynamic
readelf -lW hello-dynamic  # 通常はINTERPがある
readelf -dW hello-dynamic  # 通常はlibcなどのNEEDEDがある
```

以下の一般的な説明では、この動的リンク版を `hello` と呼ぶ。ツールチェーンによって出力を確認する。

## プログラムインタープリターとは

ここでいう**プログラムインタープリター**は、実行したいELFプログラムを起動するために、カーネルが先に実行する別のプログラムである。通常のLinuxの動的リンクELFでは、その役割を**動的リンカ**が担う。動的リンカも機械語で書かれたELFファイルであり、`hello` が必要とする共有ライブラリのロードや、残された参照の解決を準備する。その後、`hello` の入口へ制御を渡す。

「インタープリター」という名前だが、この動的リンカが `hello.c` を一行ずつ読み解いて実行するわけではない。準備後は、CPUが `hello` に含まれる機械語を実行する。シェルスクリプトの先頭にある `#!/bin/sh` もインタープリターを指定する仕組みだが、ELFの `PT_INTERP` とは異なる形式の仕組みである。

```text
./hello を実行
  → カーネルが hello の指定を読む
  → カーネルが動的リンカを配置し、その入口へ制御を渡す
  → 動的リンカが共有ライブラリなどを準備する
  → hello の入口 → 起動コード → main
```

## パスは何を指すか

例えば `/lib64/ld-linux-x86-64.so.2` は、**動的リンカのELFファイルをファイルシステム上で探すためのパス**である。先頭の `/` はルートディレクトリを表し、`lib64` はその下のディレクトリ、`ld-linux-x86-64.so.2` はファイル名である。このファイル名がシンボリックリンクなら、そのリンク先のファイルが開かれる。実際のパスやファイル名は環境とABIによって異なる。

これはメモリ上のアドレスでも、`hello` 自身のパスでも、`libc.so.6` のパスでもない。カーネルは実行時のプロセスから見えるファイルシステムでそのパスを開く。例えばコンテナ内で実行するなら、そのコンテナから見える場所に必要なインタープリターがなければならない。`hello` が存在していても、このファイルが見つからなければ起動は失敗する。

## PT_INTERPとは

`PT_INTERP` はELFの**プログラムヘッダの種類**で、上記のパス文字列が `hello` ファイル内のどこにあり、何バイトあるかを示す。文字列の末尾には終端を表すNUL文字（値 `0` のバイト）がある。`INTERP` は `readelf` の表示名で、`PT_INTERP` と同じ種類を示す。`.interp` は通常この文字列を収めるセクション名だが、カーネルが起動に使うのはプログラムヘッダである。

```text
helloファイル内
  プログラムヘッダのPT_INTERP項目 ── ファイル内の位置とサイズ ──┐
                                                            ↓
  パス文字列    /lib64/ld-linux-x86-64.so.2\0
                                                            │
                 カーネルがパスを読み、別のELFファイルを開く ──┘
```

図の `\0` は終端のNULバイトを表す記法で、パスの文字列の一部ではない。インタープリター本体が `hello` の中に格納されることを意味しない。

静的リンカは実行ファイルのリンク時にこの情報を組み込む。GNU ldの `--dynamic-linker` で指定できるが、通常はツールチェーンの既定値を使う。パスは環境やABIで異なるため、下の表示例を固定値とみなさない。

```bash
readelf -lW ./hello-dynamic  # INTERP行と Requesting program interpreter の表示
readelf -dW ./hello-dynamic  # NEEDEDなどの動的情報
readelf -hW ./hello-dynamic  # ELF種別と入口
```

例えば `[Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]` と表示されれば、カーネルはそのパスをインタープリターとして扱う。`PT_INTERP` 自体はリンカ本体でも `libc.so.6` の名前でもない。`DT_NEEDED` は動的リンカが探す共有ライブラリの依存情報で、別の役割を持つ。

## 実例：go_cgoのINTERPを読む

次は `readelf -lW go_cgo` の出力から、関係する行を抜き出したものである。これは特定のバイナリの観察結果であり、他のGoバイナリにも同じ値が入るとは限らない。`go_cgo` は配布していないため、手元にない場合はこの出力例を読むか、前節で作った `hello-dynamic` を使って同じ項目を観察する。

```text
Elf file type is EXEC (Executable file)
Entry point 0x402350

Type    Offset   VirtAddr           FileSiz  MemSiz   Flg Align
INTERP  0x000410 0x0000000000400410 0x00001c 0x00001c R   0x1
    [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
LOAD    0x000000 0x0000000000400000 0x001200 0x001200 R   0x1000
LOAD    0x002000 0x0000000000402000 0x08002d 0x08002d R E 0x1000
```

この例でカーネルに指定されているインタープリターは、**`/lib64/ld-linux-x86-64.so.2` というパスにあるファイル**である。通常のglibc環境では、このファイルが動的リンカである。パスがシンボリックリンクの場合は、実体はそのリンク先にある。実際の環境で何を指すかは `ls -l /lib64/ld-linux-x86-64.so.2` や `readlink -f /lib64/ld-linux-x86-64.so.2` で確認できる。

各値をたどると次のようになる。

1. `INTERP` の `Offset 0x410` は、**go_cgoファイルの先頭から** `0x410` バイト目にパス文字列があるという意味である。
2. `FileSiz 0x1c` は文字列を含む領域が16進数で `0x1c`、つまり28バイトあるという意味である。この例ではパスの27バイトと末尾のNUL 1バイトからなる。`MemSiz 0x1c` も表示されているが、カーネルはまずファイル内の位置とサイズを使ってパスを読む。
3. `VirtAddr 0x400410` は、この領域に対応する**go_cgo側の仮想アドレス**である。最初の `LOAD` がファイル先頭を `0x400000` に対応付けるので、`0x400000 + 0x410 = 0x400410` になる。この値は動的リンカの配置先ではない。
4. `Entry point 0x402350` は **go_cgo自身の入口**である。`EXEC` は `ET_EXEC` を意味し、この例の主実行ファイルは通常リンク時に指定された位置に配置される。ただし `INTERP` があるため、通常の起動でCPUが最初に実行するのは `0x402350` ではなく、カーネルが別途配置した動的リンカの入口である。動的リンカの準備後に `0x402350` へ進む。

この `readelf -lW` の出力だけでは、動的リンカ自身の `PT_LOAD` の値、実際の配置先、`DT_NEEDED` の具体的なライブラリ名は分からない。対象のLinux環境では次を別々に確認できる。

```bash
readelf -lW /lib64/ld-linux-x86-64.so.2  # 動的リンカ自身のLOADと入口
readelf -dW ./hello-dynamic             # 手元の動的版のNEEDEDなど
```

`readelf -lW` のアドレスはELFに記録された値であり、実行中の動的リンカの実アドレスは配置差を加えて考える。

## go_cgoが必要とするライブラリを読む

同じ `go_cgo` に対する `readelf -dW ./go_cgo` の出力では、動的セクションの冒頭に次がある。

```text
Dynamic section at offset 0x12edf0 contains 25 entries:
  Tag       Type       Name/Value
  ...       (NEEDED)   Shared library: [libfoo.so]
  ...       (NEEDED)   Shared library: [libc.so.6]
  ...       (STRTAB)   0x400988
  ...       (SYMTAB)   0x400460
  ...       (PLTGOT)   0x52ffe8
  ...       (JMPREL)   0x400d80
  ...       (RELA)     0x400d38
```

この二つの `NEEDED` は、**go_cgoが直接必要とする共有ライブラリの名前**である。`libfoo.so` の機能や提供元は、この出力だけでは分からない。両ライブラリ自身がさらに依存先を持つ場合もあるので、プロセスに読み込まれるライブラリがこの二つだけとは限らない。

三つのファイルの役割を区別する。

| 記録 | 値 | 読む主体と役割 |
| :--- | :--- | :--- |
| `PT_INTERP` | `/lib64/ld-linux-x86-64.so.2` | カーネルが指定されたファイルを開き、動的リンカとして先に実行する |
| `DT_NEEDED` | `libfoo.so` | 動的リンカが必要な共有ライブラリとして探し、配置する |
| `DT_NEEDED` | `libc.so.6` | 動的リンカが必要な共有ライブラリとして探し、配置する |

`NEEDED` の名前には `/` がないため、この二つは絶対パスではない。glibcの動的リンカは、設定に応じて `RPATH`・`RUNPATH`、`LD_LIBRARY_PATH`、キャッシュ、既定ディレクトリなどを使って探す。`RUNPATH` 等の有無やセキュア実行モードで順序・適用条件は変わる。この出力には `RPATH` / `RUNPATH` が表示されていないが、環境変数や他のライブラリの依存情報までは分からない。特に `libfoo.so` が見つからなければ、動的リンカがエラーを出し、通常はgo_cgoの入口へ進めない。検索規則は [`ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html) を参照。

### DYNAMICとセクションの対応

`readelf -lW` の出力には次の行もある。

```text
Type     Offset    VirtAddr           FileSiz  MemSiz   Flg
LOAD     0x12ede0  0x000000000052fde0 0x0081a2 0x03dac8 RW
DYNAMIC  0x12edf0  0x000000000052fdf0 0x0001e0 0x0001e0 RW

Section to Segment mapping:
  01  .interp
  02  ... .interp ... .dynsym .dynstr ... .rela.dyn .rela.plt
  05  ... .dynamic .got .got.plt .data ... .bss ...
  06  .dynamic
```

`DYNAMIC` は動的リンク用情報の位置を示すプログラムヘッダであり、その中身が `readelf -dW` の `NEEDED` 等である。`DYNAMIC` のファイル内位置 `0x12edf0` は、直前の `LOAD` の開始 `0x12ede0` より `0x10` 後ろにある。対応する仮想アドレスも `0x52fde0 + 0x10 = 0x52fdf0` となる。動的リンカは配置済みの動的情報を使って、依存ライブラリや参照の準備を進める。

`Section to Segment mapping` の番号は上から数えたプログラムヘッダの番号である。この例では `.interp` が `INTERP` と最初の `LOAD` の両方に、`.dynamic` が書込み可能な `LOAD` と `DYNAMIC` の両方に対応する。同じバイト範囲を、起動時の用途に応じて複数のプログラムヘッダが指せるという意味で、ファイルが二重に格納されるという意味ではない。セクションはリンカなどが内容を整理する単位、セグメントは実行時に使う単位である。

`STRTAB`・`SYMTAB` はそれぞれ動的リンク用の文字列表・シンボル表、`RELA`・`JMPREL` は再配置情報、`PLTGOT` は動的な関数呼出しなどに使う表に関係する。値はgo_cgo内の場所や大きさなどを示し、`libfoo.so` の実行時アドレスそのものではない。各再配置が何を指すかは `readelf -rW ./go_cgo`、動的シンボルは `readelf --dyn-syms -W ./go_cgo` で別途確認する。

```text
go_cgoをexecve
  カーネル: go_cgoを配置 → INTERPの動的リンカを配置・起動
  動的リンカ: DYNAMICを読む → libfoo.soとlibc.so.6等を探して配置
               → 必要な参照を処理 → go_cgoの入口0x402350
```

この流れは提示出力から読める依存関係を使った説明である。実ファイルが見つかるか、実際の配置先や各シンボルがどこへ解決されるかは、実行環境を確認しないと分からない。関数参照の一部は初回呼出しまで解決が遅れることもある。

## 動的リンカはOSのどこにあるか

OSを**Linuxカーネルだけ**の意味で使うなら、この動的リンカはカーネルの一部ではない。ユーザー空間で動く別のELFプログラムである。一方、Linuxディストリビューションのように、カーネルと基本ライブラリなどを含むシステム全体をOSと呼ぶなら、そのOSに含まれる基本ソフトウェアの一つといえる。

`ld-linux-x86-64.so.2` は通常glibc（GNU C Library）が提供する動的リンカである。Linuxカーネルそのものがファイルを提供するわけではなく、glibcとは別のCライブラリを使う環境では異なる動的リンカが使われる。提供元と実体は環境で確認する。

## カーネルが動的リンカを配置する

動的リンカも、ディスク上にある**実行可能な機械語を含むELFファイル**である。例えばLinux x86-64の一般的な環境では `ld-linux-x86-64.so.2` という名前を持つが、実際のパスは `readelf -lW hello` のインタープリター表示で確認する。

カーネルは `hello` の `PT_INTERP` に記録されたパスのファイルを開き、動的リンカ自身のELFヘッダとプログラムヘッダを読む。その `PT_LOAD` の指示に従い、**helloと同じ子プロセスの仮想アドレス空間に、動的リンカのコードやデータを別の領域としてマッピングする**。セグメントごとの読取り・書込み・実行権限やゼロ初期化領域も準備する。これが「動的リンカの配置」である。動的リンカ用の別プロセスを作る操作ではなく、`hello`のファイルへ動的リンカのバイナリを連結する操作でもない。

`hello`と動的リンカはそれぞれ別のELFなので、配置差（load bias）も別々に決まる。動的リンカをロードした後、カーネルは「動的リンカ自身の `e_entry` ＋ その配置差」を実行開始アドレスとして、ユーザー空間へ制御を渡す。`hello`自身の入口は、その後で動的リンカが引き継ぐために保持する。

### 動的リンカ自身は誰がロードするのか

拡張子が `.so` でも、動的リンカ自身はELFヘッダと `PT_LOAD` を持つELFファイルである。通常の `execve` では、**LinuxカーネルのELFローダが最初の動的リンカを直接配置する**。別の動的リンカを先に起動して配置するわけではない。流れを `go_cgo` の例で追う。

1. カーネルが `go_cgo` の `PT_LOAD` に従って主実行ファイルを配置し、`PT_INTERP` から `/lib64/ld-linux-x86-64.so.2` を読み取る。
2. カーネルがそのパスを開き、ファイルが対象アーキテクチャで扱えるELFか検査し、動的リンカ自身のプログラムヘッダを読む。
3. 動的リンカの各 `PT_LOAD` について、カーネルが同じプロセスの仮想アドレス空間へファイル範囲を対応付け、権限とゼロ初期化領域を用意する。配置差を選び、動的リンカの `e_entry` から実行を始める。ファイル全体の物理メモリへの即時コピーは必要ない。
4. 実行を始めた動的リンカは、必要に応じてまず自分自身の再配置などの初期処理を行い、その後に `go_cgo` が必要とする共有ライブラリを探して準備する。glibcの [`_dl_start`](https://codebrowser.dev/glibc/glibc/elf/rtld.c.html) には、自身のロード位置を求め再配置する処理がある。
5. 準備後、動的リンカが `go_cgo` の入口 `0x402350` へ制御を渡す。

「カーネルによるセグメントの配置」と「動的リンカ自身が行う初期再配置」は別の処理である。自分の再配置前にも実行できるよう、動的リンカの初期コードは通常の共有ライブラリ関数を自由に呼べる前提では作られていない。詳細はアーキテクチャや動的リンカの実装によって異なる。

```text
子プロセスの仮想アドレス空間（同じPID）
  helloのコード・データ           カーネルがhelloのPT_LOADから配置
  動的リンカのコード・データ      カーネルが動的リンカのPT_LOADから配置
         ^
         +-- カーネルから最初に実行を開始する場所
  初期スタック                   引数・環境変数・起動に必要な情報
```

図は領域の関係を示し、アドレス順や距離は表していない。この時点では、カーネルは通常、`hello`が必要とするC標準ライブラリ等まではロードしない。配置済みの動的リンカが次にそれらを探してロードする。実装上の入口はLinuxカーネルの [`load_elf_interp`](https://codebrowser.dev/linux/linux/fs/binfmt_elf.c.html) である。

## 共有ライブラリを配置して参照を解決する

例えばC標準ライブラリの `libc.so.6` も、機械語やデータを含むELFファイルである。マッピングとは、**そのファイルのどの範囲を、このプロセスのどの仮想アドレスで読んだり実行したりできるようにするか、対応付けを作ること**である。動的リンカは `mmap()`（memory map、メモリへの対応付け）等のシステムコールを使ってカーネルへ依頼し、カーネルがメモリ管理の設定を行う。

動的リンカの処理を分けると、次の順になる。

1. **必要なファイルを探す**：`hello`の依存ライブラリ名を記録した `DT_NEEDED` などを読み、ライブラリ検索パス等の規則に従って実際のファイルを開く。そのライブラリがさらに必要とするライブラリも調べる。動的リンカがディスク全体から `printf` を含むファイルを探すわけではない。
2. **セグメントを対応付ける**：共有ライブラリ自身の `PT_LOAD` を読み、ファイル内の位置・配置先・サイズ・権限に従って、同じ子プロセス内にコードやデータの領域を用意する。命令を含む領域には実行権限、変更するデータには書込み権限を与え、ファイルに初期値のない領域はゼロで用意する。ライブラリ全体を一律に書込み・実行可能にするわけではない。
3. **参照先を確定して修正する**：マッピングでロード位置が分かった後、シンボル表を使って `printf` などの実行時アドレスを調べ、必要な再配置を書き込む。つまり、メモリへ配置することと、名前をアドレスへ結び付けることは別の仕事である。一部の関数参照は、後述の遅延束縛で初回呼出し時に解決する場合もある。

```text
ディスク上のlibc.so.6              helloを動かす子の仮想アドレス空間
  命令を含むファイル範囲 ---------> libcの命令領域（printf等を実行できる）
  初期値のあるデータ範囲 ---------> libcのデータ領域
  ファイルに初期値のない領域 -----> ゼロで用意する領域

同じ子プロセス内に共存するもの：
  helloのコード・データ / 動的リンカ / libc等の共有ライブラリ / スタック
```

例えば、ファイル内の `0x2000` から始まる範囲を、仮想アドレス `0x7f0000003000` から読めるように対応付けたとする。この範囲内では、ファイル内の `0x2010` にあるバイトが、プロセスからは `0x7f0000003010` で見える。これは説明用の仮の数値である。ファイルの位置と仮想アドレスの関係は[[22_Library/情報・コンピュータ/TinyELF/03_ELF形式を読む#PT_LOADの計算|第3章「PT_LOADの計算」]]で詳しく扱う。

マッピングを作った時点で、ファイル全体を物理メモリへコピーし終える必要はない。必要なページがまだメモリにない場合、アクセスを契機にカーネルが読み込むことがある。通常、読取り専用のコードの物理ページは複数プロセスで共有できる。一方、書込み用データは通常プロセスごとの私有マッピングなので、再配置や変数の更新が他のプロセスやディスク上の `.so` を書き換えるわけではない。

動的リンクの場合、カーネルが `hello` と動的リンカを配置し、続いて**動作を開始した動的リンカが、カーネルへ依頼して共有ライブラリの配置を追加する**。共有ライブラリごとに別のプロセスを作る処理ではない。glibcの実装例は [`_dl_map_segments`](https://codebrowser.dev/glibc/glibc/elf/dl-map-segments.h.html)、マッピングの仕様は [`mmap(2)`](https://man7.org/linux/man-pages/man2/mmap.2.html)を参照。

動的リンカは起動に必要な準備後、主実行ファイルの入口へ制御を渡す。初期スタックの補助ベクトルには、主実行ファイルの入口を示す `AT_ENTRY` などがある。実際のアドレスはPIEなら配置差を含む。一部の関数参照は遅延束縛により最初の呼出し時に解決される。詳細は[[22_Library/情報・コンピュータ/TinyELF/05_Linuxローダと動的リンク|第5章]]を参照。

## PT_INTERPがない静的実行ファイル

第1章の手順5は静的リンクされた `hello` の例である。libcなど必要なライブラリを静的リンクし、`PT_INTERP`を持たないLinux ELFでは、第1章の手順4でカーネルが主実行ファイルの `PT_LOAD` を配置し、初期スタックなどを準備した後、**実行ファイル自身の入口**へ制御を渡す。外部の動的リンカを起動する処理は通らない。静的リンクされたGo実行ファイルも、`PT_INTERP`がなければ同様である。

ただし、**カーネルがすべての名前やアドレスを解決するわけではない**。静的リンカがビルド時に必要なライブラリのコードを取り込み、解決できるシンボル参照や再配置を処理する。カーネルはELFのセグメントを配置するが、通常 `printf` などの名前を検索して参照を書き換えない。

固定位置の静的実行ファイルでも、実行時に処理する参照が残る場合がある。さらに静的PIEでは、配置位置に応じて、実行ファイルに含まれる起動コードが自分自身の再配置を行う場合がある。例えばglibcの静的PIEは [`_dl_relocate_static_pie`](https://codebrowser.dev/glibc/glibc/elf/dl-reloc-static-pie.c.html) で処理する。これは外部の動的リンカをカーネルが `PT_INTERP` 経由で起動することとは別である。

Goでは `CGO_ENABLED=0` だけを根拠に、あらゆるビルド設定の結果が静的と決めず、生成されたELFを確認する。`readelf -lW ./hello` に `INTERP` がなければ、通常の `execve` では外部インタープリターを起動しない。`readelf -dW ./hello` の `NEEDED` は起動時の共有ライブラリ依存の確認に役立つが、実行中に別途ライブラリを読み込む可能性までは否定しない。`ET_DYN` だけでも動的リンクとは判定できない。

`PT_INTERP` がないことは、カーネルが外部インタープリターに制御を渡さないことを示す。これだけで、その実行ファイルが実行に必要な初期化をすべて正しく備えていることまでは保証しない。例えば動的再配置が残るELFから `PT_INTERP` だけを取り除いても、自分で再配置を処理する起動コードがなければ正常に動くとは限らない。

## 観察と失敗時の切り分け

第1章の `hello.c` を使い、Linux環境で次を比較する。静的版には対応する静的Cライブラリが必要で、環境によってはビルドできない。

```bash
gcc -O0 -fPIE -pie hello.c -o hello-dynamic
gcc -O0 -static -no-pie hello.c -o hello-static
readelf -lW hello-dynamic
readelf -dW hello-dynamic
readelf -lW hello-static
readelf -dW hello-static
```

動的版では通常 `INTERP` と libcなどの `NEEDED` が見える。静的版では通常 `INTERP` がなく、`readelf -dW` は動的セクションがない旨を表示する。ツールチェーンやリンク対象で結果は変わるので、実際の出力を読む。Goでも `CGO_ENABLED=0 go build -o hello-go .` とした成果物に同じ `readelf` コマンドを使える。カレントディレクトリにビルド可能なGoプログラムが必要である。

### 動的版の出力を読む

次は `hello-dynamic` の一つのビルドの出力例である。第5章の `build/hello` とは別に作ったファイルなので、セクションやヘッダの数・位置は同じとは限らない。

```text
$ readelf -hW ./hello-dynamic
Class:                             ELF64
Data:                              2's complement, little endian
Type:                              DYN (Position-Independent Executable file)
Machine:                           Advanced Micro Devices X86-64
Entry point address:               0x1060
Start of program headers:          64 (bytes into file)
Start of section headers:          15160 (bytes into file)
Size of this header:               64 (bytes)
Size of program headers:           56 (bytes)
Number of program headers:         14
Size of section headers:           64 (bytes)
Number of section headers:         37
Section header string table index: 36
```

これはELF64・リトルエンディアン・x86-64のPIE実行ファイルである。プログラムヘッダはファイル内オフセット64から56バイトずつ14件あり、セクションヘッダは15160バイト目から37件ある。`DYN` だけでは共有ライブラリと区別できないが、この例は `-pie` で作った主実行ファイルである。`0x1060` はそのELFに記された入口で、実行時には主実行ファイルのload biasを加える。

`readelf -lW hello-dynamic` の出力から、起動に関係する部分を抜き出す。

```text
Elf file type is DYN (Position-Independent Executable file)
Entry point 0x1060
There are 14 program headers, starting at offset 64

Type       Offset   VirtAddr           FileSiz  MemSiz   Flg Align
PHDR       0x000040 0x0000000000000040 0x000310 0x000310 R   0x8
INTERP     0x000374 0x0000000000000374 0x00001c 0x00001c R   0x1
    [Requesting program interpreter: /lib64/ld-linux-x86-64.so.2]
LOAD       0x000000 0x0000000000000000 0x000608 0x000608 R   0x1000
LOAD       0x001000 0x0000000000001000 0x0001ad 0x0001ad R E 0x1000
LOAD       0x002000 0x0000000000002000 0x000178 0x000178 R   0x1000
LOAD       0x002db8 0x0000000000003db8 0x00025c 0x000268 RW  0x1000
DYNAMIC    0x002dc8 0x0000000000003dc8 0x0001f0 0x0001f0 RW  0x8
GNU_STACK  0x000000 0x0000000000000000 0x000000 0x000000 RW  0x10
GNU_RELRO  0x002db8 0x0000000000003db8 0x000248 0x000248 R   0x1
```

`PHDR` のサイズ `0x310` は `56 × 14 = 784` バイトに一致する。`INTERP` のパスはファイル内の `0x374` から `0x1c` バイトで、パス27バイトと終端NUL 1バイトを含む。対応するELF仮想アドレスも `0x374` だが、これは動的リンカ自身の配置先ではない。最初の `LOAD` のファイル範囲内に `.interp` があり、同じ出力の対応表では `.interp` が `INTERP` とその `LOAD` の両方に現れる。

入口 `0x1060` は実行可能な2番目の `LOAD` の範囲内にある。ただし `INTERP` があるため、通常はカーネルが動的リンカを先に起動し、その準備後に主実行ファイルの入口へ進む。最後の `LOAD` では `MemSiz - FileSiz = 0xc` バイトをゼロで用意する。`DYNAMIC` はそのLOADのファイル位置 `0x2db8` から `0x10` 後、仮想アドレスも `0x3db8 + 0x10 = 0x3dc8` にある。`GNU_STACK` は非実行スタックを要求し、`GNU_RELRO` は再配置後に保護する領域を示す。

`readelf -dW hello-dynamic` の出力例では、動的情報の先頭位置が上の `DYNAMIC` と一致する。

```text
Dynamic section at offset 0x2dc8 contains 27 entries:
  (NEEDED)       Shared library: [libc.so.6]
  (INIT)         0x1000          (FINI)        0x11a0
  (INIT_ARRAY)   0x3db8          (INIT_ARRAYSZ) 8 (bytes)
  (FINI_ARRAY)   0x3dc0          (FINI_ARRAYSZ) 8 (bytes)
  (GNU_HASH)     0x390           (STRTAB)      0x460
  (SYMTAB)       0x3b8           (STRSZ)       143 (bytes)
  (SYMENT)       24 (bytes)      (PLTGOT)      0x3fb8
  (PLTRELSZ)     24 (bytes)      (PLTREL)      RELA
  (JMPREL)       0x5f0           (RELA)        0x530
  (RELASZ)       192 (bytes)     (RELAENT)     24 (bytes)
  (FLAGS)        BIND_NOW        (FLAGS_1)     Flags: NOW PIE
  (VERNEED)      0x500           (VERNEEDNUM)  1
  (VERSYM)       0x4f0           (RELACOUNT)   3
  (NULL)         0x0
```

これは27項目からの抜粋である。`NEEDED` の `libc.so.6` は動的リンカが探す直接の依存先、`INTERP` のパスはカーネルが開く動的リンカ自身であり、役割が異なる。実際にどのファイルが見つかるかはこの名前だけでは分からない。`SYMTAB` / `STRTAB`、`RELA` / `JMPREL`、`PLTGOT` は動的シンボルと再配置に関する情報を指す。`RELASZ=192` と `RELAENT=24` から通常のRELAは8件、PLT用の `PLTRELSZ=24` と `PLTREL=RELA` からPLT用は1件と分かる。`readelf -rW hello-dynamic` で内容を確認できる。

`INIT` / `FINI` と配列は初期化・終了処理、`VERNEED` / `VERSYM` はシンボルバージョンに関係する。`BIND_NOW` と `NOW` はこの例で即時束縛が要求されていることを示す。遅延束縛の一般的な説明を、この出力の実際の挙動として読み替えない。

### 静的版の出力と比較する

同じ環境で作った `hello-static` の `readelf -lW` は、次のように表示された。

```text
Elf file type is EXEC (Executable file)
Entry point 0x401720
There are 11 program headers, starting at offset 64

Type       Offset   VirtAddr           FileSiz  MemSiz   Flg Align
LOAD       0x000000 0x0000000000400000 0x0004e0 0x0004e0 R   0x1000
LOAD       0x001000 0x0000000000401000 0x084c8d 0x084c8d R E 0x1000
LOAD       0x086000 0x0000000000486000 0x025de0 0x025de0 R   0x1000
LOAD       0x0ac128 0x00000000004ac128 0x005910 0x00b120 RW  0x1000
TLS        0x0ac128 0x00000000004ac128 0x000038 0x000050 R   0x8
GNU_STACK  0x000000 0x0000000000000000 0x000000 0x000000 RW  0x10
GNU_RELRO  0x0ac128 0x00000000004ac128 0x003ed8 0x003ed8 R   0x1

$ readelf -dW hello-static
There is no dynamic section in this file.
```

これは11件から `LOAD` と主なヘッダを抜粋したものだが、元の全出力にも `INTERP` と `DYNAMIC` はない。`EXEC` の入口 `0x401720` は実行可能な `LOAD` の範囲内であり、カーネルは外部インタープリターを介さず、この主実行ファイルの入口へ進む。ここでも入口は `main` 自体とは限らず、Cランタイムの起動コードを経由する。

書込み可能な `LOAD` は `MemSiz=0xb120` が `FileSiz=0x5910` より大きく、差の `0x5810` バイトにはファイル由来の初期値がない。`TLS` はスレッドごとのデータに関する初期イメージを示し、対応表では `.tdata` と `.tbss` が含まれる。TLSの `FileSiz=0x38` と `MemSiz=0x50` はTLS用の値であり、単純に上のLOADの差に足すものではない。

静的版の対応表には `.rela.plt`、`.plt`、`.got.plt` という名前も見えるが、それだけで外部の動的リンカや `DT_NEEDED` があるとは言えない。実際にこの例では `readelf -dW` が動的セクションなしと報告する。静的版にも起動時の再配置などが必要な場合はあり、セクション名だけで処理の主体を決めず、ヘッダと起動コードを区別して読む。

実行ファイルが存在していても、指定されたインタープリターが存在しなければ `execve` が `ENOENT` で失敗することがある。一方、インタープリターが起動した後に共有ライブラリを発見できない場合は、動的リンカがエラーを表示して終了する。`readelf` で `INTERP` と `NEEDED` を分けて確認すると、どちらの段階かを切り分けやすい。詳細は [`execve(2)`](https://man7.org/linux/man-pages/man2/execve.2.html) と [`ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html) を参照。

PIEと非PIEのビルド指定・配置・起動時の違いは[[22_Library/情報・コンピュータ/TinyELF/05_Linuxローダと動的リンク#PIEとASLR|第5章「PIEとASLR」]]を参照。

次：[[22_Library/情報・コンピュータ/TinyELF/07_簡易ローダを作る|第7章]]で、共有ライブラリに依存しない専用ELFの配置処理を作る。
