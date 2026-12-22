# Changelog

## 3.2.1

3.2 merged with the changes made to 3.1 for the Northshore mod.

- Reload Child Models (Prototype Parts): loads the models of the children, doors, wheels and superstructures from disk again after exporting one. The parts stay where they are, unapplied changes too. The button next to a part's file reloads only that model.
- Copy From (Prototype Settings) can also copy the other prototype's commands; they replace this prototype's.
- Add Physics Box shows the size of the box, and in a prototype with more than one physics body asks which one it goes into.
- Removing the last physics shape warns that the prototype is then written without physics.
- Export Without Hidden Lights, in both export dialogs.
- Physics changes still waiting in .blend files of the changed 3.1 are kept.

## 3.2

For houses and objects as well as vehicles.

- Add Physics Box: new physics boxes from the faces selected in Edit Mode, around the selected meshes or at the 3D cursor, also in a prototype without physics. Physics shapes can be copied (Shift+D or Copy) and removed, and their Router Collision tick can be changed. Boxes added here and boxes added in the game's editor meanwhile are both kept.
- A prototype can be exported without lights; an existing file's own lights then stay.
- Houses, enterable ones included: all 551 of the game's (369 OpenHouses, 182 Houses) load, show their parts and export byte for byte the same.
- Update Automatically warns when a file could not be read, a change could not be kept or the file has a new fault.
- The sidebar tab is called "EM4 Prototype Tool"; the buttons and the File menu say Import / Export Prototype. Import has Show Parts.
- A new prototype from scratch is kept in the scene when none was, so its parts and physics can be edited at once.
- A new house or object gets the mass and friction most of the game's have (10 and 30), not a car's.
- Fixed: a child whose stored rotation is rounded badly (one each in bank_k_floor and hotel02_floor) counted as changed on Apply Parts.

## 3.1

- Build Light Bar (and every Simple Shapes) no longer flattens a lamp of a few flat facets into one polygon: a light bar segment with a front and a sloped top 39 degrees up became one plate tilted half way between them when two touching segments made one lamp. Each facet now keeps its own polygon (faces lying in one plane still become one); lenses of many small faces (LED cups, curved covers) still become one outline. Seen on losiii's KME light bar.

## 3.0

- Make Part Prototype: selected meshes become a wheel, door, superstructure or child prototype of their own (their own .v3o and .e4p in the mod, with the stock settings for that kind), added to the vehicle at their place with a new ID, and left out of the body from then on.
- Export Vehicle: the prototype, the unit file and the body's .v3o in one go, after Check Prototype, with backups; the game's files are refused.
- Check Mod: every prototype of the mod - reads and writes back byte for byte, its stored path, its model and part files, duplicate IDs - with Fix Safe for the stored path and the editor's fields.
- Fake Volume in the Live Preview: the first radiation area faces the camera as in the game (the layout read from em4.exe).
- Update Automatically: the kept prototype is read again by itself when the game's editor saved it.
- Find Prototype: load a prototype by typing part of its name.
- Check Prototype no longer warns about an object prototype saved in Prototypes/Vehicles: the game's wheels, doors and superstructures are saved there.
- Needs EM4 v3o importer/exporter 1.4 to leave the part meshes out of a model exported with it (Export Vehicle leaves them out with any version).

## 2.9

- Children's models from your mod: with no Mod folder set, the mod the kept prototype is in is used, so its own wheels, children and superstructures (mod:Prototypes/... that only the mod has) are found. Before, only the game's Data was searched then, and they showed as "model not found". Import Model looks in the imported file's mod too.
- Load Prototype: keep a prototype without importing its lights.
- Update Prototype: read the prototype again after changing it in the game's editor, keeping the scene's lights and the changes not exported yet. The Prototype box turns red when the file changed.
- Prototypes stay right when the editor changed the file: a part change waiting for the export goes to its own part (by its ID), not to the part now at its place in the list (before, a part removed in the editor could make the next export move another part); a part added here whose ID the editor gave to another part gets a new ID; the parts shown are the prototype's as it is now after Load, Update, Import and an export into a changed file (they stayed the old ones, and Apply Parts could write onto other parts).
- Copy Part and Add Part on a prototype with a part without an ID (4294967295: 255 of the 63,076 parts of the game and mods) gave the new part ID 0; it now gets one more than the highest real ID.

## 2.8

