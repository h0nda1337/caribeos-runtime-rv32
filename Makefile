# Copyright (c) 2026 h0nda1337
# SPDX-License-Identifier: BSD-2-Clause

SBI ?= 1
.DEFAULT_GOAL := all
PYTHON ?= python
XNU_FULL_STAGE0 ?= ../../xnu-2050.48.11/BUILD/obj/RELEASE_RISCV32/osfmk/RELEASE/xnu-caribeos-rv32-full-stage0.elf
KERNEL_ELF ?= $(XNU_FULL_STAGE0)
INIT_ELF ?= build/init_stage1.elf
CARIBED_ELF ?= build/caribed.elf
CARIBECTL_ELF ?= build/caribectl.elf
MUSL_PROBE_ELF ?= build/musl_probe.elf
INTERACTIVE_INIT_ELF ?= build/interactive_init.elf
PIPELINE_PRODUCER_ELF ?= build/pipeline_producer.elf
PIPELINE_CONSUMER_ELF ?= build/pipeline_consumer.elf
PIPELINE_SIGPIPE_ELF ?= build/pipeline_sigpipe.elf
JOBCTL_WAIT_ELF ?= build/jobctl_wait.elf
CPU1_PROBE_ELF ?= build/cpu1_probe.elf
GATE14_STRESS_ELF ?= build/gate14_stress.elf
GATE14_WORKER_ELF ?= build/gate14_worker.elf
GATE15_PROCESS_STRESS_ELF ?= build/gate15_process_stress.elf
GATE15_WORKER_ELF ?= build/gate15_worker.elf
GATE15_PIPE_STRESS_ELF ?= build/gate15_pipe_stress.elf
GATE15_SIGNAL_STRESS_ELF ?= build/gate15_signal_stress.elf
GATE15_PIPELINE_STRESS_ELF ?= build/gate15_pipeline_stress.elf
GATE15_BATCH_STRESS_ELF ?= build/gate15_batch_stress.elf
GATE15_TTY_STRESS_ELF ?= build/gate15_tty_stress.elf
PROCESS_EXIT7_ELF ?= build/process_exit7.elf
PROCESS_TWO_TASK_ELF ?= build/process_two_task.elf
PROCESS_FORK_VM_ELF ?= build/process_fork_vm.elf
PROCESS_FD_PARENT_ELF ?= build/process_fd_parent.elf
PROCESS_FD_EXEC_ELF ?= build/process_fd_exec.elf
PROCESS_EXEC_PARENT_ELF ?= build/process_exec_parent.elf
PROCESS_EXEC_CHILD_ELF ?= build/process_exec_child.elf
PROCESS_EXEC_BADINTERP_ELF ?= build/process_exec_badinterp.elf
PROCESS_WAIT_PARENT_ELF ?= build/process_wait_parent.elf
PROCESS_SIGNAL_PARENT_ELF ?= build/process_signal_parent.elf
PROCESS_SIGNAL_SELF_ELF ?= build/process_signal_self.elf
PROCESS_TTY_INPUT_ELF ?= build/process_tty_input.elf
MUSL_SYSROOT ?= build/musl-rv32-sysroot
BASH_ELF ?= build/bash-rv32/bash
INTERP_PROBE_ELF ?= build/interp_probe.elf
DYNAMIC_PROBE_ELF ?= build/dynamic_probe.elf
DYNAMIC_BIAS_PROBE_ELF ?= build/dynamic_bias_probe.elf
DYNAMIC_BADVER_PROBE_ELF ?= build/dynamic_badver_probe.elf
DYNAMIC_BADVER_BIAS_PROBE_ELF ?= build/dynamic_badver_bias_probe.elf
DYNAMIC_BADMAINVERSYM_PROBE_ELF ?= build/dynamic_badmainversym_probe.elf
DYNAMIC_BADMAINVERSYM_BIAS_PROBE_ELF ?= build/dynamic_badmainversym_bias_probe.elf
LD_CARIBE_ELF ?= build/ld-caribe-rv32.so.1
LIBCARIBE_PROBE_BASE_ELF ?= build/libcaribe_probe.elf
LIBCARIBE_PROBE_ELF ?= build/libcaribe-probe.so.1
LIBCARIBE_EXTRA_BASE_ELF ?= build/libcaribe_extra.elf
LIBCARIBE_EXTRA_ELF ?= build/libcaribe-extra.so.1
LIBCARIBE_CHAIN_BASE_ELF ?= build/libcaribe_chain.elf
LIBCARIBE_CHAIN_ELF ?= build/libcaribe-chain.so.1
LIBCARIBE_BUCKETS_BASE_ELF ?= build/libcaribe_buckets.elf
LIBCARIBE_BUCKETS_ELF ?= build/libcaribe-buckets.so.1
LIBCARIBE_BUCKETS_BADVERSYM_BASE_ELF ?= build/libcaribe_buckets_badversym.elf
LIBCARIBE_BUCKETS_BADVERSYM_ELF ?= build/libcaribe-buckets-badversym.so.1
LIBCARIBE_BUCKETS_NOVERSYM_BASE_ELF ?= build/libcaribe_buckets_noversym.elf
LIBCARIBE_BUCKETS_NOVERSYM_ELF ?= build/libcaribe-buckets-noversym.so.1
LIBCARIBE_BUCKETS_SYSV_BADVERSYM_BASE_ELF ?= build/libcaribe_buckets_sysv_badversym.elf
LIBCARIBE_BUCKETS_SYSV_BADVERSYM_ELF ?= build/libcaribe-buckets-sysv-badversym.so.1
LIBCARIBE_BUCKETS_BADVERNAME_BASE_ELF ?= build/libcaribe_buckets_badvername.elf
LIBCARIBE_BUCKETS_BADVERNAME_ELF ?= build/libcaribe-buckets-badvername.so.1
INITRD_IMG ?= build/initrd.img
INITRD_BADVER_IMG ?= build/initrd_badver.img
INITRD_BADMAINVERSYM_IMG ?= build/initrd_badmainversym.img
INITRD_BADVERSYM_IMG ?= build/initrd_badversym.img
INITRD_NOVERSYM_IMG ?= build/initrd_noversym.img
INITRD_SYSV_BADVERSYM_IMG ?= build/initrd_sysv_badversym.img
INITRD_BADVERNAME_IMG ?= build/initrd_badvername.img
QEMU_SMOKE_SECONDS ?= 30
GATE15_SECONDS ?= 180
STAGE1_FILES := \
	userland/stage1/etc/caribe/session.conf \
	userland/stage1/etc/os-release \
	userland/stage1/etc/caribe-release \
	userland/stage1/etc/passwd \
	userland/stage1/etc/group \
	userland/stage1/caribe/stage1.manifest \
	userland/stage1/usr/lib/caribe.note \
	userland/stage1/usr/lib/process-fd-fixture \
	userland/stage1/usr/lib/bash-smoke.sh \
	userland/stage1/usr/bin/dynamic-script

CC32 := $(shell \
  command -v riscv32-unknown-elf-gcc 2>/dev/null || \
  command -v riscv64-unknown-elf-gcc 2>/dev/null || echo clang)
OBJCOPY32 := $(shell \
  command -v riscv32-unknown-elf-objcopy 2>/dev/null || \
  command -v riscv64-unknown-elf-objcopy 2>/dev/null || \
  command -v llvm-objcopy 2>/dev/null || \
  command -v llvm-objcopy-19 2>/dev/null || \
  command -v objcopy 2>/dev/null || echo objcopy)

ifeq ($(notdir $(CC32)),clang)
  TGT32 := --target=riscv32-unknown-elf
  LD32 := -fuse-ld=lld
else
  TGT32 :=
  LD32 :=
endif

ARCH32 ?= rv32imac_zicsr_zifencei
CFLAGS32  := $(TGT32) -I. -march=$(ARCH32) -mabi=ilp32 -ffreestanding -nostdlib -O2 -Wall -Wextra
SECURITY_DEPS := third_party/monocypher-4.0.2
MBEDTLS_DEPS := third_party/mbedtls-3.6.5
CFLAGS32 += -ffunction-sections -fdata-sections -fno-builtin \
  -I$(SECURITY_DEPS)/src -I$(SECURITY_DEPS)/src/optional \
  -I$(MBEDTLS_DEPS)/include -I$(MBEDTLS_DEPS)/library \
  -DMBEDTLS_CONFIG_FILE='"security/mbedtls_config.h"' -DCARIBE_FREESTANDING

ifeq ($(SBI),1)
  LINK_LD := mfw/link_sbi.ld
else
  LINK_LD := mfw/link.ld
endif
LDFLAGS32 := $(TGT32) $(LD32) -Wl,-T $(LINK_LD) -Wl,--no-relax

CSRCS := mfw/mfw.c mfw/virt_dtb.c \
         booter/fdt_min.c \
         booter/uart.c booter/print.c booter/bootargs_pack.c \
         booter/mmu_sv32.c booter/plic_min.c booter/console.c booter/trap.c \
         booter/hfsplus_boot.c booter/booter.c \
         booter/caribe_security.c security/catkey.c security/crypto_port.c \
         $(SECURITY_DEPS)/src/monocypher.c \
         $(SECURITY_DEPS)/src/optional/monocypher-ed25519.c \
         $(MBEDTLS_DEPS)/library/sha256.c \
         virtio_blk_legacy.c

ifeq ($(SBI),1)
  SSRCS := mfw/scrt0.S booter/trap_entry.S
else
  SSRCS := mfw/start.S booter/trap_entry.S
endif

COBJS := $(patsubst %.c,build/%.c.o,$(CSRCS))
SOBJS := $(patsubst %.S,build/%.S.o,$(SSRCS))
OBJS  := $(COBJS) $(SOBJS)

.PHONY: security_deps
security_deps:
	$(PYTHON) scripts/prepare-security-deps.py

all: security_deps mfw/virt_dtb.c build/caribe_rv32.elf build/caribe_rv32.bin

kernel_entry: build/kernel_xnu_entry.elf

hfs_kernel: $(KERNEL_ELF)
	$(PYTHON) scripts/update-hfs-kernel.py hfsplus.img $(KERNEL_ELF) --allow-grow

hfs_initrd: $(INITRD_IMG)
	$(PYTHON) scripts/update-hfs-kernel.py hfsplus.img $(INITRD_IMG) --path //initrd.img --allow-grow || \
	$(PYTHON) scripts/hfs-create-root-file.py hfsplus.img //initrd.img $(INITRD_IMG)

