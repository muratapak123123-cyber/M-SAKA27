# M-SAKA27
MİSAKA 27 UYUMLU CİHAZLARI

## Windows package

The Windows build opens a local MobileGestalt plist inspector in your browser.
It reads plist files selected by the user locally and does not connect to
iPhones, change device settings, or upload plist data. Device identity is
shown only when present in the loaded plist; live USB scanning is not
supported. The device panel reports that limitation explicitly and derives
identity details only from the loaded plist. The model selector compares a
chosen product type to the local plist; the iPhone 17/18 identifiers are
unverified placeholders.

Profiles can be exported with `--export profile.json`, imported with
`--import profile.json`, or reset with `--reset`. Existing profiles are backed
up before replacement or reset. The `Build Windows package` workflow bundles
the HTML interface into `misaka27.4.exe` and creates
`misaka27.4-Windows.zip`.