- Auto corona sizes by kind of lamp: light bar lamps about 15, side lamps 10, markers from 9, head lights and brake lights / blinkers 12 to 15, a bigger lamp a little bigger, never over 25 (2.7 gave about 20 to most lamps). A sideways Blue or Special Light is a side lamp unless lamps facing front or back are within 20 game units (a roof bar's side and end lamps stay light bar lamps). Auto Corona Size, Create EM4 Light, Load Preset, Build Light Bar, Body Lighting and the Auto Light Rig use it; Auto Corona Size reports the sizes per kind. The usual lamp of each kind is measured: light bar, side and marker lamps on the KME engine and truck, head and brake lights over 83,052 lamps of 17 mods.

## 2.7

- Build Light Bar on both sides of the vehicle: a mesh with lamps on the left and the right side (or a left and a right mesh) makes one bar of every lamp. Before, a lamp and the one straight across the vehicle were taken for a lens over its reflector and joined into one lamp with its corona in the middle of the vehicle, and with two meshes the partners and halves ran front / back. Now each lamp's partner is the one across from it (Mirror Sides works), the halves are the sides, and the outer lamps radiate out of the sides.
- The Body Lighting box is shown for a built emergency bar spread over the vehicle too (before, only for lights selected together).
- Corona sizes: at most 25 and sized from the lamp. Auto Corona Size (Auto, in the Corona box) sizes the selected lights' coronas from their lamps' boxes: about 20 for a lamp the size of most stock lamps, 10 to 25. Create EM4 Light, Load Preset, Build Light Bar (Corona Size 0 = auto, the default), Body Lighting and the Auto Light Rig use it. Measured: the game draws a corona the same size on screen at any distance (em4.exe 0x46b894: Corona Size x camera distance x 0.0004), and 96% of its own lamps with a corona and polygons use 25 or less (982 lamps; nearly all 20, blue lights 35), whatever the lamp's size. Auto Radiation's Auto Size still reads the corona, so a smaller corona gives a smaller radiation.

## 2.6

Radiation as the game draws it: Auto Radiation makes one rectangle per light laid out for its lightmap, and every lightmap says what it looks like.

- Why radiation came out off and skewed: the game stretches the whole lightmap over each 4-corner radiation area by fixed corners, on two triangles (em4.exe 0x46dd69). A fan of 5 - 8 corners showed the lightmap again in each piece, off to the sides of the lamp, and a 4-corner area that is not a parallelogram shears it and moves its middle. The game's own lights have one near-parallelogram area each (85% of the 624 stock areas are within 10% of one), laid out so the light starts at the lamp.
- Auto Radiation: Area Rectangle (new default) makes that one area per light, laid out for the lightmap: a headlight.tga beam starts at the lamp, a semicircle.tga half glow has its bright edge at the lamp, a round glow is centred on the lit spot. Lightmap: Fitting sets the one the game's own lights use (headlights headlight.tga, blue lights circle_bold.tga, brake lights semicircle.tga ...), Keep Each Light's keeps it, or pick one. Area Outline makes the outline as before. The Auto Light Rig, Body Lighting's headlights, Build Light Bar and the Halogen Rotator's beams (headlight.tga) make rectangles too.
- Make Rectangle (Radiation box, Light Manager, right-click menu) turns an existing outline into one rectangle over the same ground, and a skewed 4-corner area into the parallelogram closest to it.
- The Radiation box (in red), the Light Manager, Check Prototype (with a Fix) and the export warn about radiation the game cannot show as one lightmap: not 4 corners, or a 4-corner area skewed by more than 20%.
- Lightmaps by look: the picture button next to the Lightmap field lists the lightmaps by look with their pictures, each with what it does (hover) and how many of the game's own lights use it; the look of the light's lightmap is shown under the field and after each name in the magnifier list (see TEXTURES).
- A child's Instantiate is now known (em4.exe 0x44ea30): on, the game makes the child an object of its own when the parent is placed; off, it stays part of the parent's model, shown by its burn states.
- Prototype Parts: hiding a child, door or wheel (its eye, or the Children eye) now hides its model too; before, only its axes went and the model stayed. New Children and Physics buttons show or hide the parts and the physics boxes separately.
- Screenshot Mode hides the parts' axes and the physics boxes and keeps their models in the picture.

## 2.5

Prototype Parts: each child, door, wheel and superstructure has its game settings in the panel, Edit Parts edits the parts on their own like Edit Radiation Plane, and the door preview opens the doors as the game does.

- Edit Parts: while editing only the parts (all, or one kind) can be picked; Apply writes them, Cancel puts them back. A part's scale is locked (the game has none).
- The selected part's settings, with the game editor's choices: a door's Axis, Type (Revolving / Sliding), use (on a vehicle None, Equipment, Person, Special; on a house Closed, Open, Locked, Always Open and Entrance), Group and sounds; whether a wheel steers; a child's Name, Instantiate and the burn states it is shown in; a superstructure's Name, with the names the game looks for. Apply Parts and the next export write the changed ones; everything else stays exactly as it was.
- Doors For: Doors Open swings all doors, or only those the game opens for Person, Equipment or Special (em4.exe 0x4fb5f0: the first door of that use, with the doors of its group). Sliding doors stay shut. A new Axis turns the door's hinge at once.
- Steering turns the wheels that steer, to check which ones do.
- Check Prototype checks the children, doors and wheels (see CHECK PROTOTYPE).
- The guide said every stock door turns about 0 0 1: 10 of the 323 turn about their own y (0 1 0).

## 2.4

Recalculate Polygons no longer makes lights that spread across the model, Auto Radiation aims each light where it lights the ground in game, and Auto Light Rig no longer takes blue roof paint for lamps.

- A lamp model made a light ('Make Emergency 4 Light' on the lamp itself) was taken for light polygons: Recalculate looked for model faces behind it, took the end plate of the bumper it sits on and put those faces in place of the lamp, so the lamp was gone from the model and the light covered the plate. Now the lamp stays in the model as it was (it is no light any more) and a new light is made from its front faces, in EXI, with its settings. A 3D lamp body without polygons made by the tool counts as such a part too. The Polygon box says in red when a light is a model part the v3o importer made.
- Behind the Light (and Auto) never takes model faces that reach far past the light: less than 60% of them under the light's outline. The light's size is now its size seen from the front; a lamp-shaped light with sides counted all of its surface and looked like a match for a panel far bigger than its front. When the faces behind reach too far, Behind the Light warns and leaves the light as it was, and Auto keeps its shape. On a 78-light fire engine, 8 front flashers and turn signals that Behind the Light spread over model faces mostly outside them (a third to four fifths of the new polygons outside the light) are now left as they are, and 2 rear light bar lights leave out a face reaching past them.
- Keep Shape: a corner of a light made of a whole lamp (front and sides) could come out of the lamp onto the model next to it (the bumper above it) or slide over to the far side of the lamp, up to 6 game units, and pull the light out of shape. Now a corner only moves across the light as far as the light stands off the model: on the fire engine its 6 side lamps move at most 2 game units. Every other light of it comes out of Recalculate exactly as in 2.3.
- Auto Radiation tells the side a lens faces from the model around it: rays from the lamp find its housing right behind the lens and room in front. 2.3 turned round every lens facing the middle of the vehicle, so the ambers on the back of a front light bar shone forward and the inner lamps of the rear corner light bars shone outward; now they face back and in. Light goes through a clear cover as far as its texture is clear (an image's Alpha in the material, or the v3o's transparency 2). With no model, or a closed opaque cover, the 2.3 rule stays.
- The cone of a diffuse lamp (LED Emergency, Brake / Tail, Turn Signal, From Lens Direction) points where its light reaches the ground past the model (the cosine law, 512 rays). A marker on the cab's front edge facing up and forward gets a cone ahead instead of a circle under the cab. A lamp that lights more of the roof or bonnet next to it than of the ground, or whose light lands within 10 degrees of its lens direction, keeps its lens direction. On the 72 radiating lights of a fire engine: the 2 ambers on the back of the front light bar face back (they had been turned by hand), the 2 inner rear lamps face in, turned 34 degrees back to where their light lands, the 5 cab markers get cones ahead, 2 rear light bar lamps turn 12 and 16 degrees, and the other 61 come out exactly as in 2.3.
- Auto Light Rig: on a vehicle painted blue, a blue patch on the roof is a Blue Light only when it is a light bar piece or a small patch clearly not the paint's shade, as red and amber roof lamps already were. Over the game's 207 vehicles (with the v3o importer 1.2, which finds the textures in Data\basedata) this drops 14 roof patches of blue paint on 8 of them (blue civilian cars and TEC vehicles) and no lamp the game has. Blue lamps low in the grille or bumper are found as before.

## 2.3

- Close lamp heads stay separate. Build Light Bar's auto Merge Distance merged traffic advisor heads less than 5 game units apart into one lamp; now it merges only small segments (LEDs of one lamp), and a head above another (two rows) no longer joins it. Simple Shapes joined separate heads of one light into one polygon across the gaps between them; now every lens keeps its own (a lens over its reflector, and faces left unwelded, are still one lens). On a 78-light fire engine every light comes out exactly as in 2.2.
- Screenshot Mode (Live Preview and the 3D view header): the radiation plane objects and all helper lines are hidden, the coronas, polygons and radiation glow stay.
- Several lights selected: Light Type, Light Visibility, Show Corona / Polygon / Radiation and the Polygon Color now change all of them, like Corona Size and Light Color already did. Colour (All) sets the light, polygon and corona colour of all of them in one go. The Radiation box shows its colour (the game uses the Light Color).
- Body lighting: lamps spread over the vehicle are found, and the group's box is called 'Body Lighting' with its buttons first. It sets the colours, corona size and Show switches of every selected lamp, and Stagger Flashes times them one after another (front to back, left to right or around).

## 2.2

Speed. Measured on a copy of a 78-light fire engine with an 850 KB prototype, one redraw of the EM4 sidebar took about 260 ms and now takes about 14 ms:

- The animated Live Preview no longer redraws the sidebar 30 times a second, only the 3D view itself. Every flash redrew all the EM4 panels, which kept Blender busy all the time.
- Light Manager (about 170 ms -> 5 - 9 ms): the problems of each light are worked out once per redraw instead of two or three times. The Multi-Flash check is remembered for each timing (it sampled every flash over a whole cycle, for every light, at every redraw). Double radiation reads each light once instead of once per pair.
- Game & Mod panel (about 90 ms -> 4 ms): the commands of the kept prototype are read once, not at every redraw (a big prototype takes 70 ms to read). The prototype settings read the kept copy once per redraw instead of once per setting, and the backup list is read again only when its folder changes (or after 2 seconds).
- Hide Blocked Coronas traces again only when the view, the scene or the frame changes (and at least once a second), not 7 times a second.
- Everything shows and checks exactly as in 2.1: compared on that vehicle and on 4,000 random Multi-Flash timings.

## 2.1

- Bright Light: why light polygons did not show in the game. em4.exe draws the polygons of a light with Bright Light black as soon as its brightness changes, so a flashing Bright Light never shows its polygons (a bug in the game; no light of the game uses Bright Light). The Light panel shows it in red under Bright Light, Check Prototype and the export warn about every light with Bright Light and polygons, and Fix All Safe turns Bright Light off. Bright Light itself is explained right: the radiation and polygons follow the daylight - full at midday, a third at night - where normal lights are full at night and a fifth at midday (read from em4.exe, see Bright Light).
- Live Preview like the game: Bright Lights get the daylight level that goes with the Map Light Level, the polygons of a flashing Bright Light are not drawn, and coronas are no longer dimmed by the Map Light Level (the game never dims them).
- The export report counts the extra lights it writes correctly: polygons over the limit, radiation pieces and Multi-Flash flashes (it called them all "polygon-only lights for lights with more than 8 polygons").

## 2.0

- The whole add-on is now losiii's own code, published under the GNU General Public License version 3 or later (License.txt). The parts that still came from the original "Emergency4 (.e4p)" exporter were written anew: Load Preset, Create EM4 Light, Corona to 3D Cursor, the texts of the light types and the default prototype path. See SPECIAL THANKS.
- A Blender extension (blender_manifest.toml) instead of a legacy add-on: install it with Preferences > Add-ons > Install from Disk (see INSTALL). Disable EM4 Prototype Tool 1.x first; 2.0 will not start next to it.
- Load Preset gives each light type the look most of the game's own lamps of that type have (measured over the 4,294 stock prototypes), e.g. a blue light: corona_bluelight.tga at size 35, circle_bold.tga lightmap, Flash Frequency 3.0, Intensity Limit 0.98, Burn Status 7. Head lights and blinkers are shown at night only, as on the game's vehicles. Create EM4 Light and Auto Light Rig use the same looks.
- Create EM4 Light makes the same light polygons as before. The model keeps its face selection, and the light's mesh is named after the light.
- Corona to 3D Cursor keeps everything else exactly in place: the light's children (also under a light scaled unevenly, or attached to its vertices) and other objects sharing its mesh, which used to move.
- Saved Timing Presets are kept in the extension's own folder; those of 1.x are still read (see INSTALL).
- A prototype saved outside any Prototypes folder gets the internal path mod:Prototypes/Vehicles/\<name>.e4p (was .../Vehicles/LightingTool/...).
- Prototype Settings without an imported prototype start from the values export writes into a new vehicle prototype.

## 1.5

- Fixed: after installing 1.4 over 1.3 without restarting Blender, Recalculate failed with "remember_shape() got an unexpected keyword argument 'cut'": the new version ran with 1.3's polygon code, which Blender had kept loaded. Now every part of the add-on is loaded from the new files when a version is installed over another. (Restarting Blender after installing 1.4 also fixes it.)
- Corona box: Corona Size and Light Color change every selected light, as the timing does in the Flashing box. A lamp of a light bar takes its other parts and, with Mirror Lamps, its partner on the other half along. Light Color is also the colour of the radiation.
- Light Bar box: Colours... colours the whole bar again as Build Light Bar does (Halves, Alternate, One Colour, All Red). Each lamp gets the Light Color (and so the radiation's colour), the Polygon Color and a corona texture of that colour.
- Light Bar box: Corona Size (All Lamps) sets every lamp's corona at once, and the lamp clicked in the Timeline has its own Colour and Corona. Mirror Lamps (on by default) gives the same colour and corona to its partner on the other half (the first and the last lamp, the second and the one before the last ...); the box names the partner.
- The corona texture for a new colour: the lamp's own when it fits (or its name tells no colour), else one that the bar or the scene already uses for that colour, else the one Build Light Bar uses. Amber uses the yellow corona.

## 1.4

- Fixed: Recalculate > Keep Shape (and Recalculate on a light kept with Keep Shape) made the polygons more complex at every click, until Blender slowed down and the shape came out wrong. Each run cut the polygons again, which only added corners. Now a light is cut only where that brings its polygons closer to a curved model, into as few pieces as do it, and only once: running it again no longer adds polygons or corners. Making the light again from the faces (Recalculate > As Made / Behind the Light, Create EM4 Light) or Join Lights lets it be cut once more.
- A light that has already grown is repaired the next time Keep Shape runs: corners on straight edges are removed (the report says how many). A light grown to 128 corners went back to 12.
- Live Preview: Textured Polygon looks as in the game - the polygons 4/3 bigger with the game's soft-edged polygon glow over them.
- Live Preview: in Dark Scene the radiation shows its lightmap on the ground, as in the game, instead of a plain area.
- Live Preview: coronas without a texture (not found, or Game Textures off) are a smooth soft glow. Coronas that share a texture are drawn together, and polygons and radiation are kept between redraws, so the preview is as fast as in 1.3 with all of this. "Game Corona Textures" is now "Game Textures" (see Preview like the game).

## 1.3

- Live Preview is much lighter: on a fire engine with 39 lights (8 of them selected) a redraw takes about 4 ms instead of 24 ms, with two 3D views 7 ms instead of 51 ms, in Quad View 15 ms instead of 101 ms. The flash timeline is worked out once every two seconds instead of at every redraw, corona textures are no longer looked up on the disk at every redraw (a new or removed texture file shows within 2 seconds, at once with Refresh Game Files), and each 3D view keeps its own corona occlusion check.
- The 3D views are only redrawn 30 times a second while something in the preview moves: a light that flashes, or the timeline playhead. With only steady lights the viewport rests instead of redrawing all the time.
- Short flashes always show: each redraw shows the brightest moment since the one before, so a flash shorter than the time between two redraws (about 33 ms) is no longer skipped now and then. The flash timeline does the same for each of its steps: a very short flash (under 8 ms) could be missing from it completely before.
- Smooth polygon and radiation outlines, the same width on every graphics card. They were jagged, and only 1 pixel wide on cards without wide-line support (Blender has deprecated that way of drawing lines).

## 1.2

- Fixed: Recalculate (and Keep Shape) pulled the corners of a light on a light bar into the parts inside the bar. Each corner was moved along one direction for the whole light, so a light wrapping round the bar's end slid past the rim onto the LEDs behind it. Now each corner moves along the way its own polygons face, a corner already on the surface stays, and faces met edge-on are passed. A corner with nothing behind it (past the model's edge) moves as its neighbours do.
- Fixed: Create EM4 Light, Recalculate, Join Lights and Build Light Bar made a lamp that wraps round a rounded corner into one flat polygon floating in front of it (too simple). Simple Shapes now uses an outline only where it stays on the faces it replaces, so such a lamp keeps one polygon per side, on the model.
- A light already damaged by the old Recalculate: undo back to before it, or Recalculate > Faces: Behind the Light, or make it again from the faces (Create EM4 Light).
- Problems in the panels are shown in red: textures not found, no polygon exported, faces skipped, folders missing, the Light Manager's problem list, Check Lights, the Parts dialogs.

## 1.1

- By losiii, who maintains and supports it: bug reports and questions go to losiii (see SUPPORT AND BUG REPORTS).
- The add-on folder is now em4prototypetool (was em4blenderlights): disable and remove the old one first (see INSTALL); 1.1 will not start next to it. Saved Timing Presets of the old version are still read.
- The Emergency 4 folder is found by itself when none is set (Steam, GOG, Program Files); a folder you set always wins.
- Light panel: the checkbox in its header makes an object a light (Blender's usual place for it); Compact Panels is the button on the right of the header. A mesh that is no light yet shows a "Make Emergency 4 Light" button.
- Right-click menu: the light tools are one "Emergency 4 Light" submenu instead of up to 16 "EM4: ..." entries. In Edit Mode the right-click menu has Create EM4 Light From Faces and Build Light Bar From Faces.
- Buttons that open a dialog or file browser end in "..." (Import Lights..., Export Lights..., Show Parts..., Add Part..., Batch Rename..., Clean Duplicates..., Join Lights & Recalculate...).
- Fixed: after opening another .blend, new and copied lights could stop getting their Order number and renames were no longer followed.
- Fixed: the light polygon preview could show the polygons of a light from the file open before, or from before an Undo, when the names were the same.
- Fixed: Edit Radiation Plane put the plane's origin off its middle for 3 and 5 - 8 corners, so rotating and scaling it went around the wrong point.
- Fixed: Create EM4 Light and Build Light Bar put new lights into an EXI collection that was not in the scene (so they vanished) and failed when EXI was excluded in the view layer; EXI is now linked into the scene and you get a warning when the view layer hides it.
- Import Model and Prototype Parts no longer load a model at a Model Scale the v3o importer cannot use (v3o importer 1.0 only takes 500 - 10000 and would change the value silently, so model and lights would not match): you get a warning instead. EM4 v3o importer/exporter 1.1 takes 100 - 100000, the same as Model Scale.

## 1.0

- The add-on is renamed from EM4 Blender Lights to EM4 Prototype Tool, as it now makes and edits whole prototypes, not only their lights. The version starts again at 1.0 (it follows 3.3). Blender treats it as the same add-on, so installing it replaces 3.x; the sidebar tab is still "EM4 Light" and every .blend keeps its settings.

## 3.3 (EM4 Blender Lights)

- New Prototype: - Model is filled in by itself: the scene's model (the .v3o it was
  - imported from or exported to, inside a Models folder) - the dialog says
  - where it comes from; else the template's.

  - Every new prototype gets physics the game can use. Fit to Model / One Box fit the boxes to the model; when no model can be measured, a default box of a median stock vehicle (202 x 86 x 84) with a warning. Sizes of at least 1, a RouterCollision for every box.
  - Children, wheels and doors move with the physics fit, so they stay on the new body.
  - Checked before anything is written, the way the editor and the game read it: every field in stock order and type, a model (or children), physics for a vehicle, paths inside the editor's folders, the editor's checklist (EditingNotes). A problem stops it with "Not written - ..." and nothing is written.
  - Verified write: a temporary file is written, read back and compared, put in place and read back again; if anything differs the old file is put back (a new file is removed).
  - From Scratch: Kind By Folder / Vehicle / Object. A person is refused (it needs a template's skeleton physics).
- Prototype Parts: cylinders, capsules and spheres are drawn in their shape and their size and turn are written back. Copy Part (mirrored to the other side or in the same place, with a new ID), Add Part at the 3D cursor, Remove Part, Set File with a file picker.
- Auto Light Rig finds red / amber emergency lamps on red-painted vehicles when their shade stands apart from the paint.
- Recalculate Polygons works on every selected light at once.
- Join Lights: the selected lights joined into the active one, the polygons made again from the model and polygons there twice removed, in one go.
- Clean Duplicates (Light Checks): removes lights that are exact copies and polygons a light has twice. Check Prototype lists them too, with fixes (removing doubled polygons is part of Fix All Safe), and also Prototype Parts changes not written yet and the New Prototype checks of the kept prototype.
- Last Export box (Game & Mod): what the last export wrote, its warnings and the game checks of the file.
- Bug fixes (every operator, panel and setting run in 6 scene states): - unit.xml keeps its encoding (UTF-16, UTF-8, or ANSI files with German
  - letters, which were written back broken); a self-closing \<missions />
  - no longer swallows the next block; the values are read back after
  - writing and kept for another try if the file does not have them.

  - Export / Import / Copy Settings From with no file chosen: a clear message (Export tried to write a stray .tmp file).
  - Timing presets: a damaged preset file no longer breaks the menu, Blender's config folder is only made when a preset is saved, and a write error is reported.
  - Restore Backup reports a write error instead of a Python error.
  - Values past float32 are clamped instead of failing the export; damaged numbers in a prototype are read as their defaults.
  - 16 bit greyscale TGA coronas show right.
  - No error giving radiation to a light the scene's light list skips.

## 3.2 (EM4 Blender Lights)

- Auto Light Rig: finds the lamps of a model from its texture colours and where they sit, and makes all its lights - head, brake, blinkers, emergency with a flash pattern, markers - with radiation and mirror pairs.
- Prototype Parts: physics boxes, children, doors, wheels as objects to move, turn and size in the viewport, doors that swing open, Apply Parts writes them back into the prototype.
- Import / export round trip: imported polygons are written back whole (the game draws bent and many-pointed polygons fine), lights that use more points / polygons than the limits keep them, and the offset of lights without a corona is kept (it was written as 0, 0, 0). Before, stock lights were split up and sometimes gave an extra light that moved the order.
- New Prototype: a whole prototype from a template (mod or game prototype, or the imported one) - every setting, command, child, wheel, door and the physics copied, the lights from this scene; the physics boxes fitted to the model as the game's own vehicles have them. Or one from scratch with a fitted box. Replaces the editor's prototype tool.
- Keep Shape: a light that was scaled or edited keeps its new shape on Recalculate (laid onto the model) instead of going back to the faces it was made from. Recalculate > Keep Shape does it on any light.
- Timing presets: save a light bar's timing under a name, put it on any bar or lights selected together, in any .blend (stretched to the lamp count, pairs kept). Six come with the add-on (Wig-Wag Doubles, Quad Alternating, Cross, LAFD Drift, Slow Sweep, Steady Burn + Flash Ends).
- Light Manager: show groups (selected, bar, loose, pairs, flashing, steady, no Made From, hidden), Light Bar and Position sorts, bar / pair tags, timeline rows, stats line, Select Same, Isolate / Show All, Batch Rename, Check Prototype.
- Check Prototype: fix buttons on each problem it can fix and Fix All Safe (corona size, corona off where two are drawn at one spot, hidden lights, double radiation, broken pairs, find Made From); new checks for hidden lights and doubled coronas.
- Light panel parts fold away (Blender remembers each), Compact Panels (button next to Enable Light, or the preferences) hides the settings used less often.
- 'Warn Above Lights' now 1024 by default: the game has no fixed limit that low.
- Recalculate Polygons finds the model faces behind the light: along each face's normal onto the light's outline, sorted into depth layers, the nearest layer of a similar shape and size. Works for lights that sit a little in front of the model and finds the model by itself when 'Made From' is empty. Before, faces next to the light within 3 units counted.
- Corona always in the middle of all the light's faces (by area) - Create EM4 Light used the middle of the bounding box. New Corona Inside Model + Depth (light setting) puts it a little behind the polygons.
- Simple Shapes: lamps use fewer game polygons (one outline per lamp or per facing side where it covers the faces).
- Build Light Bar: Traffic Advisor (12 patterns), Turn Signals (left / right by side), Brake / Tail Lights; Close Segments (merge close segments into one lamp or keep one corona each - 12 brake light LEDs make 2 lamps, not 12); Random Pairs and LAFD Random timing (pairs at different speeds).
- Light Bar box: pattern menus, Mirror Sides (opposite timing for the partner lamp), copy one half to the other, Adjust All Together, a timeline of every lamp and the selected lamp's timing. Also for any lights selected together (not only built bars); Random Pairs / LAFD Random from 2 lamps.
- Body Lighting box always shown, works on one light too.
- Recalculate Polygons searches the whole scene with modifiers applied, so it finds the faces on the mirrored side of a Mirror modifier; lights mirrored with a negative scale (Ctrl+M) or facing into the model now work and get polygons facing out. Clone and Mirror's Use the Model's Faces also works on models with a Mirror modifier.
- Changing a light's Flash Frequency or Intensity Limit changes all its other flashes too (same ratio / same proportion of length), like Flash Offset.

## 3.1 (EM4 Blender Lights)

- Left / right timing fixed: a new Flash Offset moves the whole Multi-Flash (Edit Each Flash), so sides at 0.0 / 1.0 alternate on every flash - before, the extra flashes stayed where they were and both sides flashed together on flashes 2 and 3. Also for Clone and Mirror's Flash Offset (now within one cycle: 1.0 + 1.0 = 0.0), Duplicate's offset step and mirror pairs.
- Timing edits in the Flashing box and the Light Manager change every selected light; Add Flash / Remove Flash too. Flash Frequency takes the extra flashes along.
- Mirror pairs also sync when only one of the extra flashes changed.
- Build Light Bar: one lamp per segment of the bar (or equal slices), several bars at once, Side Pattern for 4, 6, 8 ... lamps (Bar Halves, Crossover, Staggered Sweep, Inside / Outside), All Red colours, Steady Red Lamp, LAFD triple as the default pattern, the EXI collection is linked to the scene if it was not.
- Body Lighting: DOT markers, headlights, brake lights and emergency patterns with Auto left / right or front / back grouping for lamps around the body.

## 3.0 (EM4 Blender Lights)

- Corona textures by colour: colour in front of each name, sorted by colour, and a palette with pictures in one column per colour.
- Dark Scene: night view with a faint model, radiation glow, Darkness; also in the 3D view header.
- Light Manager: sort by Order Added / Colour / Name / Type / Timing, colour filter, Use as Export Order. Export uses the Order numbers, so renaming lights no longer changes the export (rotators and radiation links follow renames).
- Check Prototype: one list of everything the game would trip over.
- Children, Doors & Wheels: list, missing-file check, viewport markers, 3D cursor to child.
- Backups: dated copies of every prototype / unit.xml written, Restore and Keep Backups.
- Fix: "mod:/Emitter/..." explosion paths were reported missing (the files are in the Emitters folder).
- Credits of the original add-on, GPL notice in every file and License.txt.

## 2.11.1 (EM4 Blender Lights)

- Seats, Speed & Crew from the unit file (Units/.../unit.xml): crew seats, transport places, speed, price, default crew and equipment, edited and written back with a backup.

## 2.11 (EM4 Blender Lights)

- Prototype Settings: edit the vehicle's or person's settings (vehicle type, terrain, abilities, carried equipment, models, material, wreck, shadows, person squad / role ...) with the game's own names, suggestions while typing, path checks, revert and Copy From another prototype. Export writes only the changed settings.

## 2.10 (EM4 Blender Lights)

- Commands sorted into groups (Vehicle / Person, Helicopter / Air, Fire, EMS, Police, Rescue / Tech, General, Mission Only) with group submenus in the Add menu, the group next to each command, and Sort by Group. Dummy flags are left out.
- Clone and Mirror: the radiation area is now an exact mirror image (Turn Radiation Too to turn it with the fit). Mirror Radiation to Other Side fixes earlier copies. Linked pairs keep the exact mirror.
- New pattern: LAFD / California LED Triple (2 quick flashes, 1 long).
- Flashing box: shorter, clearer timing lines ('On 51 ms of every 0.80 s'), Flash Length and Limit greyed out when Cap Intensity is off, Preset Pattern on its own rows.

## 2.9 (EM4 Blender Lights)

- Vehicle commands: add, remove and reorder the prototype's commands from the game's and the mod's commands, with Refresh for new mod scripts.
- Preset Pattern tick box and list for each light (also in Edit Mode).
- Flash patterns re-timed from real warning lights (UN R65, NFPA, SAE, Whelen and Federal Signal patterns, FAA); new: Alternating Single, Double Flash 150, Comet Flash, Rapid Fire, EU Single / Double Flash. Re-run Flash Pattern on lights set up before to get the new timing.
- The Flashing box warns about flashes too short to show at low frame rates.

## 2.8 (EM4 Blender Lights)

- Flash model read from em4.exe: lights fade in and out with the flash (brightness = the flash wave above the Intensity Limit), and flashes are longer than earlier versions showed (0.98 = 9 % of a cycle, not 6 %; 0.71 = 36 %). Cap Intensity off now pulses smoothly and ignores the limit, as in the game. Nothing changes in exported files - the game always worked like this, only the preview and the timing helpers were off.
- Flash Length (percent of the cycle) next to the Intensity Limit and per flash; a line in the Flashing box tells the on-time and fade.
- Flash patterns and the rotator turn Cap Intensity on. FAA Pulse uses limit 0.5 (on half the cycle).
- Timeline shows the brightness curve. Preview: Hide Blocked Coronas, Map Light Level, Polygon Darken keeps polygons at full colour.

## 2.7.1 (EM4 Blender Lights)

- Fit to Model for Clone and Mirror and Duplicate Light: copies turn to the model part they land on (e.g. tail fins turned the other way), with the polygons made from the model's own faces there.
- Paste Positions: Turn With Light.

## 2.7 (EM4 Blender Lights)

- Flash timing now matches the game: one cycle = Flash Offset 2.0 (before, 1.0 was taken as a whole cycle, so Wig-Wag, Chase, Multi-Flash gaps and the rotator were only half as far apart in the game). Re-run Flash Pattern / the Halogen Rotator on lights set up with 2.5 / 2.6.
- Edit Each Flash: every flash of a Multi-Flash with its own Frequency, Offset and Limit.
- LED Triple (2 short + 1 long) and FAA aircraft flash patterns.
- Clone and Mirror makes independent lights; Link Pair is opt-in.

## 2.6 (EM4 Blender Lights)

- Auto Radiation reads the lens of the whole lamp (also closed / two-sided lenses), sizes from height and corona size, and has presets (LED / halogen headlight, spotlight, LED emergency, rotating beacon, brake, turn signal, scene light, aircraft marker).
- Centre Corona.
- Halogen Rotator: a rotating beacon faked with timed beams.

## 2.5 (EM4 Blender Lights)

- Multi-Flash (double / triple / quad flash per cycle), exported as timed copies.
- Flash Pattern presets and the flash timeline in the 3D view.
- Auto Radiation from the light's direction (cone or circle, 3 - 8 corners).
- Linked mirror pairs from Clone and Mirror (with a pair flash offset).
- Light Manager list with filters and problem check.
- Build Light Bar: a row of lamps from a light bar mesh in one step.

## 2.4 (EM4 Blender Lights)

- + / - corners change the radiation plane itself and work in its Edit Mode (selected edge / corner); new corners are pushed out so the shape grows.
- Clone and Mirror: left / right, front / back, diagonal, through the model centre or the 3D cursor.

## 2.3 (EM4 Blender Lights)

- Copy / Paste Flashing and Copy / Paste Corona (with a Flash Offset Step).
- Recalculate Polygons from the model a light was made from (Create EM4 Light remembers it), or from the model faces under the light.
- Radiation areas with 3 - 8 corners (add / remove corners, never fewer than 3), exported as several 4-corner game areas. New Radiation Area.
- Select Lamp Parts, Check Lights, Fix Double Radiation.

## 2.2 (EM4 Blender Lights)

- Paste Positions: one radiation per lamp - pasting onto a lit light and its polygon-only parts no longer makes the lamp radiate twice.
- Paste Positions: mirror left / right and front / back, automatic when the light is on the other side of the model; flip up / down.
- One radiation plane per light: Shift+D / Ctrl+V copies of a light no longer share (and move) the original's plane; renaming a light keeps its plane; unused plane copies are cleaned up.
- All light values limited to the game's range (see GAME LIMITS).

## 2.1 (EM4 Blender Lights)

- Copy / Paste Settings: copy a light's settings and paste them onto new lights (also objects that are not lights yet). The polygons, Show Polygon and Polygon Offset of the light pasted onto are kept.
- Copy / Paste Positions: copy the radiation positions and paste them onto other lights, relative to each light's corona or at the exact spot.

## 2.0 (EM4 Blender Lights)

- Import keeps the whole prototype; export writes the lights back into it and keeps every setting, command, child, physics and animation (verified before writing). The export opens on the imported file.
- New Light Prototype no longer overwrites a full vehicle prototype.
- A prototype moved or renamed outside the editor gets its path fixed.
- The Game & Mod panel shows the kept prototype.

## 1.1 (EM4 Blender Lights)

- Lights were exported at the wrong scale (4500 instead of the model's 6000) and the corona offset ignored parenting. Fixed; scale and axes are set once per scene and match the v3o import.
- Duplicate Light: copies lights with their polygons, in rows, with chase timing, as a group or to the 3D cursor.
- Lights with more than 8 polygons are split into a lit light plus polygon-only lights (grouped by area).
- Edit Radiation Plane: move the radiation area as an object.
- Clone and Mirror keeps the parent and no longer renames "Bright" or "Blue_Light"; Duplicate moves the radiation area with the copy; corona copies stay parented to the vehicle.
- Light polygons are broken down into flat, convex pieces on curved and complex surfaces; round lights stay closed (no gaps between faces).
- Limits for points per polygon, polygons per light (extra lights are added automatically), smallest polygon and number of lights.
- Polygon Offset in game units replaces the old Normal Offset.
- Degenerate faces and invalid numbers are never written.
- Corona preview draws the game texture correctly (the shape is in the alpha channel); no rings or dark halo, no images added to the .blend.
- Texture lists are read from the game and mod folders (custom coronas).
- Mod folder box; export into an existing prototype with backup.
- Import of lights from any prototype.
- Clone and Mirror keeps a positive scale and mirrors the radiation plane.
- Load (radiation plane) uses world positions.
- Burn status and per-polygon colours are kept on import/export.
- New .e4p reader/writer, verified to read and write all 37,238 binary prototypes of the game and 17 mods byte-identical.