smoke_sbi: all hfs_kernel
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -Seconds $(QEMU_SMOKE_SECONDS)

smoke_sbi_with_initrd: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS)

boot_stage1: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS)

boot_stage1_process_gate_2: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2"

boot_stage1_process_gate_2_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2"

boot_stage1_process_gate_3: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3"

boot_stage1_process_gate_3_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3"

boot_stage1_process_gate_4: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4"

boot_stage1_process_gate_4_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4"

boot_stage1_process_gate_5: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4 process-gate-5"

boot_stage1_process_gate_5_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4 process-gate-5"

boot_stage1_process_gate_6: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6"

boot_stage1_process_gate_6_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6"

boot_stage1_process_gate_7: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7"

boot_stage1_process_gate_7_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7"

boot_stage1_process_gate_7_only: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-7"

boot_stage1_process_gate_7_only_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-7"

boot_stage1_process_gate_8: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7 process-gate-8"

boot_stage1_process_gate_8_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7 process-gate-8"

boot_stage1_process_gate_8_only: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-8"

boot_stage1_process_gate_8_only_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-8"

boot_stage1_process_gate_9: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7 process-gate-8 process-gate-9"

boot_stage1_process_gate_9_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-2 process-gate-3 process-gate-4 process-gate-5 process-gate-6 process-gate-7 process-gate-8 process-gate-9"

boot_stage1_process_gate_9_only: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-9"

boot_stage1_process_gate_9_only_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f process-gate-9"

boot_stage1_process_gate_10_only: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-tty-test.ps1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-10"

boot_stage1_process_gate_10_only_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-tty-test.ps1 -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-10"

boot_stage1_process_gate_11: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Seconds $(QEMU_SMOKE_SECONDS) -Append "process-gate-11"

boot_stage1_process_gate_11_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-11"

boot_stage1_process_gate_12: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 12 -Seconds $(QEMU_SMOKE_SECONDS)

boot_stage1_process_gate_12_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 12 -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-11 process-gate-12"

boot_stage1_process_gate_13: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 13 -Seconds $(QEMU_SMOKE_SECONDS)

boot_stage1_process_gate_13_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 13 -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-11 process-gate-13"

boot_stage1_process_gate_14: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 14 -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-11 process-gate-14"

GATE14_STRESS_ROUNDS ?= 10000

boot_stage1_process_gate_14_stress: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 14 -StressRounds $(GATE14_STRESS_ROUNDS) -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -RequireSmpGateF

boot_stage1_process_gate_15: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 15 -Seconds $(GATE15_SECONDS)

boot_stage1_process_gate_15_smp: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-bash-interactive.ps1 -Gate 15 -Seconds $(GATE15_SECONDS) -Smp 2 -RequireSmpGateF -Append "smp-start smp-gate-f process-gate-11 process-gate-15"

boot_stage1_smp: boot_stage1_smp_gate_a

boot_stage1_smp_gate_a: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate A -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-smoke"

boot_stage1_smp_gate_b: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate B -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-smoke smp-gate-b"

boot_stage1_smp_gate_c: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate C -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-c"

boot_stage1_smp_gate_d: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate D -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-d"

boot_stage1_smp_gate_e: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate E -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-e"

boot_stage1_smp_gate_f: all hfs_kernel hfs_initrd
	powershell -ExecutionPolicy Bypass -File scripts/qemu-rv32-sbi.ps1 -SmokeTest -RequireStage1 -RequireSmpGate F -Seconds $(QEMU_SMOKE_SECONDS) -Smp 2 -Append "smp-start smp-gate-f"

boot_stage1_badver_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_BADVER_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_BADVER_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "VERNEED provider match=0x00000000" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-badver.txt -RunLog build/qemu-negative-badver-run.txt

boot_stage1_badmainversym_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_BADMAINVERSYM_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_BADMAINVERSYM_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "MAIN sym versym=0x00000003" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-badmainversym.txt -RunLog build/qemu-negative-badmainversym-run.txt

boot_stage1_badversym_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_BADVERSYM_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_BADVERSYM_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "GNU_HASH versym check=0x00000000" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-badversym.txt -RunLog build/qemu-negative-badversym-run.txt

boot_stage1_noversym_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_NOVERSYM_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_NOVERSYM_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "GNU_HASH missing VERSYM check=0x00000000" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-noversym.txt -RunLog build/qemu-negative-noversym-run.txt

boot_stage1_sysv_badversym_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_SYSV_BADVERSYM_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_SYSV_BADVERSYM_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "SYMTAB versym check=0x00000000" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-sysv-badversym.txt -RunLog build/qemu-negative-sysv-badversym-run.txt

boot_stage1_badvername_expected_fail: all hfs_kernel $(INITRD_IMG) $(INITRD_BADVERNAME_IMG)
	powershell -ExecutionPolicy Bypass -File scripts/qemu-stage1-negative-initrd.ps1 -BadInitrd $(INITRD_BADVERNAME_IMG) -GoodInitrd $(INITRD_IMG) -ExpectedPattern "VERNEED name match=0x00000000" -Seconds $(QEMU_SMOKE_SECONDS) -EvidenceLog build/qemu-negative-badvername.txt -RunLog build/qemu-negative-badvername-run.txt

mfw/virt_dtb.c: scripts/dump-dtb.sh
	@bash scripts/dump-dtb.sh

build/%.c.o: %.c
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -c $< -o $@

build/%.S.o: %.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -c $< -o $@

$(COBJS): | security_deps

.PHONY: security_config_force
security_config_force:

build/security-config.h: security_config_force scripts/configure-security.py
	$(PYTHON) scripts/configure-security.py --trust-header "$(DEV_TRUST_HEADER)" --output $@

$(COBJS): security/mbedtls_config.h
build/booter/caribe_security.c.o: build/security-config.h security/catkey.h include/uapi/caribe_ssbi.h

build/caribe_rv32.elf: $(OBJS) $(LINK_LD)
	$(CC32) $(CFLAGS32) $(OBJS) $(LDFLAGS32) -Wl,--gc-sections -lgcc -o $@

build/caribe_rv32.bin: build/caribe_rv32.elf
	$(OBJCOPY32) -O binary $< $@

build/kernel_xnu_stage0_trap.S.o: kernel_xnu_stage0_trap.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -c $< -o $@

build/kernel_xnu_entry.elf: build/kernel_xnu_entry.c.o build/kernel_xnu_stage0_trap.S.o rv32_payload.ld
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) $(TGT32) $(LD32) -static -Wl,--gc-sections -Wl,-T rv32_payload.ld -Wl,--no-relax $< build/kernel_xnu_stage0_trap.S.o -o $@

build/init_smoke.elf: build/userland/init_smoke.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x10000 -Wl,--no-relax $< -o $@

build/init_stage1.elf: build/userland/init_stage1.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x10000 -Wl,--no-relax $< -o $@

build/process_exit7.elf: build/userland/process_exit7.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x18000 -Wl,--no-relax $< -o $@

build/process_two_task.elf: build/userland/process_two_task.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x1a000 -Wl,--no-relax $< -o $@

build/process_fork_vm.elf: build/userland/process_fork_vm.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x1c000 -Wl,--no-relax $< -o $@

build/process_fd_parent.elf: build/userland/process_fd_parent.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x1e000 -Wl,--no-relax $< -o $@

build/process_fd_exec.elf: build/userland/process_fd_exec.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x20000 -Wl,--no-relax $< -o $@

build/process_exec_parent.elf: build/userland/process_exec_parent.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x22000 -Wl,--no-relax $< -o $@

build/process_exec_child.elf: build/userland/process_exec_child.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x26000 -Wl,--no-relax $< -o $@

build/process_exec_badinterp.elf: build/userland/process_exec_badinterp.S.o userland/process_exec_badinterp.ld
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-T,userland/process_exec_badinterp.ld -Wl,--no-relax $< -o $@

build/process_wait_parent.elf: build/userland/process_wait_parent.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2e000 -Wl,--no-relax $< -o $@

build/process_signal_parent.elf: build/userland/process_signal_parent.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x32000 -Wl,--no-relax $< -o $@

build/process_signal_self.elf: build/userland/process_signal_self.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x36000 -Wl,--no-relax $< -o $@

build/process_tty_input.elf: build/userland/process_tty_input.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x3a000 -Wl,--no-relax $< -o $@

build/caribed.elf: build/userland/caribed.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x20000 -Wl,--no-relax $< -o $@

build/caribectl.elf: build/userland/caribectl.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x30000 -Wl,--no-relax $< -o $@

build/interp_probe.elf: build/userland/interp_probe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x22000 -Wl,--no-relax $< -o $@

build/dynamic_probe.elf: build/userland/dynamic_probe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x24000 -Wl,--no-relax $< -o $@

