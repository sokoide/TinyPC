#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

/* This calls a trusted int(void) payload; it does not implement execve. */
static void die(const char *why) {
    fprintf(stderr, "loader: %s\n", why);
    exit(1);
}
static int in_file(uint64_t off, uint64_t n, size_t size) {
    return off <= size && n <= size - off;
}
int main(int argc, char **argv) {
    if (argc != 2) die("usage: loader PAYLOAD.elf");
    if (sysconf(_SC_PAGESIZE) != 4096) die("requires 4096-byte pages");
    int fd = open(argv[1], O_RDONLY);
    struct stat st;
    if (fd < 0 || fstat(fd, &st) || st.st_size < (off_t)sizeof(Elf64_Ehdr)
        || st.st_size > 16 * 1024 * 1024) die("invalid file size/open");
    size_t size = (size_t)st.st_size;
    unsigned char *file = malloc(size);
    if (!file) die("malloc");
    size_t done = 0;
    while (done < size) {
        ssize_t n = read(fd, file + done, size - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) die("short read");
        done += (size_t)n;
    }
    close(fd);
    Elf64_Ehdr e;
    memcpy(&e, file, sizeof e);
    if (memcmp(e.e_ident, "\177ELF\2\1\1", 7) || e.e_type != ET_EXEC
        || e.e_machine != EM_X86_64 || e.e_version != EV_CURRENT
        || e.e_ehsize != sizeof e || e.e_phentsize != sizeof(Elf64_Phdr)
        || !e.e_phnum || e.e_phnum > 16
        || !in_file(e.e_phoff, (uint64_t)e.e_phnum * sizeof(Elf64_Phdr), size))
        die("expected small ELF64 LE x86-64 ET_EXEC");
    Elf64_Phdr ph[16];
    uint64_t lo[16] = {0}, hi[16] = {0};
    memcpy(ph, file + e.e_phoff, e.e_phnum * sizeof ph[0]);
    int entry_ok = 0;
    /* Validate everything before mapping anything. Restrict the teaching arena. */
    for (unsigned i = 0; i < e.e_phnum; ++i) {
        Elf64_Phdr p = ph[i];
        if (p.p_type == PT_NULL) continue;
        if (p.p_type == PT_GNU_STACK && !(p.p_flags & PF_X)) continue;
        if (p.p_type != PT_LOAD) die("unsupported program header (dynamic/TLS/etc.)");
        if (!p.p_memsz || p.p_filesz > p.p_memsz
            || !in_file(p.p_offset, p.p_filesz, size)
            || p.p_vaddr < 0x40000000 || p.p_vaddr >= 0x41000000
            || p.p_memsz > 0x41000000 - p.p_vaddr
            || (p.p_offset & 4095) != (p.p_vaddr & 4095)
            || (p.p_align > 1 && ((p.p_align & (p.p_align - 1))
                || p.p_vaddr % p.p_align != p.p_offset % p.p_align))
            || (p.p_flags & ~7U) || !(p.p_flags & PF_R)
            || ((p.p_flags & (PF_W | PF_X)) == (PF_W | PF_X)))
            die("invalid segment range/alignment/permissions");
        lo[i] = p.p_vaddr & ~UINT64_C(4095);
        hi[i] = (p.p_vaddr + p.p_memsz + 4095) & ~UINT64_C(4095);
        for (unsigned j = 0; j < i; ++j)
            if (hi[j] && lo[i] < hi[j] && lo[j] < hi[i])
                die("overlapping segment pages are unsupported");
        if ((p.p_flags & PF_X) && e.e_entry >= p.p_vaddr
            && e.e_entry - p.p_vaddr < p.p_filesz) entry_ok = 1;
    }
    if (!entry_ok) die("entry is not file-backed executable code");
    for (unsigned i = 0; i < e.e_phnum; ++i) {
        if (!hi[i]) continue;
        Elf64_Phdr p = ph[i];
        void *wanted = (void *)(uintptr_t)lo[i];
        size_t length = hi[i] - lo[i];
        void *mapped = mmap(wanted, length, PROT_READ | PROT_WRITE,
                            MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
        if (mapped == MAP_FAILED) die(strerror(errno));
        if (mapped != wanted) { munmap(mapped, length); die("fixed mapping unavailable"); }
        memcpy((void *)(uintptr_t)p.p_vaddr, file + p.p_offset, p.p_filesz);
        /* Anonymous pages are zero: [vaddr+filesz, vaddr+memsz) stays zero. */
        int prot = PROT_READ | ((p.p_flags & PF_W) ? PROT_WRITE : 0)
                             | ((p.p_flags & PF_X) ? PROT_EXEC : 0);
        if (mprotect(mapped, length, prot)) die("mprotect");
        printf("LOAD %lx-%lx file=%lu mem=%lu flags=%u\n",
               (unsigned long)lo[i], (unsigned long)hi[i],
               (unsigned long)p.p_filesz, (unsigned long)p.p_memsz, p.p_flags);
    }
    free(file);
    int result = ((int (*)(void))(uintptr_t)e.e_entry)();
    printf("payload returned %d\n", result);
    return result;
}
