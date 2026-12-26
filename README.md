# GLB Rig Audit

I built this because I kept running into models that looked fine in a viewer but were missing the pieces I actually needed for animation. I wanted a quick way to inspect a GLB file without starting another graphics engine or digging through its interface.

This is a small, dependency-free, offline Python tool for inspecting rig metadata before using an asset in Godot, Unity, Blender or an AI-avatar project. It reads files without changing them.

## Usage

Requires Python 3.9 or newer. No extra packages, account or internet connection.

```bash
python glb_rig_audit.py avatar.glb
python glb_rig_audit.py avatar.glb --require-skin --require-animation
python glb_rig_audit.py avatar.glb --include-names
python -m unittest discover -s tests -v
```

Each input produces one JSON line. Exit status 1 indicates malformed input, a metadata warning, or an unmet requested capability. By default output omits absolute file paths and joint names. It counts external buffer and image references but never opens them. The binary payload is skipped rather than loaded wholesale.

## What it checks

- GLB 2.0 header, chunk lengths, alignment and JSON metadata
- Skin joint references, per-skin joint counts and mesh/skin binding
- Animation target paths and morph target counts
- External image/buffer references
- Optional joint names and a heuristic count of finger-named joints

This is a structural diagnostic, not a full glTF validator or proof that a character moves correctly. For format detail see the [Khronos glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).

## Testing

Nine automated tests passed with synthetic files, including malformed container data, invalid joints, inconsistent morph targets, opt-in joint names and path omission.

I also checked the public Khronos glTF Sample Assets **RiggedFigure** and **CesiumMan**. Each returned one skin, 19 unique joints, one animation and no audit warnings. The samples were used for testing only, are credited to their respective creators in the [source collection](https://github.com/KhronosGroup/glTF-Sample-Assets), and are not redistributed here.

## Licence

MIT, as described in [LICENSE](LICENSE), applies only to the files in this repository.