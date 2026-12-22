# EM4 Prototype Tool 3.2.1

Create and edit **Emergency 4** prototypes (`.e4p`) and vehicle lights in Blender 4.2 – 5.x, as a Blender extension (formerly *EM4 Blender Lights*, up to 3.3).

By **losiii** and **Chris07**.

📖 **[User guide](docs/GUIDE.md)** · 🛠️ **[EM4 editor guide](docs/EM4_Editor_Guide.md)** · 📝 **[Changelog](CHANGELOG.md)**

## Features

- 💡 **Vehicle lights:** edit them in Blender with a live preview using the game's corona textures, polygons, radiation and flashing
- 🚨 **Light bars, flash patterns and body lighting**, plus an Auto Light Rig that finds a model's lamps
- 📄 **Prototypes:** import, edit and export without losing settings, commands, children or physics, or create a new one from a template or from scratch
- 🚪 **Parts:** children, doors, wheels, superstructures and physics boxes as objects in the viewport
- 🚒 **Export Vehicle:** prototype, unit file and model in one go, with backups
- ✅ **Checks:** Check Prototype and Check Mod list what the game would trip over

## Install

Requires **Blender 4.2 or newer**.

1. In **Preferences → Add-ons**, disable and remove every older version first:
   - the old *Emergency4 (.e4p)* add-on (`io_scene_e4p`)
   - *EM4 Blender Lights* 3.x (`em4blenderlights`)
   - *EM4 Prototype Tool* 1.x (`em4prototypetool`)

   Then restart Blender.
2. In **Preferences → Add-ons**, click the arrow at the top right → **Install from Disk**, choose `EM4_Prototype_Tool_3.2.1.zip` and enable **EM4 Prototype Tool**. A later version installs over it the same way.
3. The Emergency 4 folder is found by itself (Steam, GOG, Program Files); the preferences and the Game & Mod panel show "Found". If it is not found, or you have more than one install, set it in the add-on preferences (or **Game & Mod → Folders & Scale**). The magnifier button looks for it again.

> [!IMPORTANT]
> All these versions use the same per-object light settings, so only one may be enabled. Since 2.0 the add-on refuses to start while *EM4 Blender Lights* or *EM4 Prototype Tool* 1.x is enabled, and says so.

> [!NOTE]
> The preferences of 1.x (game folder, default mod folder, Compact Panels) are not carried over: Blender keeps an extension's preferences apart from those of the old add-on.

**Timing presets:** saved presets are kept in the extension's own folder. Until you save one there, the presets saved with 1.x (or EM4 Blender Lights) are read. Installing a newer version keeps your presets; uninstalling the extension deletes its folder and the presets saved in it.

Your existing `.blend` files keep their lights: all settings are read from the same fields as before.

The v3o importer/exporter is a separate add-on (**EM4 v3o importer/exporter**). This one uses it for Import Model and the Prototype Parts and works without it for everything else.

## Where to find it

**3D Viewport → Sidebar (N) → EM4 Prototype Tool**

| Panel | What's in it |
|---|---|
| **Game & Mod** | Game folder, your mod folder, model scale, import/export |
| **Emergency 4 Light** | The settings of the active light |
| **Live Preview** | Coronas (real game textures), polygons, radiation, flashing |

- The checkbox in the **Emergency 4 Light** panel header makes the active mesh or empty a light (the button on the right of the header is Compact Panels).
- Right-click in **Object Mode → Emergency 4 Light:** the light tools for the selected lights (duplicate, clone & mirror, copy / paste, corona, radiation).
- Right-click in **Edit Mode:** Create EM4 Light From Faces, Build Light Bar From Faces (their settings are in the Emergency 4 Light panel).
- **File → Import / Export → Emergency 4 Prototype (.e4p)**

## Support and bug reports

Send bug reports, questions and ideas to **losiii**. A good report says:

- the add-on version (**Preferences → Add-ons → EM4 Prototype Tool**) and the Blender version
- what you did, what you expected and what happened instead
- the text of any error (**Window → Toggle System Console** shows the full message) and, if you can, the `.blend` or `.e4p` that shows the problem

The people thanked below do not support this add-on.

## Special thanks

A special thank you to **Antiphon**, whose *Emergency4 (.e4p)* light exporter (`io_scene_e4p`) gave the original idea of making Emergency 4 lights in Blender, and to the others who made that first exporter possible:

- **noBlubb**, **Eagle's Eye**: the construction of the `.e4p` file
- **MedicalByte**: the v3o Import/Export script for Blender 2.7 (emergency-planet forum)
- **Campbell Barton**, **Bastien Montagne**: Blender's OBJ exporter, which that exporter's v3o part was based on

EM4 Prototype Tool began as a successor of that exporter. Since 2.0 it contains none of its code; it still reads the light settings that exporter stored in `.blend` files, so files made with it open with their lights.

## License

Copyright © 2026 losiii and Chris07.

This program is free software: you can redistribute it and/or modify it under the terms of the [GNU General Public License](LICENSE) as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

It comes **without any warranty**; without even the implied warranty of merchantability or fitness for a particular purpose. See the [license](LICENSE) for details.