build/dynamic_bias_probe.elf: $(DYNAMIC_PROBE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(DYNAMIC_PROBE_ELF) $@ ET_DYN

build/dynamic_badver_probe.S.o: userland/dynamic_probe.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_BUCKETS_VERNEED_OTHER=3 -c $< -o $@

build/dynamic_badver_probe.elf: build/dynamic_badver_probe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x24000 -Wl,--no-relax $< -o $@

build/dynamic_badver_bias_probe.elf: $(DYNAMIC_BADVER_PROBE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(DYNAMIC_BADVER_PROBE_ELF) $@ ET_DYN

build/dynamic_badmainversym_probe.S.o: userland/dynamic_probe.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_MAIN_BUCKETS_VERSYM_INDEX=3 -c $< -o $@

build/dynamic_badmainversym_probe.elf: build/dynamic_badmainversym_probe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x24000 -Wl,--no-relax $< -o $@

build/dynamic_badmainversym_bias_probe.elf: $(DYNAMIC_BADMAINVERSYM_PROBE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(DYNAMIC_BADMAINVERSYM_PROBE_ELF) $@ ET_DYN

build/ld-caribe-rv32.so.1: build/userland/ld_caribe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x40000 -Wl,--no-relax $< -o $@

build/libcaribe_probe.elf: build/userland/libcaribe_probe.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x26000 -Wl,--no-relax $< -o $@

build/libcaribe-probe.so.1: $(LIBCARIBE_PROBE_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_PROBE_BASE_ELF) $@ ET_DYN

build/libcaribe_extra.elf: build/userland/libcaribe_extra.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x28000 -Wl,--no-relax $< -o $@

build/libcaribe-extra.so.1: $(LIBCARIBE_EXTRA_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_EXTRA_BASE_ELF) $@ ET_DYN

build/libcaribe_chain.elf: build/userland/libcaribe_chain.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2a000 -Wl,--no-relax $< -o $@

build/libcaribe-chain.so.1: $(LIBCARIBE_CHAIN_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_CHAIN_BASE_ELF) $@ ET_DYN

build/libcaribe_buckets.elf: build/userland/libcaribe_buckets.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2c000 -Wl,--no-relax $< -o $@

build/libcaribe-buckets.so.1: $(LIBCARIBE_BUCKETS_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_BUCKETS_BASE_ELF) $@ ET_DYN

build/libcaribe_buckets_badversym.S.o: userland/libcaribe_buckets.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_BUCKETS_VERSYM_INDEX=3 -c $< -o $@

build/libcaribe_buckets_badversym.elf: build/libcaribe_buckets_badversym.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2c000 -Wl,--no-relax $< -o $@

build/libcaribe-buckets-badversym.so.1: $(LIBCARIBE_BUCKETS_BADVERSYM_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_BUCKETS_BADVERSYM_BASE_ELF) $@ ET_DYN

build/libcaribe_buckets_noversym.S.o: userland/libcaribe_buckets.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_BUCKETS_NO_VERSYM=1 -c $< -o $@

build/libcaribe_buckets_noversym.elf: build/libcaribe_buckets_noversym.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2c000 -Wl,--no-relax $< -o $@

build/libcaribe-buckets-noversym.so.1: $(LIBCARIBE_BUCKETS_NOVERSYM_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_BUCKETS_NOVERSYM_BASE_ELF) $@ ET_DYN

build/libcaribe_buckets_sysv_badversym.S.o: userland/libcaribe_buckets.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_BUCKETS_NO_GNU_HASH=1 -DCARIBE_BUCKETS_VERSYM_INDEX=3 -c $< -o $@

build/libcaribe_buckets_sysv_badversym.elf: build/libcaribe_buckets_sysv_badversym.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2c000 -Wl,--no-relax $< -o $@

build/libcaribe-buckets-sysv-badversym.so.1: $(LIBCARIBE_BUCKETS_SYSV_BADVERSYM_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_BUCKETS_SYSV_BADVERSYM_BASE_ELF) $@ ET_DYN

build/libcaribe_buckets_badvername.S.o: userland/libcaribe_buckets.S
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -DCARIBE_BUCKETS_BAD_VERDEF_NAME=1 -c $< -o $@

build/libcaribe_buckets_badvername.elf: build/libcaribe_buckets_badvername.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x2c000 -Wl,--no-relax $< -o $@

build/libcaribe-buckets-badvername.so.1: $(LIBCARIBE_BUCKETS_BADVERNAME_BASE_ELF) scripts/elf32-set-type.py
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/elf32-set-type.py $(LIBCARIBE_BUCKETS_BADVERNAME_BASE_ELF) $@ ET_DYN

musl_rv32:
	powershell -ExecutionPolicy Bypass -File scripts/build-musl-rv32.ps1

bash_rv32: $(BASH_ELF)

$(BASH_ELF): scripts/build-bash-rv32.ps1 scripts/riscv32-musl-gcc.sh scripts/bash-host-gcc.sh scripts/bash-host-build-compat.h scripts/bash-rv32-pipesize.h $(MUSL_SYSROOT)/usr/lib/libc.a
	powershell -ExecutionPolicy Bypass -File scripts/build-bash-rv32.ps1

build/musl_probe.o: userland/musl_probe.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/musl_probe.elf: build/musl_probe.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/syllable-port/sources.json: scripts/prepare-graphics-deps.py ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-graphics-deps.py

GRAPHICS_AR ?= $(patsubst %gcc,%ar,$(CC32))
GRAPHICS_LIBRARY_OBJECTS = build/syllable_defaultdecorator.o build/syllable_windowdecorator.o build/caribe_surface.o
GRAPHICS_FLAGS = $(CFLAGS32) -nostdinc -nostdinc++ -I$(MUSL_SYSROOT)/usr/include -Iinclude -Iports/syllable -Ibuild/syllable-port -fno-exceptions -fno-rtti -fno-use-cxa-atexit -fno-threadsafe-statics -ffunction-sections -fdata-sections

build/syllable_component.o: userland/syllable_component.cpp ports/syllable/adapter.h include/uapi/caribe_graphics.h build/syllable-port/sources.json
	$(CC32) -x c++ $(GRAPHICS_FLAGS) -c $< -o $@

build/syllable_defaultdecorator.o: build/syllable-port/sources.json ports/syllable/adapter.h
	$(CC32) -x c++ $(GRAPHICS_FLAGS) -c build/syllable-port/defaultdecorator.cpp -o $@

build/syllable_windowdecorator.o: build/syllable-port/sources.json ports/syllable/adapter.h
	$(CC32) -x c++ $(GRAPHICS_FLAGS) -c build/syllable-port/windowdecorator.cpp -o $@

build/caribe_surface.o: userland/caribe_surface.cpp build/syllable-port/sources.json
	$(CC32) -x c++ $(GRAPHICS_FLAGS) -c $< -o $@

build/libcaribe-syllable-decorator.a: $(GRAPHICS_LIBRARY_OBJECTS)
	$(GRAPHICS_AR) rcsD $@ $^

build/syllable-component.elf: build/syllable_component.o build/libcaribe-syllable-decorator.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/syllable_component.o build/libcaribe-syllable-decorator.a -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/caribe_session.o: userland/caribe_session.c $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include -ffunction-sections -fdata-sections -c $< -o $@

build/caribe-session.elf: build/caribe_session.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/private_vm_probe.o: userland/private_vm_probe.c $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include -ffunction-sections -fdata-sections -c $< -o $@

build/private-vm-probe.elf: build/private_vm_probe.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd.img: build/syllable-component.elf build/caribe-session.elf build/private-vm-probe.elf

build/syllable-native/sources.json: scripts/prepare-syllable-native.py ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-native.py

NATIVE_IPC_FLAGS = $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include -Iinclude -Iports/syllable/native -Ibuild/syllable-native/include

build/syllable_msgport.o: ports/syllable/native/msgport.c ports/syllable/native/message_io.h ports/syllable/native/atheos/types.h include/uapi/caribe_ipc.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -c $< -o $@

build/syllable_areas.o: ports/syllable/native/areas.c ports/syllable/native/atheos/types.h include/uapi/caribe_area.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -c $< -o $@

build/syllable_semaphore.o: ports/syllable/native/semaphore.c ports/syllable/native/atheos/types.h ports/syllable/native/syllable/types.h ports/syllable/native/syllable/stddef.h include/uapi/caribe_sync.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -Wall -Wextra -c $< -o $@

build/libcaribe-syllable-native.a: build/syllable_msgport.o build/syllable_areas.o build/syllable_semaphore.o
	$(GRAPHICS_AR) rcsD $@ $^

build/native_ipc_probe.o: userland/native_ipc_probe.c include/uapi/caribe_ipc.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -c $< -o $@

build/native-ipc-probe.elf: build/native_ipc_probe.o build/libcaribe-syllable-native.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_ipc_probe.o build/libcaribe-syllable-native.a -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd.img: build/native-ipc-probe.elf

build/native_area_probe.o: userland/native_area_probe.c include/uapi/caribe_area.h include/uapi/caribe_graphics.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -c $< -o $@

build/native-area-probe.elf: build/native_area_probe.o build/libcaribe-syllable-native.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_area_probe.o build/libcaribe-syllable-native.a -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd.img: build/native-area-probe.elf

CXX_SYSROOT = build/cxx-rv32-sysroot/usr
CXX_LIBRARY = $(CXX_SYSROOT)/lib/rv32imac/ilp32/libstdc++.a
CXX_RUNTIME_FLAGS = -O2 -std=gnu++17 -D_GNU_SOURCE -ffunction-sections -fdata-sections \
  -I$(CXX_SYSROOT)/include/c++/15.1.0 -I$(CXX_SYSROOT)/include/c++/15.1.0/riscv32-unknown-linux-musl

$(CXX_LIBRARY): scripts/prepare-cxx-deps.py scripts/build-cxx-rv32.sh scripts/build-cxx-rv32.ps1 scripts/riscv32-musl-cxx.sh
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build-cxx-rv32.ps1

build/cxx_runtime_probe.o: userland/cxx_runtime_probe.cpp $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(CXX_RUNTIME_FLAGS) -c $< -o $@

build/cxx-runtime-probe.elf: build/cxx_runtime_probe.o $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(CXX_RUNTIME_FLAGS) -Wl,--gc-sections \
	  $< -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-cxx.img: build/initrd.img build/cxx-runtime-probe.elf

build/syllable-string/sources.json: scripts/prepare-syllable-string.py ports/syllable/patches/string-rv32.patch ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-string.py

SYLLABLE_STRING_FLAGS = $(CXX_RUNTIME_FLAGS) -Ibuild/syllable-string/include \
  -Iports/syllable/native -Ibuild/syllable-native/include

build/syllable_string.o: build/syllable-string/sources.json $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_STRING_FLAGS) -Wall -Wextra \
	  -c build/syllable-string/string.cpp -o $@

build/libcaribe-syllable-string.a: build/syllable_string.o
	$(GRAPHICS_AR) rcsD $@ $^

build/syllable_string_probe.o: userland/syllable_string_probe.cpp build/syllable-string/sources.json build/syllable-native/sources.json $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_STRING_FLAGS) -Wall -Wextra -c $< -o $@

build/syllable-string-probe.elf: build/syllable_string_probe.o build/libcaribe-syllable-string.a build/libcaribe-syllable-native.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_STRING_FLAGS) -Wl,--gc-sections \
	  build/syllable_string_probe.o build/libcaribe-syllable-string.a build/libcaribe-syllable-native.a \
	  -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-syllable.img: build/initrd.img build/cxx-runtime-probe.elf build/syllable-string-probe.elf

build/syllable-message/sources.json: scripts/prepare-syllable-message.py ports/syllable/patches/message-rv32.patch ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-message.py

SYLLABLE_MESSAGE_FLAGS = $(SYLLABLE_STRING_FLAGS) -Ibuild/syllable-message/include -DCARIBE_SYLLABLE_MESSAGE_CORE

