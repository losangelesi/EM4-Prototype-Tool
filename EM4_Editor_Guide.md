# How Emergency 4 Prototypes Work: a guide for modders

*For moderate to advanced EM4 modders and for anyone working on the EM4 Prototype Tool add-on (formerly EM4 Blender Lights) by losiii. Last updated with EM4 Prototype Tool 2.1. Corrections and questions go to losiii.*

Emergency 4 is barely documented, so everything here comes from three sources:

- **em4.exe, disassembled.** This shows the code that reads and writes prototypes, the editor's dialogs and the flashing maths.
- **The game's own files.** That means 4,294 stock prototypes, 127,203 lights from the game and installed mods, and 242 stock vehicles with physics.
- **Round trips.** The add-on reads and rewrites all 37,238 binary prototypes of the game and 17 mods byte for byte.

Anything we haven't confirmed is marked **(unconfirmed)**.

---

## 1. The big picture

A unit in EM4 (vehicle, person, object, house) is a **prototype**, a `.e4p` file. The prototype doesn't contain the 3D model. It points at it and describes everything around it:

| Part | What it holds | Where it points |
|---|---|---|
| Settings | name, vehicle type, shadows, collision, terrain... | `ModelName` → a `.v3o` model |
| `lights` | every light: corona, flashing, polygons, radiation | texture names (`.tga`) |
| `PhysicsObject` | collision boxes and mass | none (or a shared physics `.e4p`) |
| `Children`, `Wheels`, `Doors`, `Superstructures` | parts that move or come off | other `.e4p` files (e.g. `itw_door01.e4p`) |
| `commands` | the buttons the unit gets | built-in commands or script commands |
| `animations`, `defanim` | model animations | |
| `Explosion` | what happens when it blows up | emitter, wreck prototype |

Some things live **outside** the prototype:
- **`Units/.../unit.xml`** holds a squad unit's seats, patient places, speed, price, default crew and equipment. The prototype's own `NumPassengers` and `NumTransports` are **not** used for squad vehicles.
- **`Scripts/Game/Command/*.script`** holds the script commands, named in the prototype as `object Name : CommandScript`.

**Paths.** Files refer to each other as `mod:Prototypes/Vehicles/x.e4p` or `mod:Models/Vehicles/x.v3o`. The game looks in the mod folder first, then in `Data`. A prototype stores **its own path inside itself**, and the game finds it by that path. Rename or move a file outside the editor and you must fix that path; the add-on does it for you.

---

## 2. The .e4p file format

A prototype is a small binary tree: nodes with named, typed attributes and child nodes. Everything is little-endian.

```
file   = string(path) uint32(root_count) node*
node   = uint32(1) string(name) uint32(child_count) node* uint32(attr_count) attr*
attr   = string(key) uint32(type) value
         type 1 = uint32 (ints, flags, colours)
         type 2 = float32
         type 4 = string
string = uint32(number of UTF-16 units) then UTF-16-LE text (no terminator)
```

- The root node is always `Prototype`.
- Children come **before** attributes inside a node.
- Order matters: the editor writes a fixed order, so keep it when you add nodes.
- A few game files are an XML/UTF-16 text variant. They start with a BOM or `<?xml`. The add-on reads only the binary variant.

**Colours** are one uint32, `0xFFRRGGBB`.

---

## 3. Anatomy of a prototype

### Child order (stock files, always this order)

```
Children, PhysicsObject, RouterCollisions, animations, defanim, commands, lights,
then optionally Resistance, Explosion, Wheels, Doors, Superstructures
(houses also have Ceiling, Walls, JumppadTarget, contvol)
```

Of the 4,294 stock prototypes, 2,848 have physics (`PhysicsObject` + `RouterCollisions`) and 1,415 have neither. Doors, wheels and small decorations usually have no physics.

### Prototype attributes

