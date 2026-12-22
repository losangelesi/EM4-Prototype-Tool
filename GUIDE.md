# EM4 Prototype Tool: user guide

[← Back to the README](../README.md) · [Changelog](../CHANGELOG.md)

## Contents

- [Mod Folder](#mod-folder)
- [Textures](#textures)
- [Export](#export)
- [New Prototype](#new-prototype)
- [Backups](#backups)
- [Model Scale (Fixes Lights In the Wrong Place)](#model-scale-fixes-lights-in-the-wrong-place)
- [Polygons and Limits](#polygons-and-limits)
- [Import](#import)
- [Load and Update Prototype](#load-and-update-prototype)
- [Tools](#tools)
- [Game Limits](#game-limits)
- [Prototype Settings](#prototype-settings)
- [Children, Doors & Wheels](#children-doors--wheels)
- [Auto Light Rig](#auto-light-rig)
- [Prototype Parts](#prototype-parts)
- [Make Part Prototype](#make-part-prototype)
- [Check Prototype](#check-prototype)
- [Export Vehicle](#export-vehicle)
- [Check Mod](#check-mod)
- [Vehicle Commands](#vehicle-commands)

## Mod Folder

Pick your mod with the arrow next to "Mod" (lists EMERGENCY 4/Mods) or browse to it. The mod's Textures/Coronas and Textures/Lightmaps are listed before the game's (mods may override or add textures), and import/export open in the mod's Prototypes folder. With no Mod set here, the mod the kept prototype is in is used (the folder holding its Prototypes folder; the panel shows "The prototype's mod"), then the default mod of the preferences. Children's prototypes and models, textures and unit files are looked for in the mod first, then in the game's Data, as the game does.

## Textures

Corona, lightmap and polygon textures are file names. The magnifier next to each field lists every texture found in the mod and the game (custom mod coronas included). A red warning appears if a name is not found. Corona names show their colour first ("Red  -  corona7_red.tga") and are listed by colour: red, white, yellow, blue, green, amber, purple, other. The palette button next to the corona field opens all corona textures in one column per colour, each with its picture; the one in use is ticked. Lightmaps show their look after the name ("headlight.tga  -  headlight beam"), so typing 'glow' or 'beam' finds them. The picture button next to the Lightmap field opens the game's lightmaps by look - beams and half glows, round glows, even and other, and the mod's own - each with its picture; hover one for what it does and how many of the game's own lights use it. The look of the light's lightmap is shown under the field:

- **semicircle** half glow: bright along one edge, the lamp at its middle (the brake lights and most standard lights)
- **headlight** headlight beam from one edge (nearly all headlights); headlight2 the same with a darker middle
- **circle_bold** big bright round glow (every blue light that radiates)
- **circle** soft round glow; lightmap0_nos3tc is the same
- **circle_small** small round glow
- **lightmap5_rhc** bright hard-edged disc
- **spotlight** narrow beam from the middle of one edge
- **tunnel** bright half disc standing on one edge
- **rectangle** square glow; rectangle2 and lightmap2_nos3tc plain white; rectangle3 black (no light)
- **lightcinema** blue and teal stripes

## Export

Work on the vehicle's own prototype: import its lights, change them, export again. Only the lights change - settings, commands, children, physics, animations, doors, explosion... are written back exactly as they were, also when you changed them in the game editor in between. No more rebuilding the prototype after every light change, and no copy/paste in the editor (its paste does not keep every setting).

Houses and objects need no lights: with no light in the scene the prototype is written all the same (physics, parts, settings, commands), and the lights an existing file has stay in it. The dialog says so. (To take the lights out of a file, use the game's editor.) Lights that are in the scene but hidden or left out by Selection Only still stop the export, so they are not lost by mistake - unless "Export Without Hidden Lights" is ticked (also in Export Vehicle): then the rest is written and the file's own lights stay.

"Write To":

- **Keep Prototype** (default) the export opens on the prototype you imported. Saving over an existing file replaces only its lights; the export checks that nothing else in the file changes before it writes. Saving under a new name writes a copy of the imported prototype with the new lights (and its path set to the new place). A copy of the original is saved once as \<name>.e4p.bak.
- **New Prototype** a whole new prototype - see NEW PROTOTYPE below. It refuses to overwrite a full vehicle prototype this scene did not make. Its internal path is worked out from where you save it, e.g. saving to \<mod>/Prototypes/Vehicles/x.e4p gives mod:Prototypes/Vehicles/x.e4p.
- **Existing Prototype** choose your vehicle's .e4p: its lights are replaced (or kept and added to); everything else in the file is left exactly as it was. A copy of the original is saved once as \<name>.e4p.bak.

## New Prototype

Replaces the game editor's prototype tool for a new vehicle: Game & Mod > New Prototype... (or Export > Write To: New Prototype).

- **Start From** Template Prototype: any prototype of the mod or the game - type in the Template field to search ('police stw', 'dlk') or paste a file path. Imported Prototype: the one imported into this scene. From Scratch: default settings, no commands or children. Everything of the template is copied except its lights: every setting, the commands, children, wheels, doors, superstructures, animations, explosion, physics. The template file itself is never changed.
- **Physics** Fit to Model (default): the template's physics boxes are moved and stretched to cover this model the way they covered the template's model; mass, friction, bounce stay. One Box: a single box fitted to the model. As Template: unchanged. None: no physics. The model is every visible mesh that is not a light (Fit to Selected: only the selected meshes). The dialog shows its size.
- **Children, Wheels, Doors** copy them (on) - they point at the template's own child prototypes; move or replace them in the editor when this model's differ.
- **Model** the model file, e.g. mod:Models/Vehicles/x.v3o. Empty: the scene's model (the .v3o it was imported from or exported to, inside a Models folder), else the template's. The burned models follow the template's naming (itw_hb.v3o -> x_hb.v3o).
- **Kind** (From Scratch) By Folder: a vehicle when saved in Prototypes/Vehicles, else an object; or Vehicle / Object. A person needs a template (its skeleton physics).

The prototype's Name is the file name. After it is written, the scene keeps it like an imported prototype: export again with Keep Prototype, edit its settings and commands in the Game & Mod panel.

How the game places the physics (read from em4.exe and checked on 242 stock vehicles): the body sits at modelTrans = the middle of the model's bounding box. A box's middle is modelTrans + the body's x y z + the box's x y z; its sizes are full sizes - width front to back, height side to side, length up. Stock boxes cover ~97 % of the model's length, ~94 % of its width and from a little below its bottom to just under its top; New Prototype fits the same way. Every box gets a RouterCollision (path finding), as the editor writes. Children, wheels and doors move with the fit, so they stay on the body. When no model can be measured, a vehicle gets a default box of a median stock vehicle (202 x 86 x 84) and a warning - never a prototype without physics.

Before anything is written the prototype is checked the way the editor and the game read it: every field in stock order and type (the same check finds nothing to change on any of the 4,294 stock prototypes), a model or children, physics for a vehicle, sizes of at least 1, the path inside one of the editor's folders (Objects, Persons, Vehicles, Houses, OpenHouses), the editor's checklist (EditingNotes: Physics, Children, Lights). A problem stops the export with "Not written - the editor / the game could not use it: ..." and nothing is written. The file goes to a temporary file first, is read back and compared, put in place and read back again; if anything differs, the old file is put back (or the new one removed). The Last Export box (Game & Mod) shows what was written, the warnings and these checks.

Lights are written in the Light Manager's "Order Added" (each light's Order number), so renaming lights never changes the export order - name them as you like to keep them organised. Older files get their numbers in object-name order the first time they are opened.

## Backups

Every time the add-on writes a prototype or a unit.xml it first keeps a dated copy next to it (\<name>.e4p.20261125-143000.bak); the very first original stays as \<name>.e4p.bak and is never thrown away. Game & Mod > Backups lists them (newest first) for the prototype and its unit.xml; the arrow restores one (the current file is backed up first, so a restore can be undone), the folder button opens the folder. Keep Backups (default 10) is how many dated copies are kept per file.

The kept prototype is saved in the .blend. The Game & Mod panel shows it (name, TaskType, commands, children, physics); X forgets it. After every export the .blend keeps the version just written. If the file was moved or renamed, its internal path is updated to where it is now.

## Model Scale (Fixes Lights In the Wrong Place)

The light coordinates must use the same scale and axes as the v3o model. The v3o add-on imports with Inverse Scale 6000, so the default Model Scale is now 6000 (the old exporter used 4500, which put every light at 75% of its distance from the vehicle centre). If you import models with another scale or Forward/Up axes, set the same values in the "Game & Mod" panel.

This was checked against thousands of game and mod vehicles: light coordinates in an .e4p are the v3o model coordinates / 100 on the same axes.

## Polygons and Limits

The game draws every light polygon as a fan from its first point, so each polygon must be flat and convex or it shows up wrong or not at all. Light meshes on rounded bodywork (beacons, curved light bars, faces copied from the model) are broken down automatically on export:

- Polygon Offset (per light, game units, default 0.25 = about 4 mm) pushes the polygons out of the model so they don't flicker or hide inside it. Faces that meet at less than Smooth Angle are pushed out together and stay joined, so round lights get a closed shell instead of separate strips.
- Faces that are curved (bent more than Flatness Tolerance), concave or have more than Max Points per Polygon are split into the largest flat, convex pieces possible. The pieces cover exactly the original face.
- Pieces smaller than Min Polygon Size are dropped (too small to see).
- A light with more than Max Polygons per Light (default 8) is written as several lights that flash together. Only the first one is lit (corona, radiation, billboard); the extra ones only carry polygons, written like the polygon-only lights in the game files (offset 0, 0, 0). The polygons are shared out evenly and by area - each extra light covers one patch of the light, and the patch at the corona gets the lit light. Example: a beacon with 15 polygons becomes 8 + 7.
- The export warns when a prototype gets more lights than Warn Above Lights.
Defaults (Game & Mod panel > Polygon Limits): 8 points, 8 polygons per light, 2% flatness, 60 degree smooth angle, 0.1 min size, warn above 1024 lights. Game files mostly use 4 points and 1-8 polygons per light, but the game draws more: stock lights have polygons of up to 15 points and up to 44 polygons, and many stock polygons are bent (up to 43 degrees) - the fan still shows them. A face bent by less than 15 degrees is kept whole.

Imported lights are written back as they came: their faces are marked as the game's own polygons and exported whole, and a light that used more points or polygons than the limits keeps its own counts (shown in the Polygon box). Checked on 73 stock vehicles with 809 lights: import, then export unchanged, gives the same lights.

The live preview draws exactly the exported polygons, as fans like the game, and outlines them (smooth lines) for selected lights. The Polygon box of the light panel shows how many game polygons (and lights) a light becomes.

The old "Normal Offset" value is no longer used: in the old add-on 1.0 moved the polygons by only 0.01 game units. Polygon Offset replaces it.

## Import

Import Prototype reads the lights of any game or mod prototype into editable objects (meshes for lights with polygons, Empties for corona-only lights), with all settings. Exporting them again reproduces the same lights. With "Import Model" and the EM4 v3o importer/exporter add-on enabled, the model is imported too (mod or game file, packed or not), so you can see the lights on the vehicle. "Keep Prototype" (on by default) remembers the whole prototype for the export, and "Show Parts" shows its physics shapes, children and doors as well.

## Load and Update Prototype

Game & Mod, in the Prototype box ("Load Prototype..." when none is kept):

- **Find Prototype** (magnifier button) the same, but type part of the prototype's name or folder ('rtw', 'police stw') and pick it from the list: the mod's prototypes first, then the game's.
- **Load Prototype** (folder button) keeps a prototype in the scene without importing its lights: the next export writes the scene's lights into it, and its settings, commands and parts can be edited here. Import Its Lights (on when the scene has no lights), Show Parts (its children, doors, wheels and physics with their models) and Import Model (on when the scene has no model) choose what else comes in. Changes not exported for the prototype kept before are dropped (the dialog says which).
- **Update Prototype** (refresh button) reads the kept prototype's file again after you changed it in the game's editor: its children, wheels, doors, superstructures, physics, settings and commands become the file's, and the parts shown are shown again. The scene's lights stay, and so do the changes made here and not exported yet: each part change on its own part (found by its ID); a part added here gets a new ID if the editor gave its ID to another part. The box turns red ("The file changed") when the file was saved since this scene read or wrote it.
- Update Automatically (on) does Update Prototype by itself when the
  game's editor saved the kept prototype: about a second after the file was last written, in Object Mode and not while Edit Parts is on. The box says when it last did. It warns in red, and in a popup, when the new file could not be read, when a change made here could not be kept, when the file's lights are not the ones written from here, and when the file has a fault it did not have before (a child that is not found, two parts with one ID...). The X clears the warnings. Off: the box turns red and you press Update.

An export into a changed file without Update keeps the editor's changes too (only the lights and the changes made here are written) and shows the parts again when the file's differ.

## Tools

### Duplicate Light

full copy of the selected light(s): polygons, corona and all settings. Also in the right-click menu, where "Duplicate and Move" lets the copy follow the mouse (click to place it). After "Duplicate Light" the redo panel (bottom left) has:

- **Count** number of copies
- **Spacing** distance between copies - builds a row of lights in one go
- Flash Offset Step added per copy (1.0 = alternating,
  0.5 = 4-step chase)
- **Place At** same position or 3D cursor
- **Linked Polygons** copies share one shape (edit once)
- **Fit to Model** copies placed elsewhere (Spacing, 3D Cursor) turn to sit on the model part they land on, like Clone and Mirror's Fit to Model

Select a whole light bar to copy it as a group; it keeps its layout. Shift+R repeats the last copy.

### Edit Radiation Plane

(Radiation box) turns the 4 radiation positions into a plane in the viewport: move / rotate / scale it, or drag its corners in Edit Mode. The light uses it live (preview and export). Apply writes the corners back and removes the plane.

### Add Corona Copy

extra corona-only lights for flash patterns (Flash Offset Step 1.0 = opposite phase)

### Clone and Mirror

copies lights to the other side. Redo panel: Left / Right, Front / Back (both = the diagonally opposite corner), Up / Down, Mirror Through the model centre or the 3D cursor. Uses the game's left/right and front/back whatever the Forward setting is. Left / right swaps blinkers (type 8 \<-> 9) and Left / Right / L / R in the name; front / back swaps Front / Rear. Right-click menu: Left / Right, Front / Back, Diagonal. The radiation area is always the exact mirror image of the original's (tick Turn Radiation Too to turn it with the fit as well). Mirror Radiation to Other Side (Radiation box) puts the exact mirror of the selected light's radiation onto the light at the mirrored spot - use it to fix copies made before 2.10. Fit to Model (on): many models are not mirror images - fins, mirror housings or bars are turned differently on the other side. The copy is turned (about any axis) and moved so it sits on the part where it lands the way the original sits on its own (found by casting rays onto the model). Max Turn: larger differences count as another part and are left alone. Use the Model's Faces (on): the copy's polygons are made again from the model faces of the lamp that is really there (an exact fit; Recalculate Polygons works on the copy) - also when that side only exists through a Mirror modifier. The radiation turns along and stays on the ground. The redo panel / status bar says which copies were turned and by how much. A linked pair keeps the turn when it syncs.

### Copy / Paste Settings

(light box, and the right-click menu) copies every setting of the active light - type, visibility, textures, colours, corona, flashing, options, burn status - and pastes it onto the selected objects. Paste turns them into EM4 lights, so a new mesh or Empty becomes a finished light in one click (the button is also shown on objects that are not lights yet). Paste never changes the light's polygons. It also keeps the light's own Show Polygon and Polygon Offset (an imported light uses offset 0, a light made from model faces needs its offset to sit on the bodywork), and when the copy comes from a corona-only light (Empty) the polygon colour / texture / Textured are kept too. Radiation positions are not part of it.

### Copy / Paste Positions

(Radiation box) copies the 4 radiation positions (from the radiation plane while one is being edited) and pastes them onto the selected lights. Redo panel:

- **Place** Relative to Light (default): the same area
  - around each light's corona, like Duplicate

  Turn With Light (on): when the light sits on a

  - part turned another way than the copied one,
  - the area turns round the light to match

  Exact Positions: the very same spot
- Mirror Left / Right, Mirror Front / Back
  Auto (default): mirrored when the light sits on

  - the other side of the model's centre line than
  - the copied light (left lamp -> right lamp,
  - front -> rear). Mirror: always. Off: never.
- **Flip Up / Down** mirror the height too
- **Centre Tolerance** lights closer than this (game units) to the centre line are never auto-mirrored
- Turn On Radiation (default on)
- One Radiation per Lamp (default on): lights at the same
  spot (5 game units) with the same type and timing are one lamp - in game files a lit light with the corona plus polygon-only parts. Only the one with the corona radiates; the others get the positions with Radiation off, so the radiation is not drawn twice.

A light that is using a radiation plane gets the plane moved to the pasted corners. A light only ever has one plane: a copy made with Shift+D / Ctrl+V that still points at the original's plane gets a plane of its own (Edit Radiation Plane) and leaves the original's alone; unused copies of a light's plane are removed by Edit Radiation Plane and Apply. Settings and positions are copied separately (copying one keeps the other) and stay copied while Blender is open, also when you open another .blend.

### Corona Size, Light Color

(Corona box) with several lights selected, all of them change, as the timing does in the Flashing box. A lamp of a light bar takes its other parts and, with Mirror Lamps (Light Bar box), its partner on the other half along. Light Color is also the colour of the radiation.

### Auto Corona Size

(Auto, next to Corona Size) sizes the corona of every selected light by its kind of lamp and its size:

- **light bar lamps** about 15 (10 - 25)
- **side lamps** 10 and up (10 - 25)
- **markers, Standard Lights** 9 and up (9 - 25)
- **head lights** 12 - 15
- **brake lights, blinkers** 12 - 15

Each kind's size is for its usual lamp and grows with the square root of the lamp's size (its box: the square root of its two longest sides multiplied); never over 25; the kind's size for a light without polygons. The kind comes from the Light Type. A Blue or Special Light facing out of the vehicle's side is a side lamp, unless a Blue or Special Light facing front, back or up is within 20 game units: then it is a light bar's lamp (the side and end lamps of a roof bar). Traffic light lamps are sized like markers. The usual lamp sizes are measured: light bar 7.7, side 7.3 and marker 2.9 game units on the KME engine and truck, head lights 9.6 and brake lights 6.0 over 17 mods. The parts of a built bar's lamp count as one lamp. The game draws a corona the same size on screen at any distance (it grows with the camera's distance). Create EM4 Light, Load Preset, Build Light Bar, Body Lighting's buttons and the Auto Light Rig size new coronas the same way.

### Corona to 3D Cursor

moves the corona (object origin) of the selected lights to the 3D cursor. The polygons stay where they are, and so do the light's children and other objects that share its mesh. A corona-only light (Empty) moves to the cursor.

### Load Preset

(the button next to Light Type) gives the light the look most of the game's own lamps of its type have: colours, textures, corona on or off, flash timing, Burn Status and Light Visibility, measured over the 4,294 stock prototypes; the Corona Size is the lamp's own (Auto Corona Size, at most 25) instead of the stock 20 / 35. Head lights and blinkers are shown at night only, as on the game's vehicles. The polygons and the radiation positions stay. Create EM4 Light and Auto Light Rig use the same looks.

### Create EM4 Light

(Edit Mode) copies the selected faces into a new light. The light remembers the model and the faces it was made from ('Made From' in the Polygon box). The corona goes to the middle of all its faces (by area).

- **Simple Shapes** (on) fewer game polygons: the whole lamp becomes one outline at its front when its faces cover at least 80 % of it (a lens of many faces, LED cups, a round lens -> one polygon of at most 8 corners); else faces that point the same way at the same depth become one outline each where they cover it; else each flat group of faces becomes one rectangle / convex outline at most 15 % bigger. Shapes nothing simple covers (gaps, wrap-around lenses) are kept. A lens of a few flat facets meeting at an edge of 20 degrees or more (a light bar segment's front and its sloped top, each 15 % of the lamp or more) keeps a polygon per facet (3.1). An outline is only used where it stays on the faces it replaces (at most 5 % of its size or 0.5 game units off them): a lamp that wraps round a rounded corner keeps a polygon per side instead of one flat plate floating in front. Every lens is simplified on its own: separate heads side by side (a traffic advisor's) keep a polygon each, however close; pieces lying over each other (a lens over its reflector) or touching (less than 0.1 game units apart: faces left unwelded) are one lens.
- **Corona Inside** puts the corona Depth game units (1.5) behind the polygons, inside the model, for a glow from within the lamp. It is a light setting (Corona box): Create, Recalculate and Centre Corona keep it.

### Recalculate Polygons

(Polygon box) makes the light polygons again from the model - every selected light at once - for when Create EM4 Light did not come out right or the model changed. The settings stay; the corona goes to the middle of the new polygons.

- **Faces** Auto: the faces it was made from while the light
  - is still on them (same place, about the same
  - size), else the model faces behind the light

  As Made / Behind the Light Keep Shape: its own polygons, each corner

  - laid onto the model along the way its
  - own polygons face. A corner already on
  - the surface stays there, so corners on
  - the rim of a lamp cannot slip past it
  - into the parts inside. On a curved
  - model the polygons are cut once, into
  - as few pieces as follow the curve;
  - extra corners on straight edges are
  - removed. A corner never slides across
  - the light onto the model beside it (an
  - overhang, the panel a lamp sits on, the
  - far side of the lamp): only a light
  - standing off the model (pushed out in
  - front, sunk in) gets its side corners
  - moved across, about as far as it
  - stands off.
- Behind the Light searches every model mesh of the
- scene as it is shown - with its modifiers, so the
- mirrored side of a Mirror modifier counts - for the
- faces under the light's outline, from In Front (6)
- game units in front to Search Depth (12) behind. They
- are sorted into layers by depth (a lens, its reflector,
- the body behind ...) and the nearest layer of about the
- light's size and outline is taken; a body panel just
- behind a small lens, or the next lens the light only
- overlaps a little, is left out. The light's size is
- its size seen from the front. Faces that reach far
- past the light (less than 60% of them under its
- outline) are never taken: Behind the Light then warns
- and leaves the light as it was, Auto keeps its shape
- (Keep Shape). The report says which model, how far
- behind and how alike. 'Made From' is tried first and
- set to the model found.
- A part of the model made a light (Make Emergency 4
- Light on a lamp model: a part the v3o importer made -
- the Polygon box says so in red - or a 3D lamp body
- the tool made no polygons for): Recalculate leaves it
- in the model as it is (no longer a light, so the
- model export has it again) and makes a new light in
- EXI from its front faces, with its light settings and
- radiation plane. The new light is selected.
- Mirrored lights: copies made with Ctrl+M / a negative
- scale, copies that still carry the original's faces,
- models mirrored with a negative scale and lights whose
- polygons face into the model all find the faces on
- their own side; the new polygons face out of the model.
- Simple Shapes, Corona to the Middle (both on)
- Merge Face Angle (default: the angle it was made with)

### Copy / Paste Flashing, Copy / Paste Corona

(Flashing / Corona box, right-click menu) copy only that part: Flash Frequency, Flash Offset, Intensity Limit, Cap Intensity - or Show Corona, Corona Size, Corona Texture, Light Color. Paste Flashing has a Flash Offset Step for chases over several lights (name order).

### Radiation corners

(Radiation box, and on the radiation plane in Object or Edit Mode) - / + remove or add a corner: 3 - 8 corners for more complex ground shapes. + adds on the selected plane edge (or after the selected corner, else on the longest edge) and pushes the new corner out by Push Out x the edge length, so the shape really grows; Keep Convex pushes less where it would make a dent. The new corner is left selected on the plane: G moves it in Edit Mode.

- removes the selected plane corner, else the corner +
just added, else the one that changes the shape least. Fewer than 3 is refused with a warning; a radiation plane edited below 3 (or above 8) corners is not used and Apply refuses it until it is fixed. The game reads exactly 4 radiation points per light, so other shapes are exported as a fan of 4-corner areas: the first on the light, the others on extra radiation-only lights with the same timing (no corona, no polygons, offset 0, 0, 0, like 3,661 lights in the game and mod files). Each area shows the whole lightmap, and a 4-corner area that is not a parallelogram shears it, so a fan looks patchy and off its lamp in the game; the preview shows it as the game does. The Radiation box says so in red: Make Rectangle makes it one rectangle.

### Fake Volume

(Radiation box) the game turns the light's first 4-corner radiation area to face the camera, as a glow standing in the air instead of a patch on the ground (em4.exe: the area's x / y / z become the camera's left-right, up and towards-the-light directions around the light). The Live Preview draws it so from the 3D view's own eye; seen from straight above it is drawn as set.

### New Radiation Area

a square (or 3 - 8 corner shape) of the given width on the ground below the corona

### Select Lamp Parts

(right-click menu) selects the lights of the active light's lamp: same spot, same type and timing

### Check Lights

(Game & Mod) runs every export check without writing a file and lists the problems

### Fix Double Radiation

(Game & Mod) turns Radiation off on the extra parts of lamps that radiate twice; the light with the corona keeps it

### How the game flashes

(read from em4.exe and checked against the stock

### vehicles)

every light runs on the game clock, so all lights stay in step. Frequency 0 (anything up to 0.001) = steady, full brightness. Otherwise the light follows a wave that goes 0 -> 1 -> 0 once per cycle; a cycle takes 2 / Flash Frequency seconds (2.5 = 0.8 s, like the stock blinkers). Flash Offset 2.0 is one whole cycle: 1.0 = half a cycle (the stock roof lights use 0 and 1.0 to flash in turn); a later flash has a smaller offset. Cap Intensity ON (878 of the 881 flashing stock lights): the light is off while the wave is below the Intensity Limit. While on, its brightness IS the wave: it fades up from the limit to full and back down (the decay). So a low limit gives a long, soft flash, a high one a short, hard flash. On-time per cycle:

- **limit 0** 100 % (always on, brightness pulses) 0.5    50 %, fades 50 - 100 % 0.71   36 % (stock blinkers: 0.29 s of 0.8 s) 0.9    20 % 0.95   14 % 0.98    9 % 0.99    6.4 % (the shortest flash)

Cap Intensity OFF: the Intensity Limit is not used at all - the light pulses smoothly from dark to full and back. Flash Length (next to the Intensity Limit, and per flash in Edit Each Flash) sets the limit from the on-time you want, in percent of the cycle. The Flashing box says how the light will look ("On 0.29 s of 0.80 s, brightness 71 - 100 %") and the cycle length. The brightness scales the corona, the radiation and the polygons. Polygon Darken (game: darklight) keeps the polygons at full colour while the light is on.

### Bright Light

(game: brightlight) The game dims the radiation and the polygons by the map's light level, which follows the time of day: full at night, a fifth at midday. With Bright Light they follow the daylight instead: full at midday, only a third at night. Coronas are never dimmed. Leave Bright Light OFF on lights with polygons: the game has a bug that draws the polygons of a Bright Light black as soon as its brightness changes - while it flashes they don't show at all, a steady one shows them at a third at night until the map's light level changes. No light of the game itself uses Bright Light. Check Prototype warns about it and turns it off (Fix All Safe).

### Several Lights

The timing fields of the Flashing box (Flash Frequency, Flash Offset, Intensity Limit, Flash Length, Cap Intensity, Multi-Flash, Flash Gap, Edit Each Flash and each flash's own values) change EVERY selected light, not only the active one - the box says how many. The Light Manager's Frequency / Offset columns do the same for a selected light. Add Flash / X work on every selected light too.

### Flash Offset

moves the whole Multi-Flash: the light's other flashes keep their place after the first one, so one side at 0.0 and the other at 1.0 alternate on every flash (before, only the first flash moved). Changing Flash Frequency takes the other flashes along. Clone and Mirror's Flash Offset, Duplicate's offset step and mirror pairs move the whole Multi-Flash too, and stay within one cycle (1.0 + 1.0 = 0.0).

### Multi-Flash

(Flashing box) Single / Double / Triple / Quad: quick flashes in every cycle. Flash Gap = time between them, as a part of the cycle. The export writes one game light per flash at the same spot (how the game's own double flashes are built), so it works in the unmodified game. The box warns when the flashes run together or fill the whole cycle.

### Preset Pattern

(top of the Flashing box, and in Edit Mode while you work on a light's polygons) tick it and pick a pattern from the list: the light - and the other selected lights, as one group - get that pattern at once. Picking another pattern applies it again. The box shows the real timing behind it and says when the timing was changed by hand since.

### Edit Each Flash

(Flashing box) gives every flash its own Frequency, Offset and Limit - e.g. two short flashes and a long one. Flash 1 is the light's own setting; Add Flash adds one after the last (up to 8 flashes), X removes one. Each flash is exported as one more light at the same spot with those values. Copy / Paste Flashing and Copy Settings carry them.

### Flash Pattern

(Flashing box, Light Manager) sets the timing of the selected lights in one go. The patterns are timed from real warning lights, not the stock vehicles:

- **All Together** 120 a minute, 60 ms flash
- **Alternating Single** 120 a minute, 70 ms (Whelen SignalAlert 120)
- **Wig-Wag** 75 a minute, long soft flashes (halogen / headlight style)
- **Double Flash** 75 a minute, 2 x 50 ms (Whelen DoubleFlash 75)
- **Double Flash 150** 150 a minute, 2 x 35 ms
- **Triple Flash** 75 a minute, 3 x 50 ms
- **Quad Flash** 76 a minute, 4 quick flashes (Federal Signal Alternate Quad Flash 76)
- **Comet Flash** 120 a minute, burst of 4 (Whelen CometFlash 120)
- **Rapid Fire** 240 a minute (the fastest NFPA / SAE allow)
- **LED Triple** 75 a minute, 2 short + 1 long
- **LAFD / California LED Triple** 75 a minute, 50 ms, 50 ms, then a 170 ms flash; sides in turn. (California also needs a steady red light to the front, VC 25252: add one with Steady.)
- **EU Single / Double** UN R65: 2 - 4 flashes or groups a second
- Chase, Steady
- **FAA Anti-Collision Beacon** red, 150 ms, 50 a minute
- **FAA Strobe / Double Strobe** the shortest flash the game can do, 50 a minute
- **FAA Pulse Landing Lights** left / right, 45 a minute
- **FAA Position Lights** steady

Rules used: UN ECE R65 (Europe, 2 - 4 Hz), NFPA 1901 / 1900 (US fire apparatus, 75 / 60 - 240 a minute per light), SAE J595 (up to 4 Hz), FAA 14 CFR xx.1401 (anti-collision 40 - 100 a minute). Every flash is at least 6.4 % of its cycle (the game's shortest), so very short real flashes are a little longer in the game; the operator says when. Groups: Left / Right, Every Other or Front / Back. Lights at the same spot are one lamp and flash together; only one of them radiates. Start Offset (part of a cycle) shifts the whole pattern, e.g. to run against another group. The LED Triples turn on Edit Each Flash, so every flash can be fine-tuned afterwards.

### Flash Timeline

(Live Preview > Show) a strip in the corner of the 3D view for each selected light over 2 seconds: a faint band where it is on and a curve for how bright it is (the fade), with the playhead at the preview time. Each of its 240 steps shows the brightest moment in it, so even the shortest flash shows.

### Flashing in the view

Each redraw shows the brightest moment since the one before (with Use Timeline: in that scene frame), so a flash shorter than the time between two redraws is not skipped. The 3D views are redrawn 30 times a second only while something moves (a light that flashes, or the timeline playhead); with steady lights the view rests. Only the view itself is redrawn, not its sidebar.

### Dark Scene

(Live Preview, or the sun / eye button in the 3D view header) darkens the viewport like a night map so the lights stand out; the model stays faintly visible. Darkness sets how dark (default 0.85). Radiation glows on the ground while it is dark. Turning it on also turns on the preview and Night.

### Screenshot Mode

(Live Preview, or the camera button in the 3D view header) for pictures: hides the radiation plane objects and every helper line (radiation and polygon outlines, the flash timeline, the children markers, the axes of the parts Show Parts made and the physics boxes) and keeps the coronas, the light polygons, the radiation's glow on the ground (also without Dark Scene) and the child models of the parts (doors still swing). Turning it off shows what it hid again (a plane or part you hid yourself stays hidden). The lights still use their planes, and nothing is exported differently. Turning it on also turns on the preview.

### Preview like the game

Coronas On Top (on): the game draws coronas without a depth test. Hide Blocked Coronas (on): like the game, a corona disappears completely (no fade) when the model is between it and the camera; lenses, radiation planes and other lights don't block. Map Light Level: the level the game dims radiation and polygons by (1.0 at night, 0.2 at midday); Bright Lights get the daylight level that goes with it (0.32 at night, 1.0 at midday), and the polygons of a flashing Bright Light are not drawn, as in the game. Coronas are never dimmed and don't fade with distance (the game's r_cr_distfade is off by default). The preview adds the polygon colour on top; the game multiplies the model under the polygon by up to twice its brightness, so on a dark lens a polygon shows less in the game than in the preview.

### Game Textures

(Live Preview, on) draws with the textures from the mod / game folder, as the game does: the corona texture, the radiation's lightmap over its area in Dark Scene, and for Textured Polygon the game's soft-edged litpolygon_glow.tga over the polygons, drawn 4/3 bigger (the game never uses the Polygon Texture for it). Polygon Darken stays plain: the texture the game asks for there (litpolygon_glow3.tga) is not in its files. A corona texture that is not found shows as a soft round glow. Off: soft round coronas and plain colours.

### Auto Radiation

(Radiation box, Light Manager, right-click menu) makes the radiation area from a preset, where the light sits and which way its lens faces. The lens is read from the polygons of the whole lamp (all its parts): an open lens by its face normals, a flat lens (also a closed or two-sided disc, whose normals cancel out) by the axis it is thin along, a tall round lamp is a beacon. The side a lens faces is the side with room in front of it: rays from its largest polygons find the lamp housing right behind it, and air, a clear cover or the vehicle further off in front. A cover lets light through as far as its texture is clear (an image's Alpha plugged into the material's Alpha, the v3o's transparency 2, or EM4 Transparency Semi-Transparent on the material). Only when the model does not tell (no model, a closed opaque cover) are normals pointing into the vehicle turned round. Lights without a usable shape face away from the vehicle's middle (measured from the model meshes, so a rotor does not count). A diffuse lamp (LED Emergency, Brake / Tail, Turn Signal, From Lens Direction) points its cone where its light reaches the ground: its lens sends light out by the cosine law (512 rays), past the model and through clear covers, and the cone points the way the light that reaches the ground goes on average. A lamp that lights more of the roof or bonnet next to it than of the ground keeps its lens direction, and so does one within 10 degrees of it. A lamp facing up whose light comes down on one side (a marker on the cab's front edge) gets a cone that way, not a circle round its foot. Auto Size uses the light's height above the model's ground and its corona size (bigger corona = brighter = bigger area); Size scales everything. Presets:

- **Auto (from Light Type)** Head Light -> Halogen Headlight, Brake Light -> Brake / Tail, Blinker -> Turn Signal, Blue Light -> Rotating Beacon (tall round lamps) or LED Emergency, others -> From Lens Direction
- **From Lens Direction** cone the way the lens faces (shorter when tilted down), circle when it faces down, or up with its light coming down all round
- **LED Headlight** long wide beam on the road ahead
- **Halogen Headlight** shorter, narrower beam
- **Spotlight** small oval where the lens points at the ground
- **LED Emergency Light** short wide fan
- **Halogen Rotating Beacon** circle all round
- **Brake / Tail Light** small wide glow behind
- **Turn Signal** small very wide corner glow
- **Scene / Work Light** wide floodlight area
- **Aircraft Marker** faint small circle

Shape, Spread and Corners override the preset (0 = the preset's); Auto Size off uses Length / Near Width / Radius as typed. The redo panel lists what was found for each light. Area Rectangle (the default) makes one 4-corner area per light, laid out for its lightmap the way the game's own lights are, so the light starts at the lamp:

- a beam (headlight.tga) starts at the lamp and runs along the area (the edge Position 1 - 4 at the lamp)
- a half glow (semicircle.tga) has its bright edge at the lamp
- a round glow (circle_bold.tga, circle.tga ...) is centred on the lit spot: around a beacon, in front of a lamp that faces sideways

Lightmap: Fitting gives each light the lightmap the game's own lights use - headlights headlight.tga, blue lights circle_bold.tga, aircraft markers circle_small.tga, other round areas and spots circle.tga, brake lights, turn signals and other cones semicircle.tga. Keep Each Light's lays the rectangle out for the lightmap the light has, or pick one (hover for what it looks like). Area Outline makes the 3 - 8 corner cone / circle outline instead (Corners); the game shows the whole lightmap in each 4-corner piece of it.

### Make Rectangle

(Radiation box, Light Manager, right-click menu) turns the radiation of the selected lights into one 4-corner area the game draws as it looks here: an outline of 3 or 5 - 8 corners becomes a rectangle over the same ground, laid out for the light's lightmap (or one picked in the redo panel) from the lamp towards the outline's middle; a skewed 4-corner area becomes the parallelogram closest to it, its lightmap staying where it was.

### Centre Corona

(Corona box, right-click menu) moves the corona (the light's origin) to the middle of its polygons - by area (inside the model with Corona Inside Model) or by bounds. The polygons stay where they are.

### Halogen Rotator

(Flashing box, right-click menu) Emergency 4 cannot turn lights, so this fakes a rotating beacon with timing: 3 - 12 corona-only beams in a ring around the lamp flash one after another (Flash Offset steps of one beam, Intensity Limit so each is on for Beam Overlap x its share of a turn), clockwise or not, Turns per Second. Each beam can throw a radiation rectangle outward (a headlight.tga beam from the lamp) so the light sweeps round on the ground. The lens polygons flicker at the beam rate (or stay lit / off). Every beam is one more light in the prototype - the dialog warns about this. Rebuild and Remove are in the Flashing box of the lamp and of its beams; Remove gives the lamp its own settings back. On a corona-only lamp the lamp itself is turned off and only marks the middle.

### Linked Mirror Pairs

Clone and Mirror makes an independent light. Tick Link Pair in its redo panel (each time - it is not remembered) to keep the copy linked: changing the colour, flashing, corona, textures or radiation of one light changes the other - radiation is mirrored, blinker sides stay swapped and the Flash Offset keeps the pair's offset (Clone and Mirror > Flash Offset, e.g. 1.0 so they flash in turn). The Mirror Pair box has Sync to Partner and Unlink. A Shift+D copy of a paired light makes the pair ambiguous: it stops syncing and the Light Manager reports it (Duplicate Light does not copy the link).

### Light Manager

(own panel) every EM4 light of the scene in one list: name, colour, Flash Frequency, Flash Offset, Radiation - editable in the list. Click a row to select the light. Filter by type or colour (red / white / yellow / blue / green / amber / purple, from the corona texture, else the light colour), or show only lights with problems (corona size 0, invisible, double radiation, flat or dented radiation area, bad Multi-Flash, broken mirror pair). Sort: Order Added (the export order - each row shows its number), Colour (in the order above), Name, Type or Timing. Use as Export Order makes the shown order the export order (e.g. sort by colour, then apply). Renaming a light in the list or the outliner is safe: its number, rotator beams and radiation links follow it. Select Shown selects the listed lights. Show: all, selected, in a light bar, not in a bar, mirror pairs, flashing, steady, no Made From, hidden (hidden lights are not exported). Sort also by Light Bar (lamp order) and Position (left front to back, the middle, the right). Each row shows its bar lamp (B1.3) or pair (P2) tag; Timeline shows every light's flash cycle as blocks on one time scale. The line on top counts lights, flashing, bars, pairs, hidden. Select Same (bar / colour / timing / side / type), Isolate the shown lights and Show All, Batch Rename ({type} {side} {n:02}, {colour}, {bar}, {name}) and Check Prototype.

### Build Light Bar

(Edit Mode with the bar's faces selected - also in several bars at once - or Object Mode on the selected bar meshes, e.g. a left and a right bar together) makes one lamp per segment. Build:

- **Emergency Light Bar** as below
- **Traffic Advisor** amber, with a traffic advisor pattern (see Light Bar box)
- **Turn Signals** Blinker Left on the vehicle's left side (+y, as in the stock cars), Blinker Right on its right, amber, 2.5 / 0.71 like the stock blinkers
- **Brake / Tail Lights** Brake Light type, red, steady

Close Segments: segments whose middles are closer than the Merge Distance (auto: 5 game units for bars and traffic advisors, 20 for turn signals and brake lights; with auto only small segments such as LEDs - less than 0.4 of that across - so lamp heads close together, like a traffic advisor's, stay separate lamps; a distance you set merges everything closer than it)

- **Merge Into One Lamp** one light with all their faces and one corona in their middle - a brake light of 6 LEDs is 1 lamp, not 6
- **One Corona Each** each stays its own light, but only one of the group keeps its corona and radiation; the others are lit polygons with the same timing
- **Keep All** every segment its own corona

Simple Shapes, Corona Inside Model and Depth as for Create EM4 Light. Lamps From: Lamps From 'Each Segment' finds every separate LED head / module of the faces and lays a lamp exactly on it (pieces lying over each other, like a lens over its reflector, or touching, are one segment; heads side by side or in a second row stay apart); 'Equal Slices' cuts each bar into Lamps slices. Each lamp gets its own polygons, a corona in its middle and Made From = its bar, in the EXI collection. Colours: Halves, Alternate (mirrored about the middle), One Colour or All Red; a flash pattern (LAFD / California LED Triple by default - every lamp gets the whole triple); radiation on the outer lamps (pointing outward), every lamp or none. Lamps on both sides of the vehicle (a left and a right row, from two meshes or one mesh round the body) make one bar: each lamp's partner is the one across from it, the halves (Colours Halves, Bar Halves in Turn) are the two sides, the outer lamps radiate out of the sides, and the bar is shown as body lighting. A lamp on one side and the one across from it are never joined into one lamp. Corona Size: 0 (auto, the default) gives each lamp the size Auto Corona Size gives it (about 15, side lamps 10, turn signals and brake lights 12 - 15); at most 25. Side Pattern (shown for 4, 6, 8 ... lamps, with a two-group pattern) times the two halves of the row:

- **Bar Halves in Turn** one half 0.0, the other 1.0 (split at the middle of the row, so a bar on one side of the vehicle still alternates; with a left and a right bar: left against right)
- **Crossover (X)** outer lamps of one half with the inner lamps of the other, then the other way round
- **Staggered Sweep** each half lamp by lamp from the middle outwards, the other half the same half a cycle later
- **Inside / Outside** inner lamps against outer lamps
- **Vehicle Sides** the pattern's Groups (as before)

Steady Red Lamp: the forward-facing lamp nearest the middle burns steady red (California Vehicle Code 25252). Timing (emergency bars):

- **Pattern** the flash pattern and Side Pattern
- **Random Pairs** every pair of lamps (mirrored about the middle) gets its own random burst - single, double, triple, quad, LED triple, long-short ... - at its own spot in the cycle; the two lamps of a pair half a cycle apart. Seed: another number, another pattern
- **LAFD Random** LAFD triples on every lamp, each pair at its own speed (Speed Spread, 12 %), so the pairs slide past each other and the bar never repeats - the look of the LAFD rigs. Pairs stay half a cycle apart

### Light Bar box

(light panel) for a lamp of a built bar - the bar as a whole - or for any lights selected together at two or more spots ("Selected Lights Together"): their lamps are put in order from the left (front) end, lamps mirrored about the centre line become partners. Random Pairs and LAFD Random work from 2 lamps on (2 lamps = one pair, half a cycle apart). Re-timing, a pattern or Mirror Sides groups the selection as a light bar from then on (lamps taken out of another bar leave it; it is numbered again). Click a timeline number to make that lamp the active one

- it stays in the selection (Shift+click adds a lamp). Traffic Advisor menu (traffic advisors and selected lights): Left Arrow, Right Arrow, Center Out (builds that stay on, then dark), Left / Right / Center Out Chase (one lamp runs), Outside In, Bounce, Scatter (random order, new seed = new order), Warning: Halves, Even / Odd, Ends. Left / right is the vehicle's left / right, from where the lamps are. Random Pairs / LAFD Random (a new seed each click), Pattern and Sides menus (emergency bars). Mirror Sides: Off / Opposite / In Step - when a lamp's timing changes (here, in the Flashing box or a flash of its Multi-Flash), its partner on the other half gets the same flashes half a cycle later (Opposite) or with it. Left -> Right / Right -> Left copy one half onto the other. Adjust All Together: speed %, later by (part of a cycle), flash length % for every lamp, all flashes with it. Colours...: colour every lamp as Build Light Bar does - Halves, Alternate, One Colour, All Red (Colour A / B). Each lamp gets the Light Color (also its radiation's colour), the Polygon Color and a corona texture of that colour: its own when that fits (or its name tells no colour), else one the bar or the scene already uses for that colour, else Build Light Bar's (amber: yellow). Mirror Lamps (on): a lamp's colour and corona size go to its partner on the other half too (the first and the last lamp, the second and the one before ...), also from the Corona box. Corona Size (All Lamps): every lamp's corona at once. Timeline: one cycle of every lamp (left end first) as a row of blocks; a lamp at another speed shows its frequency. Click a number to select that lamp; its Frequency, Offset and Length are below (that lamp only, all its flashes follow, Mirror Sides applies), and its Colour and Corona (all its parts; Mirror Lamps applies, the box names the partner lamp). Select Bar Lamps (arrow button).

### Body Lighting

(light panel, always there) sets up every selected light in one go - one lamp or many. Lamps selected together that are spread over the vehicle (most of them more than 20 game units from the next one: grille, corners, sides - not side by side in a bar) are body lighting: the group's box is then called 'Body Lighting: N lamps' and shows these buttons first, then the timing tools of the Light Bar box. So is a built emergency bar whose lamps are spread that way (e.g. built from both sides); traffic advisors, turn signals and brake lights stay light bars.

- **DOT Marker** amber on the front half of the vehicle, red on the rear half, steady, at night (US FMVSS 108 markers)
- **Headlight** Head Light type, white, steady, one radiation per lamp on the road ahead
- **Brake Light** Brake Light type, red, steady
- **Emergency Pattern** Blue Light type (colours kept) with a flash pattern. Groups 'Auto' finds the sides: lamps left and right of the centre line flash in turn (0.0 / 1.0); lamps on the centre line or all on one side go front (0.0) against back (1.0). The box says which it found. 'Auto' is also in the Groups list of Flash Pattern and Preset Pattern.

Every selected lamp (2 or more lights): Colour (All) - one colour for the Light Color (also the radiation's), the Polygon Color and a corona texture of that colour - or Light and Polygon colours on their own, Corona Size, and Corona / Polygon / Radiation on or off, for all of them at once. Stagger Flashes spreads the flash start of the lamps evenly front to back, left to right or round the vehicle (a chase): lamp k of n starts at Start + Spread x k / n (Spread 2.0 = one whole cycle), Reverse turns the order round. Frequency and flash length stay.

### Join Lights

(Polygon box, 2 or more lights selected) joins the selected lights into the active one (it keeps its settings), makes the polygons again from the model and removes polygons that are there twice - in one go. Polygons: Recalculate (the model faces the lights were made from, else the faces behind them), Keep Shape (each corner laid onto the model) or As They Are. Corona to the Middle moves the corona to the middle of the joined light. Mirror pairs and light bars of the joined lights are tidied up.

### Clean Duplicates

(Light Checks) removes lights that are exact copies of another (same polygons, corona and settings) and polygons a light has twice - the game draws both, so they show twice as bright. It asks first, with counts.

## Game Limits

Taken from all 127,203 lights in the game's and the installed mods' prototypes. The settings cannot go past them (typing, paste, import) and the export clamps them again and warns:

| Setting | Range |
|---|---|
| Corona Size | 0 - 256 |
| Flash Frequency | 0 - 20 |
| Flash Offset | 0 - 10 |
| Intensity Limit | 0 - 0.99 |
| Burn Status | 1 - 7 |
| Polygon Offset | 0 - 20 |

Positions (corona, polygons, radiation) must be within 10,000 game units of the model origin; invalid numbers are written as 0.

The export also warns when two lights of one lamp both radiate and when the 4 radiation positions lie on top of each other or in a line.

## Prototype Settings

Game & Mod > Prototype Settings (after importing a prototype): the unit's own settings, with the names the game itself uses (em4.exe's script enums):

- **Unit** Name; vehicles: Vehicle Type (the VT_ type scripts check, e.g. DLK, RTW, GTF), Passengers, Transport Places, Driver, Sound Set; persons: Role, Squad, Gender, Voice, Animal
- **Movement** Moves On (Car / Truck / Offroad / Boat / Ship / Air ...), Placement, Collision, Footprint terrain
- **Abilities & Equipment** what the unit can be (Accessible, Transportable = towable, Recoverable = crane, Coolable, Cutable ...), the equipment crews can take from it (Hose, Fire Axe, Chainsaw, Shears, Extinguisher, Jump Pad, Road Block, Flash Grenade) and how it starts (Locked, Hidden, Person Enclosed)
- Model & Fire Model, Half Burned / Burned model, Material (materials.xml),
  Burn Mark, Explosion and Wreck, Shot Resistance
- **Shadows & Display** Cast / Receive / Fake Shadow, Lit, Reflection ...

Text fields suggest values while you type (models, materials, terrains, person prototypes, wrecks, emitters of the game and the mod); a path the game would not find is shown in red. Each changed setting has a revert arrow; Revert drops all changes. Copy From... takes settings from another prototype (e.g. a stock DLK's type, terrain and equipment for a new ladder truck); choose which groups; the name is never copied. Only the settings you change are written on export - every other byte of the prototype stays as it was. Values the game's lists do not name are kept and shown as "Other (n)". Seats, Speed & Crew (under Unit): a squad unit's crew seats, patient / prisoner places, speed, price, default crew and buyable equipment are not in the prototype but in the unit file (Units/.../unit.xml) that names it - the add-on finds it in the mod (or the game's Data, read only). Crew Seats = \<space>, Transport Places = \<loadspace>. Crew: - / + per crew member, Add Crew lists the Units/Personnel ids; Equipment: Add / X with the Units/Equipment ids; a warning shows when the crew does not fit the seats. Changes go into both the campaign and the free play block (only the values you changed). Save Unit File writes them now (export does it too); the first time the file is backed up as unit.xml.bak. The prototype's own NumPassengers / NumTransports are shown as Proto Passengers / Transports.

## Children, Doors & Wheels

Game & Mod > Children, Doors & Wheels lists the prototypes the vehicle loads (children, doors, wheels, superstructures) with where they sit. Red = the file is in neither the mod nor the game (the game would leave it out). Show in Viewport (eye) draws a coloured marker and the name at each one in the 3D view, so lights can be placed around doors and ladders; the cursor button puts the 3D cursor there. When Prototype Parts has shown the parts, the eye shows and hides those parts with their models instead.

## Auto Light Rig

Game & Mod > Auto Light Rig... finds the lamps of a vehicle model by itself and makes all its lights in one go. The dialog first shows what it found.

- How a lamp is found: every face gets the colour of its texture where it
- lies (or its material colour). Red, amber, blue, white and light grey faces
- that touch make one lens. Where it sits and which way it faces gives its
- job: white / light grey at the front, facing forward, low  -> Head Light red at the back, facing back                          -> Brake Light amber at a corner or on a mirror                      -> Blinker (L/R) blue on the roof or low in the grille                 -> Blue Light red / amber on the roof                               -> emergency lamp small red / amber on the flank                        -> side marker white at the back / on the roof                       -> Reverse /
  White Flasher
- A colour that covers much of the model (paint, stripes) is not a lens; a
- long patch on the roof is a light bar and is cut into lamps. Where the
- model has no amber lens, a corona-only blinker goes at the outer edge of
- the head / tail lamp - as the game's own vehicles have them.
- What is made: each lamp a light from its own model faces (Recalculate,
- Keep Shape, Made From work as on lights made by hand), corona in the
- middle, the type's preset and the lens colour. Emergency lamps get the Flash
- Pattern (left / right found by itself), head and emergency lamps a
- radiation area, left / right lamps become linked mirror pairs. Everything
- goes into the collection 'EM4 Auto Rig'. Running it again replaces only the
- lights it made (Replace Last Rig); lights made any other way are never
- touched.
- Options: which lights to make, Flash Pattern, Radiation, Mirror Pairs, and
- under Detection: Max Lens Size, Paint Share, Merge Faces. Red / amber /
- blue roof lamps on a vehicle painted that colour are found when they
- are light bar pieces or their shade stands apart from the paint
- (brighter, paler or another hue); raise Paint Share only for lamps in
- exactly the paint's colour.
- Checked against the game's own vehicles (stock models and lights): of the
- lamps it makes, 20/25 head, 34/34 brake and 65/69 blinker lamps sit where
- the game has one; it finds about half of all stock lamps (stock lens
- textures are tiny and dull). Look over the result - it is a fast start,
- not a finished rig.

## Prototype Parts

Game & Mod > Prototype Parts (after importing a prototype or making a New Prototype): Show Parts turns the prototype's physics boxes, children, doors, wheels and superstructures into objects in the collection 'EM4 Parts' - wire boxes for the physics, arrows for the children, with each child's own model loaded (needs the EM4 v3o importer/exporter; one wheel model is shared by all wheels). Move, turn and scale them like any object, then Apply Parts.

- Doors Open swings the doors open by their Open Angle about their axis
- (change a door's angle in the panel with the door selected) - to see that
- they open the right way and clear the lights. Doors For (next to it)
- swings all doors, or only those the game opens for Person, Equipment or
- Special: the first door of that use and, when its Group is not 0, every
- door of its group, as the game does (the RTW's Special opens both rear
- doors, Person its side door). Sliding doors stay shut (the game plays
- their model's animation). Steering turns the wheels that steer.
- Showing and hiding: the Children and Physics buttons at the top of the
- panel show or hide all children, doors, wheels and superstructures with
- their models (the same eye as Children, Doors & Wheels), and all physics
- boxes, each on its own. A part's own eye in the Outliner takes its model
- and door hinge with it; a model can still be hidden on its own. Screenshot
- Mode hides only the parts' axes and the physics boxes and leaves the
- models in the picture. Show Parts shows them all again.
- Apply Parts writes only what changed: positions and Rotation of children,
- doors, wheels (3 decimals, as the editor writes them), the size and middle
- of the physics boxes, door angles. Everything else stays exactly as it was.
- The next export writes them into the prototype (the panel shows how many
- wait); Hide Parts removes the part objects (Apply first to keep edits).
- As the game reads them: a box's middle = modelTrans + the body's x y z +
- the box's x y z, sizes are full sizes along the model's x / y / z; a
- child's Rotation turns its own axes into the model's. Checked on rtw: its
- door models land on the side and back of the body and open outward.
- Cylinders, capsules and spheres are drawn in their shape (a cylinder or
- capsule runs along its own z; a capsule's length leaves out its round
- ends) and their middle, size and turn are written back.
- Copy Part copies the active child, door, wheel or superstructure with a
- new ID: Mirror puts it on the other side (turned the way the stock
- vehicles have their right wheels and doors), Same Place leaves it where it
- is. Add Part adds one at the 3D cursor (pick its prototype file), Remove
- Part takes the selected ones out (Undo brings them back), Set File points
- the active one at another prototype. Apply Parts writes these too; the
- next export with Keep Prototype puts them into the file (exporting into
- another file warns and leaves them out).
- Add Physics Box makes a new physics box, also in a prototype that has no
- physics yet: in Edit Mode       "Physics Box From Faces": around the selected faces
  - of the model, along the mesh's own axes. The way to
  - box single walls of a house that is one mesh.

  Around Each Mesh   a box around every selected mesh, turned as it is Around All Meshes  one box around all selected meshes At the 3D Cursor   a box of the size you type (game units)
- A flat wall or floor gets a box at least Least Thickness thick. The box
- takes the mass and friction of the prototype's last box; the first one
- gets a stock car's, or on a house or an object 10 and 30, as most of the
- game's. The new box waits for the next export at once; after moving or
- scaling it use Apply Parts. Physics shapes can also be copied with Shift+D
- (Apply Parts adds the copies), with Copy, and taken out with Remove Part
- (deleting only the object in Blender does not remove it from the
- prototype). Router Collision, in the panel with a shape selected, is the
- editor's tick of that name. A physics file shared by several prototypes
- (persons) can't be changed here.
- An enterable house is many prototypes: the floor's, and one for each wall
- and piece of furniture (its children). Each has its own physics, so load
- the wall's prototype to change the wall's boxes.
- Edit Parts works like Edit Radiation Plane: while editing, nothing else
- in the scene can be picked, so only the parts move (G) and turn (R). The
- arrow next to it edits one kind only (children, doors, wheels,
- superstructures or physics). Apply writes them as Apply Parts does,
- Cancel puts every part back as the prototype has it; either way
- everything can be picked again. It shows the parts first if they are not
- shown. A part's scale is locked: the game has none.
- The selected part's game settings are in the box below, as the game
- editor offers them: child           Name, Instantiate, Shown: Intact / Half Burnt / Burnt
  - (BurnStatus; with none ticked the game shows it always).
  - Instantiate on: when the parent is placed, the game
  - makes the child an object of its own (named by Name,
  - with its own physics). Off: the child stays part of
  - the parent's model and is shown by its burn states.

  wheel           Steers: the wheel turns when the vehicle steers door            Axis (X / Y / Z in the door's own axes), Type

  - (Revolving: turns about its axis by the Open Angle;
  - Sliding: the game plays the door model's own
  - animation), Used For (None, Equipment, Person, Special)
  - on a vehicle, or State (Closed, Open, Locked, Always
  - Open) and Entrance on a house, Group (doors of one group
  - open together), Open / Close Sound

  superstructure  Name: type it or pick one of the names the game looks

  - for (cannon, l1 - l4, basket, arm, hook, boat ...); the
  - box says what the game uses it for
- A Type or Action Type the editor does not offer is shown in red and
- kept. Apply Parts writes only the settings you changed. Parts shown by
- 2.4 ask for a Rebuild before their settings can be edited.

## Make Part Prototype

Prototype Parts > Make Part Prototype (with the vehicle's prototype kept): the selected meshes - a wheel, a door, a ladder, a light bar that is still part of the body - become a prototype of their own, as the game's vehicles have them, instead of staying baked into the body.

- **Kind** Wheel, Door, Superstructure or Child (guessed from the name)
- **Name** the file name, by default \<vehicle>_\<mesh name>
- **Origin** Middle (the middle of the meshes: a wheel's hub) or Object Origin (the active mesh's origin: set it on a door's hinge first). The part's model is written around this point and the part is placed at it.

It writes into your mod (never into the game's Data):

- Models/\<the vehicle model's folder>/\<name>.v3o   the meshes
- Prototypes/\<the vehicle prototype's folder>/\<name>.e4p

with the settings the game's own parts of that kind have (counted over the stock files: an object, no physics, Placement, Lit, Collision, Terrain Class and Fake Shadow as on the stock wheels, doors, superstructures or children), and adds it to the kept prototype at its place with a new ID. A wheel in front of the middle steers (as 331 of the 713 stock wheels), one behind does not; a door opens 90 degrees about its up axis (check it with Doors Open). The next export writes the new part into the prototype. Existing files of that name are only replaced with Overwrite (backed up first). The meshes are hidden (Hide the Meshes) and from then on are left out of the vehicle's model - by Export Vehicle and the v3o exporter (1.4) - so the body does not carry a second, static copy. The eye button next to Make Part Prototype shows them again.

## Check Prototype

Game & Mod > Check Prototype looks over everything before you go into the game and lists errors and warnings, with a select button for lights: the Light Manager's light problems, corona / lightmap textures not in the mod or the game, the export's own warnings (values past the game limits), prototype paths (models, wreck, explosion, children) the game would not find, commands the game does not know, no unit.xml using the prototype, a crew that does not fit the seats, unknown crew / equipment ids, lights that are exact copies of another and polygons a light has twice, lights with Bright Light and polygons (the game does not show those polygons, see Bright Light), radiation the game cannot show as one lightmap (not 4 corners, or a skewed 4-corner area; Fix makes it one rectangle), Prototype Parts changes not written yet, the New Prototype checks of the kept prototype, and changes not exported yet. For the children, doors and wheels: two parts with the same ID (the game finds a door's object by its ID), a door without its Door settings, a door Type or Action Type the editor does not offer (or a house door with a vehicle's use and the other way round), a door axis other than X / Y / Z, and wheels of which none steers.

## Export Vehicle

Game & Mod > Export Vehicle writes the whole vehicle in one go:

- **Prototype and Unit File** the kept prototype with the scene's lights, its settings, commands and part changes, and the unit file (as Export with Keep Prototype)
- **Model (.v3o)** the body: the scene's model meshes without the lights, radiation planes, Prototype Parts and meshes made part prototypes, into the file the prototype's ModelName names

Check Prototype runs first: with errors nothing is written and the first ones are shown (Despite Errors writes anyway); the error that the model does not exist yet is left out when the model is being written. Every file is backed up first (BACKUPS). It refuses to write the game's own prototypes or models: a prototype in the game's Data, a ModelName outside mod:Models, or a model only the game has (written into the mod it would replace the game's for every prototype that uses it).

## Check Mod

Game & Mod > Check Mod reads every prototype of the mod (the Mod folder) and lists what is wrong, in a popup and in the text 'EM4 Check Mod':

- **errors** a file that cannot be read; a model, child, wheel, door or superstructure file not in the mod or the game; no model and no children; two lights with one id; missing required parts of the file
- **warnings** a file that reads but would not be written back byte for byte (exporting into it would change more than what changed); the path stored in the file is not where it is (the game's editor saves to the stored path); burnt models not found; two parts with one ID; fields the game's editor needs are missing; a text (XML) prototype, which is not checked; no model and no children (nothing shows)

Particle prototypes are not checked for a model: their ModelName names an effect. Fix Safe fixes what is safe - the stored path and the fields the editor needs - only in files that are written back byte for byte, each backed up first. The game's Data is never changed (it can be checked: 4,253 of its 4,296 prototypes are clean, the rest are the game's own leftovers such as cinema01's missing models).

## Vehicle Commands

Game & Mod > Commands (after importing a prototype): the buttons the unit gets in the game, in the order the game shows them. The list knows every command of the game and of the active mod: commands built into the game (on the game's prototypes), and 'object Name : CommandScript' in the game's and the mod's Scripts folders. Selecting one says where it comes from. Commands are sorted into groups by what they are for: Vehicle, Person or Vehicle & Person, then Helicopter / Air (fly, land, rope), Fire, EMS, Police, Rescue / Tech or General. The group comes from the prototypes that already use the command (a Fire Department person, an ambulance ...), else from the script (SetPossibleCallers, Vcmd / Pcmd names, what it does). Mission-only commands have their own group. Dummy... commands are not offered: they are flags scripts give a unit while running, nobody can press them and no prototype carries one.

- **+** Add menu: Search All (type a name or a group, e.g. 'fire'), Type a Name, or pick from the group submenus (a tick marks commands the unit already has). Adds after the selected one
- **-** remove the selected command
- **arrows** change the order
- **pencil** add a command by name (e.g. one from another mod)
- **Refresh** read the scripts and prototypes again - after adding or renaming a command script in the mod (also the round arrow in the box header)
- **Revert** drop the changes
- **Sort by Group** this unit's own commands first (General, Helicopter, Fire, EMS, Police, Rescue), then shared ones, then the rest; the order inside a group stays as it was

Until you change something, export leaves the prototype's commands exactly as they are. After a change, export writes this list (the report says how many) and nothing else in the prototype changes. A name not found in the game or the mod is shown in red.