build/syllable_message.o: build/syllable-message/sources.json ports/syllable/native/message_io.h ports/syllable/native/atheos/types.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_MESSAGE_FLAGS) -Wall -Wextra \
	  -c build/syllable-message/message.cpp -o $@

build/libcaribe-syllable-message.a: build/syllable_message.o
	$(GRAPHICS_AR) rcsD $@ $^

build/syllable_message_probe.o: userland/syllable_message_probe.cpp build/syllable-message/sources.json ports/syllable/native/message_io.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_MESSAGE_FLAGS) -Wall -Wextra -c $< -o $@

build/syllable-message-probe.elf: build/syllable_message_probe.o build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a build/libcaribe-syllable-native.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_MESSAGE_FLAGS) -Wl,--gc-sections \
	  build/syllable_message_probe.o build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a \
	  build/libcaribe-syllable-native.a -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-message.img: build/initrd.img build/cxx-runtime-probe.elf build/syllable-string-probe.elf build/syllable-message-probe.elf

build/native_sync_probe.o: userland/native_sync_probe.c include/uapi/caribe_sync.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -Wall -Wextra -c $< -o $@

build/native-sync-probe.elf: build/native_sync_probe.o build/libcaribe-syllable-native.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_sync_probe.o build/libcaribe-syllable-native.a -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-sync.img: build/initrd-message.img build/native-sync-probe.elf

build/native_limits_probe.o: userland/native_limits_probe.c include/uapi/caribe_ipc.h include/uapi/caribe_sync.h include/uapi/caribe_area.h build/syllable-native/sources.json
	$(CC32) $(NATIVE_IPC_FLAGS) -Wall -Wextra -c $< -o $@

build/native-limits-probe.elf: build/native_limits_probe.o build/libcaribe-syllable-native.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_limits_probe.o build/libcaribe-syllable-native.a -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-limits.img: build/initrd.img build/native-limits-probe.elf build/native-sync-probe.elf

build/native_thread_probe.o: userland/native_thread_probe.c include/uapi/caribe_thread.h include/uapi/caribe_sync.h
	$(CC32) $(NATIVE_IPC_FLAGS) -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/native-thread-probe.elf: build/native_thread_probe.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_thread_probe.o -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-threads.img: build/initrd-fonts.img build/native-thread-probe.elf

build/native_futex_probe.o: userland/native_futex_probe.c include/uapi/caribe_thread.h
	$(CC32) $(NATIVE_IPC_FLAGS) -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/native-futex-probe.elf: build/native_futex_probe.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_futex_probe.o -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-futex.img: build/initrd-threads.img build/native-futex-probe.elf

MUSL_INTERNAL_FLAGS = -Ithird_party/musl-1.2.5/arch/riscv32 -Ithird_party/musl-1.2.5/arch/generic -Ithird_party/musl-1.2.5/src/internal -include third_party/musl-1.2.5/src/include/features.h
.PHONY: verify-musl-tcb-sources
verify-musl-tcb-sources:
	$(PYTHON) tools/verify-musl-tcb-source.py > build/musl-tcb-sources.json

build/native_tcb_probe.o: userland/native_tcb_probe.c include/uapi/caribe_thread.h $(MUSL_SYSROOT)/usr/lib/libc.a | verify-musl-tcb-sources
	$(CC32) $(NATIVE_IPC_FLAGS) $(MUSL_INTERNAL_FLAGS) -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/native_tcb_tls.o: userland/native_tcb_tls.S
	$(CC32) $(CFLAGS32) -c $< -o $@

build/native-tcb-probe.elf: build/native_tcb_probe.o build/native_tcb_tls.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  build/native_tcb_probe.o build/native_tcb_tls.o -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-tcb.img: build/initrd-futex.img build/native-tcb-probe.elf

build/syllable-locker/sources.json: scripts/prepare-syllable-locker.py ports/syllable/patches/locker-rv32.patch ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-locker.py

SYLLABLE_LOCKER_FLAGS = $(SYLLABLE_STRING_FLAGS) -Ibuild/syllable-locker/include -Iinclude -msmall-data-limit=0 -fno-exceptions -fno-rtti
build/native_locker_probe.o: userland/native_locker_probe.cpp build/syllable-locker/sources.json ports/syllable/native/atheos/atomic.h ports/syllable/native/tcb_bootstrap.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_LOCKER_FLAGS) -Wall -Wextra -c $< -o $@

build/syllable_thread_identity.o: ports/syllable/native/thread_identity.c build/syllable-locker/sources.json include/uapi/caribe_thread.h
	$(CC32) $(NATIVE_IPC_FLAGS) -Ibuild/syllable-locker/include -msmall-data-limit=0 -c $< -o $@

build/syllable_tcb_bootstrap.o: ports/syllable/native/tcb_bootstrap.c ports/syllable/native/tcb_bootstrap.h $(MUSL_SYSROOT)/usr/lib/libc.a | verify-musl-tcb-sources
	$(CC32) $(NATIVE_IPC_FLAGS) $(MUSL_INTERNAL_FLAGS) -msmall-data-limit=0 -c $< -o $@

build/syllable_raw_semaphore.o: ports/syllable/native/semaphore.c build/syllable-native/sources.json include/uapi/caribe_sync.h include/uapi/caribe_thread.h
	$(CC32) $(NATIVE_IPC_FLAGS) -DCARIBE_SYNC_RAW_TCB -msmall-data-limit=0 -c $< -o $@

build/libcaribe-syllable-locker.a: build/syllable_thread_identity.o build/syllable_tcb_bootstrap.o build/syllable_raw_semaphore.o
	$(GRAPHICS_AR) rcsD $@ $^

build/native-locker-probe.elf: build/native_locker_probe.o build/native_tcb_tls.o build/libcaribe-syllable-locker.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_LOCKER_FLAGS) -Wl,--gc-sections \
	  build/native_locker_probe.o build/native_tcb_tls.o build/libcaribe-syllable-locker.a \
	  -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-locker.img: build/initrd-tcb.img build/native-locker-probe.elf

build/syllable-thread/sources.json: scripts/prepare-syllable-thread.py ports/syllable/patches/thread-rv32.patch ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-thread.py

SYLLABLE_THREAD_FLAGS = $(SYLLABLE_STRING_FLAGS) -Ibuild/syllable-locker/include -Ibuild/syllable-thread/include -Iinclude -msmall-data-limit=0
build/syllable_thread.o: build/syllable-thread/sources.json build/syllable-locker/sources.json ports/syllable/native/thread_runtime.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_THREAD_FLAGS) -Wall -Wextra -c build/syllable-thread/thread.cpp -o $@

build/syllable_thread_runtime.o: ports/syllable/native/thread_runtime.c ports/syllable/native/thread_runtime.h ports/syllable/native/tcb_bootstrap.h build/syllable-thread/sources.json build/syllable-locker/sources.json include/uapi/caribe_thread.h
	$(CC32) $(NATIVE_IPC_FLAGS) -Ibuild/syllable-locker/include -Ibuild/syllable-thread/include -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/syllable_thread_semaphore.o: ports/syllable/native/semaphore.c build/syllable-thread/sources.json build/syllable-native/sources.json include/uapi/caribe_sync.h include/uapi/caribe_thread.h
	$(CC32) $(NATIVE_IPC_FLAGS) -Ibuild/syllable-thread/include -DCARIBE_SYNC_RAW_TCB -DCARIBE_SYNC_NATIVE_CLOCK -msmall-data-limit=0 -c $< -o $@

build/libcaribe-syllable-thread.a: build/syllable_thread.o build/syllable_thread_runtime.o build/syllable_thread_identity.o build/syllable_tcb_bootstrap.o build/syllable_thread_semaphore.o
	$(GRAPHICS_AR) rcsD $@ $^

build/syllable_thread_probe.o: userland/syllable_thread_probe.cpp build/syllable-thread/sources.json build/syllable-locker/sources.json ports/syllable/native/thread_runtime.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_THREAD_FLAGS) -Wall -Wextra -c $< -o $@

build/syllable-thread-probe.elf: build/syllable_thread_probe.o build/native_tcb_tls.o build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_THREAD_FLAGS) -Wl,--gc-sections \
	  build/syllable_thread_probe.o build/native_tcb_tls.o build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a \
	  -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-threadapi.img: build/initrd-locker.img build/syllable-thread-probe.elf

build/syllable-queue/sources.json: scripts/prepare-syllable-queue.py ports/syllable/patches/messagequeue-rv32.patch ports/syllable/COPYING.LIB
	$(PYTHON) scripts/prepare-syllable-queue.py

SYLLABLE_QUEUE_FLAGS = $(SYLLABLE_THREAD_FLAGS) -Ibuild/syllable-queue/include -Ibuild/syllable-message/include -DCARIBE_SYLLABLE_MESSAGE_CORE
build/syllable_queue.o: build/syllable-queue/sources.json build/syllable-message/sources.json build/syllable-locker/sources.json $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_QUEUE_FLAGS) -Wall -Wextra -c build/syllable-queue/messagequeue.cpp -o $@

build/syllable_raw_msgport.o: ports/syllable/native/msgport.c ports/syllable/native/message_io.h build/syllable-thread/sources.json build/syllable-native/sources.json include/uapi/caribe_thread.h include/uapi/caribe_ipc.h
	$(CC32) $(NATIVE_IPC_FLAGS) -Ibuild/syllable-thread/include -DCARIBE_IPC_RAW_THREAD -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/libcaribe-syllable-queue.a: build/syllable_queue.o build/syllable_raw_msgport.o
	$(GRAPHICS_AR) rcsD $@ $^

build/syllable_queue_probe.o: userland/syllable_queue_probe.cpp build/syllable-queue/sources.json build/syllable-thread/sources.json build/syllable-message/sources.json build/syllable-locker/sources.json ports/syllable/native/thread_runtime.h $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_QUEUE_FLAGS) -Wall -Wextra -c $< -o $@

build/syllable-queue-probe.elf: build/syllable_queue_probe.o build/native_tcb_tls.o build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_QUEUE_FLAGS) -Wl,--gc-sections \
	  build/syllable_queue_probe.o build/native_tcb_tls.o build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a \
	  build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-queue.img: build/initrd-threadapi.img build/syllable-queue-probe.elf