| Group | Attributes |
|---|---|
| Always present | `Name`, `isparticle`, `ModelName`, `HalfBurnedModelName`, `FullBurnedModelName`, `Placement`, `CastShadow`, `ReceiveShadow`, `Lit`, `Ambient`, `PureAmbient`, `Collision`, `ShadowCull`, `Flags`, `EditingNotes`, `TerrainClass`, `TerrainNameN/HB/FB`, `FakeShadow`, `Reflection`, `DirtSpot`, `AlphaReflection` |
| Sometimes | `Gender`, `Material`, `DirtSpotTexture` |
| Vehicles | `Sound`, `TaskType` (the `VT_` vehicle type scripts check), `Driver`, `ResistanceShot`, `NumPassengers`, `NumTransports`, `SmokeLevelDuration` |
| Persons | `Voice`, `Role`, `SquadType`, `AnimalRole` |

`Name` is the display name the editor shows, such as `"STW   Patrol Car"`, not the file name. `Flags` packs many on/off abilities (accessible, towable, coolable, ...). The add-on's Prototype Settings panel shows them under the names em4.exe's script enums use.

### Children, Wheels, Doors, Superstructures

Each part is a `Child` node with these attributes:

| Attribute | Meaning |
|---|---|
| `Type`, `ID`, `Name` | identity |
| `Filename` | the child's own prototype, e.g. `mod:Prototypes/Vehicles/Police/stw_door01.e4p` |
| `PosX/Y/Z` | position on the parent, in game units |
| `Rotation` | 9 floats as one string (a 3×3 matrix) |
| `Instantiate`, `BurnStatus` | the child box's ticks (see 6b) |

Each kind of part has one extra node:
- **Wheels** have `VehicleWheel` (`Steering`).
- **Doors** have `Door`: `AxisX/Y/Z`, `OpenAngle`, `Type`, `ActionType`, `OpenSound`, `CloseSound`, `GroupId`, `Entrance`.
- **Superstructures** have `VehicleSuperstructure`.

What the 4,294 stock prototypes show:
- `Type` goes by the group: Children 0, Wheels 2, Doors 3, Superstructures 4. `Instantiate` is mostly 0 and `BurnStatus` mostly 7 (see 6b).
- `ID`s are unique within a prototype (only hotel01 repeats one).
- A new door as the stock ones have it: `AxisX 0, AxisY 0, AxisZ 1, OpenAngle 90, Type 0, ActionType 2, OpenSound "", CloseSound "", GroupId 0, Entrance 0`.
- Every `Filename` is a `mod:Prototypes/...` path. A `FireChild` has no `Rotation` and no `Filename`.

