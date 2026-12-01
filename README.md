# NAVA PLAYER

A native Android local-music-player starter project. It scans audio files already on the device with Android MediaStore and plays them with AndroidX Media3 ExoPlayer. It does not bundle, stream, or download copyrighted music.

## Build an installable test APK in GitHub Actions

1. Upload the **contents of this folder** to the root of `yasermashadi85-stack/nava-player` (not the enclosing `nava` folder).
2. Make sure the default branch is `main` or `master`.
3. Open the repository's **Actions** tab and run **Build NAVA PLAYER APK**, or push a commit to the default branch.
4. When the workflow succeeds, open its run and download the `NAVA-PLAYER-APK` artifact. Extract the ZIP and install `app-debug.apk` on your Android phone.

The workflow builds a debug-signed APK for device testing. It is **not** a store-release build. For Myket/Bazaar distribution, first test the app on real devices, then create and safely back up a private release keystore and configure a signed release APK/AAB. Never commit keystore files or passwords to the repository.

## Current app scope

- Lists local audio tracks indexed by Android MediaStore.
- Plays the selected track and provides previous/play-pause/next controls.
- Requests only the Android audio-library permission needed to list local tracks.

This is an initial functional build, not a claim of store approval or complete background playback/lock-screen controls. Those features and privacy/store compliance need implementation and testing before publication.

## Build settings

- Android Gradle Plugin 8.7.3
- Kotlin 2.0.21
- Gradle 8.9
- JDK 17
- compileSdk 35 / minSdk 23 / targetSdk 35
