# Releases

There is no release pipeline. ring is built from source (`just install`), and it does not update itself:
the rebuild removed Sparkle, because the update feed belonged to the project this one was rebuilt from and
would have replaced a rebuilt ring with the old one.

`just package X.Y` makes a distributable archive: a universal build for Apple silicon and Intel, signed with
a Developer ID Application identity and the hardened runtime, notarized, stapled, and zipped to
`dist/ring.app.zip`. It needs `NOTARYTOOL_PROFILE` (a keychain profile from `xcrun notarytool
store-credentials`) and uses the first Developer ID identity in the keychain unless
`DEVELOPER_ID_APPLICATION` names one. The build number is the commit count plus 100.

User-visible changes go in `CHANGELOG.md` under `## Unreleased` as they land, written for users.

`scripts/bundle.sh --debug` stays native for local development. `scripts/check-universal.sh
path/to/ring.app` checks that the executable has both architectures; bundling runs it before signing and
packaging repeats it on the unpacked archive.

The bundle identifier is still `com.knth.ring`, so an Accessibility grant and a login item made for an
earlier ring carry over. Change it in `Resources/Info.plist` if the two should be told apart.