The rest:
- `Explosion` holds `Emitter` and `Wreck`.
- `defanim` has `name` (`"none"` when there's no animation). Each `animation` has `name`, `mode` and `speed`.
- Each `command` has `name`, in the order the game shows the buttons.

---

## 4. Coordinates and scale

- **Game units.** Everything in a prototype (light points, physics, child positions) is in game units, in the **model's own space**: x forward, y to the vehicle's left, z up. The STW patrol car is about 207 long, 81 wide and 80 high.
- **The .v3o model** stores its vertices at 100× game units. Its `CBOX` line holds the same box in game units. For example, the ITW's `CBOX` x is −163.98 to 161.89, and its vertices run from −16397 to 16189.
- **Blender.** The v3o importer uses Inverse Scale 6000, so with the default Model Scale **1 Blender unit = 60 game units**. The add-on converts with `GameSpace`: `game = (blender.y, −blender.x, blender.z) × 60`, after the scene's axis settings.

---

## 5. Lights

### The light node

```
light
  points            exactly 4 "point" (x, y, z): the radiation area on the ground
  polydata          polygon = 1 if any polygons
    litpolygon*     its "point"s, litpolycolor, textured, texture
  id, radiate, corona, billboard, offset ("x, y, z" as text: the corona's place)
  flashfreq, flashoffs, coronasize, color, lightmap, coronatex,
  capintensity, ilimit, lighttype, lightvis, burnstatus, brightlight, darklight
```

| Field | Values |
|---|---|
| `lighttype` | 0 Standard, 1 Brake, 2 Blue, 3 Head, 4 Special, 5/6/7 Traffic Green/Yellow/Red, 8/9 Blinker Left/Right |
| `lightvis` | 0 always, 1 only at night, 2 random at night |
| `darklight` | "Polygon Darken": the polygons stay at full colour while lit |
| `brightlight` | "Bright Light": radiation and polygons follow the daylight instead of the night (see below). Leave it off on lights with polygons |

**Game limits** (seen in all 127,203 lights): corona size 0–256, flash frequency 0–20, flash offset 0–10, intensity limit 0–0.99, burn status 1–7, and positions within 10,000 units of the model origin. The **number of lights** has no fixed limit anywhere near 1,024. More lights only cost frame rate.

### How flashing works

All lights run on the game clock, so they never drift apart.

- **Steady.** `flashfreq` 0 (anything up to 0.001) means steady at full brightness.
- **The wave.** Otherwise the brightness follows a wave that goes 0 → 1 → 0 once per cycle. One **cycle = 2 / flashfreq seconds**, so 2.5 gives 0.8 s, the stock blinker.
- **`flashoffs` shifts the wave.** 2.0 is one whole cycle and 1.0 is half a cycle. Stock roof lights use 0 and 1.0 to alternate. **A smaller offset flashes later.**
- **`capintensity` = 1** (878 of 881 flashing stock lights): the light is **off while the wave is below `ilimit`**. While on, its brightness *is* the wave. So the limit sets the flash length:

  | ilimit | on-time per cycle |
  |---|---|
  | 0 | 100% (always on, pulsing) |
  | 0.5 | 50% |
  | 0.71 | 36% (stock blinker: 0.29 s of 0.8 s) |
  | 0.9 | 20% |
  | 0.99 | 6.4% (the shortest flash) |

- **`capintensity` = 0:** `ilimit` is ignored and the light pulses smoothly from dark to full.
- **Double, triple and quad flashes** don't exist as a setting. The game's own vehicles use **several lights at the same spot** with the same frequency and slightly different offsets. The add-on's Multi-Flash and Edit Each Flash write exactly that.

### Polygons and radiation

- **Polygons are drawn as a fan from their first point.** So each one must be convex; it need not be perfectly flat.
  - Stock polygons have 3 to 15 points (4 points: 2,502 of 2,760) and lights have up to 44 polygons. Many stock polygons are bent by up to 43° and still draw.
  - The add-on's defaults (8 points, 8 polygons per light) apply to new lights. Lights with more polygons are split into extra polygon-only lights with the same timing.
  - Imported polygons are written back whole, so an unchanged imported light exports as it was (checked on 73 stock vehicles, 809 lights).
- **Two light layouts.** Most files put `litpolygon` under `polydata`. 23 stock lights use the older layout, read by a second loader (em4.exe 0x4ba200): `litpolygon` sits directly under `light`, with its own `polygon` flag, a `polylightmap` key (always `rectangle2.tga`) and `litpolycolor` read as hex. The default polygon texture is `rectangle2.tga`.
- **Lights without a corona keep their `offset`.** The game stores it even when `corona` is 0, and the add-on now writes it back.
- **Radiation (the glow on the ground) is exactly 4 points.** Each 4-corner area shows the whole lightmap.
  - Other shapes are written as a fan of 4-corner areas: the first on the light, the rest on extra radiation-only lights.
  - That's like the game's own 3,661 lights with no corona, no polygons and offset `0, 0, 0`.
  - The lightmap goes onto two triangles (Positions 2 1 3 and 1 3 4) by fixed texture corners: Position 1 u 1 v 0, Position 2 u 0 v 0, Position 3 u 0 v 1, Position 4 u 1 v 1 (em4.exe 0x46dd69, no texture generation). On an area that is not a parallelogram the two triangles stretch it differently, so the lightmap is sheared and its middle lands half way between Positions 1 and 3, not in the area's middle. A fan shows it again in each piece.
  - The game's own lights have one near-parallelogram area each: in 85% of the 624 stock radiation areas the midpoints of the two diagonals are less than 10% of the diagonal apart (median 2.7%, 95% under 22%).
  - They lay it out for the lightmap so the light starts at the lamp: `headlight.tga` with the lamp at u ≈ 0.95 (the edge Position 1–4) and the beam running towards Positions 2–3, `semicircle.tga` with the lamp near its bright top edge, the round glows centred on the lamp (`circle_bold.tga` at u 0.53, v 0.5).

  | Lightmap | Look | Where the light starts (u, v) | Stock radiating lights |
  |---|---|---|---|
  | `semicircle.tga` | half glow from the top edge | 0.48, 0.03, running to v 1 | 269 (152 brake, 114 standard) |
  | `headlight.tga` | beam with streaks from the u 1 edge | 0.95, 0.48, running to u 0 | 170 (156 head) |
  | `circle_bold.tga` | big bright round glow | middle | 101 (all 63 blue) |
  | `circle.tga`, `lightmap0_nos3tc.tga` | soft round glow | middle | 32, 28 |
  | `circle_small.tga` | small round glow | middle | 14 |
  | `lightcinema_nos3tc.tga` | blue / teal stripes | – | 4 |
  | `lightmap5_rhc.tga` | bright hard-edged disc | middle | 2 |
  | `headlight2.tga` | beam with a darker middle | 0.94, 0.49, running to u 0 | 1 |
  | `rectangle.tga` | square glow | middle | 1 |
  | `rectangle2.tga`, `lightmap2_nos3tc.tga` | plain white | – | 1, 1 |
  | `spotlight.tga` | narrow beam from the top edge | 0.52, 0.05, running to v 1 | 0 |
  | `tunnel.tga` | bright half disc on the bottom edge | 0.5, 0.98, running to v 0 | 0 |
  | `rectangle3.tga` | black | – | 0 |
- **How the game draws polygons and radiation** (em4.exe 0x46e260 / 0x46d5a0 and `Data/shader.vsf`; the Live Preview copies it from 1.4 on):
  - `textured` 1: the polygon is drawn 4/3 bigger about the mean of its points, with the game's own soft-edged `Textures/litpolygon_glow.tga` over it. The polygon's own `texture` is loaded, but none of the polygon shaders uses it.
  - `darklight` 1: full colour, with a darkening shader whose texture (`litpolygon_glow3.tga`) is not in the game files.
  - Without `darklight` the colour is `litpolycolor` × the map's light level (its bright level with `brightlight`) × the light's intensity.
  - The two levels follow the time of day (em4.exe 0x4675c0, × the console value `e4_lightfactor`, 1.0). The normal level is 1.0 at night (21:00–5:00) and 0.2 at midday (9:00–14:00). The bright level is the other way round: 0.32 at night and 1.0 at midday. Radiation uses the same level as the polygons. Coronas use neither: they are white, with the light's intensity as alpha.
  - **`brightlight` breaks polygons.** After a light is built, each change of its intensity (every flash) recolours its polygons in 0x46bf30. For `brightlight` that gives `litpolycolor` × intensity / 255 / 255, which is black, instead of × intensity × level / 255². A black polygon leaves the lens as it is. So a flashing `brightlight` light never shows its polygons. A steady one shows them at a third at night until the map's level changes. `darklight` lights are not affected. No stock light uses `brightlight` (0 of 2,838); 510 mod lights do.
  - The polygon shaders blend `dst_color, one`: the model under the polygon is multiplied by 1 + the polygon colour, so at most twice as bright. On a dark lens a polygon shows little.
  - Radiation shows the whole lightmap over each 4-corner area. The image's top-left corner is at Position 2 and its top edge runs from Position 1 to Position 2 (the game's texture coordinates, checked against the stock lightmaps: in the 196 stock lights using `semicircle.tga` the light itself falls near its bright top edge, median v 0.17).
