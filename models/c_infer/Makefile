CC = clang
CFLAGS = -O3 -ffp-contract=off -std=c11 -Wall -Wextra -Wpedantic
LDLIBS = -lm
all: build/earshot_cli build/libearshot.dylib build/libai_engine.dylib
build:
	mkdir -p build
build/earshot_cli: earshot.c earshot.h cli.c | build
	$(CC) $(CFLAGS) earshot.c cli.c -o $@ $(LDLIBS)
build/libearshot.dylib: earshot.c earshot.h | build
	$(CC) $(CFLAGS) -fPIC -shared earshot.c -o $@ $(LDLIBS)
build/libai_engine.dylib: earshot.c earshot.h ai_engine.c ai_engine.h | build
	$(CC) $(CFLAGS) -fPIC -shared earshot.c ai_engine.c -o $@ $(LDLIBS)
# Source SDK environment first. This target does not modify the SDK.
qnx: | build
	qcc -Vgcc_ntoaarch64le $(CFLAGS) earshot.c cli.c -o build/earshot_cli.qnx $(LDLIBS)
	qcc -Vgcc_ntoaarch64le $(CFLAGS) -fPIC -shared earshot.c ai_engine.c -o build/libai_engine.qnx.so $(LDLIBS)
portable: | build
	$(CC) $(CFLAGS) -DEAR_NO_NEON earshot.c cli.c -o build/earshot_cli.portable $(LDLIBS)
.PHONY: all qnx portable
