.PHONY: help setup install build dev api lint typecheck test clean audit status \
  android\:build android\:build-release android\:install-phone android\:install-watch \
  ios\:pods ios\:build ios\:build-sim

# Override to target a specific device, e.g. ADB="adb -s R58MB0ABCDE"
ADB ?= adb

help:
	@echo "TYB — monorepo (Expo mobile app + FastAPI backend + shared packages)"
	@echo ""
	@echo "Setup:"
	@echo "  make setup          Full workspace setup (pnpm + poetry + env files)"
	@echo "  make install        pnpm install + build internal packages"
	@echo ""
	@echo "Develop:"
	@echo "  make api            Run the FastAPI backend (apps/api, uvicorn)"
	@echo "  make api-docker     Run the backend + Postgres + Redis + MinIO via docker compose"
	@echo "  make mobile         Run the Expo mobile app (apps/mobile)"
	@echo "  make mobile:web     Run the Expo app in the browser"
	@echo ""
	@echo "Quality:"
	@echo "  make build          turbo build (all packages + apps)"
	@echo "  make typecheck      turbo typecheck"
	@echo "  make lint           turbo lint"
	@echo "  make test           turbo test"
	@echo ""
	@echo "Native build (runs ONCE — all native modules are declared):"
	@echo "  make prebuild       expo prebuild in apps/mobile (generates ios/ + android/)"
	@echo "  make eas-build      EAS build (cloud) for the mobile app"
	@echo ""
	@echo "Android (requires make prebuild first):"
	@echo "  make android:build          Gradle assembleDebug for phone app + Wear OS app"
	@echo "  make android:build-release  Gradle assembleRelease for phone app + Wear OS app"
	@echo "  make android:install-phone  adb install phone debug APK"
	@echo "  make android:install-watch  adb install Wear OS debug APK to the Pixel Watch"
	@echo "                              (ADB=\"adb -s <serial>\" if multiple devices connected)"
	@echo ""
	@echo "iOS (macOS/Xcode required; requires make prebuild first):"
	@echo "  make ios:pods       pod install in apps/mobile/ios"
	@echo "  make ios:build      xcodebuild Debug for device (builds embedded TYB Watch)"
	@echo "  make ios:build-sim  xcodebuild Debug for iOS simulator"
	@echo ""
	@echo "Docs:"
	@echo "  make audit          Print pointers to AUDIT.md / RULES.md / docs/handoff.md"

install:
	cd scripts && ./setup.sh

setup:
	cd scripts && ./setup.sh

build:
	pnpm turbo build

dev:
	pnpm turbo dev

api:
	cd apps/api && uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

api-docker:
	cd apps/api && docker compose up --build

mobile:
	cd apps/mobile && npx expo start

mobile\:web:
	cd apps/mobile && npx expo start --web

prebuild:
	cd apps/mobile && npx expo prebuild

eas-build:
	cd apps/mobile && npx eas-cli build

android\:build:
	cd apps/mobile/android && ./gradlew :wear:assembleDebug :app:assembleDebug

android\:build-release:
	cd apps/mobile/android && ./gradlew :wear:assembleRelease :app:assembleRelease

android\:install-phone:
	$(ADB) install -r apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk

android\:install-watch:
	$(ADB) install -r apps/mobile/android/wear/build/outputs/apk/debug/wear-debug.apk

ios\:pods:
	cd apps/mobile/ios && pod install

ios\:build:
	cd apps/mobile/ios && xcodebuild -workspace TYB.xcworkspace -scheme TYB -configuration Debug -destination 'generic/platform=iOS' build

ios\:build-sim:
	cd apps/mobile/ios && xcodebuild -workspace TYB.xcworkspace -scheme TYB -configuration Debug -destination 'platform=iOS Simulator,name=iPhone 16' build

typecheck:
	pnpm turbo typecheck

lint:
	pnpm turbo lint

test:
	pnpm turbo test

clean:
	pnpm turbo clean

audit:
	@echo "AUDIT:  ./AUDIT.md"
	@echo "RULES:  ./RULES.md"
	@echo "HANDOFF: ./docs/handoff.md"
	@echo "CONTRIBUTING: ./CONTRIBUTING.md"

status:
	git status --short