HEAP_SYSROOT = build/musl-heap-rv32-sysroot
HEAP_LIBRARY = $(HEAP_SYSROOT)/usr/lib/libc.a
HEAP_WRAP = -Wl,--wrap=malloc,--wrap=calloc,--wrap=realloc,--wrap=free,--wrap=posix_memalign,--wrap=aligned_alloc
$(HEAP_LIBRARY): scripts/build-musl-heap-rv32.ps1 scripts/build-musl-heap-rv32.sh scripts/prepare-musl-heap.py ports/musl/patches/native-heap-rv32.patch
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build-musl-heap-rv32.ps1 -Jobs 2

build/syllable_heap_runtime.o: ports/syllable/native/heap_runtime.c ports/syllable/native/heap_runtime.h include/uapi/caribe_thread.h $(HEAP_LIBRARY)
	$(CC32) $(NATIVE_IPC_FLAGS) $(MUSL_INTERNAL_FLAGS) -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/native_heap_lock_probe.o: userland/native_heap_lock_probe.c ports/syllable/native/heap_runtime.h $(HEAP_LIBRARY)
	$(CC32) $(NATIVE_IPC_FLAGS) $(MUSL_INTERNAL_FLAGS) -msmall-data-limit=0 -Wall -Wextra -c $< -o $@

build/native_heap_probe.o: userland/native_heap_probe.cpp build/syllable-queue/sources.json build/syllable-thread/sources.json build/syllable-message/sources.json build/syllable-locker/sources.json ports/syllable/native/heap_runtime.h $(HEAP_LIBRARY) $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_QUEUE_FLAGS) -Wall -Wextra -c $< -o $@

build/native-heap-probe.elf: build/native_heap_probe.o build/native_heap_lock_probe.o build/syllable_heap_runtime.o build/native_tcb_tls.o build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a $(HEAP_LIBRARY) $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(SYLLABLE_QUEUE_FLAGS) $(HEAP_WRAP) -Wl,--gc-sections \
	  build/native_heap_probe.o build/native_heap_lock_probe.o build/syllable_heap_runtime.o build/native_tcb_tls.o \
	  build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a \
	  -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -o $@

build/initrd-heap.img: build/initrd-queue.img build/native-heap-probe.elf

LOOPER_FLAGS = -include ports/syllable/native/atheos/types.h -Ibuild/syllable-looper/native/include -Ibuild/syllable-looper-runtime/include -Ibuild/syllable-looper/include $(SYLLABLE_QUEUE_FLAGS)
CXX_CONTEXT_WRAP = -Wl,--wrap=_Unwind_Find_FDE,--wrap=__cxa_guard_acquire,--wrap=__cxa_guard_release,--wrap=__cxa_guard_abort
CXX_CONTEXT_OBJECTS = build/native-cxx-context/eh_globals.o build/native-cxx-context/eh_alloc.o build/syllable_cxx_context.o
build/native-cxx-context/eh_globals.o build/native-cxx-context/eh_alloc.o &: scripts/build-native-cxx-context.ps1 scripts/prepare-native-cxx-context.py $(CXX_LIBRARY) $(HEAP_LIBRARY)
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build-native-cxx-context.ps1

build/syllable_cxx_context.o: ports/syllable/native/cxx_context.c ports/syllable/native/cxx_context.h $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-gcc.sh -O2 -ffunction-sections -fdata-sections -Iinclude -Iports/syllable/native -c $< -o $@

build/syllable-looper-runtime/sources.json: scripts/prepare-syllable-looper-runtime.py scripts/prepare-syllable-looper.py ports/syllable/patches/looper-runtime-rv32.patch
	$(PYTHON) scripts/prepare-syllable-looper-runtime.py

build/syllable_runtime_looper.o: build/syllable-looper-runtime/sources.json $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(LOOPER_FLAGS) -c build/syllable-looper-runtime/looper.cpp -o $@
build/syllable_runtime_handler.o: build/syllable-looper-runtime/sources.json $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(LOOPER_FLAGS) -c build/syllable-looper-runtime/handler.cpp -o $@
build/syllable_runtime_filter.o: build/syllable-looper-runtime/sources.json $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(LOOPER_FLAGS) -c build/syllable-looper-runtime/messagefilter.cpp -o $@
build/syllable_looper_runtime.o: ports/syllable/native/looper_runtime.c ports/syllable/native/looper_runtime.h $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-gcc.sh -O2 -ffunction-sections -fdata-sections -Iinclude -Iports/syllable/native -Ibuild/syllable-locker/include -Ibuild/syllable-native/include -c $< -o $@
build/libcaribe-syllable-looper.a: build/syllable_runtime_looper.o build/syllable_runtime_handler.o build/syllable_runtime_filter.o build/syllable_looper_runtime.o
	$(GRAPHICS_AR) rcsD $@ $^
build/syllable_looper_probe.o: userland/syllable_looper_probe.cpp build/syllable-looper-runtime/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(LOOPER_FLAGS) -c $< -o $@
build/syllable-looper-probe.elf: build/syllable_looper_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o build/native_tcb_tls.o build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a $(HEAP_LIBRARY) $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(LOOPER_FLAGS) $(HEAP_WRAP) $(CXX_CONTEXT_WRAP) -Wl,--gc-sections \
	  build/syllable_looper_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o build/native_tcb_tls.o \
	  -Wl,--start-group build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-message.a build/libcaribe-syllable-string.a -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -Wl,--end-group -o $@
build/initrd-looper.img: build/initrd-heap.img build/syllable-looper-probe.elf

MESSENGER_FLAGS = -Ibuild/syllable-messenger/include $(LOOPER_FLAGS) -DCARIBE_SYLLABLE_MESSAGE_DELIVERY
build/syllable-messenger/sources.json: scripts/prepare-syllable-messenger.py ports/syllable/patches/messenger-runtime-rv32.patch build/syllable-message/sources.json
	$(PYTHON) scripts/prepare-syllable-messenger.py
build/syllable_messenger.o: build/syllable-messenger/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(MESSENGER_FLAGS) -c build/syllable-messenger/messenger.cpp -o $@
build/syllable_delivery_message.o: build/syllable-messenger/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(MESSENGER_FLAGS) -c build/syllable-messenger/message.cpp -o $@
build/libcaribe-syllable-messenger.a: build/syllable_messenger.o build/syllable_delivery_message.o
	$(GRAPHICS_AR) rcsD $@ $^
build/syllable_messenger_probe.o: userland/syllable_messenger_probe.cpp build/syllable-messenger/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(MESSENGER_FLAGS) -c $< -o $@
build/syllable-messenger-probe.elf: build/syllable_messenger_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o build/libcaribe-syllable-messenger.a build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a $(HEAP_LIBRARY) $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(MESSENGER_FLAGS) $(HEAP_WRAP) $(CXX_CONTEXT_WRAP) -Wl,--gc-sections \
	  build/syllable_messenger_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o \
	  -Wl,--start-group build/libcaribe-syllable-messenger.a build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -Wl,--end-group -o $@
build/initrd-messenger.img: build/initrd-looper.img build/syllable-messenger-probe.elf

VARIANT_FLAGS = -Ibuild/syllable-variant/include $(MESSENGER_FLAGS) -DCARIBE_SYLLABLE_MESSAGE_VARIANT
build/syllable-variant/sources.json: scripts/prepare-syllable-variant.py ports/syllable/patches/variant-runtime-rv32.patch build/syllable-messenger/sources.json
	$(PYTHON) scripts/prepare-syllable-variant.py
build/syllable_variant.o: build/syllable-variant/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(VARIANT_FLAGS) -c build/syllable-variant/variant.cpp -o $@
build/syllable_variant_message.o: build/syllable-variant/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(VARIANT_FLAGS) -c build/syllable-variant/message.cpp -o $@
build/libcaribe-syllable-variant.a: build/syllable_variant.o build/syllable_variant_message.o
	$(GRAPHICS_AR) rcsD $@ $^
