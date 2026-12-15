.PHONY: android ios all android-local ios-local clean-native status help

EAS := npx eas-cli
PROFILE ?= production
# eas-cli needs the Android SDK to do a --local build. Exported here because
# `make` runs non-login/non-interactive, so it never picks up ~/.zprofile
# (where this Mac normally sets it) on its own.
export ANDROID_HOME := $(HOME)/Library/Android/sdk
export PATH := $(ANDROID_HOME)/emulator:$(ANDROID_HOME)/platform-tools:$(PATH)

help:
	@echo "Targets:"
	@echo "  make android       - EAS cloud build, Android ($(PROFILE) profile) — uses your EAS build quota"
	@echo "  make ios           - EAS cloud build, iOS ($(PROFILE) profile) — uses your EAS build quota"
	@echo "  make all           - EAS cloud build, both platforms"
	@echo "  make android-local - build Android LOCALLY on this machine (--local) — no EAS quota used"
	@echo "  make ios-local     - build iOS LOCALLY on this machine (--local) — no EAS quota used"
	@echo "  make clean-native  - remove stale native build caches only (no build)"
	@echo "  make status        - list the 5 most recent EAS builds for this project"
	@echo ""
	@echo "Override the profile with PROFILE=preview (default: production)."

# Wipes generated native build output. Required before every EAS build: the
# RN Gradle plugin caches its resolved autolinking paths in
# android/build/generated/autolinking/autolinking.json (and similar per-module
# caches under android/wear/), and those bake in THIS machine's absolute
# node_modules path. .easignore keeps them out of the upload going forward,
# but a stale copy left over from a local build still breaks the cloud build
# if it's still on disk when `eas build` reads local project state.
clean-native:
	rm -rf android/build android/app/build android/wear/build android/wear/.gradle \
		android/.gradle android/.cxx android/local.properties android/wear/local.properties
	rm -rf ios/Pods ios/build

android: clean-native
	$(EAS) build --platform android --profile $(PROFILE) --non-interactive

ios: clean-native
	$(EAS) build --platform ios --profile $(PROFILE) --non-interactive

all: clean-native
	$(EAS) build --platform all --profile $(PROFILE) --non-interactive

# --local runs Gradle/Xcode directly on this machine instead of queuing on
# EAS's cloud build service — no cloud build credits/quota consumed. Slower
# and less reproducible than the cloud build (uses whatever SDKs/toolchains
# are already installed here), but it's the escape hatch when the account's
# EAS build allowance is exhausted.
android-local: clean-native
	$(EAS) build --platform android --profile $(PROFILE) --local --non-interactive --output ./build-android-local.aab

ios-local: clean-native
	$(EAS) build --platform ios --profile $(PROFILE) --local --non-interactive --output ./build-ios-local.ipa

status:
	$(EAS) build:list --limit 5
