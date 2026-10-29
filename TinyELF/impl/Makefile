HOST_OS := $(shell uname -s)
LINUX_MACHINE ?= x64-linux-env
.DEFAULT_GOAL := all

ifeq ($(HOST_OS),Darwin)
.PHONY: all verify core clean shell $(MAKECMDGOALS)
all verify core clean $(filter-out shell all verify core clean,$(MAKECMDGOALS)):
	@./in-linux.sh $(LINUX_MACHINE) make $@
shell:
	@./in-linux.sh $(LINUX_MACHINE)
else
CC = gcc
AS = as
LD = ld
PYTHON = python3
CFLAGS = -Wall -Wextra -Werror -O0 -g -fno-omit-frame-pointer
B = build

.PHONY: all verify core clean
all: $(B)/hello $(B)/hello-dynamic $(B)/hello-static $(B)/hello-nopie $(B)/hello.o $(B)/loader $(B)/payload.elf $(B)/tiny $(B)/gnu-tiny $(B)/crash

$(B):
	mkdir -p $@
$(B)/hello: hello.c | $(B)
	$(CC) $(CFLAGS) -fPIE -pie $< -o $@
# Requires the static C runtime development files.
$(B)/hello-static: hello.c | $(B)
	$(CC) $(CFLAGS) -fno-pie -static -no-pie $< -o $@
$(B)/hello-dynamic: hello.c | $(B)
	$(CC) -O0 -g -fPIE -pie $< -o $@
$(B)/hello-nopie: hello.c | $(B)
	$(CC) $(CFLAGS) -fno-pie -no-pie $< -o $@
$(B)/hello.o: hello.c | $(B)
	$(CC) $(CFLAGS) -fno-pie -c $< -o $@
$(B)/loader: loader.c | $(B)
	$(CC) $(CFLAGS) -fPIE -pie $< -o $@
$(B)/%.o: %.s | $(B)
	$(AS) --64 $< -o $@
$(B)/payload.elf: $(B)/payload.o payload.ld
	$(LD) -m elf_x86_64 -T payload.ld $< -o $@
$(B)/tiny: $(B)/start.o $(B)/answer.o minild.py elf64.py
	$(PYTHON) minild.py $@ $(B)/start.o $(B)/answer.o
$(B)/gnu-tiny: $(B)/start.o $(B)/answer.o
	$(LD) -m elf_x86_64 -e _start $^ -o $@
$(B)/crash: crash.c | $(B)
	$(CC) $(CFLAGS) -fno-pie -no-pie $< -o $@
verify: all
	$(PYTHON) verify.py
core: $(B)/crash
	./core.sh
clean:
	rm -rf $(B) __pycache__
endif
