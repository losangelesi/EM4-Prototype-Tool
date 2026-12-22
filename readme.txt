EM4 Prototype Tool 3.2.1
========================

Emergency 4 prototypes (.e4p) and vehicle lights in Blender 4.2 - 5.x, as a
Blender extension (formerly EM4 Blender Lights, up to 3.3).

By losiii, who maintains and supports it.

SUPPORT AND BUG REPORTS
-----------------------
Send bug reports, questions and ideas to losiii. A good report says:
  - the add-on version (Preferences > Add-ons > EM4 Prototype Tool) and the
    Blender version
  - what you did, what you expected and what happened instead
  - the text of any error (Window > Toggle System Console shows the full
    message) and, if you can, the .blend or .e4p that shows the problem
The people thanked under SPECIAL THANKS do not support this add-on.

INSTALL
-------
From 2.0 on the add-on is a Blender extension (Blender 4.2 or newer).
1. Preferences > Add-ons: disable and remove every older version first -
   the old "Emergency4 (.e4p)" add-on (io_scene_e4p), EM4 Blender Lights
   3.x (em4blenderlights) and EM4 Prototype Tool 1.x (em4prototypetool).
   They all use the same per-object light settings, so only one may be
   enabled; 2.0 refuses to start while EM4 Blender Lights or EM4 Prototype
   Tool 1.x is enabled and says so. Restart Blender after removing them.
2. Preferences > Add-ons > the arrow at the top right > Install from Disk:
   choose EM4_Prototype_Tool_3.2.1.zip and enable "EM4 Prototype Tool". A
   later version installs over it the same way.
3. The Emergency 4 folder is found by itself (Steam, GOG, Program Files);
   the preferences and the Game & Mod panel show "Found". If it is not
   found, or you have more than one install, set it in the add-on
   preferences (or Game & Mod > Folders & Scale). The magnifier button looks
   for it again. The preferences of 1.x (game folder, default mod folder,
   Compact Panels) are not carried over: Blender keeps an extension's
   preferences apart from those of the old add-on.
4. Saved Timing Presets are kept in the extension's own folder. Until you
   save one there, the presets saved with 1.x (or EM4 Blender Lights) are
   read. Installing a newer version keeps your presets; uninstalling the
   extension deletes its folder and the presets saved in it.

Your existing .blend files keep their lights: all settings are read from the
same fields as before. The v3o importer/exporter is a separate add-on
("EM4 v3o importer/exporter"); this one uses it for Import Model and the
Prototype Parts and works without it for everything else.

WHERE
-----
3D Viewport > Sidebar (N) > "EM4 Prototype Tool":
  Game & Mod        game folder, your mod folder, model scale, import/export
  Emergency 4 Light the settings of the active light
  Live Preview      coronas (real game textures), polygons, radiation, flashing
The checkbox in the "Emergency 4 Light" panel header makes the active mesh or
empty a light (the button on the right of the header is Compact Panels).
Right-click in Object Mode > Emergency 4 Light: the light tools for the
selected lights (duplicate, clone & mirror, copy / paste, corona, radiation).
Right-click in Edit Mode: Create EM4 Light From Faces, Build Light Bar From
Faces (the settings for them are in the Emergency 4 Light panel).
File > Import / Export > "Emergency 4 Prototype (.e4p)"

MOD FOLDER
----------
Pick your mod with the arrow next to "Mod" (lists EMERGENCY 4/Mods) or browse
to it. The mod's Textures/Coronas and Textures/Lightmaps are listed before
the game's (mods may override or add textures), and import/export open in
the mod's Prototypes folder.
With no Mod set here, the mod the kept prototype is in is used (the folder
holding its Prototypes folder; the panel shows "The prototype's mod"), then
the default mod of the preferences. Children's prototypes and models,
textures and unit files are looked for in the mod first, then in the
game's Data, as the game does.

TEXTURES
--------
Corona, lightmap and polygon textures are file names. The magnifier next to
each field lists every texture found in the mod and the game (custom mod
coronas included). A red warning appears if a name is not found.
Corona names show their colour first ("Red  -  corona7_red.tga") and are
listed by colour: red, white, yellow, blue, green, amber, purple, other.
The palette button next to the corona field opens all corona textures in
one column per colour, each with its picture; the one in use is ticked.
Lightmaps show their look after the name ("headlight.tga  -  headlight
beam"), so typing 'glow' or 'beam' finds them. The picture button next to
the Lightmap field opens the game's lightmaps by look - beams and half
glows, round glows, even and other, and the mod's own - each with its
picture; hover one for what it does and how many of the game's own lights
use it. The look of the light's lightmap is shown under the field:
  semicircle      half glow: bright along one edge, the lamp at its middle
                  (the brake lights and most standard lights)
  headlight       headlight beam from one edge (nearly all headlights);
                  headlight2 the same with a darker middle
  circle_bold     big bright round glow (every blue light that radiates)
  circle          soft round glow; lightmap0_nos3tc is the same
  circle_small    small round glow
  lightmap5_rhc   bright hard-edged disc
  spotlight       narrow beam from the middle of one edge
  tunnel          bright half disc standing on one edge
  rectangle       square glow; rectangle2 and lightmap2_nos3tc plain white;
                  rectangle3 black (no light)
  lightcinema     blue and teal stripes

EXPORT
------
Work on the vehicle's own prototype: import its lights, change them, export
again. Only the lights change - settings, commands, children, physics,
animations, doors, explosion... are written back exactly as they were, also
when you changed them in the game editor in between. No more rebuilding the
prototype after every light change, and no copy/paste in the editor (its
paste does not keep every setting).

Houses and objects need no lights: with no light in the scene the prototype
is written all the same (physics, parts, settings, commands), and the lights
an existing file has stay in it. The dialog says so. (To take the lights out
of a file, use the game's editor.) Lights that are in the scene but hidden or
left out by Selection Only still stop the export, so they are not lost by
mistake - unless "Export Without Hidden Lights" is ticked (also in Export
Vehicle): then the rest is written and the file's own lights stay.

"Write To":
  Keep Prototype       (default) the export opens on the prototype you
                       imported. Saving over an existing file replaces only
                       its lights; the export checks that nothing else in the
                       file changes before it writes. Saving under a new name
                       writes a copy of the imported prototype with the new
                       lights (and its path set to the new place). A copy of
                       the original is saved once as <name>.e4p.bak.
  New Prototype        a whole new prototype - see NEW PROTOTYPE below.
                       It refuses to overwrite a full vehicle prototype this
                       scene did not make. Its internal path is worked out
                       from where you save it, e.g. saving to
                       <mod>/Prototypes/Vehicles/x.e4p gives
                       mod:Prototypes/Vehicles/x.e4p.
  Existing Prototype   choose your vehicle's .e4p: its lights are replaced
                       (or kept and added to); everything else in the file is
                       left exactly as it was. A copy of the original is saved
                       once as <name>.e4p.bak.

NEW PROTOTYPE
-------------
Replaces the game editor's prototype tool for a new vehicle: Game & Mod >
New Prototype... (or Export > Write To: New Prototype).

  Start From     Template Prototype: any prototype of the mod or the game -
                 type in the Template field to search ('police stw', 'dlk')
                 or paste a file path. Imported Prototype: the one imported
                 into this scene. From Scratch: default settings, no
                 commands or children.
                 Everything of the template is copied except its lights:
                 every setting, the commands, children, wheels, doors,
                 superstructures, animations, explosion, physics. The
                 template file itself is never changed.
  Physics        Fit to Model (default): the template's physics boxes are
                 moved and stretched to cover this model the way they
                 covered the template's model; mass, friction, bounce stay.
                 One Box: a single box fitted to the model. As Template:
                 unchanged. None: no physics.
                 The model is every visible mesh that is not a light
                 (Fit to Selected: only the selected meshes). The dialog
                 shows its size.
  Children, Wheels, Doors   copy them (on) - they point at the template's
                 own child prototypes; move or replace them in the editor
                 when this model's differ.
  Model          the model file, e.g. mod:Models/Vehicles/x.v3o. Empty:
                 the scene's model (the .v3o it was imported from or
                 exported to, inside a Models folder), else the template's.
                 The burned models follow the template's naming
                 (itw_hb.v3o -> x_hb.v3o).
  Kind           (From Scratch) By Folder: a vehicle when saved in
                 Prototypes/Vehicles, else an object; or Vehicle / Object.
                 A person needs a template (its skeleton physics).

The prototype's Name is the file name. After it is written, the scene keeps
it like an imported prototype: export again with Keep Prototype, edit its
settings and commands in the Game & Mod panel.

How the game places the physics (read from em4.exe and checked on 242 stock
vehicles): the body sits at modelTrans = the middle of the model's bounding
box. A box's middle is modelTrans + the body's x y z + the box's x y z; its
sizes are full sizes - width front to back, height side to side, length up.
Stock boxes cover ~97 % of the model's length, ~94 % of its width and from a
little below its bottom to just under its top; New Prototype fits the same
way. Every box gets a RouterCollision (path finding), as the editor writes.
Children, wheels and doors move with the fit, so they stay on the body.
When no model can be measured, a vehicle gets a default box of a median
stock vehicle (202 x 86 x 84) and a warning - never a prototype without
physics.

Before anything is written the prototype is checked the way the editor and
the game read it: every field in stock order and type (the same check finds
nothing to change on any of the 4,294 stock prototypes), a model or
children, physics for a vehicle, sizes of at least 1, the path inside one of
the editor's folders (Objects, Persons, Vehicles, Houses, OpenHouses), the
editor's checklist (EditingNotes: Physics, Children, Lights). A problem
stops the export with "Not written - the editor / the game could not use
it: ..." and nothing is written. The file goes to a temporary file first,
is read back and compared, put in place and read back again; if anything
differs, the old file is put back (or the new one removed). The Last Export
box (Game & Mod) shows what was written, the warnings and these checks.

Lights are written in the Light Manager's "Order Added" (each light's Order
number), so renaming lights never changes the export order - name them as
you like to keep them organised. Older files get their numbers in
object-name order the first time they are opened.

BACKUPS
-------
Every time the add-on writes a prototype or a unit.xml it first keeps a
dated copy next to it (<name>.e4p.20261125-143000.bak); the very first
original stays as <name>.e4p.bak and is never thrown away. Game & Mod >
Backups lists them (newest first) for the prototype and its unit.xml;
the arrow restores one (the current file is backed up first, so a restore
can be undone), the folder button opens the folder. Keep Backups (default
10) is how many dated copies are kept per file.

The kept prototype is saved in the .blend. The Game & Mod panel shows it
(name, TaskType, commands, children, physics); X forgets it. After every
export the .blend keeps the version just written. If the file was moved or
renamed, its internal path is updated to where it is now.

MODEL SCALE (fixes lights in the wrong place)
---------------------------------------------
The light coordinates must use the same scale and axes as the v3o model.
The v3o add-on imports with Inverse Scale 6000, so the default Model Scale
is now 6000 (the old exporter used 4500, which put every light at 75% of
its distance from the vehicle centre). If you import models with another
scale or Forward/Up axes, set the same values in the "Game & Mod" panel.

This was checked against thousands of game and mod vehicles: light
coordinates in an .e4p are the v3o model coordinates / 100 on the same axes.

POLYGONS AND LIMITS
-------------------
The game draws every light polygon as a fan from its first point, so each
polygon must be flat and convex or it shows up wrong or not at all. Light
meshes on rounded bodywork (beacons, curved light bars, faces copied from the
model) are broken down automatically on export:

- Polygon Offset (per light, game units, default 0.25 = about 4 mm) pushes the
  polygons out of the model so they don't flicker or hide inside it. Faces
  that meet at less than Smooth Angle are pushed out together and stay
  joined, so round lights get a closed shell instead of separate strips.
- Faces that are curved (bent more than Flatness Tolerance), concave or have
  more than Max Points per Polygon are split into the largest flat, convex
  pieces possible. The pieces cover exactly the original face.
- Pieces smaller than Min Polygon Size are dropped (too small to see).
- A light with more than Max Polygons per Light (default 8) is written as
  several lights that flash together. Only the first one is lit (corona,
  radiation, billboard); the extra ones only carry polygons, written like the
  polygon-only lights in the game files (offset 0, 0, 0). The polygons are
  shared out evenly and by area - each extra light covers one patch of the
  light, and the patch at the corona gets the lit light. Example: a beacon
  with 15 polygons becomes 8 + 7.
- The export warns when a prototype gets more lights than Warn Above Lights.

Defaults (Game & Mod panel > Polygon Limits): 8 points, 8 polygons per
light, 2% flatness, 60 degree smooth angle, 0.1 min size, warn above 1024
lights. Game files mostly use 4 points and 1-8 polygons per light, but the
game draws more: stock lights have polygons of up to 15 points and up to 44
polygons, and many stock polygons are bent (up to 43 degrees) - the fan
still shows them. A face bent by less than 15 degrees is kept whole.

Imported lights are written back as they came: their faces are marked as the
game's own polygons and exported whole, and a light that used more points or
polygons than the limits keeps its own counts (shown in the Polygon box).
Checked on 73 stock vehicles with 809 lights: import, then export unchanged,
gives the same lights.

The live preview draws exactly the exported polygons, as fans like the game,
and outlines them (smooth lines) for selected lights. The Polygon box of the light panel
shows how many game polygons (and lights) a light becomes.

The old "Normal Offset" value is no longer used: in the old add-on 1.0 moved
the polygons by only 0.01 game units. Polygon Offset replaces it.

IMPORT
------
Import Prototype reads the lights of any game or mod prototype into editable
objects (meshes for lights with polygons, Empties for corona-only lights),
with all settings. Exporting them again reproduces the same lights. With
"Import Model" and the EM4 v3o importer/exporter add-on enabled, the model is
imported too (mod or game file, packed or not), so you can see the lights
on the vehicle. "Keep Prototype"
(on by default) remembers the whole prototype for the export, and "Show
Parts" shows its physics shapes, children and doors as well.

