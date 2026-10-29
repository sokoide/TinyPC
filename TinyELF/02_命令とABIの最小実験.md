---
title: "TinyELF：命令とABIを最小のプログラムで確かめる"
type: chapter
topic: 情報・コンピュータ
source:
  - "https://www.ucw.cz/~hubicka/papers/abi/"
  - "https://man7.org/linux/man-pages/man5/elf.5.html"
created: 2026-10-23
updated: 2026-10-28
tags: [ELF, Linux, x86-64, リンカ, ローダ, 教材]
---

# 命令とABIを最小のプログラムで確かめる

## この章の到達点と準備

**プロセスの入口と関数の入口を区別する。** libcなしの `_start` から `answer` を呼び、終了コード42をカーネルへ渡す。終了する命令と関数から戻る命令を、逆アセンブルで区別する。

以下のコマンドはすべて `TinyELF/impl/` をカレントディレクトリとして実行する。Vaultルートからは `cd 22_Library/情報・コンピュータ/TinyELF/impl` で移動する。 macOSでは続けて `make shell` を実行し、開いたLinuxシェルで以後のコマンドを実行する。[[22_Library/情報・コンピュータ/TinyELF/学習ガイド|学習ガイド]]も参照。

```bash
make build/gnu-tiny
```

## レジスタと命令

この章以降で使うレジスタ、命令、メモリ参照の読み方は[[22_Library/情報・コンピュータ/TinyELF/付録_x64アセンブリ簡易リファレンス|x64アセンブリ簡易リファレンス]]にまとめている。

レジスタはCPU内の作業領域。`rax`は64ビット、`eax`はその下位32ビットである。x86-64では `eax` への書込みは `rax` の上位32ビットもゼロにする。`RIP`（Instruction Pointer、命令ポインタ）は次に実行する命令の位置を保持し、`rsp`はスタック先頭を指す。

Intel構文の `mov edi, eax` は「eaxからediへコピー」。`call`は戻り先をスタックへ積んで分岐し、`ret`はその戻り先へ戻る。

## libcを使わない終了

