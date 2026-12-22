# Changelog

## EM4 v3o importer/exporter 1.5 (2026-12-16)

- Bug fix (crash): a vertex link (the last D field, kept from an imported
  file) that points past the model's vertices is written as 0. Such links
  made the game and the editor crash while loading the model
  (vision71.dll) once an imported model's vertex count had changed.
- Bug fix (animation timing): the game blends from a keyframe to the NEXT
  one in that keyframe's time (the game's own files: gate12.v3o open0..5,
  the last frame 1 ms). Import and export used to read the time as the
  time taken to REACH a keyframe, which shifted every animation one step
  (e.g. a fast middle and a slow end). Import now puts keyframe 0 on the
  marker; export writes the pose at the marker as keyframe 0, a keyframe's
  time up to the next one, and the last keyframe as a 1 ms hold (an
  imported animation keeps its own). Models exported with 1.4 or older
  play with the old timing: export them again.
- Keyframe names are always \<marker name>\<n>: a shape key named like the
  animation (e.g. "open") no longer gives a keyframe without its number.
- Every keyframe that moves anything lists all vertices, the still ones
  with 0 offset, as the game's own files do. Listing only the moved
  vertices made the editor show the rest pose for a moment when an
  animation started (a gate jumped shut, then open, on "close").
- An animation that only holds one pose (closed, opened) is written as a
  single keyframe of 1 ms, like the game's files.
- Import: imported keyframes are Linear (Blender 5.x ignores the
  preference for keyframes made by a script, so they came in Bezier).
- Imported models exported again unchanged still give the file's own
  keyframe lines, names and times (also one-frame animations, holds over
  several frames and names ending in digits, e.g. liftcarebox020). Tested
  on all 132 animated game object models (Data\Models\Objects): every M,
  A, D and P line the same.

## EM4 v3o importer/exporter 1.4 (2026-12-02)

- Export also leaves out the meshes that EM4 Prototype Tool 3.0's Make
  Part Prototype made a part of their own (a wheel, door, superstructure
  or child with its own model): written into the body too they would be
  a second, static copy of the part. Its Show Part Meshes shows them in
  Blender again; they stay out of the model.

## EM4 v3o importer/exporter 1.3 (2026-12-02)

- A Blender extension (blender_manifest.toml) instead of a legacy add-on:
  install it with Install from Disk (see INSTALLATION). Disable the older
  version first; 1.3 will not start next to it.
- Bug fix: export no longer writes the EM4 Prototype Tool's Prototype
  Parts into the model. With the parts shown (the models of the children,
  doors and wheels, and the physics shapes), exporting the whole scene
  wrote them into the vehicle's .v3o as static copies: a second set of
  wheels that never turned and stayed after the wheels were removed from
  the prototype, and every child twice. They are left out now, like the
  lights - also with By Name when the 'EM4 Parts' collection sits inside
  an EX collection - and so are the radiation planes. The export says
  how many objects it left out. A model exported before 1.3 with the
  parts shown keeps those copies until it is exported again.

## EM4 v3o importer/exporter 1.2 (2026-12-01)

Clear (see-through) parts of textures show better in Blender:
- Textures that are not next to the model are now found in the game's
  Data\basedata folder, as the game finds them (it is the game's own data
  directory). 1,407 of the 5,143 textured surfaces of the game's models
  name a texture that is only there - 448 of them semi-transparent (glass,
  fences, trees) - and came in as an empty placeholder with nothing clear
  about it. Now all but 40 are found (those 40 name .tif files in one
  dummy model). Mods' models find them too. Export still writes the bare
  texture name, so the file is the same.
- 'Smooth See-Through' (import option, default on, and a button in the EM4
  Surface panel): raises the scene's Viewport Samples to 256 when the model
  has semi-transparent surfaces. With Blender's 16, a part-clear light bar
  lens is grainy in Material Preview; at 256 it is smooth and the lamps
  inside show through it. It never lowers the samples.
- The EM4 Surface panel tells how much of the texture is clear when a
  material made in Blender would be written opaque, and that
  Semi-Transparent shows and writes it see-through. It is not switched on
  by the texture alone: 248 of the game's 3,514 textured opaque surfaces
  use a texture with clear texels (the police and ambulance persons'
  textures are 93-97% clear - their alpha means something else).
- Checked and unchanged: Blender reads the clear of the game's DDS textures
  (DXT1 with its 1-bit alpha, DXT3, DXT5) as the files hold it (a game
  texture of each kind, texel for texel against a second decoder).

## EM4 v3o importer/exporter 1.1 (2026-11-29)

