#!/usr/bin/env bash
# Verify an in-place upgrade from the previous public production APK.
set -euo pipefail

package=io.github.styayur.calligraphystudio
baseline=work/android-baseline/CalligraphyStudio-Android-0.10.0.apk
candidate=apps/web/android/app/build/outputs/apk/release/app-release.apk
evidence=work/android-upgrade
mkdir -p "$evidence"
adb shell getprop ro.build.version.sdk > "$evidence/android-api.txt"

launch() {
  local generation=$1
  adb logcat -c
  adb shell am start -W -n "$package/.MainActivity" | tee "$evidence/$generation-launch.txt"
  grep -q '^Status: ok' "$evidence/$generation-launch.txt"
  # Android may report the activity launched while its WebView restores the
  # workspace. Inspect the actual editor before recording the candidate.
  local attempt screen="$evidence/$generation-screen.xml"
  local remote_screen="/sdcard/calligra-upgrade-$generation.xml"
  local ready=false
  for attempt in {1..12}; do
    # UiAutomator can report an empty root during the transition to the WebView.
    if adb shell rm -f "$remote_screen" &&
       adb shell uiautomator dump "$remote_screen" &&
       adb pull "$remote_screen" "$screen" &&
       grep -Fq "package=\"$package\"" "$screen" &&
       { [[ "$generation" == baseline ]] || grep -Eq '集字内容|生成作品|Composition text|Generate' "$screen"; }; then
      ready=true
      break
    fi
    sleep 2
  done
  if [[ "$ready" != true ]]; then
    echo "Could not verify the $generation editor screen" >&2
    return 1
  fi
  adb exec-out screencap -p > "$evidence/$generation-screen.png"
  local pid
  pid=$(adb shell pidof -s "$package" | tr -d '\r')
  test -n "$pid"
  adb logcat -d --pid="$pid" 'AndroidRuntime:E' '*:S' > "$evidence/$generation-crashes.txt"
  ! grep -q 'FATAL EXCEPTION' "$evidence/$generation-crashes.txt"
}

adb install "$baseline" | tee "$evidence/baseline-install.txt"
launch baseline
adb shell dumpsys package "$package" > "$evidence/baseline-package.txt"
grep -q 'versionName=0\.10\.0' "$evidence/baseline-package.txt"

adb install -r work/android-stable/CalligraphyStudio-Android-0.11.0.apk | tee "$evidence/stable-install.txt"
launch stable
adb shell dumpsys package "$package" > "$evidence/stable-package.txt"
grep -q 'versionName=0\.11\.0' "$evidence/stable-package.txt"

adb install -r work/android-rc/CalligraphyStudio-Android-0.12.0-rc.1.apk | tee "$evidence/rc-install.txt"
launch rc
adb shell dumpsys package "$package" > "$evidence/rc-package.txt"
grep -Fq 'versionName=0.12.0-rc.1' "$evidence/rc-package.txt"

adb install -r "$candidate" | tee "$evidence/upgrade-install.txt"
launch candidate
adb shell dumpsys package "$package" > "$evidence/candidate-package.txt"

version=$(python -c 'import json; print(json.load(open("release/version.json"))["version"])')
code=$(python -c 'import json; print(json.load(open("release/version.json"))["android_version_code"])')
grep -Fq "versionName=$version" "$evidence/candidate-package.txt"
grep -Fq "versionCode=$code " "$evidence/candidate-package.txt"
for field in 'appId|userId' 'dataDir' 'firstInstallTime'; do
  before=$(grep -m1 -E "^[[:space:]]+($field)=" "$evidence/baseline-package.txt")
  after=$(grep -m1 -E "^[[:space:]]+($field)=" "$evidence/candidate-package.txt")
  [[ "$before" == "$after" ]]
done
python scripts/test_android_update_screen.py --output "$evidence"
adb shell cmd connectivity airplane-mode enable
adb shell svc wifi disable
adb shell svc data disable
adb shell settings get global airplane_mode_on | tr -d '\r' | grep -qx 1
adb shell am force-stop "$package"
launch offline
python scripts/test_android_typesetting.py --output "$evidence"
echo 'PASS: existing production certificate accepted an in-place Android emulator upgrade; app ID, data path, and original install time preserved.'
