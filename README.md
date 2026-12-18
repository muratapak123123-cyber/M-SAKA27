# M-SAKA27
MİSAKA 27 UYLUMLU CIHAZLARI

## Windows package

The Windows build is a command-line application (there is no HTML interface in
this source). Run `misaka27.4.exe` in a terminal to view its options. Profiles
can be exported with `--export profile.json` and imported with
`--import profile.json`.

This build only manages local JSON profiles; it does not connect to iPhones or
apply the listed iOS system features. Before `--reset` or an import replaces
an existing profile, it creates a timestamped backup beside that profile.

The `Build Windows package` workflow creates `misaka27.4.exe` and
`misaka27.4-Windows.zip` on a Windows runner.
