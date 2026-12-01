# Installs the viewer as a macOS app.
#
# The app is a small bundle: Info.plist (from macos_app/Info.plist) and a
# launcher that runs runme.sh. The command line, including --path, stays in
# runme.sh, so the app and ./runme.sh always start the same thing.
#
#   make install                       build the app in /Applications
#   make uninstall                     remove it
#   make install INSTALL_DIR=~/Desktop build it somewhere else

APP_NAME    ?= Image Viewer
INSTALL_DIR ?= /Applications
ROOT        := $(patsubst %/,%,$(dir $(abspath $(lastword $(MAKEFILE_LIST)))))
RUN_SCRIPT  ?= $(ROOT)/runme.sh
BUNDLE_ID   := local.image-in-window-screensaver
APP         := $(INSTALL_DIR)/$(APP_NAME).app

.PHONY: help install uninstall check-ours

help:
	@echo "make install    build \"$(APP_NAME).app\" in $(INSTALL_DIR); it runs $(RUN_SCRIPT)"
	@echo "make uninstall  remove \"$(APP_NAME).app\" from $(INSTALL_DIR)"

# Stop before replacing or removing an app of the same name that this
# Makefile did not build.
check-ours:
	@if [ -e "$(APP)" ] && ! grep -q "$(BUNDLE_ID)" "$(APP)/Contents/Info.plist" 2>/dev/null; then \
		echo "stopping: $(APP) exists and was not built by this Makefile"; exit 1; \
	fi

install: check-ours
	@test -x "$(RUN_SCRIPT)" || { echo "stopping: not executable: $(RUN_SCRIPT)"; exit 1; }
	rm -rf "$(APP)"
	mkdir -p "$(APP)/Contents/MacOS"
	sed 's/@APP_NAME@/$(APP_NAME)/g' "$(ROOT)/macos_app/Info.plist" > "$(APP)/Contents/Info.plist"
	printf '#!/bin/bash\nexec "%s"\n' "$(RUN_SCRIPT)" > "$(APP)/Contents/MacOS/launcher"
	chmod +x "$(APP)/Contents/MacOS/launcher"
	@echo "installed: $(APP)"

uninstall: check-ours
	rm -rf "$(APP)"
	@echo "removed: $(APP)"
