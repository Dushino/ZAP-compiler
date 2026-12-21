# 65c02 experimental compiler

APPNAME=p1
LIBDIR=lib
SRC1DIR=src1
SRC2DIR=src2
OBJDIR=obj
BINDIR=out

USBDEVICE=/dev/serial/by-id/usb-1a86_USB_Serial-if00-port0

# compiler and linekr options
ZC   = python3 compiler.py
CL   = cl65
CC   = cc65
AS   = ca65
LD   = ld65
DA   = da65
SIM  = 6502_simulator

# main
APPDIR 		=  $(APPNAME)
APPSRC1DIR 	=  $(APPDIR)/$(SRC1DIR)
APPSRC1 	=  $(APPSRC1DIR)/$(APPNAME).zap
APPSRC2DIR 	=  $(APPDIR)/$(SRC2DIR)
APPSRC 		=  $(APPSRC2DIR)/$(APPNAME).s
APPOBJDIR 	=  $(APPDIR)/$(OBJDIR)
APPOBJ 		=  $(APPOBJDIR)/$(APPNAME).o
APPBINDIR 	=  $(APPDIR)/$(BINDIR)
APPBIN 		:= $(APPBINDIR)/$(APPNAME)
LIBDIR      =  lib
TEST_REPORT_FILE = tests_report.txt

ATARI_CPU = 6502
ATARI_AS_OPTS = -I $(LIBDIR) -t none --cpu $(ATARI_CPU) -g
ATARI_LD_OPTS = -Ln $(APPBINDIR)/$(APPNAME).lbl

SBC_CPU   = w65c02
SBC_AS_OPTS  = -I $(LIBDIR) -t none --cpu $(SBC_CPU) -g
SBC_LD_OPTS = -Ln $(APPBINDIR)/$(APPNAME).lbl


# Rules
.PHONY:	all clean sbc atari tests test


all: atari 

upload: sbc
	@./upload.sh $(BINDIR)/$(APPNAME).s19 $(USBDEVICE)

run: atari
	atari800 -basic $(APPBIN).com

atari: compile_atari
	$(AS) $(ATARI_AS_OPTS) $(LIBDIR)/atari/exehdr.s -o $(APPOBJDIR)/exehdr.o
	$(LD) -C cfg/my_atari.cfg $(ATARI_LD_OPTS) $(APPOBJ) $(APPOBJDIR)/exehdr.o  -o $(APPBIN).com	
	dd if=$(APPBIN).com of=$(APPBIN).cut bs=6 skip=1
	$(DA) --cpu $(ATARI_CPU) --multi-pass --start-addr $4006 --comments 3 --hexoffs --verbose --verbose  $(APPBIN).cut > $(APPBIN).da65


compile_atari: 
	@mkdir -p $(APPSRC2DIR) $(APPOBJDIR) $(APPBINDIR)	
	$(ZC) -6502 $(APPSRC1) -o $(APPSRC)
	$(AS) $(ATARI_AS_OPTS) $(APPSRC) -o $(APPOBJ)


upload: sbc

sbc: compile_sbc
	$(AS) $(SBC_AS_OPTS) $(LIBDIR)/atari/exehdr.s -o $(APPOBJDIR)/exehdr.o
	$(LD) -C cfg/my_sbc.cfg $(SBC_LD_OPTS) $(APPOBJ) -o $(APPBIN).com	
	$(DA) --cpu $(SBC_CPU) --multi-pass --start-addr $4006 --comments 3 --hexoffs --verbose --verbose  $(APPBIN).cut > $(APPBIN).da65

compile_sbc: 
	@mkdir -p $(APPSRC2DIR) $(APPOBJDIR) $(APPBINDIR)	
	$(ZC) $(APPSRC1) -o $(APPSRC)
	$(AS) $(SBC_AS_OPTS) $(APPSRC) -o $(APPOBJ)


# All tests, several at the same time: `make tests`, `make tests JOBS=4`
tests: clean
	@status=0; \
	$(if $(TEST_DIRS),,$(RUN_CASES) || status=1;) \
	python3 tests/run_tests.py $(if $(JOBS),--jobs $(JOBS)) --zc "$(ZC)" --ca65 "$(AS)" \
		--ld65 "$(LD)" --da65 "$(DA)" --sim "$(SIM)" $(TEST_DIRS) || status=1; \
	exit $$status


# The small cases in tests/cases: `make cases`, `make cases CASES="loops:step* initializers"`
RUN_CASES = python3 tests/check_runner.py && python3 tests/check_cli.py && python3 tests/run_cases.py $(if $(JOBS),--jobs $(JOBS)) $(CASES)
.PHONY: cases metrics measure
cases:
	@$(RUN_CASES)


# Size and speed of all programs against tests/metrics.lst: `make metrics`, `make metrics ACCEPT=1` records them
metrics:
	@python3 tests/measure/measure.py metrics $(if $(ACCEPT),--accept)


# What the tests are worth: coverage, messages, planted faults (see tests/README.md)
measure:
	@python3 tests/measure/measure.py


# Single directories: `make test pass/015-for-loop`, `make test pass/350-a tests/fail/181-b`
# Additional goals after `test` are directories under tests/.
ifeq ($(firstword $(MAKECMDGOALS)),test)
TEST_DIRS := $(filter-out test tests,$(MAKECMDGOALS))

# Prevent make from treating the extra arguments as real targets
ifneq ($(strip $(TEST_DIRS)),)
.PHONY: $(TEST_DIRS)
$(TEST_DIRS):
	@:
endif
endif

test: tests

# --------------------------------------------------------------------------
# Cleanup rules
clean:
	find $(APPOBJDIR)  -name '*.o' -type f -delete 2>/dev/null | true
	find $(APPBINDIR)  -name '*.com' -type f -delete 2>/dev/null | true
	find $(APPBINDIR)  -name '*.cut' -type f -delete 2>/dev/null | true
	find $(APPBINDIR)  -name '*.da65' -type f -delete 2>/dev/null | true
	find $(APPSRC2DIR) -name '*.s' -type f -delete 2>/dev/null | true
	find $(APPSRC2DIR) -name '*.inc' -type f -delete 2>/dev/null | true
	find tests -name '$(TEST_REPORT_FILE)' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.s' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.o' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.com' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.cut' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.txt' -type f -delete 2>/dev/null | true
	find tests/pass -name '*.da65' -type f -delete 2>/dev/null | true
	find tests/fail -name '*.s' -type f -delete 2>/dev/null | true
	find tests/fail -name '*.o' -type f -delete 2>/dev/null | true
	find tests/fail -name '*.actual_err' -type f -delete 2>/dev/null | true
	
	
	


