#!/bin/bash
# Builds the Google Play bundle (.aab) and a matching .apk in a Linux container, signed with the upload key.
# Run from Windows (C:\nfcsrc = a copy of this folder without node_modules):
#   docker run --rm -v C:\nfcsrc:/src -v %USERPROFILE%\.android-keys:/keys:ro -v nfc-gradle-cache:/root/.gradle ^
#     reactnativecommunity/react-native-android:latest bash /src/store/build-android.sh
# /keys/ams-nfc-writer-upload.properties holds storePassword, keyPassword, keyAlias (never commit it).
set -euo pipefail
props=/keys/ams-nfc-writer-upload.properties
get() { grep "^$1=" "$props" | cut -d= -f2- | tr -d '\r'; }

rm -rf /app && cp -r /src /app && cd /app && rm -rf out android
npm ci --silent
CI=1 npx expo prebuild --platform android --no-install >/dev/null

cat >> android/app/build.gradle <<'EOF'

// Release signing with the Play upload key (values passed in with -P by store/build-android.sh)
android {
    signingConfigs {
        upload {
            storeFile file(UPLOAD_STORE_FILE)
            storePassword UPLOAD_STORE_PASSWORD
            keyAlias UPLOAD_KEY_ALIAS
            keyPassword UPLOAD_KEY_PASSWORD
        }
    }
    buildTypes { release { signingConfig signingConfigs.upload } }
}
EOF

cd android
NODE_ENV=production ./gradlew bundleRelease assembleRelease --no-daemon -q \
  -PreactNativeArchitectures=arm64-v8a,armeabi-v7a,x86_64 \
  -PUPLOAD_STORE_FILE=/keys/ams-nfc-writer-upload.jks \
  -PUPLOAD_KEY_ALIAS="$(get keyAlias)" \
  -PUPLOAD_STORE_PASSWORD="$(get storePassword)" \
  -PUPLOAD_KEY_PASSWORD="$(get keyPassword)"

mkdir -p /src/out
version=$(node -p "require('/app/app.json').expo.android.versionCode")
cp app/build/outputs/bundle/release/app-release.aab "/src/out/AMS-NFC-Writer-v${version}.aab"
cp app/build/outputs/apk/release/app-release.apk "/src/out/AMS-NFC-Writer-v${version}.apk"
ls -la /src/out