- **Coronas** are drawn without depth testing. Two lights with the same colour and timing at the same spot look twice as bright.

---

## 6. Physics

This was the hardest part to find. Here is what em4.exe reads, checked against 242 stock vehicles.

```
PhysicsObject   version "0.1", name, collMode, noMulti, freezed, static, refBody,
                x, y, z, modelTransX/Y/Z, Enabled, UseAlwayPhysicsGeometry
  RigidBody     name, collMode, x, y, z, R0..R8 (rotation), rollfrict
    Geom        class, mass, density, friction, bounce, bounceVel,
                x, y, z, Yaw, Pitch, Roll (or R0..R8), then the sizes
RouterCollisions
  Collision     body, geom, collision      (one per geom)
```

Persons have no inline physics. They use `PhysicsObject FileRef="mod:Prototypes/Persons/PersonPhysics.e4p"`, one shared file.

**Geom classes** come from the loader and the editor's own dialog:

| class | shape | sizes |
|---|---|---|
| 1 | Box | `width`, `height`, `length` |
| 2 | Sphere | `radius` |
| 3 | Cylinder | `length`, `radius` |
| 4 | Capsule | `length`, `radius` |

Each of `mass`, `density`, `friction`, `bounce` and `bounceVel` is read only if it's present. Rotation is read from `R0..R8` when present, otherwise from Roll/Pitch/Yaw.