LOAD AND UPDATE PROTOTYPE
-------------------------
Game & Mod, in the Prototype box ("Load Prototype..." when none is kept):
  Find Prototype     (magnifier button) the same, but type part of the
                     prototype's name or folder ('rtw', 'police stw') and
                     pick it from the list: the mod's prototypes first, then
                     the game's.
  Load Prototype     (folder button) keeps a prototype in the scene without
                     importing its lights: the next export writes the
                     scene's lights into it, and its settings, commands and
                     parts can be edited here. Import Its Lights (on when
                     the scene has no lights), Show Parts (its children,
                     doors, wheels and physics with their models) and
                     Import Model (on when the scene has no model) choose
                     what else comes in. Changes not exported for the
                     prototype kept before are dropped (the dialog says
                     which).
  Update Prototype   (refresh button) reads the kept prototype's file again
                     after you changed it in the game's editor: its
                     children, wheels, doors, superstructures, physics,
                     settings and commands become the file's, and the
                     parts shown are shown again. The scene's lights stay,
                     and so do the changes made here and not exported yet:
                     each part change on its own part (found by its ID); a
                     part added here gets a new ID if the editor gave its
                     ID to another part. The box turns red ("The file
                     changed") when the file was saved since this scene
                     read or wrote it.
  Update Automatically (on) does Update Prototype by itself when the
                     game's editor saved the kept prototype: about a second
                     after the file was last written, in Object Mode and
                     not while Edit Parts is on. The box says when it last
                     did. It warns in red, and in a popup, when the new
                     file could not be read, when a change made here could
                     not be kept, when the file's lights are not the ones
                     written from here, and when the file has a fault it
                     did not have before (a child that is not found, two
                     parts with one ID...). The X clears the warnings.
                     Off: the box turns red and you press Update.
An export into a changed file without Update keeps the editor's changes
too (only the lights and the changes made here are written) and shows the
parts again when the file's differ.

TOOLS
-----
Duplicate Light      full copy of the selected light(s): polygons, corona and
                     all settings. Also in the right-click menu, where
                     "Duplicate and Move" lets the copy follow the mouse
                     (click to place it). After "Duplicate Light" the redo
                     panel (bottom left) has:
                       Count             number of copies
                       Spacing           distance between copies - builds a
                                         row of lights in one go
                       Flash Offset Step added per copy (1.0 = alternating,
                                         0.5 = 4-step chase)
                       Place At          same position or 3D cursor
                       Linked Polygons   copies share one shape (edit once)
                       Fit to Model      copies placed elsewhere (Spacing,
                                         3D Cursor) turn to sit on the model
                                         part they land on, like Clone and
                                         Mirror's Fit to Model
                     Select a whole light bar to copy it as a group; it keeps
                     its layout. Shift+R repeats the last copy.
Edit Radiation Plane (Radiation box) turns the 4 radiation positions into
                     a plane in the viewport: move / rotate / scale it, or
                     drag its corners in Edit Mode. The light uses it live
                     (preview and export). Apply writes the corners back and
                     removes the plane.
Add Corona Copy      extra corona-only lights for flash patterns
                     (Flash Offset Step 1.0 = opposite phase)
Clone and Mirror     copies lights to the other side. Redo panel: Left / Right,
                     Front / Back (both = the diagonally opposite corner),
                     Up / Down, Mirror Through the model centre or the 3D
                     cursor. Uses the game's left/right and front/back
                     whatever the Forward setting is. Left / right swaps
                     blinkers (type 8 <-> 9) and Left / Right / L / R in the
                     name; front / back swaps Front / Rear. Right-click menu:
                     Left / Right, Front / Back, Diagonal.
                     The radiation area is always the exact mirror image of
                     the original's (tick Turn Radiation Too to turn it with
                     the fit as well). Mirror Radiation to Other Side
                     (Radiation box) puts the exact mirror of the selected
                     light's radiation onto the light at the mirrored spot -
                     use it to fix copies made before 2.10.
                     Fit to Model (on): many models are not mirror images -
                     fins, mirror housings or bars are turned differently on
                     the other side. The copy is turned (about any axis) and
                     moved so it sits on the part where it lands the way the
                     original sits on its own (found by casting rays onto the
                     model). Max Turn: larger differences count as another
                     part and are left alone. Use the Model's Faces (on): the
                     copy's polygons are made again from the model faces of
                     the lamp that is really there (an exact fit; Recalculate
                     Polygons works on the copy) - also when that side only
                     exists through a Mirror modifier. The radiation turns along
                     and stays on the ground. The redo panel / status bar
                     says which copies were turned and by how much. A linked
                     pair keeps the turn when it syncs.
Copy / Paste Settings
                     (light box, and the right-click menu) copies every
                     setting of the active light - type, visibility, textures,
                     colours, corona, flashing, options, burn status - and
                     pastes it onto the selected objects. Paste turns them
                     into EM4 lights, so a new mesh or Empty becomes a
                     finished light in one click (the button is also shown on
                     objects that are not lights yet).
                     Paste never changes the light's polygons. It also keeps
                     the light's own Show Polygon and Polygon Offset (an
                     imported light uses offset 0, a light made from model
                     faces needs its offset to sit on the bodywork), and when
                     the copy comes from a corona-only light (Empty) the
                     polygon colour / texture / Textured are kept too.
                     Radiation positions are not part of it.
Copy / Paste Positions
                     (Radiation box) copies the 4 radiation positions (from
                     the radiation plane while one is being edited) and
                     pastes them onto the selected lights. Redo panel:
                       Place  Relative to Light (default): the same area
                                around each light's corona, like Duplicate
                              Turn With Light (on): when the light sits on a
                                part turned another way than the copied one,
                                the area turns round the light to match
                              Exact Positions: the very same spot
                       Mirror Left / Right, Mirror Front / Back
                              Auto (default): mirrored when the light sits on
                                the other side of the model's centre line than
                                the copied light (left lamp -> right lamp,
                                front -> rear). Mirror: always. Off: never.
                       Flip Up / Down  mirror the height too
                       Centre Tolerance  lights closer than this (game units)
                              to the centre line are never auto-mirrored
                       Turn On Radiation (default on)
                       One Radiation per Lamp (default on): lights at the same
                              spot (5 game units) with the same type and timing
                              are one lamp - in game files a lit light with
                              the corona plus polygon-only parts. Only the one
                              with the corona radiates; the others get the
                              positions with Radiation off, so the radiation
                              is not drawn twice.
                     A light that is using a radiation plane gets the plane
                     moved to the pasted corners. A light only ever has one
                     plane: a copy made with Shift+D / Ctrl+V that still
                     points at the original's plane gets a plane of its own
                     (Edit Radiation Plane) and leaves the original's alone;
                     unused copies of a light's plane are removed by Edit
                     Radiation Plane and Apply.
                     Settings and positions are copied separately (copying
                     one keeps the other) and stay copied while Blender is
                     open, also when you open another .blend.
Corona Size, Light Color
                     (Corona box) with several lights selected, all of them
                     change, as the timing does in the Flashing box. A lamp
                     of a light bar takes its other parts and, with Mirror
                     Lamps (Light Bar box), its partner on the other half
                     along. Light Color is also the colour of the radiation.
Auto Corona Size     (Auto, next to Corona Size) sizes the corona of every
                     selected light by its kind of lamp and its size:
                       light bar lamps            about 15 (10 - 25)
                       side lamps                 10 and up (10 - 25)
                       markers, Standard Lights   9 and up (9 - 25)
                       head lights                12 - 15
                       brake lights, blinkers     12 - 15
                     Each kind's size is for its usual lamp and grows with
                     the square root of the lamp's size (its box: the square
                     root of its two longest sides multiplied); never over
                     25; the kind's size for a light without polygons. The
                     kind comes from the Light Type. A Blue or Special Light
                     facing out of the vehicle's side is a side lamp, unless
                     a Blue or Special Light facing front, back or up is
                     within 20 game units: then it is a light bar's lamp
                     (the side and end lamps of a roof bar). Traffic light
                     lamps are sized like markers. The usual lamp sizes are
                     measured: light bar 7.7, side 7.3 and marker 2.9 game
                     units on the KME engine and truck, head lights 9.6 and
                     brake lights 6.0 over 17 mods. The parts of a built
                     bar's lamp count as one lamp. The game draws a corona
                     the same size on screen at any distance (it grows with
                     the camera's distance). Create EM4 Light, Load Preset,
                     Build Light Bar, Body Lighting's buttons and the Auto
                     Light Rig size new coronas the same way.
Corona to 3D Cursor  moves the corona (object origin) of the selected lights
                     to the 3D cursor. The polygons stay where they are, and
                     so do the light's children and other objects that share
                     its mesh. A corona-only light (Empty) moves to the
                     cursor.
Load Preset          (the button next to Light Type) gives the light the look
                     most of the game's own lamps of its type have: colours,
                     textures, corona on or off, flash timing, Burn Status
                     and Light Visibility, measured over the 4,294 stock
                     prototypes; the Corona Size is the lamp's own (Auto
                     Corona Size, at most 25) instead of the stock 20 / 35.
                     Head lights and blinkers are shown at night only, as on
                     the game's vehicles. The polygons and the radiation
                     positions stay. Create EM4 Light and Auto Light Rig use
                     the same looks.