> [!note] 注: システムコールと`syscall`命令
> **システムコール（system call）**は、プログラムがカーネルへ、ファイルへの読み書きやプロセスの終了などを依頼するための入口である。Linux x86-64では、依頼の種類を`rax`、引数を所定のレジスタに入れ、`syscall`命令でカーネルへ制御を移す。例えば番号60は`exit`で、`rdi`に終了コードを渡す。通常の関数呼出しは同じユーザー空間のコードへ`call`で進むのに対し、システムコールはカーネル側の処理を依頼する。詳細は[syscalls(2)](https://man7.org/linux/man-pages/man2/syscalls.2.html)を参照。

`impl/start.s` は `answer` を呼び、返された42をLinuxのexitシステムコールへ渡す。

```asm
.intel_syntax noprefix
.global _start
.extern answer
.section .text
_start:
    call answer
    mov edi, eax
    mov eax, 60
    syscall
```

`impl/answer.s` の本体は次の2命令だけである。

```asm
answer:
    mov eax, 42
    ret
```

実ファイルには非実行スタックを宣言する `.note.GNU-stack` も含める。

```bash
make build/gnu-tiny
./build/gnu-tiny
echo $?                         # 42
objdump -d -Mintel build/gnu-tiny
readelf -lW build/gnu-tiny
```

出力がなくても正常である。42は表示文字列ではなく終了状態。シェルでは非ゼロ終了を失敗扱いするため、`set -e`のスクリプトではそのまま実行しない。

## 関数呼出しとsyscallは異なるABI

### 例1：Cのaddへ二つの引数を渡す

次を`add.c`として保存する。

```c
int add(int a, int b) {
    return a + b;
}
```

Linux x86-64のSystem V ABIでは、`add(20, 22)`の呼出し側は第1引数を`edi`、第2引数を`esi`へ入れる。`int`はこの環境では32ビットなので、64ビットレジスタの下位32ビットを使う。戻り値の`int`は`eax`で受け取る。

```asm
    mov edi, 20       # 第1引数a
    mov esi, 22       # 第2引数b
    call add          # 戻り先をスタックへ積み、addへ進む
    # ここへ戻るとeaxに42がある
```

`add`の処理を表す最小のアセンブリは次のようになる。これは役割を説明するための例であり、コンパイラが必ず同じ命令列を出すという意味ではない。

```asm
add:
    mov eax, edi      # aを戻り値用レジスタへ
    add eax, esi      # bを加える。eax = 20 + 22 = 42
    ret               # callが保存した戻り先へ戻る
```

> [!note] 注: 引数名が実行時に渡されるわけではない
> `a`・`b`という名前や、Cの型宣言をCPUが読んでいるわけではない。呼出し側と呼出先が「第1引数はedi、第2引数はesi、intの戻り値はeax」という同じ約束に従うことで値が伝わる。最適化でインライン化されると、そもそもcallがなくなる場合もある。

### 例2：addの戻り値をexitシステムコールへ渡す

次を`add_start.s`として保存する。上のC関数を呼び、その結果42を終了コードにする。この例ではCランタイムをリンクせず、自分の`_start`をプロセスの入口にする。

```asm
.intel_syntax noprefix
.global _start
.extern add
.section .text
_start:
    mov edi, 20
    mov esi, 22
    call add
    mov edi, eax      # addの戻り値42をexitの第1引数へ移す
    mov eax, 60       # raxをexitのシステムコール番号60にする
    syscall           # カーネルへ終了を依頼。ここからは戻らない
.section .note.GNU-stack,"",@progbits
```

`eax`への32ビット書込みは`rax`の上位32ビットもゼロにするので、`mov eax, 60`で`rax=60`になる。`edi`についても同じで、この正の値の例では`rdi=42`になる。

```text
addを呼ぶ直前       edi=20、esi=22
call add → ret後    eax=42                 ← 通常の関数の戻り値
mov edi, eax後      edi=42                 ← exitへ渡す引数へコピー
mov eax, 60後       rax=60、rdi=42         ← 依頼の種類と引数
syscall後           スレッドが終了する     ← 呼出元へ戻る値はない
```

`eax`に42が入ったまま`syscall`を実行しても「42を終了コードにする」意味にはならない。システムコールでは`rax`は**依頼の種類**なので、先に結果を`edi`へ移してから番号60を設定する。

Linux x86-64上の作業ディレクトリで、次のようにビルドして確認する。

```bash
gcc -O0 -g -fno-pie -c add.c -o add.o
as --64 add_start.s -o add_start.o
ld -m elf_x86_64 -e _start add_start.o add.o -o add-exit
./add-exit
echo $?                         # 42。画面へ42を表示するわけではない
objdump -d -Mintel add-exit
```

Cコンパイラが生成した`add`には、レジスタの値を一時的にスタックへ保存する命令などが追加されることがある。それでも入口でedi・esiを受け取り、戻るときeaxに結果を置く約束は同じである。このコマンドは本文の例を手作業で作るもので、配布Makefileのターゲットではない。

| 比較点 | 通常の関数add(20, 22) | exitシステムコール |
| :--- | :--- | :--- |
| 何を実行するか | callの宛先addで指定 | rax=60で指定 |
| 引数 | edi=20、esi=22 | rdi=42（終了コード） |
| 実行する場所 | ユーザー空間 | カーネルへ制御を移す |
| 結果 | eax=42を呼出元へ返す | 終了により呼出元へ戻らない |
| 制御移譲 | call、戻るときret | syscall |

> [!note] 注: システムコールにも戻るものがある
> `write`などは通常、処理結果をraxへ返す。`exit`は終了するため戻らない例外的な例である。また、Linuxの番号60のexitは呼び出したスレッドを終了する。この教材の例は単一スレッドなのでプロセスも終了する。Cライブラリの`exit(42)`は、バッファのフラッシュ等も行う別の関数であり、番号60の直接呼出しと同じ処理ではない。

### printfも通常の関数呼出し

例えば、Cで次のように書く場合を考える。

```c
printf("answer = %d\n", 42);
```

`printf` はC標準ライブラリの通常の関数で、ユーザー空間で書式文字列を解釈し、整数42を文字列へ変換する。関数呼出しとしては、書式文字列へのポインタを第1引数、整数42を第2引数として渡す。このLinux x86-64の例では、それぞれ`rdi`と`esi`を使う。`printf`は可変長引数の関数なので、実際の呼出しにはベクトルレジスタ引数の使用数を`al`で伝える等の規約もある。

出力先が通常の端末やファイルなら、ライブラリは必要に応じて`write`等のシステムコールを使い、カーネルへ文字の転送を依頼する。

```text
Cのコード → printf（ユーザー空間で書式変換・バッファ処理）
                         ↓ 出力が必要なとき
               write等のシステムコール → カーネルが出力を処理
```

> [!note] 注: printfを1回呼ぶとsyscallも1回か
> 標準入出力にはバッファがあるため、呼出し回数は一対一とは限らない。複数回の`printf`の結果をまとめて出力したり、`fflush(stdout)`や正常終了時に残りを出力したりする。`printf`の書式変換と、カーネルへの出力依頼を分けて考える。バッファの説明は[stdio(3)](https://man7.org/linux/man-pages/man3/stdio.3.html)を参照。

一方、上のアセンブリでは`call answer`が通常の関数呼出し、番号60を指定した`syscall`がカーネルへの終了依頼に対応する。`answer`は`ret`で戻るが、終了に成功した`exit`システムコールは戻らない。

| 項目 | 通常の整数・ポインタ引数のC関数 | Linux x86-64 syscall |
| :--- | :--- | :--- |
| 引数1〜6 | rdi,rsi,rdx,rcx,r8,r9 | rdi,rsi,rdx,r10,r8,r9 |
| 指定するもの | call先の命令アドレス | raxにシステムコール番号 |
| 戻り値 | 通常rax（intはeax） | rax |
| 注意 | callee-savedレジスタ・スタック整列を守る | rcx,r11が破壊される |

番号60はexit。番号をロードしただけでは終了せず、`syscall`命令でカーネルへ要求する。通常のC関数で整数・ポインタ引数を渡す場合の表であり、浮動小数点や構造体などの全規則は省略している。

関数ではrbx, rbp, r12〜r15などを保存・復元する。通常の `call` 直前はrspを16バイト境界へそろえ、入口では戻り先8バイト分ずれる。`_start`は通常のC関数ではない。カーネルが用意した入口のrspは16バイト境界で、先頭には戻り先ではなくargcがある。この実験の `_start` は初期スタックを読まない。

## 制作課題

1. `answer`を7へ変更し、終了状態が7になることを確認する。
2. `ret`を削除したら次にどのバイトを命令として読むか、逆アセンブルから予想する。
3. `_start`の末尾を `ret` にしてはいけない理由を説明する。

次：[[22_Library/情報・コンピュータ/TinyELF/03_ELF形式を読む|03_ELF形式を読む]]。