- **Cylinders and capsules run along their own z axis** (the shape code at 0x911210 and 0x911000). A capsule's `length` leaves out its round ends: its full length is `length + 2 × radius`.
- **Yaw turns about x, Pitch about y, Roll about z** (0x5740c0).
- In the stock files all 5,269 geoms use Yaw/Pitch/Roll (none has R0..R8), `mass` and `friction` are always above 0, and only 8 box sizes are below 1. 166 PhysicsObjects use `FileRef`. Only persons have a turned `RigidBody` (their ragdolls).

### Where the boxes are

Stock data settles these rules:

1. **`modelTrans` is the middle of the model's bounding box** (`CBOX`). The editor puts the physics body there. Over 242 vehicles the median difference is 0.00 on all three axes.
2. **A box's middle in model space = modelTrans + RigidBody x y z + Geom x y z.**
3. **Box sizes are full sizes** (not half sizes): `width` is front to back (model x), `height` is side to side (y), `length` is up (z). The names don't match what you'd expect, so watch out.
4. **How tight they are.** Together, the boxes cover about 97% of the model's length and 94% of its width. Vertically they run from about 3% below the model's bottom to about 1% under its top.

**Worked example: the STW patrol car.** `modelTransZ` is 44.24. Its body box has `z` −18.96 and `length` 37.03, so it spans z ≈ 6.7 to 43.8. Its cabin box has `z` 15.11 and `length` 26.56, so it spans z ≈ 46 to 72.6. The model itself spans z 8.5 to 88.5.

**Other settings in stock vehicles:**
- `Enabled` is 0 and `UseAlwayPhysicsGeometry` is 1, with `freezed 1` and `collMode 4`.
- `friction` is usually 2 × `mass`.
- `bounce` is 0.2 and `bounceVel` is 0.1.
- `RouterCollisions` has one `Collision(body, geom, 1)` per box. This is the editor's "RouterCollision" tick box, used for path finding.

---

## 6b. Children, doors and wheels

```
Children / Doors / Wheels / Superstructures
  Child   Type, ID, Name, Filename (a prototype), PosX/Y/Z, Rotation, Instantiate, BurnStatus
    Door            AxisX/Y/Z, OpenAngle, Type, ActionType, OpenSound, CloseSound, GroupId, Entrance
    VehicleWheel    Steering (1 = front, steers)
```