Create EM4 Light     (Edit Mode) copies the selected faces into a new light.
                     The light remembers the model and the faces it was made
                     from ('Made From' in the Polygon box). The corona goes to
                     the middle of all its faces (by area).
                       Simple Shapes   (on) fewer game polygons: the whole lamp
                                       becomes one outline at its front when
                                       its faces cover at least 80 % of it (a
                                       lens of many faces, LED cups, a round
                                       lens -> one polygon of at most 8
                                       corners); else faces that point the
                                       same way at the same depth become one
                                       outline each where they cover it; else
                                       each flat group of faces becomes one
                                       rectangle / convex outline at most 15 %
                                       bigger. Shapes nothing simple covers
                                       (gaps, wrap-around lenses) are kept.
                                       A lens of a few flat facets meeting at
                                       an edge of 20 degrees or more (a light
                                       bar segment's front and its sloped
                                       top, each 15 % of the lamp or more)
                                       keeps a polygon per facet (3.1).
                                       An outline is only used where it
                                       stays on the faces it replaces (at
                                       most 5 % of its size or 0.5 game
                                       units off them): a lamp that wraps
                                       round a rounded corner keeps a
                                       polygon per side instead of one
                                       flat plate floating in front.
                                       Every lens is simplified on its own:
                                       separate heads side by side (a
                                       traffic advisor's) keep a polygon
                                       each, however close; pieces lying
                                       over each other (a lens over its
                                       reflector) or touching (less than
                                       0.1 game units apart: faces left
                                       unwelded) are one lens.
                       Corona Inside   puts the corona Depth game units (1.5)
                                       behind the polygons, inside the model,
                                       for a glow from within the lamp. It is
                                       a light setting (Corona box): Create,
                                       Recalculate and Centre Corona keep it.
Recalculate Polygons (Polygon box) makes the light polygons again from the
                     model - every selected light at once - for when Create
                     EM4 Light did not come out right or the model changed. The settings stay; the corona goes
                     to the middle of the new polygons.
                       Faces  Auto: the faces it was made from while the light
                                is still on them (same place, about the same
                                size), else the model faces behind the light
                              As Made / Behind the Light
                              Keep Shape: its own polygons, each corner
                                laid onto the model along the way its
                                own polygons face. A corner already on
                                the surface stays there, so corners on
                                the rim of a lamp cannot slip past it
                                into the parts inside. On a curved
                                model the polygons are cut once, into
                                as few pieces as follow the curve;
                                extra corners on straight edges are
                                removed. A corner never slides across
                                the light onto the model beside it (an
                                overhang, the panel a lamp sits on, the
                                far side of the lamp): only a light
                                standing off the model (pushed out in
                                front, sunk in) gets its side corners
                                moved across, about as far as it
                                stands off.
                       Behind the Light searches every model mesh of the
                       scene as it is shown - with its modifiers, so the
                       mirrored side of a Mirror modifier counts - for the
                       faces under the light's outline, from In Front (6)
                       game units in front to Search Depth (12) behind. They
                       are sorted into layers by depth (a lens, its reflector,
                       the body behind ...) and the nearest layer of about the
                       light's size and outline is taken; a body panel just
                       behind a small lens, or the next lens the light only
                       overlaps a little, is left out. The light's size is
                       its size seen from the front. Faces that reach far
                       past the light (less than 60% of them under its
                       outline) are never taken: Behind the Light then warns
                       and leaves the light as it was, Auto keeps its shape
                       (Keep Shape). The report says which model, how far
                       behind and how alike. 'Made From' is tried first and
                       set to the model found.
                       A part of the model made a light (Make Emergency 4
                       Light on a lamp model: a part the v3o importer made -
                       the Polygon box says so in red - or a 3D lamp body
                       the tool made no polygons for): Recalculate leaves it
                       in the model as it is (no longer a light, so the
                       model export has it again) and makes a new light in
                       EXI from its front faces, with its light settings and
                       radiation plane. The new light is selected.
                       Mirrored lights: copies made with Ctrl+M / a negative
                       scale, copies that still carry the original's faces,
                       models mirrored with a negative scale and lights whose
                       polygons face into the model all find the faces on
                       their own side; the new polygons face out of the model.
                       Simple Shapes, Corona to the Middle (both on)
                       Merge Face Angle (default: the angle it was made with)
Copy / Paste Flashing, Copy / Paste Corona
                     (Flashing / Corona box, right-click menu) copy only that
                     part: Flash Frequency, Flash Offset, Intensity Limit,
                     Cap Intensity - or Show Corona, Corona Size, Corona
                     Texture, Light Color. Paste Flashing has a Flash Offset
                     Step for chases over several lights (name order).
Radiation corners    (Radiation box, and on the radiation plane in Object or
                     Edit Mode) - / + remove or add a corner: 3 - 8 corners
                     for more complex ground shapes.
                     + adds on the selected plane edge (or after the selected
                     corner, else on the longest edge) and pushes the new
                     corner out by Push Out x the edge length, so the shape
                     really grows; Keep Convex pushes less where it would
                     make a dent. The new corner is left selected on the
                     plane: G moves it in Edit Mode.
                     - removes the selected plane corner, else the corner +
                     just added, else the one that changes the shape least. Fewer
                     than 3 is refused with a warning; a radiation plane
                     edited below 3 (or above 8) corners is not used and
                     Apply refuses it until it is fixed.
                     The game reads exactly 4 radiation points per light, so
                     other shapes are exported as a fan of 4-corner areas: the
                     first on the light, the others on extra radiation-only
                     lights with the same timing (no corona, no polygons,
                     offset 0, 0, 0, like 3,661 lights in the game and mod
                     files). Each area shows the whole lightmap, and a
                     4-corner area that is not a parallelogram shears it, so
                     a fan looks patchy and off its lamp in the game; the
                     preview shows it as the game does. The Radiation box
                     says so in red: Make Rectangle makes it one rectangle.
Fake Volume          (Radiation box) the game turns the light's first
                     4-corner radiation area to face the camera, as a
                     glow standing in the air instead of a patch on the
                     ground (em4.exe: the area's x / y / z become the
                     camera's left-right, up and towards-the-light
                     directions around the light). The Live Preview draws
                     it so from the 3D view's own eye; seen from straight
                     above it is drawn as set.
New Radiation Area   a square (or 3 - 8 corner shape) of the given width on
                     the ground below the corona
Select Lamp Parts    (right-click menu) selects the lights of the active
                     light's lamp: same spot, same type and timing
Check Lights         (Game & Mod) runs every export check without writing a
                     file and lists the problems
Fix Double Radiation (Game & Mod) turns Radiation off on the extra parts of
                     lamps that radiate twice; the light with the corona keeps
                     it
How the game flashes (read from em4.exe and checked against the stock
vehicles):
                     every light runs on the game clock, so all lights stay in
                     step. Frequency 0 (anything up to 0.001) = steady, full
                     brightness. Otherwise the light follows a wave that goes
                     0 -> 1 -> 0 once per cycle; a cycle takes 2 / Flash
                     Frequency seconds (2.5 = 0.8 s, like the stock blinkers).
                     Flash Offset 2.0 is one whole cycle: 1.0 = half a cycle
                     (the stock roof lights use 0 and 1.0 to flash in turn); a
                     later flash has a smaller offset.
                     Cap Intensity ON (878 of the 881 flashing stock lights):
                     the light is off while the wave is below the Intensity
                     Limit. While on, its brightness IS the wave: it fades up
                     from the limit to full and back down (the decay). So a
                     low limit gives a long, soft flash, a high one a short,
                     hard flash. On-time per cycle:
                       limit 0     100 % (always on, brightness pulses)
                             0.5    50 %, fades 50 - 100 %
                             0.71   36 % (stock blinkers: 0.29 s of 0.8 s)
                             0.9    20 %
                             0.95   14 %
                             0.98    9 %
                             0.99    6.4 % (the shortest flash)
                     Cap Intensity OFF: the Intensity Limit is not used at
                     all - the light pulses smoothly from dark to full and
                     back.
                     Flash Length (next to the Intensity Limit, and per flash
                     in Edit Each Flash) sets the limit from the on-time you
                     want, in percent of the cycle. The Flashing box says how
                     the light will look ("On 0.29 s of 0.80 s, brightness
                     71 - 100 %") and the cycle length.
                     The brightness scales the corona, the radiation and the
                     polygons. Polygon Darken (game: darklight) keeps the
                     polygons at full colour while the light is on.
Bright Light         (game: brightlight) The game dims the radiation and the
                     polygons by the map's light level, which follows the
                     time of day: full at night, a fifth at midday. With
                     Bright Light they follow the daylight instead: full at
                     midday, only a third at night. Coronas are never dimmed.
                     Leave Bright Light OFF on lights with polygons: the game
                     has a bug that draws the polygons of a Bright Light black
                     as soon as its brightness changes - while it flashes they
                     don't show at all, a steady one shows them at a third at
                     night until the map's light level changes. No light of
                     the game itself uses Bright Light. Check Prototype warns
                     about it and turns it off (Fix All Safe).
Several Lights       The timing fields of the Flashing box (Flash Frequency,
                     Flash Offset, Intensity Limit, Flash Length, Cap
                     Intensity, Multi-Flash, Flash Gap, Edit Each Flash and
                     each flash's own values) change EVERY selected light, not
                     only the active one - the box says how many. The Light
                     Manager's Frequency / Offset columns do the same for a
                     selected light. Add Flash / X work on every selected
                     light too.
Flash Offset         moves the whole Multi-Flash: the light's other flashes
                     keep their place after the first one, so one side at 0.0
                     and the other at 1.0 alternate on every flash (before,
                     only the first flash moved). Changing Flash Frequency
                     takes the other flashes along. Clone and Mirror's Flash
                     Offset, Duplicate's offset step and mirror pairs move the
                     whole Multi-Flash too, and stay within one cycle (1.0 +
                     1.0 = 0.0).
Multi-Flash          (Flashing box) Single / Double / Triple / Quad: quick
                     flashes in every cycle. Flash Gap = time between them, as
                     a part of the cycle. The export writes one game light per
                     flash at the same spot (how the game's own double flashes
                     are built), so it works in the unmodified game. The box
                     warns when the flashes run together or fill the whole
                     cycle.
Preset Pattern       (top of the Flashing box, and in Edit Mode while you work
                     on a light's polygons) tick it and pick a pattern from the
                     list: the light - and the other selected lights, as one
                     group - get that pattern at once. Picking another pattern
                     applies it again. The box shows the real timing behind
                     it and says when the timing was changed by hand since.
Edit Each Flash      (Flashing box) gives every flash its own Frequency,
                     Offset and Limit - e.g. two short flashes and a long one.
                     Flash 1 is the light's own setting; Add Flash adds one
                     after the last (up to 8 flashes), X removes one. Each
                     flash is exported as one more light at the same spot with
                     those values. Copy / Paste Flashing and Copy Settings
                     carry them.
Flash Pattern        (Flashing box, Light Manager) sets the timing of the
                     selected lights in one go. The patterns are timed from
                     real warning lights, not the stock vehicles:
                       All Together        120 a minute, 60 ms flash
                       Alternating Single  120 a minute, 70 ms (Whelen
                                           SignalAlert 120)
                       Wig-Wag             75 a minute, long soft flashes
                                           (halogen / headlight style)
                       Double Flash        75 a minute, 2 x 50 ms (Whelen
                                           DoubleFlash 75)
                       Double Flash 150    150 a minute, 2 x 35 ms
                       Triple Flash        75 a minute, 3 x 50 ms
                       Quad Flash          76 a minute, 4 quick flashes
                                           (Federal Signal Alternate Quad
                                           Flash 76)
                       Comet Flash         120 a minute, burst of 4 (Whelen
                                           CometFlash 120)
                       Rapid Fire          240 a minute (the fastest NFPA /
                                           SAE allow)
                       LED Triple          75 a minute, 2 short + 1 long
                       LAFD / California LED Triple  75 a minute, 50 ms,
                                           50 ms, then a 170 ms flash; sides
                                           in turn. (California also needs a
                                           steady red light to the front, VC
                                           25252: add one with Steady.)
                       EU Single / Double  UN R65: 2 - 4 flashes or groups a
                                           second
                       Chase, Steady
                       FAA Anti-Collision Beacon  red, 150 ms, 50 a minute
                       FAA Strobe / Double Strobe  the shortest flash the
                                           game can do, 50 a minute
                       FAA Pulse Landing Lights   left / right, 45 a minute
                       FAA Position Lights        steady
                     Rules used: UN ECE R65 (Europe, 2 - 4 Hz), NFPA 1901 /
                     1900 (US fire apparatus, 75 / 60 - 240 a minute per
                     light), SAE J595 (up to 4 Hz), FAA 14 CFR xx.1401
                     (anti-collision 40 - 100 a minute). Every flash is at
                     least 6.4 % of its cycle (the game's shortest), so very
                     short real flashes are a little longer in the game; the
                     operator says when. Groups: Left / Right, Every Other or Front /
                     Back. Lights at the same spot are one lamp and flash
                     together; only one of them radiates. Start Offset (part
                     of a cycle) shifts the whole pattern, e.g. to run against
                     another group. The LED Triples turn on Edit Each Flash, so
                     every flash can be fine-tuned afterwards.
Flash Timeline       (Live Preview > Show) a strip in the corner of the 3D view
                     for each selected light over 2 seconds: a faint band
                     where it is on and a curve for how bright it is (the
                     fade), with the playhead at the preview time. Each of
                     its 240 steps shows the brightest moment in it, so even
                     the shortest flash shows.
Flashing in the view Each redraw shows the brightest moment since the one
                     before (with Use Timeline: in that scene frame), so a
                     flash shorter than the time between two redraws is not
                     skipped. The 3D views are redrawn 30 times a second only
                     while something moves (a light that flashes, or the
                     timeline playhead); with steady lights the view rests.
                     Only the view itself is redrawn, not its sidebar.
Dark Scene           (Live Preview, or the sun / eye button in the 3D view
                     header) darkens the viewport like a night map so the
                     lights stand out; the model stays faintly visible.
                     Darkness sets how dark (default 0.85). Radiation glows
                     on the ground while it is dark. Turning it on also
                     turns on the preview and Night.
Screenshot Mode      (Live Preview, or the camera button in the 3D view
                     header) for pictures: hides the radiation plane objects
                     and every helper line (radiation and polygon outlines,
                     the flash timeline, the children markers, the axes of
                     the parts Show Parts made and the physics boxes) and
                     keeps the coronas, the light polygons, the radiation's
                     glow on the ground (also without Dark Scene) and the
                     child models of the parts (doors still swing). Turning
                     it off shows what it hid again (a plane or part you hid
                     yourself stays hidden). The lights still use their
                     planes, and nothing is exported differently. Turning it
                     on also turns on the preview.
Preview like the game  Coronas On Top (on): the game draws coronas without a
                     depth test. Hide Blocked Coronas (on): like the game, a
                     corona disappears completely (no fade) when the model is
                     between it and the camera; lenses, radiation planes and
                     other lights don't block. Map Light Level: the level the
                     game dims radiation and polygons by (1.0 at night, 0.2
                     at midday); Bright Lights get the daylight level that
                     goes with it (0.32 at night, 1.0 at midday), and the
                     polygons of a flashing Bright Light are not drawn, as
                     in the game. Coronas are never dimmed and don't fade
                     with distance (the game's r_cr_distfade is off by
                     default). The preview adds the polygon colour on top;
                     the game multiplies the model under the polygon by up
                     to twice its brightness, so on a dark lens a polygon
                     shows less in the game than in the preview.
Game Textures        (Live Preview, on) draws with the textures from the mod
                     / game folder, as the game does: the corona texture,
                     the radiation's lightmap over its area in Dark Scene,
                     and for Textured Polygon the game's soft-edged
                     litpolygon_glow.tga over the polygons, drawn 4/3
                     bigger (the game never uses the Polygon Texture for
                     it). Polygon Darken stays plain: the texture the game
                     asks for there (litpolygon_glow3.tga) is not in its
                     files. A corona texture that is not found shows as a
                     soft round glow. Off: soft round coronas and plain
                     colours.
Auto Radiation       (Radiation box, Light Manager, right-click menu) makes the
                     radiation area from a preset, where the light sits and
                     which way its lens faces. The lens is read from the
                     polygons of the whole lamp (all its parts): an open lens
                     by its face normals, a flat lens (also a closed or
                     two-sided disc, whose normals cancel out) by the axis it
                     is thin along, a tall round lamp is a beacon. The side a
                     lens faces is the side with room in front of it: rays
                     from its largest polygons find the lamp housing right
                     behind it, and air, a clear cover or the vehicle further
                     off in front. A cover lets light through as far as its
                     texture is clear (an image's Alpha plugged into the
                     material's Alpha, the v3o's transparency 2, or EM4
                     Transparency Semi-Transparent on the material). Only
                     when the model does not tell (no model, a closed opaque
                     cover) are normals pointing into the vehicle turned
                     round. Lights without a usable shape face away from the
                     vehicle's middle (measured from the model meshes, so a
                     rotor does not count).
                     A diffuse lamp (LED Emergency, Brake / Tail, Turn Signal,
                     From Lens Direction) points its cone where its light
                     reaches the ground: its lens sends light out by the
                     cosine law (512 rays), past the model and through clear
                     covers, and the cone points the way the light that
                     reaches the ground goes on average. A lamp that lights
                     more of the roof or bonnet next to it than of the ground
                     keeps its lens direction, and so does one within 10
                     degrees of it. A lamp facing up whose light comes down
                     on one side (a marker on the cab's front edge) gets a
                     cone that way, not a circle round its foot.
                     Auto Size uses the light's height above the model's
                     ground and its corona size (bigger corona = brighter =
                     bigger area); Size scales everything.
                     Presets:
                       Auto (from Light Type)  Head Light -> Halogen
                         Headlight, Brake Light -> Brake / Tail, Blinker ->
                         Turn Signal, Blue Light -> Rotating Beacon (tall
                         round lamps) or LED Emergency, others -> From Lens
                         Direction
                       From Lens Direction  cone the way the lens faces
                         (shorter when tilted down), circle when it faces
                         down, or up with its light coming down all round
                       LED Headlight        long wide beam on the road ahead
                       Halogen Headlight    shorter, narrower beam
                       Spotlight            small oval where the lens points
                                            at the ground
                       LED Emergency Light  short wide fan
                       Halogen Rotating Beacon  circle all round
                       Brake / Tail Light   small wide glow behind
                       Turn Signal          small very wide corner glow
                       Scene / Work Light   wide floodlight area
                       Aircraft Marker      faint small circle
                     Shape, Spread and Corners override the preset (0 = the
                     preset's); Auto Size off uses Length / Near Width /
                     Radius as typed. The redo panel lists what was found
                     for each light.
                     Area Rectangle (the default) makes one 4-corner area per
                     light, laid out for its lightmap the way the game's own
                     lights are, so the light starts at the lamp:
                       a beam (headlight.tga) starts at the lamp and runs
                         along the area (the edge Position 1 - 4 at the lamp)
                       a half glow (semicircle.tga) has its bright edge at
                         the lamp
                       a round glow (circle_bold.tga, circle.tga ...) is
                         centred on the lit spot: around a beacon, in front
                         of a lamp that faces sideways
                     Lightmap: Fitting gives each light the lightmap the
                     game's own lights use - headlights headlight.tga, blue
                     lights circle_bold.tga, aircraft markers
                     circle_small.tga, other round areas and spots
                     circle.tga, brake lights, turn signals and other cones
                     semicircle.tga. Keep Each Light's lays the rectangle out
                     for the lightmap the light has, or pick one (hover for
                     what it looks like). Area Outline makes the 3 - 8 corner
                     cone / circle outline instead (Corners); the game shows
                     the whole lightmap in each 4-corner piece of it.
Make Rectangle       (Radiation box, Light Manager, right-click menu) turns
                     the radiation of the selected lights into one 4-corner
                     area the game draws as it looks here: an outline of 3
                     or 5 - 8 corners becomes a rectangle over the same
                     ground, laid out for the light's lightmap (or one picked
                     in the redo panel) from the lamp towards the outline's
                     middle; a skewed 4-corner area becomes the parallelogram
                     closest to it, its lightmap staying where it was.
Centre Corona        (Corona box, right-click menu) moves the corona (the
                     light's origin) to the middle of its polygons - by area
                     (inside the model with Corona Inside Model) or by bounds.
                     The polygons stay where they are.
Halogen Rotator      (Flashing box, right-click menu) Emergency 4 cannot turn
                     lights, so this fakes a rotating beacon with timing: 3 -
                     12 corona-only beams in a ring around the lamp flash one
                     after another (Flash Offset steps of one beam, Intensity
                     Limit so each is on for Beam Overlap x its share of a
                     turn), clockwise or not, Turns per Second. Each beam can
                     throw a radiation rectangle outward (a headlight.tga
                     beam from the lamp) so the light sweeps round on the
                     ground. The lens polygons flicker at
                     the beam rate (or stay lit / off). Every beam is one more
                     light in the prototype - the dialog warns about this.
                     Rebuild and Remove are in the Flashing box of the lamp
                     and of its beams; Remove gives the lamp its own settings
                     back. On a corona-only lamp the lamp itself is turned
                     off and only marks the middle.
Linked Mirror Pairs  Clone and Mirror makes an independent light. Tick Link
                     Pair in its redo panel (each time - it is not remembered)
                     to keep the copy linked: changing the colour, flashing,
                     corona, textures or radiation of one light changes the
                     other - radiation is mirrored, blinker sides stay swapped
                     and the Flash Offset keeps the pair's offset (Clone and
                     Mirror > Flash Offset, e.g. 1.0 so they flash in turn). The Mirror Pair
                     box has Sync to Partner and Unlink. A Shift+D copy of a
                     paired light makes the pair ambiguous: it stops syncing
                     and the Light Manager reports it (Duplicate Light does
                     not copy the link).
Light Manager        (own panel) every EM4 light of the scene in one list:
                     name, colour, Flash Frequency, Flash Offset, Radiation -
                     editable in the list. Click a row to select the light.
                     Filter by type or colour (red / white / yellow / blue /
                     green / amber / purple, from the corona texture, else
                     the light colour), or show only lights with problems
                     (corona size 0, invisible, double radiation, flat or
                     dented radiation area, bad Multi-Flash, broken mirror
                     pair). Sort: Order Added (the export order - each row
                     shows its number), Colour (in the order above), Name,
                     Type or Timing. Use as Export Order makes the shown
                     order the export order (e.g. sort by colour, then
                     apply). Renaming a light in the list or the outliner is
                     safe: its number, rotator beams and radiation links
                     follow it. Select Shown selects the listed lights.
                     Show: all, selected, in a light bar, not in a bar,
                     mirror pairs, flashing, steady, no Made From, hidden
                     (hidden lights are not exported). Sort also by Light
                     Bar (lamp order) and Position (left front to back, the
                     middle, the right). Each row shows its bar lamp (B1.3)
                     or pair (P2) tag; Timeline shows every light's flash
                     cycle as blocks on one time scale. The line on top
                     counts lights, flashing, bars, pairs, hidden. Select
                     Same (bar / colour / timing / side / type), Isolate the
                     shown lights and Show All, Batch Rename ({type} {side}
                     {n:02}, {colour}, {bar}, {name}) and Check Prototype.
Build Light Bar      (Edit Mode with the bar's faces selected - also in several
                     bars at once - or Object Mode on the selected bar meshes,
                     e.g. a left and a right bar together) makes one lamp per
                     segment. Build:
                       Emergency Light Bar  as below
                       Traffic Advisor      amber, with a traffic advisor
                                            pattern (see Light Bar box)
                       Turn Signals         Blinker Left on the vehicle's left
                                            side (+y, as in the stock cars),
                                            Blinker Right on its right, amber,
                                            2.5 / 0.71 like the stock blinkers
                       Brake / Tail Lights  Brake Light type, red, steady
                     Close Segments: segments whose middles are closer than
                     the Merge Distance (auto: 5 game units for bars and
                     traffic advisors, 20 for turn signals and brake lights;
                     with auto only small segments such as LEDs - less than
                     0.4 of that across - so lamp heads close together, like
                     a traffic advisor's, stay separate lamps; a distance you
                     set merges everything closer than it)
                       Merge Into One Lamp  one light with all their faces and
                                            one corona in their middle - a
                                            brake light of 6 LEDs is 1 lamp,
                                            not 6
                       One Corona Each      each stays its own light, but only
                                            one of the group keeps its corona
                                            and radiation; the others are lit
                                            polygons with the same timing
                       Keep All             every segment its own corona
                     Simple Shapes, Corona Inside Model and Depth as for
                     Create EM4 Light. Lamps From: Lamps From 'Each Segment' finds every separate
                     LED head / module of the faces and lays a lamp exactly on
                     it (pieces lying over each other, like a lens over its
                     reflector, or touching, are one segment; heads side by
                     side or in a second row stay apart); 'Equal Slices' cuts each bar
                     into Lamps slices. Each lamp gets its own polygons, a
                     corona in its middle and Made From = its bar, in the EXI
                     collection. Colours: Halves, Alternate (mirrored about
                     the middle), One Colour or All Red; a flash pattern
                     (LAFD / California LED Triple by default - every lamp
                     gets the whole triple); radiation on the outer lamps
                     (pointing outward), every lamp or none.
                     Lamps on both sides of the vehicle (a left and a right
                     row, from two meshes or one mesh round the body) make
                     one bar: each lamp's partner is the one across from it,
                     the halves (Colours Halves, Bar Halves in Turn) are the
                     two sides, the outer lamps radiate out of the sides, and
                     the bar is shown as body lighting. A lamp on one side and
                     the one across from it are never joined into one lamp.
                     Corona Size: 0 (auto, the default) gives each lamp the
                     size Auto Corona Size gives it (about 15, side lamps
                     10, turn signals and brake lights 12 - 15); at most 25.
                     Side Pattern (shown for 4, 6, 8 ... lamps, with a
                     two-group pattern) times the two halves of the row:
                       Bar Halves in Turn  one half 0.0, the other 1.0 (split
                                           at the middle of the row, so a bar
                                           on one side of the vehicle still
                                           alternates; with a left and a right
                                           bar: left against right)
                       Crossover (X)       outer lamps of one half with the
                                           inner lamps of the other, then the
                                           other way round
                       Staggered Sweep     each half lamp by lamp from the
                                           middle outwards, the other half the
                                           same half a cycle later
                       Inside / Outside    inner lamps against outer lamps
                       Vehicle Sides       the pattern's Groups (as before)
                     Steady Red Lamp: the forward-facing lamp nearest the
                     middle burns steady red (California Vehicle Code 25252).
                     Timing (emergency bars):
                       Pattern             the flash pattern and Side Pattern
                       Random Pairs        every pair of lamps (mirrored about
                                           the middle) gets its own random burst
                                           - single, double, triple, quad, LED
                                           triple, long-short ... - at its own
                                           spot in the cycle; the two lamps of
                                           a pair half a cycle apart. Seed:
                                           another number, another pattern
                       LAFD Random         LAFD triples on every lamp, each pair
                                           at its own speed (Speed Spread, 12 %),
                                           so the pairs slide past each other
                                           and the bar never repeats - the look
                                           of the LAFD rigs. Pairs stay half a
                                           cycle apart
Light Bar box        (light panel) for a lamp of a built bar - the bar as a
                     whole - or for any lights selected together at two or
                     more spots ("Selected Lights Together"): their lamps are
                     put in order from the left (front) end, lamps mirrored
                     about the centre line become partners. Random Pairs and
                     LAFD Random work from 2 lamps on (2 lamps = one pair, half
                     a cycle apart). Re-timing, a pattern or Mirror Sides
                     groups the selection as a light bar from then on (lamps
                     taken out of another bar leave it; it is numbered again).
                     Click a timeline number to make that lamp the active one
                     - it stays in the selection (Shift+click adds a lamp).
                       Traffic Advisor menu (traffic advisors and selected
                       lights): Left Arrow, Right
                       Arrow, Center Out (builds that stay on, then dark),
                       Left / Right / Center Out Chase (one lamp runs), Outside
                       In, Bounce, Scatter (random order, new seed = new
                       order), Warning: Halves, Even / Odd, Ends. Left / right
                       is the vehicle's left / right, from where the lamps are.
                       Random Pairs / LAFD Random (a new seed each click),
                       Pattern and Sides menus (emergency bars).
                       Mirror Sides: Off / Opposite / In Step - when a lamp's
                       timing changes (here, in the Flashing box or a flash of
                       its Multi-Flash), its partner on the other half gets the
                       same flashes half a cycle later (Opposite) or with it.
                       Left -> Right / Right -> Left copy one half onto the
                       other.
                       Adjust All Together: speed %, later by (part of a cycle),
                       flash length % for every lamp, all flashes with it.
                       Colours...: colour every lamp as Build Light Bar does -
                       Halves, Alternate, One Colour, All Red (Colour A / B).
                       Each lamp gets the Light Color (also its radiation's
                       colour), the Polygon Color and a corona texture of that
                       colour: its own when that fits (or its name tells no
                       colour), else one the bar or the scene already uses for
                       that colour, else Build Light Bar's (amber: yellow).
                       Mirror Lamps (on): a lamp's colour and corona size go
                       to its partner on the other half too (the first and
                       the last lamp, the second and the one before ...),
                       also from the Corona box.
                       Corona Size (All Lamps): every lamp's corona at once.
                       Timeline: one cycle of every lamp (left end first) as a
                       row of blocks; a lamp at another speed shows its
                       frequency. Click a number to select that lamp; its
                       Frequency, Offset and Length are below (that lamp only,
                       all its flashes follow, Mirror Sides applies), and its
                       Colour and Corona (all its parts; Mirror Lamps applies,
                       the box names the partner lamp).
                       Select Bar Lamps (arrow button).
Body Lighting        (light panel, always there) sets up every selected light
                     in one go - one lamp or many. Lamps selected together
                     that are spread over the vehicle (most of them more
                     than 20 game units from the next one: grille, corners,
                     sides - not side by side in a bar) are body lighting:
                     the group's box is then called 'Body Lighting: N lamps'
                     and shows these buttons first, then the timing tools of
                     the Light Bar box. So is a built emergency bar whose
                     lamps are spread that way (e.g. built from both sides);
                     traffic advisors, turn signals and brake lights stay
                     light bars.
                       DOT Marker      amber on the front half of the
                                       vehicle, red on the rear half, steady,
                                       at night (US FMVSS 108 markers)
                       Headlight       Head Light type, white, steady, one
                                       radiation per lamp on the road ahead
                       Brake Light     Brake Light type, red, steady
                       Emergency Pattern  Blue Light type (colours kept) with
                                       a flash pattern. Groups 'Auto' finds the
                                       sides: lamps left and right of the
                                       centre line flash in turn (0.0 / 1.0);
                                       lamps on the centre line or all on one
                                       side go front (0.0) against back (1.0).
                                       The box says which it found. 'Auto' is
                                       also in the Groups list of Flash Pattern
                                       and Preset Pattern.
                     Every selected lamp (2 or more lights): Colour (All) -
                     one colour for the Light Color (also the radiation's),
                     the Polygon Color and a corona texture of that colour -
                     or Light and Polygon colours on their own, Corona Size,
                     and Corona / Polygon / Radiation on or off, for all of
                     them at once.
                     Stagger Flashes spreads the flash start of the lamps
                     evenly front to back, left to right or round the
                     vehicle (a chase): lamp k of n starts at Start + Spread
                     x k / n (Spread 2.0 = one whole cycle), Reverse turns
                     the order round. Frequency and flash length stay.
Join Lights          (Polygon box, 2 or more lights selected) joins the
                     selected lights into the active one (it keeps its
                     settings), makes the polygons again from the model and
                     removes polygons that are there twice - in one go.
                     Polygons: Recalculate (the model faces the lights were
                     made from, else the faces behind them), Keep Shape
                     (each corner laid onto the model) or As They Are.
                     Corona to the Middle moves the corona to the middle of
                     the joined light. Mirror pairs and light bars of the
                     joined lights are tidied up.
Clean Duplicates     (Light Checks) removes lights that are exact copies of
                     another (same polygons, corona and settings) and
                     polygons a light has twice - the game draws both, so
                     they show twice as bright. It asks first, with counts.

GAME LIMITS
-----------
Taken from all 127,203 lights in the game's and the installed mods'
prototypes. The settings cannot go past them (typing, paste, import) and the
export clamps them again and warns:
  Corona Size 0 - 256        Flash Frequency 0 - 20     Flash Offset 0 - 10
  Intensity Limit 0 - 0.99   Burn Status 1 - 7          Polygon Offset 0 - 20
  positions (corona, polygons, radiation) within 10,000 game units of the
  model origin; invalid numbers are written as 0.
The export also warns when two lights of one lamp both radiate and when the
4 radiation positions lie on top of each other or in a line.

PROTOTYPE SETTINGS
------------------
Game & Mod > Prototype Settings (after importing a prototype): the unit's
own settings, with the names the game itself uses (em4.exe's script enums):
  Unit         Name; vehicles: Vehicle Type (the VT_ type scripts check,
               e.g. DLK, RTW, GTF), Passengers, Transport Places, Driver,
               Sound Set; persons: Role, Squad, Gender, Voice, Animal
  Movement     Moves On (Car / Truck / Offroad / Boat / Ship / Air ...),
               Placement, Collision, Footprint terrain
  Abilities & Equipment   what the unit can be (Accessible, Transportable =
               towable, Recoverable = crane, Coolable, Cutable ...), the
               equipment crews can take from it (Hose, Fire Axe, Chainsaw,
               Shears, Extinguisher, Jump Pad, Road Block, Flash Grenade)
               and how it starts (Locked, Hidden, Person Enclosed)
  Model & Fire Model, Half Burned / Burned model, Material (materials.xml),
               Burn Mark, Explosion and Wreck, Shot Resistance
  Shadows & Display   Cast / Receive / Fake Shadow, Lit, Reflection ...
Text fields suggest values while you type (models, materials, terrains,
person prototypes, wrecks, emitters of the game and the mod); a path the
game would not find is shown in red. Each changed setting has a revert
arrow; Revert drops all changes. Copy From... takes settings from another
prototype (e.g. a stock DLK's type, terrain and equipment for a new ladder
truck); choose which groups; the name is never copied.
Only the settings you change are written on export - every other byte of the
prototype stays as it was. Values the game's lists do not name are kept and
shown as "Other (n)".
Seats, Speed & Crew (under Unit): a squad unit's crew seats, patient /
prisoner places, speed, price, default crew and buyable equipment are not
in the prototype but in the unit file (Units/.../unit.xml) that names it -
the add-on finds it in the mod (or the game's Data, read only). Crew Seats
= <space>, Transport Places = <loadspace>. Crew: - / + per crew member,
Add Crew lists the Units/Personnel ids; Equipment: Add / X with the
Units/Equipment ids; a warning shows when the crew does not fit the seats.
Changes go into both the campaign and the free play block (only the values
you changed). Save Unit File writes them now (export does it too); the
first time the file is backed up as unit.xml.bak. The prototype's own
NumPassengers / NumTransports are shown as Proto Passengers / Transports.

CHILDREN, DOORS & WHEELS
------------------------
Game & Mod > Children, Doors & Wheels lists the prototypes the vehicle
loads (children, doors, wheels, superstructures) with where they sit.
Red = the file is in neither the mod nor the game (the game would leave it
out). Show in Viewport (eye) draws a coloured marker and the name at each
one in the 3D view, so lights can be placed around doors and ladders; the
cursor button puts the 3D cursor there. When Prototype Parts has shown the
parts, the eye shows and hides those parts with their models instead.

AUTO LIGHT RIG
--------------
Game & Mod > Auto Light Rig... finds the lamps of a vehicle model by itself
and makes all its lights in one go. The dialog first shows what it found.

  How a lamp is found: every face gets the colour of its texture where it
  lies (or its material colour). Red, amber, blue, white and light grey faces
  that touch make one lens. Where it sits and which way it faces gives its
  job:
    white / light grey at the front, facing forward, low  -> Head Light
    red at the back, facing back                          -> Brake Light
    amber at a corner or on a mirror                      -> Blinker (L/R)
    blue on the roof or low in the grille                 -> Blue Light
    red / amber on the roof                               -> emergency lamp
    small red / amber on the flank                        -> side marker
    white at the back / on the roof                       -> Reverse /
                                                             White Flasher
  A colour that covers much of the model (paint, stripes) is not a lens; a
  long patch on the roof is a light bar and is cut into lamps. Where the
  model has no amber lens, a corona-only blinker goes at the outer edge of
  the head / tail lamp - as the game's own vehicles have them.
  What is made: each lamp a light from its own model faces (Recalculate,
  Keep Shape, Made From work as on lights made by hand), corona in the
  middle, the type's preset and the lens colour. Emergency lamps get the Flash
  Pattern (left / right found by itself), head and emergency lamps a
  radiation area, left / right lamps become linked mirror pairs. Everything
  goes into the collection 'EM4 Auto Rig'. Running it again replaces only the
  lights it made (Replace Last Rig); lights made any other way are never
  touched.
  Options: which lights to make, Flash Pattern, Radiation, Mirror Pairs, and
  under Detection: Max Lens Size, Paint Share, Merge Faces. Red / amber /
  blue roof lamps on a vehicle painted that colour are found when they
  are light bar pieces or their shade stands apart from the paint
  (brighter, paler or another hue); raise Paint Share only for lamps in
  exactly the paint's colour.
  Checked against the game's own vehicles (stock models and lights): of the
  lamps it makes, 20/25 head, 34/34 brake and 65/69 blinker lamps sit where
  the game has one; it finds about half of all stock lamps (stock lens
  textures are tiny and dull). Look over the result - it is a fast start,
  not a finished rig.

PROTOTYPE PARTS
---------------
Game & Mod > Prototype Parts (after importing a prototype or making a New
Prototype): Show Parts turns the prototype's physics boxes, children, doors,
wheels and superstructures into objects in the collection 'EM4 Parts' -
wire boxes for the physics, arrows for the children, with each child's own
model loaded (needs the EM4 v3o importer/exporter; one wheel model is shared by all
wheels). Move, turn and scale them like any object, then Apply Parts.
  Doors Open swings the doors open by their Open Angle about their axis
  (change a door's angle in the panel with the door selected) - to see that
  they open the right way and clear the lights. Doors For (next to it)
  swings all doors, or only those the game opens for Person, Equipment or
  Special: the first door of that use and, when its Group is not 0, every
  door of its group, as the game does (the RTW's Special opens both rear
  doors, Person its side door). Sliding doors stay shut (the game plays
  their model's animation). Steering turns the wheels that steer.
  Showing and hiding: the Children and Physics buttons at the top of the
  panel show or hide all children, doors, wheels and superstructures with
  their models (the same eye as Children, Doors & Wheels), and all physics
  boxes, each on its own. A part's own eye in the Outliner takes its model
  and door hinge with it; a model can still be hidden on its own. Screenshot
  Mode hides only the parts' axes and the physics boxes and leaves the
  models in the picture. Show Parts shows them all again.
  Apply Parts writes only what changed: positions and Rotation of children,
  doors, wheels (3 decimals, as the editor writes them), the size and middle
  of the physics boxes, door angles. Everything else stays exactly as it was.
  The next export writes them into the prototype (the panel shows how many
  wait); Hide Parts removes the part objects (Apply first to keep edits).
  As the game reads them: a box's middle = modelTrans + the body's x y z +
  the box's x y z, sizes are full sizes along the model's x / y / z; a
  child's Rotation turns its own axes into the model's. Checked on rtw: its
  door models land on the side and back of the body and open outward.
  Cylinders, capsules and spheres are drawn in their shape (a cylinder or
  capsule runs along its own z; a capsule's length leaves out its round
  ends) and their middle, size and turn are written back.
  Copy Part copies the active child, door, wheel or superstructure with a
  new ID: Mirror puts it on the other side (turned the way the stock
  vehicles have their right wheels and doors), Same Place leaves it where it
  is. Add Part adds one at the 3D cursor (pick its prototype file), Remove
  Part takes the selected ones out (Undo brings them back), Set File points
  the active one at another prototype. Apply Parts writes these too; the
  next export with Keep Prototype puts them into the file (exporting into
  another file warns and leaves them out).
  Add Physics Box makes a new physics box, also in a prototype that has no
  physics yet:
    in Edit Mode       "Physics Box From Faces": around the selected faces
                       of the model, along the mesh's own axes. The way to
                       box single walls of a house that is one mesh.
    Around Each Mesh   a box around every selected mesh, turned as it is
    Around All Meshes  one box around all selected meshes
    At the 3D Cursor   a box of the size you type (game units)
  A flat wall or floor gets a box at least Least Thickness thick. The box
  takes the mass and friction of the prototype's last box; the first one
  gets a stock car's, or on a house or an object 10 and 30, as most of the
  game's. The new box waits for the next export at once; after moving or
  scaling it use Apply Parts. Physics shapes can also be copied with Shift+D
  (Apply Parts adds the copies), with Copy, and taken out with Remove Part
  (deleting only the object in Blender does not remove it from the
  prototype). Router Collision, in the panel with a shape selected, is the
  editor's tick of that name. A physics file shared by several prototypes
  (persons) can't be changed here.
  An enterable house is many prototypes: the floor's, and one for each wall
  and piece of furniture (its children). Each has its own physics, so load
  the wall's prototype to change the wall's boxes.
  Edit Parts works like Edit Radiation Plane: while editing, nothing else
  in the scene can be picked, so only the parts move (G) and turn (R). The
  arrow next to it edits one kind only (children, doors, wheels,
  superstructures or physics). Apply writes them as Apply Parts does,
  Cancel puts every part back as the prototype has it; either way
  everything can be picked again. It shows the parts first if they are not
  shown. A part's scale is locked: the game has none.
  The selected part's game settings are in the box below, as the game
  editor offers them:
    child           Name, Instantiate, Shown: Intact / Half Burnt / Burnt
                    (BurnStatus; with none ticked the game shows it always).
                    Instantiate on: when the parent is placed, the game
                    makes the child an object of its own (named by Name,
                    with its own physics). Off: the child stays part of
                    the parent's model and is shown by its burn states.
    wheel           Steers: the wheel turns when the vehicle steers
    door            Axis (X / Y / Z in the door's own axes), Type
                    (Revolving: turns about its axis by the Open Angle;
                    Sliding: the game plays the door model's own
                    animation), Used For (None, Equipment, Person, Special)
                    on a vehicle, or State (Closed, Open, Locked, Always
                    Open) and Entrance on a house, Group (doors of one group
                    open together), Open / Close Sound
    superstructure  Name: type it or pick one of the names the game looks
                    for (cannon, l1 - l4, basket, arm, hook, boat ...); the
                    box says what the game uses it for
  A Type or Action Type the editor does not offer is shown in red and
  kept. Apply Parts writes only the settings you changed. Parts shown by
  2.4 ask for a Rebuild before their settings can be edited.

MAKE PART PROTOTYPE
-------------------
Prototype Parts > Make Part Prototype (with the vehicle's prototype kept):
the selected meshes - a wheel, a door, a ladder, a light bar that is still
part of the body - become a prototype of their own, as the game's vehicles
have them, instead of staying baked into the body.
  Kind       Wheel, Door, Superstructure or Child (guessed from the name)
  Name       the file name, by default <vehicle>_<mesh name>
  Origin     Middle (the middle of the meshes: a wheel's hub) or Object
             Origin (the active mesh's origin: set it on a door's hinge
             first). The part's model is written around this point and
             the part is placed at it.
It writes into your mod (never into the game's Data):
  Models/<the vehicle model's folder>/<name>.v3o   the meshes
  Prototypes/<the vehicle prototype's folder>/<name>.e4p
with the settings the game's own parts of that kind have (counted over the
stock files: an object, no physics, Placement, Lit, Collision, Terrain Class
and Fake Shadow as on the stock wheels, doors, superstructures or
children), and adds it to the kept prototype at its place with a new ID. A
wheel in front of the middle steers (as 331 of the 713 stock wheels), one
behind does not; a door opens 90 degrees about its up axis (check it with
Doors Open). The next export writes the new part into the prototype.
Existing files of that name are only replaced with Overwrite (backed up
first). The meshes are hidden (Hide the Meshes) and from then on are left
out of the vehicle's model - by Export Vehicle and the v3o exporter (1.4) -
so the body does not carry a second, static copy.
The eye button next to Make Part Prototype shows them again.

CHECK PROTOTYPE
---------------
Game & Mod > Check Prototype looks over everything before you go into the
game and lists errors and warnings, with a select button for lights:
the Light Manager's light problems, corona / lightmap textures not in the
mod or the game, the export's own warnings (values past the game limits),
prototype paths (models, wreck, explosion, children) the game would not
find, commands the game does not know, no unit.xml using the prototype,
a crew that does not fit the seats, unknown crew / equipment ids, lights
that are exact copies of another and polygons a light has twice, lights
with Bright Light and polygons (the game does not show those polygons, see
Bright Light), radiation the game cannot show as one lightmap (not 4
corners, or a skewed 4-corner area; Fix makes it one rectangle), Prototype
Parts changes not written yet, the New Prototype
checks of the kept prototype, and changes not exported yet. For the
children, doors and wheels: two parts with the same ID (the game finds a
door's object by its ID), a door without its Door settings, a door Type or
Action Type the editor does not offer (or a house door with a vehicle's use
and the other way round), a door axis other than X / Y / Z, and wheels of
which none steers.

EXPORT VEHICLE
--------------
Game & Mod > Export Vehicle writes the whole vehicle in one go:
  Prototype and Unit File   the kept prototype with the scene's lights,
                            its settings, commands and part changes, and
                            the unit file (as Export with Keep Prototype)
  Model (.v3o)              the body: the scene's model meshes without the
                            lights, radiation planes, Prototype Parts and
                            meshes made part prototypes, into the file the
                            prototype's ModelName names
Check Prototype runs first: with errors nothing is written and the first
ones are shown (Despite Errors writes anyway); the error that the model
does not exist yet is left out when the model is being written. Every file
is backed up first (BACKUPS). It refuses to write the game's own
prototypes or models: a prototype in the game's Data, a ModelName outside
mod:Models, or a model only the game has (written into the mod it would
replace the game's for every prototype that uses it).

CHECK MOD
---------
Game & Mod > Check Mod reads every prototype of the mod (the Mod folder)
and lists what is wrong, in a popup and in the text 'EM4 Check Mod':
  errors     a file that cannot be read; a model, child, wheel, door or
             superstructure file not in the mod or the game; no model and
             no children; two lights with one id; missing required parts
             of the file
  warnings   a file that reads but would not be written back byte for byte
             (exporting into it would change more than what changed); the
             path stored in the file is not where it is (the game's editor
             saves to the stored path); burnt models not found; two parts
             with one ID; fields the game's editor needs are missing; a
             text (XML) prototype, which is not checked; no model and no
             children (nothing shows)
Particle prototypes are not checked for a model: their ModelName names an
effect. Fix Safe fixes what is safe - the stored path and the fields the
editor needs - only in files that are written back byte for byte, each
backed up first. The game's Data is never changed (it can be checked:
4,253 of its 4,296 prototypes are clean, the rest are the game's own
leftovers such as cinema01's missing models).

VEHICLE COMMANDS
----------------
Game & Mod > Commands (after importing a prototype): the buttons the unit
gets in the game, in the order the game shows them. The list knows every
command of the game and of the active mod: commands built into the game (on
the game's prototypes), and 'object Name : CommandScript' in the game's and
the mod's Scripts folders. Selecting one says where it comes from.
Commands are sorted into groups by what they are for: Vehicle, Person or
Vehicle & Person, then Helicopter / Air (fly, land, rope), Fire, EMS,
Police, Rescue / Tech or General. The group comes from the prototypes that
already use the command (a Fire Department person, an ambulance ...), else
from the script (SetPossibleCallers, Vcmd / Pcmd names, what it does).
Mission-only commands have their own group. Dummy... commands are not
offered: they are flags scripts give a unit while running, nobody can press
them and no prototype carries one.
  +            Add menu: Search All (type a name or a group, e.g. 'fire'),
               Type a Name, or pick from the group submenus (a tick marks
               commands the unit already has). Adds after the selected one
  -            remove the selected command
  arrows       change the order
  pencil       add a command by name (e.g. one from another mod)
  Refresh      read the scripts and prototypes again - after adding or
               renaming a command script in the mod (also the round arrow
               in the box header)
  Revert       drop the changes
  Sort by Group  this unit's own commands first (General, Helicopter, Fire,
               EMS, Police, Rescue), then shared ones, then the rest; the
               order inside a group stays as it was
Until you change something, export leaves the prototype's commands exactly
as they are. After a change, export writes this list (the report says how
many) and nothing else in the prototype changes. A name not found in the
game or the mod is shown in red.

LICENSE
-------
EM4 Prototype Tool is written and maintained by losiii.
Copyright 2026 losiii.

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU General Public License as published by the Free
Software Foundation, either version 3 of the License, or (at your option)
any later version. It comes WITHOUT ANY WARRANTY; without even the implied
warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License in License.txt for more details. Bug reports go
to losiii (see SUPPORT AND BUG REPORTS).

SPECIAL THANKS
--------------
A special thank you to Antiphon, whose "Emergency4 (.e4p)" light exporter
(io_scene_e4p) gave the original idea of making Emergency 4 lights in
Blender, and to the others who made that first exporter possible:
  noBlubb, Eagle's Eye      the construction of the .e4p file
  MedicalByte               the v3o Import/Export script for Blender 2.7
                            (emergency-planet forum)
  Campbell Barton,
  Bastien Montagne          Blender's OBJ exporter, which that exporter's
                            v3o part was based on
EM4 Prototype Tool began as a successor of that exporter. Since 2.0 it
contains none of its code; it still reads the light settings that exporter
stored in .blend files, so files made with it open with their lights.

CHANGES IN 3.2.1
----------------
3.2 merged with the changes made to 3.1 for the Northshore mod.
- Reload Child Models (Prototype Parts): loads the models of the children,
  doors, wheels and superstructures from disk again after exporting one. The
  parts stay where they are, unapplied changes too. The button next to a
  part's file reloads only that model.
- Copy From (Prototype Settings) can also copy the other prototype's
  commands; they replace this prototype's.
- Add Physics Box shows the size of the box, and in a prototype with more
  than one physics body asks which one it goes into.
- Removing the last physics shape warns that the prototype is then written
  without physics.
- Export Without Hidden Lights, in both export dialogs.
- Physics changes still waiting in .blend files of the changed 3.1 are kept.

CHANGES IN 3.2
--------------
For houses and objects as well as vehicles.
- Add Physics Box: new physics boxes from the faces selected in Edit Mode,
  around the selected meshes or at the 3D cursor, also in a prototype without
  physics. Physics shapes can be copied (Shift+D or Copy) and removed, and
  their Router Collision tick can be changed. Boxes added here and boxes
  added in the game's editor meanwhile are both kept.
- A prototype can be exported without lights; an existing file's own lights
  then stay.
- Houses, enterable ones included: all 551 of the game's (369 OpenHouses, 182
  Houses) load, show their parts and export byte for byte the same.
- Update Automatically warns when a file could not be read, a change could
  not be kept or the file has a new fault.
- The sidebar tab is called "EM4 Prototype Tool"; the buttons and the File
  menu say Import / Export Prototype. Import has Show Parts.
- A new prototype from scratch is kept in the scene when none was, so its
  parts and physics can be edited at once.
- A new house or object gets the mass and friction most of the game's have
  (10 and 30), not a car's.
- Fixed: a child whose stored rotation is rounded badly (one each in
  bank_k_floor and hotel02_floor) counted as changed on Apply Parts.

CHANGES IN 3.1
--------------
- Build Light Bar (and every Simple Shapes) no longer flattens a lamp of a
  few flat facets into one polygon: a light bar segment with a front and a
  sloped top 39 degrees up became one plate tilted half way between them
  when two touching segments made one lamp. Each facet now keeps its own
  polygon (faces lying in one plane still become one); lenses of many small
  faces (LED cups, curved covers) still become one outline. Seen on
  losiii's KME light bar.

CHANGES IN 3.0
--------------
- Make Part Prototype: selected meshes become a wheel, door,
  superstructure or child prototype of their own (their own .v3o and .e4p
  in the mod, with the stock settings for that kind), added to the vehicle
  at their place with a new ID, and left out of the body from then on.
- Export Vehicle: the prototype, the unit file and the body's .v3o in one
  go, after Check Prototype, with backups; the game's files are refused.
- Check Mod: every prototype of the mod - reads and writes back byte for
  byte, its stored path, its model and part files, duplicate IDs - with
  Fix Safe for the stored path and the editor's fields.
- Fake Volume in the Live Preview: the first radiation area faces the
  camera as in the game (the layout read from em4.exe).
- Update Automatically: the kept prototype is read again by itself when the
  game's editor saved it.
- Find Prototype: load a prototype by typing part of its name.
- Check Prototype no longer warns about an object prototype saved in
  Prototypes/Vehicles: the game's wheels, doors and superstructures are
  saved there.
- Needs EM4 v3o importer/exporter 1.4 to leave the part meshes out of a
  model exported with it (Export Vehicle leaves them out with any version).

CHANGES IN 2.9
--------------
- Children's models from your mod: with no Mod folder set, the mod the
  kept prototype is in is used, so its own wheels, children and
  superstructures (mod:Prototypes/... that only the mod has) are found.
  Before, only the game's Data was searched then, and they showed as
  "model not found". Import Model looks in the imported file's mod too.
- Load Prototype: keep a prototype without importing its lights.
- Update Prototype: read the prototype again after changing it in the
  game's editor, keeping the scene's lights and the changes not exported
  yet. The Prototype box turns red when the file changed.
- Prototypes stay right when the editor changed the file: a part change
  waiting for the export goes to its own part (by its ID), not to the part
  now at its place in the list (before, a part removed in the editor could
  make the next export move another part); a part added here whose ID the
  editor gave to another part gets a new ID; the parts shown are the
  prototype's as it is now after Load, Update, Import and an export into a
  changed file (they stayed the old ones, and Apply Parts could write onto
  other parts).
- Copy Part and Add Part on a prototype with a part without an ID
  (4294967295: 255 of the 63,076 parts of the game and mods) gave the new
  part ID 0; it now gets one more than the highest real ID.

CHANGES IN 2.8
--------------
- Auto corona sizes by kind of lamp: light bar lamps about 15, side lamps
  10, markers from 9, head lights and brake lights / blinkers 12 to 15, a
  bigger lamp a little bigger, never over 25 (2.7 gave about 20 to most
  lamps). A sideways Blue or Special Light is a side lamp unless lamps
  facing front or back are within 20 game units (a roof bar's side and end
  lamps stay light bar lamps). Auto Corona Size, Create EM4 Light, Load
  Preset, Build Light Bar, Body Lighting and the Auto Light Rig use it;
  Auto Corona Size reports the sizes per kind. The usual lamp of each kind
  is measured: light bar, side and marker lamps on the KME engine and
  truck, head and brake lights over 83,052 lamps of 17 mods.

CHANGES IN 2.7
--------------
- Build Light Bar on both sides of the vehicle: a mesh with lamps on the
  left and the right side (or a left and a right mesh) makes one bar of
  every lamp. Before, a lamp and the one straight across the vehicle were
  taken for a lens over its reflector and joined into one lamp with its
  corona in the middle of the vehicle, and with two meshes the partners
  and halves ran front / back. Now each lamp's partner is the one across
  from it (Mirror Sides works), the halves are the sides, and the outer
  lamps radiate out of the sides.
- The Body Lighting box is shown for a built emergency bar spread over the
  vehicle too (before, only for lights selected together).
- Corona sizes: at most 25 and sized from the lamp. Auto Corona Size (Auto,
  in the Corona box) sizes the selected lights' coronas from their lamps'
  boxes: about 20 for a lamp the size of most stock lamps, 10 to 25. Create
  EM4 Light, Load Preset, Build Light Bar (Corona Size 0 = auto, the
  default), Body Lighting and the Auto Light Rig use it. Measured: the game
  draws a corona the same size on screen at any distance (em4.exe
  0x46b894: Corona Size x camera distance x 0.0004), and 96% of its own
  lamps with a corona and polygons use 25 or less (982 lamps; nearly all
  20, blue lights 35), whatever the lamp's size. Auto Radiation's Auto Size
  still reads the corona, so a smaller corona gives a smaller radiation.

CHANGES IN 2.6
--------------
Radiation as the game draws it: Auto Radiation makes one rectangle per light
laid out for its lightmap, and every lightmap says what it looks like.
- Why radiation came out off and skewed: the game stretches the whole
  lightmap over each 4-corner radiation area by fixed corners, on two
  triangles (em4.exe 0x46dd69). A fan of 5 - 8 corners showed the lightmap
  again in each piece, off to the sides of the lamp, and a 4-corner area
  that is not a parallelogram shears it and moves its middle. The game's
  own lights have one near-parallelogram area each (85% of the 624 stock
  areas are within 10% of one), laid out so the light starts at the lamp.
- Auto Radiation: Area Rectangle (new default) makes that one area per
  light, laid out for the lightmap: a headlight.tga beam starts at the
  lamp, a semicircle.tga half glow has its bright edge at the lamp, a round
  glow is centred on the lit spot. Lightmap: Fitting sets the one the
  game's own lights use (headlights headlight.tga, blue lights
  circle_bold.tga, brake lights semicircle.tga ...), Keep Each Light's
  keeps it, or pick one. Area Outline makes the outline as before. The Auto
  Light Rig, Body Lighting's headlights, Build Light Bar and the Halogen
  Rotator's beams (headlight.tga) make rectangles too.
- Make Rectangle (Radiation box, Light Manager, right-click menu) turns an
  existing outline into one rectangle over the same ground, and a skewed
  4-corner area into the parallelogram closest to it.
- The Radiation box (in red), the Light Manager, Check Prototype (with a
  Fix) and the export warn about radiation the game cannot show as one
  lightmap: not 4 corners, or a 4-corner area skewed by more than 20%.
- Lightmaps by look: the picture button next to the Lightmap field lists
  the lightmaps by look with their pictures, each with what it does
  (hover) and how many of the game's own lights use it; the look of the
  light's lightmap is shown under the field and after each name in the
  magnifier list (see TEXTURES).
- A child's Instantiate is now known (em4.exe 0x44ea30): on, the game
  makes the child an object of its own when the parent is placed; off, it
  stays part of the parent's model, shown by its burn states.
- Prototype Parts: hiding a child, door or wheel (its eye, or the Children
  eye) now hides its model too; before, only its axes went and the model
  stayed. New Children and Physics buttons show or hide the parts and the
  physics boxes separately.
- Screenshot Mode hides the parts' axes and the physics boxes and keeps
  their models in the picture.

CHANGES IN 2.5
--------------
Prototype Parts: each child, door, wheel and superstructure has its game
settings in the panel, Edit Parts edits the parts on their own like Edit
Radiation Plane, and the door preview opens the doors as the game does.
- Edit Parts: while editing only the parts (all, or one kind) can be
  picked; Apply writes them, Cancel puts them back. A part's scale is
  locked (the game has none).
- The selected part's settings, with the game editor's choices: a door's
  Axis, Type (Revolving / Sliding), use (on a vehicle None, Equipment,
  Person, Special; on a house Closed, Open, Locked, Always Open and
  Entrance), Group and sounds; whether a wheel steers; a child's Name,
  Instantiate and the burn states it is shown in; a superstructure's Name,
  with the names the game looks for. Apply Parts and the next export write
  the changed ones; everything else stays exactly as it was.
- Doors For: Doors Open swings all doors, or only those the game opens
  for Person, Equipment or Special (em4.exe 0x4fb5f0: the first door of
  that use, with the doors of its group). Sliding doors stay shut. A new
  Axis turns the door's hinge at once.
- Steering turns the wheels that steer, to check which ones do.
- Check Prototype checks the children, doors and wheels (see CHECK
  PROTOTYPE).
- The guide said every stock door turns about 0 0 1: 10 of the 323 turn
  about their own y (0 1 0).

CHANGES IN 2.4
--------------
Recalculate Polygons no longer makes lights that spread across the model,
Auto Radiation aims each light where it lights the ground in game, and
Auto Light Rig no longer takes blue roof paint for lamps.
- A lamp model made a light ('Make Emergency 4 Light' on the lamp itself)
  was taken for light polygons: Recalculate looked for model faces behind
  it, took the end plate of the bumper it sits on and put those faces in
  place of the lamp, so the lamp was gone from the model and the light
  covered the plate. Now the lamp stays in the model as it was (it is no
  light any more) and a new light is made from its front faces, in EXI,
  with its settings. A 3D lamp body without polygons made by the tool
  counts as such a part too. The Polygon box says in red when a light is a
  model part the v3o importer made.
- Behind the Light (and Auto) never takes model faces that reach far past
  the light: less than 60% of them under the light's outline. The light's
  size is now its size seen from the front; a lamp-shaped light with sides
  counted all of its surface and looked like a match for a panel far
  bigger than its front. When the faces behind reach too far, Behind the
  Light warns and leaves the light as it was, and Auto keeps its shape. On
  a 78-light fire engine, 8 front flashers and turn signals that Behind
  the Light spread over model faces mostly outside them (a third to four
  fifths of the new polygons outside the light) are now left as they are,
  and 2 rear light bar lights leave out a face reaching past them.
- Keep Shape: a corner of a light made of a whole lamp (front and sides)
  could come out of the lamp onto the model next to it (the bumper above
  it) or slide over to the far side of the lamp, up to 6 game units, and
  pull the light out of shape. Now a corner only moves across the light
  as far as the light stands off the model: on the fire engine its 6 side
  lamps move at most 2 game units. Every other light of it comes out of
  Recalculate exactly as in 2.3.
- Auto Radiation tells the side a lens faces from the model around it:
  rays from the lamp find its housing right behind the lens and room in
  front. 2.3 turned round every lens facing the middle of the vehicle,
  so the ambers on the back of a front light bar shone forward and the
  inner lamps of the rear corner light bars shone outward; now they face
  back and in. Light goes through a clear cover as far as its texture is
  clear (an image's Alpha in the material, or the v3o's transparency 2).
  With no model, or a closed opaque cover, the 2.3 rule stays.
- The cone of a diffuse lamp (LED Emergency, Brake / Tail, Turn Signal,
  From Lens Direction) points where its light reaches the ground past
  the model (the cosine law, 512 rays). A marker on the cab's front edge
  facing up and forward gets a cone ahead instead of a circle under the
  cab. A lamp that lights more of the roof or bonnet next to it than of
  the ground, or whose light lands within 10 degrees of its lens
  direction, keeps its lens direction. On the 72 radiating lights of a
  fire engine: the 2 ambers on the back of the front light bar face
  back (they had been turned by hand), the 2 inner rear lamps face in,
  turned 34 degrees back to where their light lands, the 5 cab markers
  get cones ahead, 2 rear light bar lamps turn 12 and 16 degrees, and
  the other 61 come out exactly as in 2.3.
- Auto Light Rig: on a vehicle painted blue, a blue patch on the roof is
  a Blue Light only when it is a light bar piece or a small patch clearly
  not the paint's shade, as red and amber roof lamps already were. Over
  the game's 207 vehicles (with the v3o importer 1.2, which finds the
  textures in Data\basedata) this drops 14 roof patches of blue paint on
  8 of them (blue civilian cars and TEC vehicles) and no lamp the game
  has. Blue lamps low in the grille or bumper are found as before.

CHANGES IN 2.3
--------------
- Close lamp heads stay separate. Build Light Bar's auto Merge Distance
  merged traffic advisor heads less than 5 game units apart into one lamp;
  now it merges only small segments (LEDs of one lamp), and a head above
  another (two rows) no longer joins it. Simple Shapes joined separate
  heads of one light into one polygon across the gaps between them; now
  every lens keeps its own (a lens over its reflector, and faces left
  unwelded, are still one lens). On a 78-light fire engine every light
  comes out exactly as in 2.2.
- Screenshot Mode (Live Preview and the 3D view header): the radiation
  plane objects and all helper lines are hidden, the coronas, polygons and
  radiation glow stay.
- Several lights selected: Light Type, Light Visibility, Show Corona /
  Polygon / Radiation and the Polygon Color now change all of them, like
  Corona Size and Light Color already did. Colour (All) sets the light,
  polygon and corona colour of all of them in one go. The Radiation box
  shows its colour (the game uses the Light Color).
- Body lighting: lamps spread over the vehicle are found, and the group's
  box is called 'Body Lighting' with its buttons first. It sets the colours,
  corona size and Show switches of every selected lamp, and Stagger Flashes
  times them one after another (front to back, left to right or around).

CHANGES IN 2.2
--------------
Speed. Measured on a copy of a 78-light fire engine with an 850 KB
prototype, one redraw of the EM4 sidebar took about 260 ms and now takes
about 14 ms:
- The animated Live Preview no longer redraws the sidebar 30 times a
  second, only the 3D view itself. Every flash redrew all the EM4 panels,
  which kept Blender busy all the time.
- Light Manager (about 170 ms -> 5 - 9 ms): the problems of each light
  are worked out once per redraw instead of two or three times. The
  Multi-Flash check is remembered for each timing (it sampled every flash
  over a whole cycle, for every light, at every redraw). Double radiation
  reads each light once instead of once per pair.
- Game & Mod panel (about 90 ms -> 4 ms): the commands of the kept
  prototype are read once, not at every redraw (a big prototype takes
  70 ms to read). The prototype settings read the kept copy once per
  redraw instead of once per setting, and the backup list is read again
  only when its folder changes (or after 2 seconds).
- Hide Blocked Coronas traces again only when the view, the scene or the
  frame changes (and at least once a second), not 7 times a second.
- Everything shows and checks exactly as in 2.1: compared on that vehicle
  and on 4,000 random Multi-Flash timings.

CHANGES IN 2.1
--------------
- Bright Light: why light polygons did not show in the game. em4.exe
  draws the polygons of a light with Bright Light black as soon as its
  brightness changes, so a flashing Bright Light never shows its polygons
  (a bug in the game; no light of the game uses Bright Light). The Light
  panel shows it in red under Bright Light, Check Prototype and the export
  warn about every light with Bright Light and polygons, and Fix All Safe
  turns Bright Light off. Bright Light itself is explained right: the
  radiation and polygons follow the daylight - full at midday, a third at
  night - where normal lights are full at night and a fifth at midday
  (read from em4.exe, see Bright Light).
- Live Preview like the game: Bright Lights get the daylight level that
  goes with the Map Light Level, the polygons of a flashing Bright Light
  are not drawn, and coronas are no longer dimmed by the Map Light Level
  (the game never dims them).
- The export report counts the extra lights it writes correctly: polygons
  over the limit, radiation pieces and Multi-Flash flashes (it called them
  all "polygon-only lights for lights with more than 8 polygons").

CHANGES IN 2.0
--------------
- The whole add-on is now losiii's own code, published under the GNU
  General Public License version 3 or later (License.txt). The parts that
  still came from the original "Emergency4 (.e4p)" exporter were written
  anew: Load Preset, Create EM4 Light, Corona to 3D Cursor, the texts of
  the light types and the default prototype path. See SPECIAL THANKS.
- A Blender extension (blender_manifest.toml) instead of a legacy add-on:
  install it with Preferences > Add-ons > Install from Disk (see INSTALL).
  Disable EM4 Prototype Tool 1.x first; 2.0 will not start next to it.
- Load Preset gives each light type the look most of the game's own lamps
  of that type have (measured over the 4,294 stock prototypes), e.g. a
  blue light: corona_bluelight.tga at size 35, circle_bold.tga lightmap,
  Flash Frequency 3.0, Intensity Limit 0.98, Burn Status 7. Head lights and
  blinkers are shown at night only, as on the game's vehicles. Create EM4
  Light and Auto Light Rig use the same looks.
- Create EM4 Light makes the same light polygons as before. The model
  keeps its face selection, and the light's mesh is named after the light.
- Corona to 3D Cursor keeps everything else exactly in place: the light's
  children (also under a light scaled unevenly, or attached to its
  vertices) and other objects sharing its mesh, which used to move.
- Saved Timing Presets are kept in the extension's own folder; those of
  1.x are still read (see INSTALL).
- A prototype saved outside any Prototypes folder gets the internal path
  mod:Prototypes/Vehicles/<name>.e4p (was .../Vehicles/LightingTool/...).
- Prototype Settings without an imported prototype start from the values
  export writes into a new vehicle prototype.

CHANGES IN 1.5
--------------
- Fixed: after installing 1.4 over 1.3 without restarting Blender,
  Recalculate failed with "remember_shape() got an unexpected keyword
  argument 'cut'": the new version ran with 1.3's polygon code, which
  Blender had kept loaded. Now every part of the add-on is loaded from
  the new files when a version is installed over another. (Restarting
  Blender after installing 1.4 also fixes it.)
- Corona box: Corona Size and Light Color change every selected light,
  as the timing does in the Flashing box. A lamp of a light bar takes
  its other parts and, with Mirror Lamps, its partner on the other half
  along. Light Color is also the colour of the radiation.
- Light Bar box: Colours... colours the whole bar again as Build Light
  Bar does (Halves, Alternate, One Colour, All Red). Each lamp gets the
  Light Color (and so the radiation's colour), the Polygon Color and a
  corona texture of that colour.
- Light Bar box: Corona Size (All Lamps) sets every lamp's corona at
  once, and the lamp clicked in the Timeline has its own Colour and
  Corona. Mirror Lamps (on by default) gives the same colour and corona
  to its partner on the other half (the first and the last lamp, the
  second and the one before the last ...); the box names the partner.
- The corona texture for a new colour: the lamp's own when it fits (or
  its name tells no colour), else one that the bar or the scene already
  uses for that colour, else the one Build Light Bar uses. Amber uses
  the yellow corona.

CHANGES IN 1.4
--------------
- Fixed: Recalculate > Keep Shape (and Recalculate on a light kept with
  Keep Shape) made the polygons more complex at every click, until
  Blender slowed down and the shape came out wrong. Each run cut the
  polygons again, which only added corners. Now a light is cut only where
  that brings its polygons closer to a curved model, into as few pieces
  as do it, and only once: running it again no longer adds polygons or
  corners.
  Making the light again from the faces (Recalculate > As Made / Behind
  the Light, Create EM4 Light) or Join Lights lets it be cut once more.
- A light that has already grown is repaired the next time Keep Shape
  runs: corners on straight edges are removed (the report says how
  many). A light grown to 128 corners went back to 12.
- Live Preview: Textured Polygon looks as in the game - the polygons 4/3
  bigger with the game's soft-edged polygon glow over them.
- Live Preview: in Dark Scene the radiation shows its lightmap on the
  ground, as in the game, instead of a plain area.
- Live Preview: coronas without a texture (not found, or Game Textures
  off) are a smooth soft glow. Coronas that share a texture are drawn
  together, and polygons and radiation are kept between redraws, so the
  preview is as fast as in 1.3 with all of this. "Game Corona Textures"
  is now "Game Textures" (see Preview like the game).

CHANGES IN 1.3
--------------
- Live Preview is much lighter: on a fire engine with 39 lights (8 of them
  selected) a redraw takes about 4 ms instead of 24 ms, with two 3D views
  7 ms instead of 51 ms, in Quad View 15 ms instead of 101 ms. The flash
  timeline is worked out once every two seconds instead of at every redraw,
  corona textures are no longer looked up on the disk at every redraw (a
  new or removed texture file shows within 2 seconds, at once with Refresh
  Game Files), and each 3D view keeps its own corona occlusion check.
- The 3D views are only redrawn 30 times a second while something in the
  preview moves: a light that flashes, or the timeline playhead. With only
  steady lights the viewport rests instead of redrawing all the time.
- Short flashes always show: each redraw shows the brightest moment since
  the one before, so a flash shorter than the time between two redraws
  (about 33 ms) is no longer skipped now and then. The flash timeline does
  the same for each of its steps: a very short flash (under 8 ms) could be
  missing from it completely before.
- Smooth polygon and radiation outlines, the same width on every graphics
  card. They were jagged, and only 1 pixel wide on cards without wide-line
  support (Blender has deprecated that way of drawing lines).

CHANGES IN 1.2
--------------
- Fixed: Recalculate (and Keep Shape) pulled the corners of a light on a
  light bar into the parts inside the bar. Each corner was moved along one
  direction for the whole light, so a light wrapping round the bar's end
  slid past the rim onto the LEDs behind it. Now each corner moves along
  the way its own polygons face, a corner already on the surface stays,
  and faces met edge-on are passed. A corner with nothing behind it (past
  the model's edge) moves as its neighbours do.
- Fixed: Create EM4 Light, Recalculate, Join Lights and Build Light Bar
  made a lamp that wraps round a rounded corner into one flat polygon
  floating in front of it (too simple). Simple Shapes now uses an outline
  only where it stays on the faces it replaces, so such a lamp keeps one
  polygon per side, on the model.
- A light already damaged by the old Recalculate: undo back to before it,
  or Recalculate > Faces: Behind the Light, or make it again from the
  faces (Create EM4 Light).
- Problems in the panels are shown in red: textures not found, no
  polygon exported, faces skipped, folders missing, the Light Manager's
  problem list, Check Lights, the Parts dialogs.

CHANGES IN 1.1
--------------
- By losiii, who maintains and supports it: bug reports and questions go to
  losiii (see SUPPORT AND BUG REPORTS).
- The add-on folder is now em4prototypetool (was em4blenderlights): disable
  and remove the old one first (see INSTALL); 1.1 will not start next to it.
  Saved Timing Presets of the old version are still read.
- The Emergency 4 folder is found by itself when none is set (Steam, GOG,
  Program Files); a folder you set always wins.
- Light panel: the checkbox in its header makes an object a light (Blender's
  usual place for it); Compact Panels is the button on the right of the
  header. A mesh that is no light yet shows a "Make Emergency 4 Light" button.
- Right-click menu: the light tools are one "Emergency 4 Light" submenu
  instead of up to 16 "EM4: ..." entries. In Edit Mode the right-click menu
  has Create EM4 Light From Faces and Build Light Bar From Faces.
- Buttons that open a dialog or file browser end in "..." (Import Lights...,
  Export Lights..., Show Parts..., Add Part..., Batch Rename..., Clean
  Duplicates..., Join Lights & Recalculate...).
- Fixed: after opening another .blend, new and copied lights could stop
  getting their Order number and renames were no longer followed.
- Fixed: the light polygon preview could show the polygons of a light from
  the file open before, or from before an Undo, when the names were the same.
- Fixed: Edit Radiation Plane put the plane's origin off its middle for 3 and
  5 - 8 corners, so rotating and scaling it went around the wrong point.
- Fixed: Create EM4 Light and Build Light Bar put new lights into an EXI
  collection that was not in the scene (so they vanished) and failed when
  EXI was excluded in the view layer; EXI is now linked into the scene and
  you get a warning when the view layer hides it.
- Import Model and Prototype Parts no longer load a model at a Model Scale
  the v3o importer cannot use (v3o importer 1.0 only takes 500 - 10000 and
  would change the value silently, so model and lights would not match):
  you get a warning instead. EM4 v3o importer/exporter 1.1 takes 100 -
  100000, the same as Model Scale.

CHANGES IN 1.0
--------------
- The add-on is renamed from EM4 Blender Lights to EM4 Prototype Tool, as it
  now makes and edits whole prototypes, not only their lights. The version
  starts again at 1.0 (it follows 3.3). Blender treats it as the same
  add-on, so installing it replaces 3.x; the sidebar tab is still
  "EM4 Light" and every .blend keeps its settings.

EARLIER VERSIONS (EM4 BLENDER LIGHTS 3.3 DOWN TO 1.1)
=====================================================

CHANGES IN 3.3
--------------
- New Prototype:
  - Model is filled in by itself: the scene's model (the .v3o it was
    imported from or exported to, inside a Models folder) - the dialog says
    where it comes from; else the template's.
  - Every new prototype gets physics the game can use. Fit to Model / One
    Box fit the boxes to the model; when no model can be measured, a default
    box of a median stock vehicle (202 x 86 x 84) with a warning. Sizes of at
    least 1, a RouterCollision for every box.
  - Children, wheels and doors move with the physics fit, so they stay on
    the new body.
  - Checked before anything is written, the way the editor and the game read
    it: every field in stock order and type, a model (or children), physics
    for a vehicle, paths inside the editor's folders, the editor's checklist
    (EditingNotes). A problem stops it with "Not written - ..." and nothing
    is written.
  - Verified write: a temporary file is written, read back and compared, put
    in place and read back again; if anything differs the old file is put
    back (a new file is removed).
  - From Scratch: Kind By Folder / Vehicle / Object. A person is refused
    (it needs a template's skeleton physics).
- Prototype Parts: cylinders, capsules and spheres are drawn in their shape
  and their size and turn are written back. Copy Part (mirrored to the other
  side or in the same place, with a new ID), Add Part at the 3D cursor,
  Remove Part, Set File with a file picker.
- Auto Light Rig finds red / amber emergency lamps on red-painted vehicles
  when their shade stands apart from the paint.
- Recalculate Polygons works on every selected light at once.
- Join Lights: the selected lights joined into the active one, the polygons
  made again from the model and polygons there twice removed, in one go.
- Clean Duplicates (Light Checks): removes lights that are exact copies and
  polygons a light has twice. Check Prototype lists them too, with fixes
  (removing doubled polygons is part of Fix All Safe), and also Prototype
  Parts changes not written yet and the New Prototype checks of the kept
  prototype.
- Last Export box (Game & Mod): what the last export wrote, its warnings and
  the game checks of the file.
- Bug fixes (every operator, panel and setting run in 6 scene states):
  - unit.xml keeps its encoding (UTF-16, UTF-8, or ANSI files with German
    letters, which were written back broken); a self-closing <missions />
    no longer swallows the next block; the values are read back after
    writing and kept for another try if the file does not have them.
  - Export / Import / Copy Settings From with no file chosen: a clear
    message (Export tried to write a stray .tmp file).
  - Timing presets: a damaged preset file no longer breaks the menu,
    Blender's config folder is only made when a preset is saved, and a write
    error is reported.
  - Restore Backup reports a write error instead of a Python error.
  - Values past float32 are clamped instead of failing the export; damaged
    numbers in a prototype are read as their defaults.
  - 16 bit greyscale TGA coronas show right.
  - No error giving radiation to a light the scene's light list skips.

CHANGES IN 3.2
--------------
- Auto Light Rig: finds the lamps of a model from its texture colours and
  where they sit, and makes all its lights - head, brake, blinkers,
  emergency with a flash pattern, markers - with radiation and mirror pairs.
- Prototype Parts: physics boxes, children, doors, wheels as objects to move,
  turn and size in the viewport, doors that swing open, Apply Parts writes
  them back into the prototype.
- Import / export round trip: imported polygons are written back whole (the
  game draws bent and many-pointed polygons fine), lights that use more
  points / polygons than the limits keep them, and the offset of lights
  without a corona is kept (it was written as 0, 0, 0). Before, stock lights
  were split up and sometimes gave an extra light that moved the order.
- New Prototype: a whole prototype from a template (mod or game prototype,
  or the imported one) - every setting, command, child, wheel, door and the
  physics copied, the lights from this scene; the physics boxes fitted to the
  model as the game's own vehicles have them. Or one from scratch with a
  fitted box. Replaces the editor's prototype tool.
- Keep Shape: a light that was scaled or edited keeps its new shape on
  Recalculate (laid onto the model) instead of going back to the faces it was
  made from. Recalculate > Keep Shape does it on any light.
- Timing presets: save a light bar's timing under a name, put it on any bar
  or lights selected together, in any .blend (stretched to the lamp count,
  pairs kept). Six come with the add-on (Wig-Wag Doubles, Quad Alternating,
  Cross, LAFD Drift, Slow Sweep, Steady Burn + Flash Ends).
- Light Manager: show groups (selected, bar, loose, pairs, flashing, steady,
  no Made From, hidden), Light Bar and Position sorts, bar / pair tags,
  timeline rows, stats line, Select Same, Isolate / Show All, Batch Rename,
  Check Prototype.
- Check Prototype: fix buttons on each problem it can fix and Fix All Safe
  (corona size, corona off where two are drawn at one spot, hidden lights,
  double radiation, broken pairs, find Made From); new checks for hidden
  lights and doubled coronas.
- Light panel parts fold away (Blender remembers each), Compact Panels
  (button next to Enable Light, or the preferences) hides the settings used
  less often.
- 'Warn Above Lights' now 1024 by default: the game has no fixed limit that
  low.
- Recalculate Polygons finds the model faces behind the light: along each
  face's normal onto the light's outline, sorted into depth layers, the
  nearest layer of a similar shape and size. Works for lights that sit a
  little in front of the model and finds the model by itself when 'Made
  From' is empty. Before, faces next to the light within 3 units counted.
- Corona always in the middle of all the light's faces (by area) - Create EM4
  Light used the middle of the bounding box. New Corona Inside Model + Depth
  (light setting) puts it a little behind the polygons.
- Simple Shapes: lamps use fewer game polygons (one outline per lamp or per
  facing side where it covers the faces).
- Build Light Bar: Traffic Advisor (12 patterns), Turn Signals (left / right
  by side), Brake / Tail Lights; Close Segments (merge close segments into one
  lamp or keep one corona each - 12 brake light LEDs make 2 lamps, not 12);
  Random Pairs and LAFD Random timing (pairs at different speeds).
- Light Bar box: pattern menus, Mirror Sides (opposite timing for the
  partner lamp), copy one half to the other, Adjust All Together, a timeline
  of every lamp and the selected lamp's timing. Also for any lights selected
  together (not only built bars); Random Pairs / LAFD Random from 2 lamps.
- Body Lighting box always shown, works on one light too.
- Recalculate Polygons searches the whole scene with modifiers applied, so it
  finds the faces on the mirrored side of a Mirror modifier; lights mirrored
  with a negative scale (Ctrl+M) or facing into the model now work and get
  polygons facing out. Clone and Mirror's Use the Model's Faces also works on
  models with a Mirror modifier.
- Changing a light's Flash Frequency or Intensity Limit changes all its other
  flashes too (same ratio / same proportion of length), like Flash Offset.

CHANGES IN 3.1
--------------
- Left / right timing fixed: a new Flash Offset moves the whole Multi-Flash
  (Edit Each Flash), so sides at 0.0 / 1.0 alternate on every flash - before,
  the extra flashes stayed where they were and both sides flashed together
  on flashes 2 and 3. Also for Clone and Mirror's Flash Offset (now within one
  cycle: 1.0 + 1.0 = 0.0), Duplicate's offset step and mirror pairs.
- Timing edits in the Flashing box and the Light Manager change every
  selected light; Add Flash / Remove Flash too. Flash Frequency takes the
  extra flashes along.
- Mirror pairs also sync when only one of the extra flashes changed.
- Build Light Bar: one lamp per segment of the bar (or equal slices), several
  bars at once, Side Pattern for 4, 6, 8 ... lamps (Bar Halves, Crossover,
  Staggered Sweep, Inside / Outside), All Red colours, Steady Red Lamp, LAFD
  triple as the default pattern, the EXI collection is linked to the scene if
  it was not.
- Body Lighting: DOT markers, headlights, brake lights and emergency patterns
  with Auto left / right or front / back grouping for lamps around the body.

CHANGES IN 3.0
--------------
- Corona textures by colour: colour in front of each name, sorted by
  colour, and a palette with pictures in one column per colour.
- Dark Scene: night view with a faint model, radiation glow, Darkness;
  also in the 3D view header.
- Light Manager: sort by Order Added / Colour / Name / Type / Timing,
  colour filter, Use as Export Order. Export uses the Order numbers, so
  renaming lights no longer changes the export (rotators and radiation
  links follow renames).
- Check Prototype: one list of everything the game would trip over.
- Children, Doors & Wheels: list, missing-file check, viewport markers,
  3D cursor to child.
- Backups: dated copies of every prototype / unit.xml written, Restore and
  Keep Backups.
- Fix: "mod:/Emitter/..." explosion paths were reported missing (the
  files are in the Emitters folder).
- Credits of the original add-on, GPL notice in every file and License.txt.

CHANGES IN 2.11.1
-----------------
- Seats, Speed & Crew from the unit file (Units/.../unit.xml): crew seats,
  transport places, speed, price, default crew and equipment, edited and
  written back with a backup.

CHANGES IN 2.11
---------------
- Prototype Settings: edit the vehicle's or person's settings (vehicle type,
  terrain, abilities, carried equipment, models, material, wreck, shadows,
  person squad / role ...) with the game's own names, suggestions while
  typing, path checks, revert and Copy From another prototype. Export writes
  only the changed settings.

CHANGES IN 2.10
---------------
- Commands sorted into groups (Vehicle / Person, Helicopter / Air, Fire,
  EMS, Police, Rescue / Tech, General, Mission Only) with group submenus in
  the Add menu, the group next to each command, and Sort by Group. Dummy
  flags are left out.
- Clone and Mirror: the radiation area is now an exact mirror image (Turn
  Radiation Too to turn it with the fit). Mirror Radiation to Other Side
  fixes earlier copies. Linked pairs keep the exact mirror.
- New pattern: LAFD / California LED Triple (2 quick flashes, 1 long).
- Flashing box: shorter, clearer timing lines ('On 51 ms of every 0.80 s'),
  Flash Length and Limit greyed out when Cap Intensity is off, Preset
  Pattern on its own rows.

CHANGES IN 2.9
--------------
- Vehicle commands: add, remove and reorder the prototype's commands from
  the game's and the mod's commands, with Refresh for new mod scripts.
- Preset Pattern tick box and list for each light (also in Edit Mode).
- Flash patterns re-timed from real warning lights (UN R65, NFPA, SAE,
  Whelen and Federal Signal patterns, FAA); new: Alternating Single, Double
  Flash 150, Comet Flash, Rapid Fire, EU Single / Double Flash. Re-run Flash
  Pattern on lights set up before to get the new timing.
- The Flashing box warns about flashes too short to show at low frame
  rates.

CHANGES IN 2.8
--------------
- Flash model read from em4.exe: lights fade in and out with the flash
  (brightness = the flash wave above the Intensity Limit), and flashes are
  longer than earlier versions showed (0.98 = 9 % of a cycle, not 6 %; 0.71 =
  36 %). Cap Intensity off now pulses smoothly and ignores the limit, as in
  the game. Nothing changes in exported files - the game always worked like
  this, only the preview and the timing helpers were off.
- Flash Length (percent of the cycle) next to the Intensity Limit and per
  flash; a line in the Flashing box tells the on-time and fade.
- Flash patterns and the rotator turn Cap Intensity on. FAA Pulse uses limit
  0.5 (on half the cycle).
- Timeline shows the brightness curve. Preview: Hide Blocked Coronas, Map
  Light Level, Polygon Darken keeps polygons at full colour.

CHANGES IN 2.7.1
----------------
- Fit to Model for Clone and Mirror and Duplicate Light: copies turn to the
  model part they land on (e.g. tail fins turned the other way), with the
  polygons made from the model's own faces there.
- Paste Positions: Turn With Light.

CHANGES IN 2.7
--------------
- Flash timing now matches the game: one cycle = Flash Offset 2.0 (before,
  1.0 was taken as a whole cycle, so Wig-Wag, Chase, Multi-Flash gaps and
  the rotator were only half as far apart in the game). Re-run Flash Pattern
  / the Halogen Rotator on lights set up with 2.5 / 2.6.
- Edit Each Flash: every flash of a Multi-Flash with its own Frequency,
  Offset and Limit.
- LED Triple (2 short + 1 long) and FAA aircraft flash patterns.
- Clone and Mirror makes independent lights; Link Pair is opt-in.

CHANGES IN 2.6
--------------
- Auto Radiation reads the lens of the whole lamp (also closed / two-sided
  lenses), sizes from height and corona size, and has presets (LED / halogen
  headlight, spotlight, LED emergency, rotating beacon, brake, turn signal,
  scene light, aircraft marker).
- Centre Corona.
- Halogen Rotator: a rotating beacon faked with timed beams.

CHANGES IN 2.5
--------------
- Multi-Flash (double / triple / quad flash per cycle), exported as timed
  copies.
- Flash Pattern presets and the flash timeline in the 3D view.
- Auto Radiation from the light's direction (cone or circle, 3 - 8 corners).
- Linked mirror pairs from Clone and Mirror (with a pair flash offset).
- Light Manager list with filters and problem check.
- Build Light Bar: a row of lamps from a light bar mesh in one step.

CHANGES IN 2.4
--------------
- + / - corners change the radiation plane itself and work in its Edit Mode
  (selected edge / corner); new corners are pushed out so the shape grows.
- Clone and Mirror: left / right, front / back, diagonal, through the model
  centre or the 3D cursor.

CHANGES IN 2.3
--------------
- Copy / Paste Flashing and Copy / Paste Corona (with a Flash Offset Step).
- Recalculate Polygons from the model a light was made from (Create EM4 Light
  remembers it), or from the model faces under the light.
- Radiation areas with 3 - 8 corners (add / remove corners, never fewer than
  3), exported as several 4-corner game areas. New Radiation Area.
- Select Lamp Parts, Check Lights, Fix Double Radiation.

CHANGES IN 2.2
--------------
- Paste Positions: one radiation per lamp - pasting onto a lit light and its
  polygon-only parts no longer makes the lamp radiate twice.
- Paste Positions: mirror left / right and front / back, automatic when the
  light is on the other side of the model; flip up / down.
- One radiation plane per light: Shift+D / Ctrl+V copies of a light no longer
  share (and move) the original's plane; renaming a light keeps its plane;
  unused plane copies are cleaned up.
- All light values limited to the game's range (see GAME LIMITS).

CHANGES IN 2.1
--------------
- Copy / Paste Settings: copy a light's settings and paste them onto new
  lights (also objects that are not lights yet). The polygons, Show Polygon
  and Polygon Offset of the light pasted onto are kept.
- Copy / Paste Positions: copy the radiation positions and paste them onto
  other lights, relative to each light's corona or at the exact spot.

CHANGES IN 2.0
--------------
- Import keeps the whole prototype; export writes the lights back into it and
  keeps every setting, command, child, physics and animation (verified before
  writing). The export opens on the imported file.
- New Light Prototype no longer overwrites a full vehicle prototype.
- A prototype moved or renamed outside the editor gets its path fixed.
- The Game & Mod panel shows the kept prototype.

EM4 BLENDER LIGHTS 1.1
----------------------
- Lights were exported at the wrong scale (4500 instead of the model's 6000)
  and the corona offset ignored parenting. Fixed; scale and axes are set once
  per scene and match the v3o import.
- Duplicate Light: copies lights with their polygons, in rows, with chase
  timing, as a group or to the 3D cursor.
- Lights with more than 8 polygons are split into a lit light plus
  polygon-only lights (grouped by area).
- Edit Radiation Plane: move the radiation area as an object.
- Clone and Mirror keeps the parent and no longer renames "Bright" or
  "Blue_Light"; Duplicate moves the radiation area with the copy; corona
  copies stay parented to the vehicle.
- Light polygons are broken down into flat, convex pieces on curved and
  complex surfaces; round lights stay closed (no gaps between faces).
- Limits for points per polygon, polygons per light (extra lights are added
  automatically), smallest polygon and number of lights.
- Polygon Offset in game units replaces the old Normal Offset.
- Degenerate faces and invalid numbers are never written.
- Corona preview draws the game texture correctly (the shape is in the
  alpha channel); no rings or dark halo, no images added to the .blend.
- Texture lists are read from the game and mod folders (custom coronas).
- Mod folder box; export into an existing prototype with backup.
- Import of lights from any prototype.
- Clone and Mirror keeps a positive scale and mirrors the radiation plane.
- Load (radiation plane) uses world positions.
- Burn status and per-polygon colours are kept on import/export.
- New .e4p reader/writer, verified to read and write all 37,238 binary
  prototypes of the game and 17 mods byte-identical.
