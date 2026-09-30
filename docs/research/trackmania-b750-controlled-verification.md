# TrackMania wine-11.0 runtime revalidation

Date: 2026-09-30

The TrackMania preflight Wine pin was updated from
`e41e5d4de332d01bb5b544e499bc111cac60b8673adc5345a0666cc30416288c` to
`b75003c284dc9ac5582762c05def6ec2b5fd4f85a295fd388940f219a5ae5e80` after a
controlled gameplay revalidation. The earlier e41e binary was the one used for
the historical known-good run on 2026-09-24. The b750 binary belongs to the
later/rebuilt `wine-11.0-freetype` runtime and had not been verified against
TrackMania before this experiment.

The current runtime was tested explicitly from a scratch copy of the
`trackmania-official` bottle on 2026-09-30. Runtime identity:

- Wine executable: `/Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-freetype/wine`
- Wine version: `wine-11.0`
- Wine SHA-256: `b75003c284dc9ac5582762c05def6ec2b5fd4f85a295fd388940f219a5ae5e80`
- Configuration file: `/Users/alibi/Documents/Awiline/.awiline-dev/build/wine-11.0-freetype/config.log`
- Configuration SHA-256: `bb171961ca6a2f2e1e853146292367ad2de92c9f913913046a9b82693fe13637`
- Scratch bottle: `/tmp/awiline-trackmania-b750-verify/bottle`
- Scratch user data: `/tmp/awiline-trackmania-b750-verify/UserData`

The historical checksum gate was bypassed only for this isolated test; the
production preflight was not weakened. The user visually confirmed that the
game window and menu rendered, a race entered and rendered in 3D, keyboard
controls worked, and gameplay remained functional. The scratch process ran
for more than 30 seconds before it exited. Launch logs and a screen capture are
in `/tmp/awiline-trackmania-b750-verify/` on the test machine.

The original bottle and its separate user-data directory were inventoried
before launch and compared afterward. Both inventories matched exactly. The
prelaunch combined inventory digest was
`5a083a96ccca47c2afdee44f0a72a642f16937d869261e58998fc6fcfc1874f2`.
No Wine binary or historical benchmark evidence was modified.
