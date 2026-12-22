# EM4 v3o importer/exporter 1.5

Import and export **Emergency 4** models (`.v3o`) in Blender, including persons and animals with their skeleton and animations (`.vmo`). Formerly called *EM4 V3O Importer* (up to 2.4). A Blender extension from 1.3 on.

By **losiii** and **Chris07**.

## Features

- 📦 **Import straight from the game.** Game files are packed, and nothing needs unpacking first. A texture that isn't next to the model is taken from the game's `Data\basedata` folder, as the game does.
- 🧍 **Persons and animals** with armature, vertex weights and animations
- 🎬 **Vertex animations** (rotors, doors, ...) as shape keys and timeline markers
- 🪟 **Surface settings** per material (transparency, backface culling)
- 🔁 **Exported as imported:** an unchanged model gives the same file again

## Contents

- [Installation](#installation)
- [Persons and animals (.vmo)](#persons-and-animals-vmo)
- [Export options](#export-options)
- [Surfaces (SRF lines)](#surfaces-srf-lines)
- [Import options](#import-options)
- [Exported as imported](#exported-as-imported)
- [Changelog](CHANGELOG.md)
- [Credits](#credits)
- [License](#license)

## Installation

Requires **Blender 4.2 or newer**.

1. In **Edit → Preferences → Add-ons**, disable and remove the older versions first:
   - *EM4 v3o importer/exporter* 1.0 – 1.2
   - *EM4 V3O Importer* 2.x (module `em4v3oimporter`)
   - the old *Emergency4 (.v3o)* add-on (`io_scene_v3o`)

   Then restart Blender.
2. In **Preferences → Add-ons**, click the arrow at the top right → **Install from Disk**, choose `em4v3oimporter-1.5.0.zip` and enable **EM4 v3o importer/exporter**. A later version installs over it the same way.

> [!IMPORTANT]
> All these versions use the same menu entries, so only one may be enabled. Since 1.3 the add-on refuses to start while *EM4 v3o importer/exporter* 1.2 or older is enabled, and says so.

Your `.blend` files keep their materials' **EM4 Surface** settings. Import and export are under:

- **File → Import → Emergency4 (.v3o)**
- **File → Export → Emergency4 (.v3o)**

## Persons and animals (.vmo)

A person or animal is two files: the model (`name.v3o`) and its skeleton with animations (`name.vmo`, next to it).

### Import

Import reads both and creates:

- an armature with the exact bind pose of the `.vmo`, the mesh parented to it with an Armature modifier and one vertex group per bone (every bone of a vertex, up to 4, with its weight)
- **Person Animations:** one action per animation of the model's own `.vmo` (e.g. the paramedic's stretcher animations), named `<model>|<animation>`
- **Shared Person Animations** (off by default): the game's shared person animations (`Models/Persons/adult_anim.vmo`: walk, run, ...) as actions to preview them. They are never written into the model's `.vmo`.

### Export

Export writes `name.v3o` and, with **Write Skeleton (.vmo)**, `name.vmo` next to it. An existing `.vmo` is backed up once as `.vmo.bak`.

- The mesh is written in the rest pose, whatever pose the armature is in.
- Unchanged skeletons and animations are written byte for byte as imported. An edited action is written from its keyframes, and a new action is added.
- The game gives every person the animations of `adult_anim.vmo` only if its skeleton has the same bones. Export warns when bones are missing.

> [!NOTE]
> Persons are never merged on import (**Merge Vertices** is ignored for them): the vertices at a seam belong to different bones.

## Export options

| Option | What it does |
|---|---|
| **Selection Only** | Only the selected objects are included in the export. |
| **By Name** | Exports multiple objects at once, grouped by collection. See [Export by name](#export-by-name). |
| **Center Objects** | Moves the objects to the center of the v3o file. Only useful if single objects are exported or all objects share their origin. |
| **Apply Modifiers** | Applies all modifiers before exporting. |
| **Scale** | The same number as **Scale by 1/** on import (6000 is the usual one). 100 – 100000. |
| **Path Mode** | How the reference to the texture is treated. See [Path modes](#path-modes). |
| **Forward** | The world forward direction. |
| **Up** | The world up direction. |
| **Frame Time** | The time used per animation frame. |
| **Frame Step** | Additional time per frame. Negative entries are allowed. |
| **Forward Animation Name** | Name of the forward animation. |
| **Reverse Animation Name** | Name of the reverse animation. |
| **Add End States** | Adds the end state of animations as separate animations, named `opened` and `closed`. |
| **Forward Animation** | Whether to include a forward animation. No effect with **By Name**. |
| **Reverse Animation** | Whether to include a reverse animation. No effect with **By Name**. |
| **Marker Animations** | One named animation per timeline marker. Default on. See [Marker animations](#marker-animations). |
| **Write Skeleton (.vmo)** | Persons and animals: writes the skeleton and its animations as `<name>.vmo` next to the `.v3o`. Default on. |
| **Backface Culling** | The sides field of every SRF line. See [Backface culling](#backface-culling). |
| **Show Alpha in Blender** | After the export, every material written as semi-transparent (2) gets its texture's Alpha plugged into the shader, so Blender shows it see-through where the texture is clear, as the game does (Material Preview / Rendered view). Only the material nodes change; the file is the same either way. Default on. |
| **Animation Normals** | May fix distorted normals in an animated object. |

> [!WARNING]
> **Animation Normals** drastically increases the number of vertices and is generally not necessary.

> [!NOTE]
> **Lights are never written into the v3o**, whatever the options. Objects in collections whose name starts with `EXI`, and lights of the EM4 Prototype Tool add-on (Light Settings enabled), are left out. They belong in the prototype (`.e4p`).

### Export by name

Put every group of objects that should go into one v3o file into one collection, named `[prefix]_[suffix]`:

- `[suffix]` is the file name extension used for this v3o file.
- `[prefix]` is the type of the object:

| Prefix | Meaning |
|---|---|
| `EX` | An object without animation. |
| `EXA` | An animated object. The animation is named `open`. |
| `EXR` | An animated object. The animation is reversed and named `close`. |
| `EXL` | An animated object with forward and reverse animation, named `open` and `close`. |
| `EXC` | An object whose origin should be moved to the center of the v3o file. |

Example scene (`[C]` is a collection, `[O]` an object):

```text
[C] EX
    [O] Front
    [O] Back
[C] EXL_door01
    [O] DoorFrontLeft
[C] EXL_door02
    [O] DoorFrontRight
```

Exported **By Name** to `truck.v3o`, this creates:

| File | Contents |
|---|---|
| `truck.v3o` | `Front` and `Back`, without animations |
| `truck_door01.v3o` | `DoorFrontLeft`, with two animations |
| `truck_door02.v3o` | `DoorFrontRight`, with two animations |

### Path modes

| Mode | Texture reference |
|---|---|
| **Auto** | Relative paths for files in a subdirectory of the export location, absolute for anything outside it. |
| **Absolute** | Full paths. |
| **Relative** | Relative paths in every case. |
| **Match** | Relative or absolute, matching the paths used in Blender. |
| **Strip Path** | Only the file name, without the path. |
| **Copy** | Copies the file on export and references it with a relative path. |

### Marker animations

Writes one named animation per timeline marker (`still`, `start`, `fly`, `stop`, `open`, ...).

- The pose at the marker becomes the first v3o keyframe (`<marker name>0`, where the animation starts). Every keyframe after the marker, up to the next marker, becomes one more (`<marker name>1`, `2`, ...).
- A keyframe's time in ms is the time the game takes to blend from it to the **next** keyframe. The last one holds 1 ms (imported animations keep their own).
- An animation that only holds one pose (`closed`, `opened`) is written as a single 1 ms keyframe.
- Every keyframe that moves anything lists all vertices (still ones with 0 offset), as the game's own files do.
- Put hold animations first, like the game: `closed`, `open`, `opened`, `close`.
- Animations imported from a v3o are written back this way.
- While the scene has markers with keyframes after them, **Forward/Reverse Animation** are not used.

### Backface culling

| Choice | SRF sides field |
|---|---|
| **Off for All (Both Sides)** (default) | 1 on every surface. No face goes missing when seen from behind. |
| **From Material** | Each material's own Backface Culling checkbox: ticked = 0 (drawn from the front only), unticked = 1 (drawn from both sides). |
| **On for All** | 0 on every surface. |

Transparency is set per material, see [Surfaces](#surfaces-srf-lines).

## Surfaces (SRF lines)

Every material becomes one SRF line, for example:

```text
SRF, kme_engine, 0, 0, 0, kme_engine.png, 517, 2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0
```

Counted from the name (1), the add-on sets these fields:

| Field | Meaning |
|---|---|
| 5 | The texture file. |
| 7 | Transparency: 0 = opaque, 2 = semi-transparent (the texture's alpha is used: glass, lights, fences). 1 makes the alpha do nothing. |
| 12 | Sides: 0 = backface culling (front side only), 1 = both sides drawn. |

Fields 7 and 12 are in the material's properties under **EM4 Surface**, which also shows what will be written. Import sets both from the file. The other fields of an imported material are written back as they were; a new material gets 0 in all of them.

### EM4 Transparency

- **Semi-Transparent (2)**, **Opaque (0)** or **Auto**.
- **Auto:** an imported material keeps the value of its file. Any other material is 2 when the texture's Alpha is plugged into the shader's Alpha (or Alpha is below 1, or the render method is Blended), else 0. It is also 2 when the name contains `tran`, as before.
- A material whose texture has alpha but no Alpha link needs **Semi-Transparent**.
- Setting **Semi-Transparent** plugs the texture's Alpha into the shader, so Blender shows the surface see-through where the texture is clear (e.g. light bar lenses: the lamps inside show through, as in the game). **Opaque** unplugs it.
- The panel warns when a surface is clear in the game but solid in Blender. **Show Alpha on All Semi-Transparent** fixes every such material at once.

> [!IMPORTANT]
> A material made in Blender (not imported) whose texture has clear parts is written **opaque** until it is set to Semi-Transparent. The panel says how much of the texture is clear. It is not switched by the texture alone, because many game textures of opaque surfaces have clear alpha that means something else (the police and ambulance persons' textures are 93–97% clear).

### See-through in Blender

Material Preview and Rendered view draw each clear texel solid or see-through per sample and average the samples. With Blender's 16 Viewport Samples, a part-clear lens (e.g. a light bar at 42%) looks grainy.

**Smooth See-Through** (EM4 Surface panel, and the import option of the same name) raises the scene's Viewport Samples to 256, which is smooth. It never lowers them.

Solid view draws fully clear texels clear but part-clear ones solid (a Blender limit): use Material Preview.

### Backface Culling checkbox

Blender's own checkbox (**Material → Settings**): ticked = 0, unticked = 1. The export option **Backface Culling** can override it for all materials.

## Import options

| Option | What it does |
|---|---|
| **Scale by 1/** | Blender size = game size × 100 / this number (6000 = 60 game units per Blender unit). Use the same number on export and as the EM4 Prototype Tool's Model Scale. 100 – 100000. Only the size in Blender changes: the file keeps its detail (1/100 game unit) at any number. |
| **Use Existing Materials** | Checked: tries to use existing Blender materials. Unchecked: always creates a new material. |
| **Import Smoothing** | Whether smooth faces are imported. Experimental: if results are not as expected, please report to losiii. |
| **Forward** | The world forward direction. |
| **Up** | The world up direction. |
| **Apply Scaling** | Whether to apply scaling in Blender. |
| **Merge Vertices** | Merges vertices at the same place into one (easier editing). Off by default, which keeps every vertex of the file, so an unchanged model exports exactly as it was imported. Ignored for persons. |
| **Import Animations** | Keeps the model's vertex animations (rotors, doors, ...). Every v3o keyframe becomes a shape key with the same name, keyed 0 → 1 → 0 around its time, and every animation gets a timeline marker. Play the timeline to preview them; export with **Marker Animations** writes the same names and times back. Default on. |
| **Person Animations** | Persons and animals: one action per animation of the model's `.vmo`. Default on. |
| **Shared Person Animations** | Also loads the game's shared person animations (`adult_anim.vmo`) as actions to preview. Default off. |
| **Smooth See-Through** | When the model has semi-transparent surfaces (glass, light lenses), raises the scene's Viewport Samples to 256 (never lowers them), so Material Preview shows them smooth instead of grainy. The file is not affected. Default on. |

**Textures** are looked for next to the model (or at the path the file gives), then in the game's `Data\basedata` folder, the game's own data directory, where it finds the textures of many of its models. A texture found nowhere is kept as a placeholder, so its name is written back.

## Exported as imported

An imported model that is exported again without changes (with **Backface Culling** set to **From Material**) gives the same file. Tested on all 163 game persons with a `.vmo` and 132 other game models (vehicles, rotors, houses, objects): every `D`, `BP`, `P`, `SRF`, `K`, `BOX`/`N`/`CBOX`, `M` and `A` line is the same, and every `.vmo` is byte for byte the same.

To make this possible, import keeps what Blender cannot hold itself (as mesh attributes / properties named `em4_...`): the exact normals, the file's vertex numbers and positions, the `BP` and `K` lines, the last `D` field, the bounds and the header style. They are only used for the parts of a model that are still unchanged; anything edited is written from Blender. Deleting these attributes is harmless.

> [!NOTE]
> The last `D` field (`em4_did`) links a vertex to another one. When a model's vertex count changes, kept links can point past its vertices, which crashes the game and the editor. Export then writes 0 for that object's links, with a warning.

## Credits

**Authors:** losiii and Chris07. **Maintainer and support:** losiii.

This add-on is a derived work of earlier GPL v2 code, released with the original author's agreement. Thank you to the authors of that code:

- **Antiphon**: the `io_scene_v3o` add-on
- **MedicalByte**: the v3o script for Blender 2.7
- **Campbell Barton** and **Bastien Montagne**: Blender's OBJ add-on

They do not provide support for this add-on.

## License

Copyright © losiii and Chris07.

This program is free software: you can redistribute it and/or modify it under the terms of the [GNU General Public License](LICENSE) as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

It is distributed in the hope that it will be useful, but **without any warranty**; without even the implied warranty of merchantability or fitness for a particular purpose. See the [license](LICENSE) for details.