- **`PosX/Y/Z`** is where the child's own origin sits, in the parent's model space.
- **`Rotation`** is 9 numbers written with 3 decimals (`"-1.000 0.000 0.000 ..."`): the rows of the matrix that turns the child's axes into the parent's. Column *i* is where the child's axis *i* points. The right-hand wheels are turned 180° (`-1 0 0 0 -1 0 0 0 1`), so one wheel model serves both sides.
- **Doors** turn about `Axis` (in the door's own axes; 313 of the 323 stock doors use 0 0 1, and 10 use 0 1 0) by `OpenAngle` degrees, and the sign gives the direction (the RTW's two rear doors use +90 and −90).
- **Checked:** with these rules, the RTW's door models land on the side and back of the body, and opening them swings the rear doors out behind the vehicle and the side door forward and out.
- **Mirroring** (left to right): right wheels are the left ones turned 180° about z (`-1 0 0 0 -1 0 0 0 1`); right doors are turned −90° about z where the left ones are +90°, and `OpenAngle` stays positive. In matrix terms the mirrored part has `S_y · R · F_a`: `S_y` flips the model's y, `F_a` flips the part's own axis that runs most along the model's x.

### The settings of each part (em4.exe)

- **Door `Type`:** 0 is Revolving (turns about `Axis` by `OpenAngle`). 1 is Sliding: the game plays the door model's own animation instead (VisAnimation_cl::Start at 0x4fb8ca). Stock: 298 Revolving, 25 Sliding.
- **Door `ActionType`** says what opens the door.
  - The vehicle editor's door box (0x5d356f) offers None 0, Equipment 1, Person 2 and Special 3 (the script enum DAT_NONE to DAT_SPECIAL).
  - The house editor's (0x57c025) offers Closed 0, Open 16, Locked 17 and Always Open 18, plus the Entrance Door tick (`Entrance`).
  - Both offer the axis as X, Y or Z only: X when AxisX is 1, Y when AxisY is 1, else Z.
- **Which doors open** (0x4fb5f0): for an action the game takes the *first* door of that `ActionType`. With `GroupId` 0 it opens that door alone; otherwise it opens every door of the same group. The RTW's two rear doors are Special in group 1, so both open; its side door is Person in group 0.
- **The game finds a door's object by its `ID`**, so every part needs its own.
- **`Steering`** 1: the wheel turns when the vehicle steers (331 of 713 stock wheels).
- **`BurnStatus`** is three ticks of the editor's child box (0x57e172): 1 intact, 2 half burnt, 4 burnt. A 0 reads as 7. Stock children: 3,576 use 7 and 100 use 1.
- **`Instantiate`** is that box's Instantiate tick: on for 530 of the 3,687 stock children (360 on open houses, 154 houses, 15 objects and 1 vehicle, freightcar20's castor01; never on particles).
  - On: when the parent is placed, the game makes the child a game object of its own (0x44ea30): it is built by the factory for its prototype's type (0x4d7750 → 0x4c7ee0), named by the child's `Name`, placed by the parent's matrix and its physics started.
  - Off: the child stays a part of the parent's model. It moves with it and is shown by `BurnStatus` and the parent's burn state (0x4fdb52, 0x43c090). So `BurnStatus` only matters for children that are not instantiated.
- **Superstructures are found by `Name`.** The vehicle code looks for `cannon`, `l1`–`l4`, `basket`, `arm`, `hook`, `boat` and a few more (the strings at 0x9dc5d8–0x9dc948).

### The editor's checklist and folders

- **`EditingNotes`** is the editor's checklist (stored at +0x138). Bit 16+i means "done", bit i means "not needed", for the columns Physics, Children, Lights, Fire, Traits and General (i = 0 to 5).
- The editor lists prototypes from five folders under `Prototypes` (0x592e7c): `Objects`, `Persons`, `Vehicles`, `Houses` and `OpenHouses`. A prototype stored anywhere else is not shown.
- The base save is at 0x4b5840 and the vehicle save at 0x4c4a00: they write the fields in the stock order the add-on uses.
- Checked against all 4,294 stock prototypes: the add-on's field check finds nothing to change on any of them (order and types right). Its game check stops only coveredparking1 (no model and no children). 13 animals and persons have a PhysicsObject without a geom (so they don't collide); that is a warning, not an error.

## 6c. The .v3o model, as the game reads it

The model reader is in `vision71.dll` (the Trinigy Vision engine, base 0x10000000), text parser at about 0x10095200–0x10096b00.

