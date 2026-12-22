# AMS NFC Writer (Android and iPhone)

Writes a hologram card link such as `https://me.alaahady.com/alaa` onto an NFC tag, reads it back to
check it, and can lock the tag for good. Works with NTAG213 / 215 / 216 stickers and cards.

- **Write tab**: sign in to pick one of your cards, or type any link. Shows the link's size against
  each NTAG, has an optional permanent lock (asks twice), and keeps a count for writing many tags in a row.
- **Read tab**: shows what a tag holds, its space, whether it is locked, its ID and type.
- **QR code tab**: the card's QR code from the website, with Share and a PNG download.

Sign-in uses the website's app API (`/_allauth/app/v1`, session token kept in the phone's secure
storage). Accounts with an authenticator app are asked for the code. Accounts made with Google or
another provider need a password set on the website (Security page) to sign in here; the link field
works without signing in.

## Run it on your phone (development)

NFC needs native code, so Expo Go will not work; use a development build.

```
cd tools/nfc-writer-mobile
npm install
npx expo run:android        (Android phone on USB with developer mode on; needs Android Studio)
npx expo run:ios            (Mac with Xcode; iPhone 7 or newer)
npm test                    (link and tag-size checks)
```

## Build an installable app

Using Expo's build service (free account at expo.dev):

```
npm install -g eas-cli
eas login
npm run build:apk           Android .apk you can install directly (profile "preview")
npm run build:ios           iPhone build for TestFlight / App Store (needs an Apple Developer account)
```

### Build the APK on Windows with Docker (no Expo account)

Windows path limits break the Android C++ build, so build in Linux:

```
docker run --rm -v C:\nfcsrc:/src -v nfc-gradle-cache:/root/.gradle reactnativecommunity/react-native-android:latest bash -lc "cp -r /src /app && cd /app && npm ci && CI=1 npx expo prebuild -p android --no-install && cd android && ./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a,armeabi-v7a && mkdir -p /src/out && cp app/build/outputs/apk/release/app-release.apk /src/out/AMS-NFC-Writer.apk"
```

(`C:\nfcsrc` is a copy of this folder without `node_modules`.) That APK is signed with the
development key: fine for installing on your own phones, not for the Play Store.

### Google Play release (signed .aab)

`store/build-android.sh` builds `AMS-NFC-Writer-v<versionCode>.aab` (for Play) and a matching `.apk`, signed
with the upload key in `%USERPROFILE%\.android-keys` (kept out of git; back it up). Raise
`expo.android.versionCode` in `app.json` for every new upload. Listing text, graphics and the Data safety
answers are in `store/PLAY-STORE.md`; `python store/make_art.py` redraws the icon and graphics.

## iPhone notes

- `NFCReaderUsageDescription` is set in `app.json` ("Write your hologram business card link onto NFC
  tags and check them.") and the NFC tag-reading capability is added by the `react-native-nfc-manager`
  plugin. In the Apple Developer portal, turn on **NFC Tag Reading** for the App ID `ca.amsol.nfcwriter`.
- iPhones write tags only while the app is open and the NFC sheet is showing; hold the tag near the top
  of the phone.

## Android notes

- Turn NFC on (the app offers a shortcut when it is off). Hold the tag to the middle of the back.
- Package name `ca.amsol.nfcwriter`; change it in `app.json` before publishing if needed.