build/syllable_variant_probe.o: userland/syllable_variant_probe.cpp build/syllable-variant/sources.json $(CXX_LIBRARY) $(HEAP_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(VARIANT_FLAGS) -c $< -o $@
build/syllable-variant-probe.elf: build/syllable_variant_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o build/libcaribe-syllable-variant.a build/libcaribe-syllable-messenger.a build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a $(HEAP_LIBRARY) $(CXX_LIBRARY)
	CARIBE_MUSL_SYSROOT=$(CURDIR)/$(HEAP_SYSROOT) bash scripts/riscv32-musl-cxx.sh $(VARIANT_FLAGS) $(HEAP_WRAP) $(CXX_CONTEXT_WRAP) -Wl,--wrap=_Znaj,--gc-sections \
	  build/syllable_variant_probe.o $(CXX_CONTEXT_OBJECTS) build/syllable_heap_runtime.o \
	  -Wl,--start-group build/libcaribe-syllable-variant.a build/libcaribe-syllable-messenger.a build/libcaribe-syllable-looper.a build/libcaribe-syllable-queue.a build/libcaribe-syllable-thread.a build/libcaribe-syllable-string.a -L$(CXX_SYSROOT)/lib/rv32imac/ilp32 -lstdc++ -Wl,--end-group -o $@
build/initrd-variant.img: build/initrd-messenger.img build/syllable-variant-probe.elf

.PHONY: audit-syllable-clients audit-syllable-server
audit-syllable-clients:
	$(PYTHON) scripts/audit-syllable-client-compile.py --native-platform
audit-syllable-server:
	$(PYTHON) scripts/audit-syllable-server-compile.py

FREETYPE_LIBRARY = build/freetype-rv32-sysroot/usr/lib/libfreetype.a
FREETYPE_FLAGS = $(NATIVE_IPC_FLAGS) -Ibuild/freetype-rv32-sysroot/usr/include/freetype2

$(FREETYPE_LIBRARY): scripts/prepare-font-deps.py scripts/build-freetype-rv32.ps1
	powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build-freetype-rv32.ps1

build/font-sources.json: scripts/prepare-font-deps.py
	$(PYTHON) $<

build/freetype_probe.o: userland/freetype_probe.c $(FREETYPE_LIBRARY) build/syllable-native/sources.json
	$(CC32) $(FREETYPE_FLAGS) -Wall -Wextra -c $< -o $@

build/freetype-probe.elf: build/freetype_probe.o $(FREETYPE_LIBRARY) build/libcaribe-syllable-native.a $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< $(FREETYPE_LIBRARY) build/libcaribe-syllable-native.a -L$(MUSL_SYSROOT)/usr/lib \
	  -Wl,--start-group -lc -lm -lgcc -Wl,--end-group $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-fonts.img: build/initrd-sync.img build/freetype-probe.elf build/font-sources.json ports/freetype/NOTICE.md

build/graphical_init.o: private CFLAGS32 += -DCARIBE_GRAPHICAL_INIT
build/interactive_init.o build/graphical_init.o: userland/interactive_init.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/interactive_init.elf build/graphical_init.elf: build/%.elf: build/%.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/pipeline_producer.o: userland/pipeline_producer.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/pipeline_producer.elf: build/pipeline_producer.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/pipeline_consumer.o: userland/pipeline_consumer.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/pipeline_consumer.elf: build/pipeline_consumer.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/pipeline_sigpipe.o: userland/pipeline_sigpipe.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/pipeline_sigpipe.elf: build/pipeline_sigpipe.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/jobctl_wait.o: userland/jobctl_wait.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/jobctl_wait.elf: build/jobctl_wait.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/memfd_probe.o: include/uapi/caribe_graphics.h
build/clock_probe.o: include/uapi/caribe_thread.h
build/cpu1_probe.o build/exec_banks.o build/exec_frame.o build/pty_probe.o build/caribe_tools.o build/desktop_abi_probe.o build/clock_probe.o build/local_socket_probe.o build/local_rights_probe.o build/memfd_probe.o build/event_probe.o build/work_probe.o build/watch_probe.o build/date.o: build/%.o: userland/%.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/cpu1_probe.elf build/exec_banks.elf build/exec_frame.elf build/pty_probe.elf build/caribe_tools.elf build/desktop_abi_probe.elf build/clock_probe.elf build/local_socket_probe.elf build/local_rights_probe.elf build/memfd_probe.elf build/event_probe.elf build/work_probe.elf build/watch_probe.elf build/date.elf: build/%.elf: build/%.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate14_stress.elf: build/userland/gate14_stress.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x3c000 -Wl,--no-relax $< -o $@

build/gate14_worker.elf: build/userland/gate14_worker.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x3e000 -Wl,--no-relax $< -o $@

build/gate15_process_stress.o: userland/gate15_process_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_process_stress.elf: build/gate15_process_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate15_worker.elf: build/userland/gate15_worker.S.o
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdlib -static -Wl,-Ttext=0x40000 -Wl,--no-relax $< -o $@

build/gate15_pipe_stress.o: userland/gate15_pipe_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_pipe_stress.elf: build/gate15_pipe_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate15_signal_stress.o: userland/gate15_signal_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_signal_stress.elf: build/gate15_signal_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate15_pipeline_stress.o: userland/gate15_pipeline_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_pipeline_stress.elf: build/gate15_pipeline_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate15_batch_stress.o: userland/gate15_batch_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_batch_stress.elf: build/gate15_batch_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/gate15_tty_stress.o: userland/gate15_tty_stress.c $(MUSL_SYSROOT)/usr/lib/libc.a
	@mkdir -p $(dir $@)
	$(CC32) $(CFLAGS32) -nostdinc -I$(MUSL_SYSROOT)/usr/include \
	  -ffunction-sections -fdata-sections -c $< -o $@

build/gate15_tty_stress.elf: build/gate15_tty_stress.o $(MUSL_SYSROOT)/usr/lib/libc.a
	$(CC32) -march=$(ARCH32) -mabi=ilp32 -nostdlib -static \
	  -Wl,--gc-sections -Wl,--no-relax -Wl,-e,_start \
	  $(MUSL_SYSROOT)/usr/lib/crt1.o $(MUSL_SYSROOT)/usr/lib/crti.o \
	  $< -L$(MUSL_SYSROOT)/usr/lib -lc -lgcc \
	  $(MUSL_SYSROOT)/usr/lib/crtn.o -o $@

build/initrd-raster.img: build/initrd.img build/syllable-server-raster/syllable-raster-probe.elf
build/initrd-session.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-session/appserver.elf build/syllable-server-session/syllable-session-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT)
build/initrd-peer.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-peer/appserver.elf build/syllable-server-peer/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT)
build/initrd-app.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-app/appserver.elf build/syllable-server-app/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT) build/syllable-server-app/syllable-app-probe.elf build/syllable-server-app/locale.fixture
build/initrd-type.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-type/appserver.elf build/syllable-server-type/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT) build/syllable-server-type/syllable-app-probe.elf build/syllable-server-type/locale.fixture build/syllable-server-type/syllable-type-probe.elf
build/initrd-window.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-window/appserver.elf build/syllable-server-window/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT) build/syllable-server-window/syllable-app-probe.elf build/syllable-server-window/locale.fixture build/syllable-server-window/syllable-type-probe.elf build/syllable-server-window/syllable-window-probe.elf
build/initrd-widget.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-widget/appserver.elf build/syllable-server-widget/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT) build/syllable-server-widget/syllable-app-probe.elf build/syllable-server-widget/locale.fixture build/syllable-server-widget/syllable-type-probe.elf build/syllable-server-widget/syllable-widget-probe.elf build/syllable-server-widget/syllable-window-probe.elf
CARIBE_TOOLS := ls cat wc head uname clear printenv id sleep tty
build/caribe-tools.elf: build/caribe_tools.elf
	$(OBJCOPY32) --strip-all $< $@

build/date-utc.elf: build/date.elf
	$(OBJCOPY32) --strip-all $< $@

build/initrd-tools.img build/initrd-terminal.img build/initrd-studio.img: build/date-utc.elf
build/initrd-tools.img: Makefile build/initrd.img build/caribe-tools.elf build/desktop_abi_probe.elf build/clock_probe.elf
build/initrd-local.img: Makefile build/initrd.img build/local_socket_probe.elf build/local_rights_probe.elf
build/backbuffer-probe.elf: userland/backbuffer_probe.cpp ports/syllable/server-native/caribe_peer.cpp \
  ports/syllable/server-native/caribe_peer.h ports/syllable/server-native/caribe_surface.h \
  include/uapi/caribe_area.h include/uapi/caribe_ipc.h include/uapi/caribe_thread.h \
  build/syllable_raw_msgport.o $(MUSL_SYSROOT)/usr/lib/libc.a $(CXX_LIBRARY)
	bash scripts/riscv32-musl-cxx.sh $(CXX_RUNTIME_FLAGS) -fno-exceptions -fno-rtti \
	  -Iinclude -Iports/syllable/native -Ibuild/syllable-native/include -Iports/syllable/server-native \
	  -Wl,--gc-sections userland/backbuffer_probe.cpp ports/syllable/server-native/caribe_peer.cpp \
	  build/syllable_raw_msgport.o -o $@

build/initrd-buffer.img: Makefile build/initrd.img build/backbuffer-probe.elf

build/initrd-shared.img: Makefile build/initrd.img build/memfd_probe.elf
build/work_probe.o build/watch_probe.o: include/uapi/caribe_work.h
build/initrd-watch.img: Makefile build/initrd.img build/watch_probe.elf LICENSE
build/initrd-work.img: Makefile build/initrd.img build/work_probe.elf LICENSE
build/initrd-events.img: Makefile build/initrd.img build/event_probe.elf
build/initrd-pty.img: build/initrd.img build/pty_probe.elf
build/initrd-pool.img: build/initrd.img build/exec_banks.elf build/exec_frame.elf
PREF_IMAGES := build/initrd-preferences.img build/initrd-graphical.img
WORK_IMAGES := build/initrd-writer.img $(PREF_IMAGES)
STUDIO_IMAGES := build/initrd-studio.img $(WORK_IMAGES)
build/initrd-graphical.img: build/graphical_init.elf userland/stage1/etc/caribe/graphical.conf
$(PREF_IMAGES): $(addprefix build/syllable-apps/session/,DesktopPrefs-session.elf Curve.png Dark.png)
$(WORK_IMAGES): build/syllable-apps/session/WorkBrowser-session.elf
$(STUDIO_IMAGES): build/syllable-apps/session/AEdit-session.elf
$(STUDIO_IMAGES) build/initrd-terminal.img: Makefile build/syllable-apps/session/Terminal.elf build/caribe-tools.elf
$(STUDIO_IMAGES) build/initrd-terminal.img build/initrd-dock.img: $(addprefix build/syllable-apps/session/,Dock-session.elf About.elf)

$(STUDIO_IMAGES) build/initrd-terminal.img build/initrd-dock.img build/initrd-desktop.img: $(addprefix build/syllable-apps/session/,Desktop-session.elf session.elf American) build/exec_banks.elf NOTICE.md LICENSE build/initrd.img build/syllable-apps/FileBrowser-session.elf build/syllable-apps/session/appserver.elf build/syllable-png-frontier/locale.fixture ports/syllable/server-native/appserver.conf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT)
build/initrd-browser.img: build/initrd.img build/syllable-apps/FileBrowser-session.elf build/syllable-apps/appserver.elf build/syllable-png-frontier/locale.fixture ports/syllable/server-native/appserver.conf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT)
build/initrd-png.img: build/initrd.img $(addprefix build/syllable-png-frontier/filebrowser/,gallery-session.elf png-session.elf resource-session.elf resource-reader.elf) build/syllable-png-frontier/appserver.elf build/syllable-png-frontier/locale.fixture ports/syllable/server-native/appserver.conf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT)
build/initrd-resources.img: build/initrd.img $(addprefix build/syllable-filebrowser-frontier/filebrowser/,resource-session.elf resource-reader.elf)
build/initrd-label.img: ports/syllable/server-native/appserver.conf build/initrd.img build/syllable-server-label/appserver.elf build/syllable-server-label/syllable-peer-probe.elf $(addprefix third_party/ttf-bitstream-vera-1.10/,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT) build/syllable-server-label/syllable-app-probe.elf build/syllable-server-label/locale.fixture build/syllable-server-label/syllable-type-probe.elf build/syllable-server-label/syllable-widget-probe.elf build/syllable-server-label/syllable-window-probe.elf build/syllable-server-label/syllable-about.elf

build/initrd-display.img: build/initrd.img build/syllable-server-display/syllable-display-probe.elf