- **Header.** `[VNUM=x]` is compared as version × 1000 with 1.31, 1.33 and 1.43. `[NUM...]` lines are read only from 1.43 on. `[SPRITE]` is refused ("Sprites are not supported"). `[LEVEL_OF_DETAIL]`, `[MUSCLE_USE_NORMALS]`, `[SKELETAL]` and `[BLENDED]` set flags.
- **`D` (vertex):** x, y, z × 0.01; normals ÷ 256; u, v ÷ 1024; field 9 skipped; fields 10–12 passed on (the last is the bone / tool id).
- **`N`:** only the 4th number is used (a radius). **`BOX`** is recomputed; **`CBOX`** (6 floats) overrides it.
- **`SRF` (surface), fields after `SRF`:** 1 name; 4 a string (`0` / `[NULL]` = none); 5 the texture, or for types 1, 2 and 128 an **RGB555 colour number**; 6 = type + lighting × 256 (517 = textured, lighting 2); 7 transparency (0 opaque, 2 semi, 4 colour key); 8–9 second texture and its strength (≥ 1.31); 10 third texture (≥ 1.43); 11 an int (≥ 1.33); 12 sides; 14–16 RGB colour; 17 the number of extra textures (≥ 1.31), followed by their names.
- **Refused in models:** sky surfaces (type 80 / 81, "Sky in models is not allowed"), lightmapping (lighting 4), specularity outside 0–8, and a reflectivity byte.
- **ZModeler 3's Emergency filter** writes `SRF, %s, 0, 0, 0, %s, %li, %li, 0, 0, 0, 0, %li, 0,0,0,0,0,0` and `P, 3, ...` (triangles only). It also knows a binary `VBIN` format, but none of the 34,528 game and mod files uses it.

---

## 7. How the add-on uses all this

| Module | Job |
|---|---|
| `e4pfile.py` | read and write `.e4p` byte for byte (`Node`, `load`, `save`, `to_xml`) |
| `export_e4p.py` | build light nodes; `export()` modes KEEP / MERGE / NEW; the kept prototype stored in the .blend |
| `prototype.py` | **New Prototype**: template search, model bounds, physics fitting, building the prototype |
| `import_e4p.py` | lights from any prototype into editable Blender objects |
| `protoattrs.py`, `commands.py`, `unitfile.py` | prototype settings, the commands list, `unit.xml` |
| `gamedata.py` | game and mod folders, `GameSpace` (Blender ↔ game units), textures |
| `polygons.py`, `shapes.py` | flat convex polygons, Recalculate, Keep Shape |
| `features.py`, `presets.py` | light bars, patterns, timing presets, Light Manager |
| `workbench.py` | Check Prototype (with fixes), backups, child previews |
| `autorig.py` | **Auto Light Rig**: lens detection from texture colours, roles, building the lights |
| `parts.py` | **Prototype Parts**: physics geoms (box, sphere, cylinder, capsule) and children as objects, door swing (all doors or those of one action), steering, each part's game settings, Edit Parts, copy / mirror / add / remove, Apply Parts |
| `lighttools.py` | **Join Lights** and **Clean Duplicates** (exact copies, doubled polygons) |

**Safety rules the add-on follows:**
- **Keep Prototype** changes only the lights. It checks, byte for byte, that nothing else would change before it writes.
- Every write first saves `<file>.bak` once, plus dated copies.
- **New Prototype** never changes the template. It refuses to overwrite a full prototype that this scene didn't make.
- **New Prototype** checks the prototype as the editor and the game read it before writing (fields, model, physics, paths, checklist); a problem means nothing is written. Every write goes to a temporary file that is read back and compared, then put in place and read back again; on any difference the old file is put back.
- A new vehicle always gets physics: fitted to the model, or a default box of a median stock vehicle (202 × 86 × 84) when the model can't be measured.

---

## 8. Recipes