- 'Scale by 1/' (import) and 'Scale' (export) now go from 100 to 100000
  (was 500 - 10000), the same range as the EM4 Prototype Tool's Model
  Scale, so a model at any of its scales imports to match the lights.
  The number only sets the size in Blender: a v3o stores its corners as
  whole 1/100 game units, so the file keeps the same detail at any scale
  (checked over all 34,509 models of the game and its mods).
- Tooltips for both say what the number means.

## EM4 v3o importer/exporter 1.0 (2026-11-29)

The add-on is renamed from EM4 V3O Importer to EM4 v3o importer/exporter,
and its version starts again at 1.0 (it follows 2.4). Blender treats it as
the same add-on, so installing it replaces 2.x.

### Bug fixes

- Import with the active collection inside a hidden or excluded
  collection, or in a collection that is not selectable, puts the model
  into the scene's own collection, so it is seen, selected and scaled.
- Importing several files: a damaged file that fails with any error (not
  only a read error) is reported, and the others are still imported.
- A .vmo with a bone matrix past the float range (e.g. a bone scaled to
  almost nothing) is written with the largest float instead of failing.
- A negative Frame Step no longer writes negative keyframe times.
- Importing vertex animations no longer marks Blender's preferences as
  changed (they were set and put back, but Blender would save them).
- Tooltip typos.

## EM4 V3O Importer 2.4 (2026-11-28)

Bug fixes (a full pass; every game .vmo still reads and writes byte for
byte, every complete game .v3o reads and writes back the same):
- A comma in a material, texture, bone or animation name no longer shifts
  the fields after it (the game splits lines at commas): it is written as
  '_' in material, texture and animation names. Bone names with a comma
  are refused with a message, and nothing is written.
- Materials: Blender's '.001' ending is left out of the surface name when
  the rest is the file's own name. A second import reuses a material only
  when its surface line is the same; a surface with other settings gets
  its own material (before, it took the first one's settings).
- Export restores the selection, the active object, the frame and the mode
  also when it fails (e.g. a folder that is not there), and reports the
  error.
- Objects with a negative scale (mirrored with Ctrl+M) export with their
  normals facing out.
- A damaged or cut-short .vmo gives a clear message instead of a Python
  error; skeletons that list a bone before its parent are read right;
  animations with fewer frames for a bone than the animation has no
  longer fail.
- Short or damaged lines in a .v3o (P, K) are read with defaults.
- Importing several files: each file that fails is reported and the
  others are still imported.
- Import with the active collection hidden or excluded puts the model
  into the scene's own collection, so it is seen and scaled.

## EM4 V3O Importer 2.3 (2026-11-28)

- Surfaces coloured by a number (SRF type 1 / 2 / 128: the texture field is
  an RGB555 colour, as the game reads it) import with that colour and export
  with the number kept. Before they came in untextured white.
- Export warns about surfaces the game refuses in a model: sky surfaces
  (type 80 / 81, "Sky in models is not allowed") and lightmapped ones
  (lighting 4, "Lightmapping in models is not allowed").
- Checked against the game's own model reader (vision71.dll) and ZModeler 3's
  Emergency filter: 34,528 game and mod files read without an error, 691
  unchanged round trips byte for byte.

- Semi-transparent surfaces show their texture's alpha in Blender as in the game:
  on import (transparency 2), when EM4 Transparency is set to Semi-Transparent
  (Opaque takes it out again), after an export ('Show Alpha in Blender') and with
  'Show Alpha on All Semi-Transparent' in the EM4 Surface panel.
- 'Backface Culling' export option: 'Off for All (Both Sides)' is the default.

## EM4 V3O Importer 2.2 (2026-11-27)

- Export leaves out lights: objects in 'EXI' collections and lights of the EM4
  Blender Lights add-on. With 'By Name' off, 2.1 wrote them into the model as
  untextured faces (an extra 'None' / NoMaterialFound surface) that covered the
  lamps they were built from, e.g. the inside of a light bar.
- Author and support: losiii.

## EM4 V3O Importer 2.1 (2026-11-26)

- SRF lines: transparency (2 / 0) and sides (both sides 1 / backface culling 0)
  now come from the material: 'EM4 Surface' panel (EM4 Transparency) and the
  Backface Culling checkbox, plus the export option 'Backface Culling' (see
  SURFACES). 2.0 and io_scene_v3o set them for new materials from the name only
  ('tran', 'back'), so a material without those words lost its
  semi-transparency and was written with backface culling.
- Import sets EM4 Transparency and Backface Culling from the file's SRF line.
- Imported materials keep all their SRF fields. New ones write 0 in the field
  after the transparency, as the mod's and ZModeler's files (2.0 left it empty,
  io_scene_v3o 2.1.0 wrote 1).

## EM4 V3O Importer 2.0 (2026-11-26)

New name and module (em4v3oimporter); the import/export code was rewritten.

### Persons and animals

- Import reads the .vmo next to the model (also VMOTA files and the game's
  packed files) and builds the armature in the exact bind pose; mirrored bones
  (birds, horses) included. Every bone of a vertex is kept (up to 4), not one.
- Import of the .vmo animations as actions; export writes them back. Object
  .vmo files (radar, cranes, yachts) whose first animation is a real one, and
  animals whose pose is called 'BoneReference', are handled.
- Export writes [SKELETAL]/[BLENDED], NUMBLENDVERTS, BP lines with the game's
  normals, real K boxes and weights summing to 1024; up to 4 bones per vertex
  (was 2); the rest pose is used even when the armature is posed. A person
  exports with its skeleton even when no .vmo lies at the export path.
- Export writes the .vmo; the old writer added a byte before every frame's
  matrix, its reader misread VMOTA files and names of animations with a
  multiple of 256 frames.
- The bounding boxes in the .vmo follow an edited mesh.

### All models

- Game files (packed) import directly, also the 3 that are cut short in the
  game (their readable part).
- Positions, normals and texture coordinates are rounded, not cut off.
- N (culling radius) is the radius of the bounds like the game's files (was
  always 100), BOX is rounded outward (was cut off).