build/initrd-buffer.img build/initrd-watch.img build/initrd-work.img build/initrd-events.img build/initrd-shared.img build/initrd-local.img build/initrd-tools.img build/initrd-limits.img build/initrd-pool.img build/initrd-pty.img $(STUDIO_IMAGES) build/initrd-terminal.img build/initrd-dock.img build/initrd-desktop.img build/initrd-browser.img build/initrd-png.img build/initrd-resources.img build/initrd-label.img build/initrd-widget.img build/initrd-window.img build/initrd-type.img build/initrd-app.img build/initrd-peer.img build/initrd-session.img build/initrd-display.img build/initrd-raster.img build/initrd.img build/initrd-cxx.img build/initrd-syllable.img build/initrd-message.img build/initrd-sync.img build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(MUSL_PROBE_ELF) $(INTERACTIVE_INIT_ELF) $(PIPELINE_PRODUCER_ELF) $(PIPELINE_CONSUMER_ELF) $(PIPELINE_SIGPIPE_ELF) $(JOBCTL_WAIT_ELF) $(CPU1_PROBE_ELF) $(GATE14_STRESS_ELF) $(GATE14_WORKER_ELF) $(GATE15_PROCESS_STRESS_ELF) $(GATE15_WORKER_ELF) $(GATE15_PIPE_STRESS_ELF) $(GATE15_SIGNAL_STRESS_ELF) $(GATE15_PIPELINE_STRESS_ELF) $(GATE15_BATCH_STRESS_ELF) $(GATE15_TTY_STRESS_ELF) $(PROCESS_EXIT7_ELF) $(PROCESS_TWO_TASK_ELF) $(PROCESS_FORK_VM_ELF) $(PROCESS_FD_PARENT_ELF) $(PROCESS_FD_EXEC_ELF) $(PROCESS_EXEC_PARENT_ELF) $(PROCESS_EXEC_CHILD_ELF) $(PROCESS_EXEC_BADINTERP_ELF) $(PROCESS_WAIT_PARENT_ELF) $(PROCESS_SIGNAL_PARENT_ELF) $(PROCESS_SIGNAL_SELF_ELF) $(PROCESS_TTY_INPUT_ELF) $(MUSL_SYSROOT)/usr/lib/libc.a $(BASH_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  sbin/interactive-init=$(if $(filter build/initrd-graphical.img,$@),build/graphical_init.elf,$(INTERACTIVE_INIT_ELF)) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/musl-probe=$(MUSL_PROBE_ELF) \
	  bin/syllable-component=build/syllable-component.elf \
	  bin/caribe-session=build/caribe-session.elf \
	  $(if $(filter build/initrd-raster.img,$@),bin/syllable-raster-probe=build/syllable-server-raster/syllable-raster-probe.elf) \
	  $(if $(filter build/initrd-session.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-session/appserver.elf bin/syllable-session-probe=build/syllable-server-session/syllable-session-probe.elf $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-peer.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-peer/appserver.elf bin/syllable-peer-probe=build/syllable-server-peer/syllable-peer-probe.elf $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-app.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-app/appserver.elf bin/syllable-peer-probe=build/syllable-server-app/syllable-peer-probe.elf bin/syllable-app-probe=build/syllable-server-app/syllable-app-probe.elf app-test/Settings/System/Locale=build/syllable-server-app/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-type.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-type/appserver.elf bin/syllable-peer-probe=build/syllable-server-type/syllable-peer-probe.elf bin/syllable-app-probe=build/syllable-server-type/syllable-app-probe.elf bin/syllable-type-probe=build/syllable-server-type/syllable-type-probe.elf app-test/Settings/System/Locale=build/syllable-server-type/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-window.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-window/appserver.elf bin/syllable-peer-probe=build/syllable-server-window/syllable-peer-probe.elf bin/syllable-app-probe=build/syllable-server-window/syllable-app-probe.elf bin/syllable-type-probe=build/syllable-server-window/syllable-type-probe.elf bin/syllable-window-probe=build/syllable-server-window/syllable-window-probe.elf app-test/Settings/System/Locale=build/syllable-server-window/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-widget.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-widget/appserver.elf bin/syllable-peer-probe=build/syllable-server-widget/syllable-peer-probe.elf bin/syllable-app-probe=build/syllable-server-widget/syllable-app-probe.elf bin/syllable-type-probe=build/syllable-server-widget/syllable-type-probe.elf bin/syllable-window-probe=build/syllable-server-widget/syllable-window-probe.elf bin/syllable-widget-probe=build/syllable-server-widget/syllable-widget-probe.elf app-test/Settings/System/Locale=build/syllable-server-widget/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-tools.img,$@),tests/desktop-abi=build/desktop_abi_probe.elf tests/clock=build/clock_probe.elf) \
	  $(if $(filter build/initrd-tools.img $(STUDIO_IMAGES) build/initrd-terminal.img,$@),bin/date=build/date-utc.elf) \
	  $(if $(filter build/initrd-tools.img $(STUDIO_IMAGES) build/initrd-terminal.img,$@),$(foreach tool,$(CARIBE_TOOLS),bin/$(tool)=build/caribe-tools.elf)) \
	  $(if $(filter build/initrd-limits.img,$@),tests/limits=build/native-limits-probe.elf bin/native-sync-probe=build/native-sync-probe.elf) \
	  $(if $(filter build/initrd-local.img,$@),tests/rights=build/local_rights_probe.elf tests/unix=build/local_socket_probe.elf) \
	  $(if $(filter build/initrd-buffer.img,$@),tests/buffer=build/backbuffer-probe.elf) \
	  $(if $(filter build/initrd-shared.img,$@),tests/memfd=build/memfd_probe.elf) \
	  $(if $(filter build/initrd-watch.img,$@),home/guest/Desktop/Documents/LICENSE=LICENSE tests/watch=build/watch_probe.elf) \
	  $(if $(filter build/initrd-work.img,$@),home/guest/Desktop/Documents/LICENSE=LICENSE tests/work=build/work_probe.elf) \
	  $(if $(filter build/initrd-events.img,$@),tests/events=build/event_probe.elf) \
	  $(if $(filter build/initrd-pty.img,$@),tests/pty=build/pty_probe.elf) \
	  $(if $(filter build/initrd-pool.img,$@),tests/exec-frame=build/exec_frame.elf tests/exec-banks=build/exec_banks.elf) \
	  $(if $(filter $(STUDIO_IMAGES) build/initrd-terminal.img,$@),bin/Terminal=build/syllable-apps/session/Terminal.elf) \
	  $(if $(filter $(STUDIO_IMAGES),$@),bin/AEdit=build/syllable-apps/session/AEdit-session.elf) \
	  $(if $(filter $(STUDIO_IMAGES) build/initrd-terminal.img build/initrd-dock.img,$@),bin/Dock=build/syllable-apps/session/Dock-session.elf bin/About=build/syllable-apps/session/About.elf) \
	  $(if $(filter $(STUDIO_IMAGES) build/initrd-terminal.img build/initrd-dock.img build/initrd-desktop.img,$@),system/keymaps/American=build/syllable-apps/session/American tests/exec-banks=build/exec_banks.elf system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-apps/session/appserver.elf bin/Desktop=build/syllable-apps/session/Desktop-session.elf bin/SyllableSession=build/syllable-apps/session/session.elf home/guest/Desktop/CaribeOS/os-release=userland/stage1/etc/os-release home/guest/Desktop/CaribeOS/caribe-release=userland/stage1/etc/caribe-release home/guest/Desktop/Documents/NOTICE.md=NOTICE.md home/guest/Desktop/Documents/LICENSE=LICENSE bin/FileBrowser=$(if $(filter $(WORK_IMAGES),$@),build/syllable-apps/session/WorkBrowser-session.elf,build/syllable-apps/FileBrowser-session.elf) app-test/Settings/System/Locale=build/syllable-png-frontier/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter $(PREF_IMAGES),$@),bin/DesktopPrefs=build/syllable-apps/session/DesktopPrefs-session.elf $(foreach image,Curve.png Dark.png,system/resources/wallpapers/$(image)=build/syllable-apps/session/$(image))) \
	  $(if $(filter build/initrd-browser.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-apps/appserver.elf bin/FileBrowser=build/syllable-apps/FileBrowser-session.elf app-test/Settings/System/Locale=build/syllable-png-frontier/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-png.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-png-frontier/appserver.elf bin/syllable-gallery=build/syllable-png-frontier/filebrowser/gallery-session.elf app-test/Settings/System/Locale=build/syllable-png-frontier/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font)) bin/syllable-png=build/syllable-png-frontier/filebrowser/png-session.elf bin/resource-reader=build/syllable-png-frontier/filebrowser/resource-session.elf bin/resource-other=build/syllable-png-frontier/filebrowser/resource-reader.elf) \
	  $(if $(filter build/initrd-resources.img,$@),bin/resource-reader=build/syllable-filebrowser-frontier/filebrowser/resource-session.elf bin/resource-other=build/syllable-filebrowser-frontier/filebrowser/resource-reader.elf) \
	  $(if $(filter build/initrd-label.img,$@),system/config/appserver=ports/syllable/server-native/appserver.conf bin/appserver=build/syllable-server-label/appserver.elf bin/syllable-peer-probe=build/syllable-server-label/syllable-peer-probe.elf bin/syllable-app-probe=build/syllable-server-label/syllable-app-probe.elf bin/syllable-type-probe=build/syllable-server-label/syllable-type-probe.elf bin/syllable-window-probe=build/syllable-server-label/syllable-window-probe.elf bin/syllable-widget-probe=build/syllable-server-label/syllable-widget-probe.elf bin/syllable-about=build/syllable-server-label/syllable-about.elf app-test/Settings/System/Locale=build/syllable-server-label/locale.fixture $(foreach font,Vera.ttf VeraBd.ttf VeraMono.ttf COPYRIGHT.TXT,system/fonts/$(font)=third_party/ttf-bitstream-vera-1.10/$(font))) \
	  $(if $(filter build/initrd-display.img,$@),bin/syllable-display-probe=build/syllable-server-display/syllable-display-probe.elf) \
	  bin/private-vm-probe=build/private-vm-probe.elf \
	  bin/native-ipc-probe=build/native-ipc-probe.elf \
	  bin/native-area-probe=build/native-area-probe.elf \
	  $(if $(filter build/initrd-cxx.img build/initrd-syllable.img build/initrd-message.img build/initrd-sync.img build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/cxx-runtime-probe=build/cxx-runtime-probe.elf) \
	  $(if $(filter build/initrd-syllable.img build/initrd-message.img build/initrd-sync.img build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-string-probe=build/syllable-string-probe.elf) \
	  $(if $(filter build/initrd-message.img build/initrd-sync.img build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-message-probe=build/syllable-message-probe.elf) \
	  $(if $(filter build/initrd-sync.img build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-sync-probe=build/native-sync-probe.elf) \
	  $(if $(filter build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-thread-probe=build/native-thread-probe.elf) \
	  $(if $(filter build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-futex-probe=build/native-futex-probe.elf) \
	  $(if $(filter build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-tcb-probe=build/native-tcb-probe.elf) \
	  $(if $(filter build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-locker-probe=build/native-locker-probe.elf) \
	  $(if $(filter build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-thread-probe=build/syllable-thread-probe.elf) \
	  $(if $(filter build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-queue-probe=build/syllable-queue-probe.elf) \
	  $(if $(filter build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/native-heap-probe=build/native-heap-probe.elf) \
	  $(if $(filter build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-looper-probe=build/syllable-looper-probe.elf) \
	  $(if $(filter build/initrd-messenger.img build/initrd-variant.img,$@),bin/syllable-messenger-probe=build/syllable-messenger-probe.elf) \
	  $(if $(filter build/initrd-variant.img,$@),bin/syllable-variant-probe=build/syllable-variant-probe.elf) \
	  $(if $(filter build/initrd-fonts.img build/initrd-threads.img build/initrd-futex.img build/initrd-tcb.img build/initrd-locker.img build/initrd-threadapi.img build/initrd-queue.img build/initrd-heap.img build/initrd-looper.img build/initrd-messenger.img build/initrd-variant.img,$@),bin/freetype-probe=build/freetype-probe.elf \
	    usr/share/fonts/vera/Vera.ttf=third_party/ttf-bitstream-vera-1.10/Vera.ttf \
	    usr/share/fonts/vera/VeraBd.ttf=third_party/ttf-bitstream-vera-1.10/VeraBd.ttf \
	    usr/share/fonts/vera/VeraMono.ttf=third_party/ttf-bitstream-vera-1.10/VeraMono.ttf \
	    usr/share/fonts/vera/COPYRIGHT.TXT=third_party/ttf-bitstream-vera-1.10/COPYRIGHT.TXT \
	    usr/share/licenses/freetype/LICENSE.TXT=third_party/freetype-2.15.0/LICENSE.TXT \
	    usr/share/licenses/freetype/FTL.TXT=third_party/freetype-2.15.0/docs/FTL.TXT \
	    usr/share/licenses/freetype/NOTICE.md=ports/freetype/NOTICE.md \
	    usr/share/licenses/freetype/BDF.txt=third_party/freetype-2.15.0/src/bdf/README \
	    usr/share/licenses/freetype/PCF.txt=third_party/freetype-2.15.0/src/pcf/README \
	    usr/share/licenses/freetype/zlib.h=third_party/freetype-2.15.0/src/gzip/zlib.h \
	    usr/share/licenses/freetype/hb-script-list.h=third_party/freetype-2.15.0/src/autofit/hb-script-list.h) \
	  etc/caribe/session.conf=userland/stage1/etc/caribe/$(if $(filter build/initrd-graphical.img,$@),graphical,session).conf \
	  bin/pipeline-producer=$(PIPELINE_PRODUCER_ELF) \
	  bin/pipeline-consumer=$(PIPELINE_CONSUMER_ELF) \
	  bin/pipeline-sigpipe=$(PIPELINE_SIGPIPE_ELF) \
	  bin/jobctl-wait=$(JOBCTL_WAIT_ELF) \
	  bin/cpu1-probe=$(CPU1_PROBE_ELF) \
	  bin/gate14-stress=$(GATE14_STRESS_ELF) \
	  bin/gate14-worker=$(GATE14_WORKER_ELF) \
	  bin/gate15-process=$(GATE15_PROCESS_STRESS_ELF) \
	  bin/gate15-worker=$(GATE15_WORKER_ELF) \
	  bin/gate15-pipes=$(GATE15_PIPE_STRESS_ELF) \
	  bin/gate15-signals=$(GATE15_SIGNAL_STRESS_ELF) \
	  bin/gate15-pipelines=$(GATE15_PIPELINE_STRESS_ELF) \
	  bin/gate15-batches=$(GATE15_BATCH_STRESS_ELF) \
	  bin/gate15-tty=$(GATE15_TTY_STRESS_ELF) \
	  bin/process-exit7=$(PROCESS_EXIT7_ELF) \
	  bin/process-two-task=$(PROCESS_TWO_TASK_ELF) \
	  bin/process-fork-vm=$(PROCESS_FORK_VM_ELF) \
	  bin/process-fd-parent=$(PROCESS_FD_PARENT_ELF) \
	  bin/process-fd-exec=$(PROCESS_FD_EXEC_ELF) \
	  bin/process-exec-parent=$(PROCESS_EXEC_PARENT_ELF) \
	  bin/process-exec-child=$(PROCESS_EXEC_CHILD_ELF) \
	  bin/process-exec-badinterp=$(PROCESS_EXEC_BADINTERP_ELF) \
	  bin/process-wait-parent=$(PROCESS_WAIT_PARENT_ELF) \
	  bin/process-signal-parent=$(PROCESS_SIGNAL_PARENT_ELF) \
	  bin/process-signal-self=$(PROCESS_SIGNAL_SELF_ELF) \
	  bin/process-tty-input=$(PROCESS_TTY_INPUT_ELF) \
	  bin/bash=$(BASH_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  etc/passwd=userland/stage1/etc/passwd \
	  etc/group=userland/stage1/etc/group \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/lib/process-fd-fixture=userland/stage1/usr/lib/process-fd-fixture \
	  usr/lib/bash-smoke.sh=userland/stage1/usr/lib/bash-smoke.sh \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_badver.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BADVER_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BADVER_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_badmainversym.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BADMAINVERSYM_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BADMAINVERSYM_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_badversym.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_BADVERSYM_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_BADVERSYM_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_noversym.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_NOVERSYM_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_NOVERSYM_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_sysv_badversym.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_SYSV_BADVERSYM_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_SYSV_BADVERSYM_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

build/initrd_badvername.img: $(INIT_ELF) $(CARIBED_ELF) $(CARIBECTL_ELF) $(INTERP_PROBE_ELF) $(DYNAMIC_PROBE_ELF) $(DYNAMIC_BIAS_PROBE_ELF) $(LD_CARIBE_ELF) $(LIBCARIBE_PROBE_ELF) $(LIBCARIBE_EXTRA_ELF) $(LIBCARIBE_CHAIN_ELF) $(LIBCARIBE_BUCKETS_BADVERNAME_ELF) scripts/make-newc-initrd.py $(STAGE1_FILES)
	@mkdir -p $(dir $@)
	$(PYTHON) scripts/make-newc-initrd.py $@ \
	  init=$(INIT_ELF) \
	  sbin/init=$(CARIBED_ELF) \
	  sbin/caribed=$(CARIBED_ELF) \
	  bin/caribectl=$(CARIBECTL_ELF) \
	  bin/interp-probe=$(INTERP_PROBE_ELF) \
	  bin/dynamic-probe=$(DYNAMIC_PROBE_ELF) \
	  bin/dynamic-bias-probe=$(DYNAMIC_BIAS_PROBE_ELF) \
	  lib/ld-caribe-rv32.so.1=$(LD_CARIBE_ELF) \
	  lib/libcaribe-probe.so.1=$(LIBCARIBE_PROBE_ELF) \
	  lib/libcaribe-extra.so.1=$(LIBCARIBE_EXTRA_ELF) \
	  lib/libcaribe-chain.so.1=$(LIBCARIBE_CHAIN_ELF) \
	  lib/libcaribe-buckets.so.1=$(LIBCARIBE_BUCKETS_BADVERNAME_ELF) \
	  etc/os-release=userland/stage1/etc/os-release \
	  etc/caribe-release=userland/stage1/etc/caribe-release \
	  caribe/stage1.manifest=userland/stage1/caribe/stage1.manifest \
	  usr/lib/caribe.note=userland/stage1/usr/lib/caribe.note \
	  usr/bin/dynamic-script=userland/stage1/usr/bin/dynamic-script

run: all
	bash scripts/qemu-rv32.sh

run_sbi: all
	bash scripts/qemu-rv32-sbi.sh

dtb:
	bash scripts/dump-dtb.sh

clean:
	rm -rf build
	rm -f mfw/virt_dtb.c

.PHONY: all kernel_entry musl_rv32 bash_rv32 hfs_kernel hfs_initrd smoke_sbi smoke_sbi_with_initrd boot_stage1 boot_stage1_process_gate_2 boot_stage1_process_gate_2_smp boot_stage1_process_gate_3 boot_stage1_process_gate_3_smp boot_stage1_process_gate_4 boot_stage1_process_gate_4_smp boot_stage1_process_gate_5 boot_stage1_process_gate_5_smp boot_stage1_process_gate_6 boot_stage1_process_gate_6_smp boot_stage1_process_gate_7 boot_stage1_process_gate_7_smp boot_stage1_process_gate_7_only boot_stage1_process_gate_7_only_smp boot_stage1_process_gate_8 boot_stage1_process_gate_8_smp boot_stage1_process_gate_8_only boot_stage1_process_gate_8_only_smp boot_stage1_process_gate_9 boot_stage1_process_gate_9_smp boot_stage1_process_gate_9_only boot_stage1_process_gate_9_only_smp boot_stage1_process_gate_10_only boot_stage1_process_gate_10_only_smp boot_stage1_process_gate_11 boot_stage1_process_gate_11_smp boot_stage1_process_gate_12 boot_stage1_process_gate_12_smp boot_stage1_process_gate_13 boot_stage1_process_gate_13_smp boot_stage1_process_gate_14 boot_stage1_process_gate_14_stress boot_stage1_process_gate_15 boot_stage1_process_gate_15_smp boot_stage1_smp boot_stage1_smp_gate_a boot_stage1_smp_gate_b boot_stage1_smp_gate_c boot_stage1_smp_gate_d boot_stage1_smp_gate_e boot_stage1_smp_gate_f boot_stage1_badver_expected_fail boot_stage1_badmainversym_expected_fail boot_stage1_badversym_expected_fail boot_stage1_noversym_expected_fail boot_stage1_sysv_badversym_expected_fail boot_stage1_badvername_expected_fail dtb run run_sbi clean