**A new vehicle without the game editor's prototype tool**
1. Import your `.v3o` and build the lights.
2. Game & Mod > **New Prototype...**
3. In the template field, type to search for a similar stock vehicle (e.g. `police stw`). Physics: **Fit to Model**.
4. Save into `<mod>/Prototypes/Vehicles/...`. **Model** is filled in from your scene's `.v3o` when it lies in a `Models` folder; otherwise set it to your `mod:Models/...v3o`.
5. You now have every setting, command, wheel and door of the template, physics fitted to your model, and your lights.
6. Move or replace the template's doors and wheels in the game editor if your model's differ.
7. From then on, export with **Keep Prototype**.

**Changing only the lights of an existing vehicle:** Import Lights from its `.e4p`, edit, then Export with **Keep Prototype**.

**Lights in a minute (Auto Light Rig)**
1. Import the `.v3o` with its textures.
2. Game & Mod > **Auto Light Rig...**. The dialog shows what it found (e.g. "2 head lights, 2 brake / tail, 4 blinkers, 4 blue").
3. Untick what you don't want and pick a Flash Pattern. On a red vehicle, red lamps are found when their shade stands apart from the paint; raise Paint Share under Detection only for lamps in exactly the paint's colour.
4. Check the result and fix what it missed. Every light is an ordinary light, made from its own model faces.

**Placing wheels, doors and physics without the game editor**
1. With a prototype kept (imported, or made with New Prototype), open Game & Mod > Prototype Parts > **Edit Parts**. Only the parts can be picked now.
2. Move the wheels and doors onto your model and scale the physics boxes. Drag **Doors Open** to check the doors swing the right way.
3. Select each door and set what opens it (Person, Equipment, Special) and its group. Pick it in **Doors For** to see which doors the game opens.
4. Press **Apply**, then export with Keep Prototype.

---

## 9. For the curious: where to look in em4.exe

Image base 0x400000. `.text` starts at RVA 0x1000; `.rdata` at VA 0x9d2000.

| Address | What |
|---|---|
| 0x913a95 | reads `modelTransX/Y/Z`, passes them to the setter 0x8f12a0 (stores at object +0xdc/+0xe0/+0xe4), then reads `RigidBody` |
| ~0x913e7f | Geom loader: the class switch, sizes, optional mass/friction... |
| 0x4adea8 | the save side: `PhysicsObject` (FileRef or inline), `Enabled`, `UseAlwayPhysicsGeometry`, and the RouterCollisions loop over bodies × geoms |
| 0x598700 – 0x598d20 | the editor's physics dialog ("Radius :", "Length :", "Width :", "Height :") |
| 0x59b2e6 / 0x59b327 | the editor's `BodyBox` / `GeomBox` |
| 0x4b5c00 / 0x4b6f00 | light load / save, `polydata` layout |
| 0x911210 / 0x911000 | cylinder / capsule shapes (both along local z) |
| 0x5740c0 | Yaw / Pitch / Roll to a matrix (about x / y / z) |
| 0x4b5840 / 0x4c4a00 | prototype save (base / vehicle fields) |
| 0x592e7c | the editor's prototype folders |
| 0x4ba200 / 0x4bb700 | light load / save, older layout (`litpolygon` under `light`, `polylightmap`) |
| 0x46e260 / 0x46d5a0 | light polygon / radiation drawing (`textured` grows the points ×4/3 in 0x469060) |
| 0x46dd69 | a radiation area on the ground: the 4 points, their fixed texture corners, triangles 2 1 3 and 1 3 4 |
| 0x44ea30 | an instantiated child made a game object of its own |
| 0x4fb5f0 / 0x4fb8ca | opening the doors for an action / a sliding door's animation |
| 0x5d356f / 0x57c025 / 0x57e172 | the editor's vehicle door, house door and child boxes |
| 0x9dc5d8 – 0x9dc948 | the superstructure names the vehicle code looks for |
| vision71.dll 0x10095200–0x10096b00 | the `.v3o` text parser (surface create at 0x100951b0) |

---

## 10. Still open

- How the game uses `Enabled` = 0 at run time (physics only after a crash?). **(unconfirmed)**
- What a few `Flags` bits and the `Resistance`, `Ceiling` and `Walls` nodes mean.