- Faces without a material get their own 'None' surface (they used surface 1).
- Double-sided parts and faces that use a vertex twice are no longer lost on
  import (Blender cannot hold them as they are; they get a copy of a vertex,
  export joins it again).
- Imported materials keep all their SRF fields (io_scene_v3o rewrote them).
- First keyframes of 0 ms (still0) keep their 0 ms.
- Export took the objects' positions before going to frame 1 when animating,
  so exporting with the timeline on another frame gave wrong offsets.
- 'Merge Vertices' is off by default (see the option).

## old add-on io_scene_v3o 2.2.0 (2026-11-25)

### Animations

- Import keeps v3o animations as shape keys + timeline markers (Import Animations).
- Export writes named animations from timeline markers with their own keyframe
  times (Marker Animations), so imported animations survive a re-export with the
  same names and times. Keyframes can sit between frames (sub-frame timing).
- Fixed: exporting shape key animations shifted every shape key a little more
  each frame (the triangulation wrote back into the evaluated shape keys).
- A model that does not move itself (e.g. a helicopter body) gets the scene's
  marker animations as timing only: "M, fly0, \<length-1>" / "M, fly1, 1" and no
  vertex lines, like the game's rhc.v3o and the Northview helicopter. The engine
  plays the vehicle's animation (still/start/fly/stop) and its child objects
  (the rotor) play the animation of the same name; a vehicle model without them
  leaves the rotor standing still, and the editor drops the vehicle prototype's
  animation entries when it saves.
- Animated files get [MUSCLE] / [MUSCLE_USE_NORMALS] and the real animation
  count in [NUMMUSCLEANIMS] like the game's own models (ZModeler files with 0
  there load fine too).
- Export with many shape keys is fast again (a 289-keyframe rotor: ~4 s instead of
  over half a minute); objects that do not move are read only once.
- The export dialog warns when 'Selection Only' is off while writing marker
  animations (the whole scene would go into the animated model).

## old add-on io_scene_v3o 2.1.0 (2026-11-23)

Updated for Blender 5.x (tested with Blender 5.3):
- Import/export options moved into the file dialog's own panels (layout.panel),
  the old FILE_PT_operator sub-panels no longer exist.
- Export no longer fails with "Please enter Edit-Mode..." when the active object
  has no Edit Mode (empty, camera, light).
- Import: file list uses OperatorFileListElement and falls back to the file path
  when called from a script; whole-file encoding detection (UTF-8 / Latin-1);
  fixed a crash in the error handling for unreadable files.
- Material.use_nodes is only set on Blender \< 5.0 (deprecated in 5.0).
- VMO reader uses cp1252 instead of the Windows-only 'ansi' codec.
### Materials

- Export 'Path Mode' now defaults to 'Strip Path', so SRF lines contain only the
  texture file name (as Emergency 4 expects) instead of a full Windows path.
- Export uses the image connected to the Principled BSDF 'Base Color' input, so
  extra image nodes (normal maps etc.) are no longer exported by mistake.
- Import keeps the texture reference (as a placeholder image) when the texture
  file is not found, so the texture name survives a re-export instead of
  becoming 'NoImageFound'.
- 'Use Existing Materials' now matches on the texture file name, so importing
  the same model twice reuses its materials instead of duplicating them.
- (This SRF field 9 change was wrong; EM4 V3O Importer 2.1 writes 0, see above.)
