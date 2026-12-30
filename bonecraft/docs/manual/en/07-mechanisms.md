# Mechanisms

[← Contents](index.md)

## Add Joint Constraints

In **Pose Mode**, select one or more bones. Open **BoneCraft → Rigging → Add Joint Constraints**. The name above the switch identifies the active bone. The count beside it indicates additional selected bones on that armature.

Choose **Preset Joints** for a ready-made joint or **Custom Joints** to build constraints. Switching sections leaves the rig alone. **Applied** identifies the current setup. **Modified** marks edits to the joint draft. Both sections share a collapsed **Transform Locks** panel at the bottom.

### Edit an applied joint

1. Select only the bone you want to change. If a handle is selected, use **Add Rig Handles → Select Driven Bones** first.
2. Check the **Applied** label. Open **Preset Joints** for a built-in preset or **Custom Joints** for custom limits. To discard pending edits and reload the last applied values, click **Restore Draft** in that section.
3. Change the range. **Modified** indicates an unapplied edit. Click **Apply Preset** or **Apply Constraints** to replace the BoneCraft limits on every selected bone. You can leave the old limits in place until you apply the change.

For example, to reduce a shoulder hinge’s maximum from 100° to 75°, change **Max** to 75° and click **Apply Preset**. To change just one custom rotation range, edit that axis under **Rotation Limits** and click **Apply Constraints**. Keep the other enabled axes checked.

### Preset Joints

1. Pick **Mechanical Parts** (Hinge, Swivel, Slider or Fixed) or **Human Anatomy** (Elbow, Knee, Wrist or Finger).
2. Adjust the settings below the preset. A hinge uses one range on the selected axis. Changing the axis moves the range to that axis. **Reverse** mirrors the range. A slider uses local travel and requires a disconnected bone. Fixed holds the rest transform. New Wrist presets have independent XYZ ranges. Existing single-axis wrists keep their previous settings.
3. Click **Apply Preset** to set locks and constraints together on selected bones. **Remove Preset** removes the setup and restores the prior locks. Save your own reusable entries under **My Presets**.
4. To edit a preset before applying, choose **Customize Preset**. It replaces the custom draft and opens Custom Joints. Suggested padlocks appear separately in **Pending Locks** when they differ from the bone. Accept them with **Apply Locks** or discard them with **Cancel**. You can apply the constraints independently.

### Custom Joints

1. Open **Rotation Limits**, **Location Limits** or **Scale Limits**. Rotation opens by default. Check the axes to constrain and set each minimum and maximum. Disabled values have no effect. Folded headings show the enabled draft axes.
2. For a local Z hinge, leave **Armature axes** off. Enable X and Y and set both ends of each range to 0°. Enable Z and enter −35° and +35°. An unchecked axis is free. An axis with equal endpoints is held at that value.
3. Click **Apply Constraints** to update the BoneCraft limits on the selected bones using the active draft. The button becomes available when at least one axis is enabled. Native padlocks and unrelated constraints stay intact. To remove a single limit, uncheck its axis and apply again. To clear the entire set, click **Remove Constraints**.
4. Pose the bone in the viewport to check its travel. Cancel an in-progress transform with **Esc**, or use **Undo** after confirming it. **Restore Draft** reloads the applied settings or defaults. Keep generated constraint names intact so BoneCraft can identify them.

**Armature axes** uses the armature’s rest axes and follows the parent. Conversion constraints can enforce a hinge on an angled child even when individual rotation channels appear unlocked. Use local axes for an angled root. Local **Affect Transform** also limits interactive edits. Location and scale use local axes. A connected bone must be disconnected for translation. Limits can move an existing pose outside the new range back inside it. IK solver settings are separate.

### Transform Locks

Expand this shared section below **My Presets** for optional controls over manual movement. Padlocks restrict manual edits. The limits above determine the permitted range.

- **Live Locks** starts on. Clicking a padlock or choosing **Quick Locks** updates the native Item tab immediately. Undo reverses the change. Locking an axis creates no constraint.
- Turn **Live Locks** off to stage changes. Use **Apply Locks** or **Cancel**. While a draft is pending the fold is labeled **Pending Locks**. Resolve it before applying a preset or switching lock behavior. A dash indicates mixed locks. The first click stages or sets a lock for all selected bones.
- **Quick Locks → Restore** recalls each bone’s locks from before the first manual change. Unlocking leaves constraints in place.

### Reuse a joint

**Save as Preset** in Custom Joints saves the active draft, including its pending locks, without changing the rig. Choose a name in **My Presets** to apply that saved configuration. Apply or cancel pending locks before recalling another preset. **Copy** and **Paste** transfer settings within the session.

**My Presets → Update** replaces a named entry. **Delete** removes the entry while leaving existing rigs intact. Library changes persist outside project undo. **Export** writes the entire library to JSON. **Import** merges another library, declining duplicate names or invalid entries. The library is stored in `bonecraft/joints.json` under the Bforartists user configuration folder.

## Add Rig Handles

In Pose Mode, select the bones you want to control. Open **BoneCraft → Rigging → Add Rig Handles** or **Pose → Add Rig Handles**.

| Button | Result |
| --- | --- |
| **Add FK Handle** | Adds a rotation handle to each selected bone and selects the new handles. Existing FK pairs are skipped. |
| **Add IK Handle** | Selects a movable target at the tip. Press **G** to move it. IK starts active without a switch. |
| **Add IK/FK Handles** | Adds missing FK controls, reuses existing BoneCraft FK handles and selects a switch. Start in FK. Click **IK** or slide the switch to IK, then move the target. |

For IK, select consecutive bones to control exactly that span. Selecting only the last bone includes its immediate parent. Check the two names and bone count displayed below the buttons. On the five-bone practice arm select **Bone.002** through **Bone.004** for the claw tip. The quick buttons respect supported joint limits, use rigid links and add a bend guide for freely rotating two-bone chains. Choose **IK/FK Rigging** for custom target placement, stretch or other advanced options.

Use **Remove IK Handle** for target-only IK. For the combined mode, **Remove IK/FK** leaves the FK handles in place. Use **Remove FK Controls** to remove those too. If you have animated the controls, use **Bake Rig** first.

The menu below the quick buttons offers three workflows.

- **Shape Existing Bones** changes the drawing on the selected bones. Use **Change Shape** or **Custom Shapes**. **Clear Shape** returns to the ordinary bone display. No extra bones, constraints or mesh links are created. Use Undo to restore a previous custom drawing.
- **Create Control Bones** is the default. Select unanimated joints and click **Add FK Handle** for separate handles. This keeps the original joint constraints in place.
- **Auto Control Rig** creates FK handles across the entire armature or only the selected bones. Use **IK/FK Rigging** separately if you need an IK target.

### Auto Control Rig

1. Turn off collection solo and select an editable armature in Pose Mode. Choose **Auto Control Rig**.
2. Choose **Entire Armature** or **Selected Bones**. All seven **Advanced Options** start enabled.
3. Click **Generate Control Rig**. The report counts created, updated and skipped bones. Pose the new controls or use **Solo FK Controls** to hide the original joints. **Controller Appearance** adjusts the active drawing. **Custom Shapes** lets you edit or share it.

| Advanced option | Effect |
| --- | --- |
| Detect Joint Constraints | Uses applied BoneCraft joints, local limits and native locks. Hinges get rings, swivels get circular arrows, sliders get straight arrows and free joints get globes. Turn off for rings throughout. |
| Skip Fixed Joints | Leaves out joints with no rotational or translational freedom. When included, fixed joints get boxes if detection is on. |
| Match Rotation Axes | Orients rings to rotation axes and arrows to travel axes. Keeps the bone roll and pivot. |
| Auto-Size to Mesh | Estimates a radius from rigidly attached mesh geometry or vertices with at least 25% weight on that bone. Uses bone length when geometry is unavailable. Fine-tune tight spaces with **Size** or **Offset**. |
| Color by Joint Type | Uses orange for hinges, blue for swivels, green for sliders, violet for free joints and gray for fixed joints. |
| Preserve Existing Controllers | Keeps existing handles unchanged on repeat runs. Turning it off restyles eligible BoneCraft handles in place, including their custom drawings. It keeps the links. |
| Organize Bone Collections | Puts new handles in **BoneCraft FK**. Turn off to use the original bones’ collections. |

The generator skips animated bones, recognized helpers, IK chains and bones already controlled by other rigs. For an assembly with unmarked helper bones, use **Selected Bones**. Detection and sizing are starting points. Check the result before animating.

### Create Control Bones

1. Choose **Add FK Handle**. Each selected bone gets a non-deforming control named `CTRL-…`. The new handles are selected. Existing pairs are skipped. Each handle follows the original joint’s parent, so rotating the shoulder carries the wrist and claw along.
2. Turn on **In Front** to see the armature through the mesh. **Solo FK Controls** solos the BoneCraft FK collection. Other soloed collections also stay visible. Turn solo off to see the original bones again.
3. Rotate a handle in the viewport. The original bone copies the handle’s local transform before evaluating its existing constraints. A handle can pass the joint limit while the part stops at the limit. The original mesh parenting and bone rest transforms stay in place.
4. Use **Select Driven Bones** to return to Add Joint Constraints. This exits FK solo. Choose **Select Controls** to pose again. The Pose tool shelf also offers **Switch FK Selection**. Native padlocks are copied at creation. Later lock edits apply only to the bone you edit.
5. **Change Shape** sets Ring, Box, Diamond, Globe, Swivel or Arrow for all selected pairs. Expand **Controller Appearance** for the active handle alone. Pick a mesh in **Shape**, adjust **Size**, move the drawing with **Offset**, or orient it with **Rotation**. These fields leave the joint pivot alone. Set line width and the normal, selected and active colors for readability.
6. **Remove FK Controls** transfers the current local pose back to the original bones, removes the selected links and deletes their handles. Animation, attached payloads, extra constraints or modified links can block removal. Use Undo for an immediate reversal.

Create handles before adding animation or IK. Use an armature with its own data. If you want an IK target and a viewport switch, continue to **IK/FK Rigging**.

### Custom Shapes

Open **Add Rig Handles → Custom Shapes** with an FK handle, a driven bone or a bone in **Shape Existing Bones** mode selected.

- **Edit Shape Copy** starts from the active handle. Try **Change Shape → Ring**, then **Edit Shape Copy**. Bforartists enters mesh Edit Mode with a private outline at the joint. Move vertices or extrude edges to draw a tab or arrow. Choose **Finish Shape** in the same panel or the Mesh menu to return to Pose Mode. Keep at least one edge. If you left Edit Mode, select the editable mesh and use **Object → Finish Shape**.
- **Use Mesh Shape** takes a mesh from the **Mesh** picker. To draw a new shape, create a mesh circle in Object Mode, edit the outline and name the object. Select the armature, return to Pose Mode and select one or more handles. Pick that mesh and click **Use Mesh Shape**. BoneCraft centers and scales a wire copy of its base geometry. The original stays in the scene. Hide it separately if needed. Apply modifiers to a duplicate first if you want their evaluated shape.
- **Copy Active Shape** shares a drawing. Select the destination handles first and the source handle last. The individual sizes, offsets, rotations, colors and pivots stay intact. **Edit Shape Copy** keeps subsequent edits independent.
- For a live reference to an object, use **Controller Appearance → Shape**. Use **Size**, **Offset** and **Rotation** to place the drawing. The object origin matters for a live reference.

### Shape Library

Select FK handles or choose **Shape Existing Bones** and select the originals. Open **Add Rig Handles → Shape Library** and click the name under a thumbnail. The library includes 18 basic, mechanical and anatomy shapes. Search by name or folder and use the star to filter favorites.

To reuse your own wire shape, assign a mesh under **Custom Shapes**, enter a folder and a unique name in **Shape Library**, then click **Save Active Shape**. The library stores mesh vertices and edges in your local BoneCraft configuration. Export a JSON copy to share custom shapes and favorites. Import merges entries and rejects conflicting names. Deleting a library entry leaves applied shapes in the scene.

**Controller Appearance** changes the selected drawings. Use **Set Size** for a uniform size or disable Uniform for XYZ. **Fit to Mesh** estimates the width from attached geometry and uses a default size without geometry. **Match Active** copies the active style. **Reset Appearance** recalls the initial display for new handles or the first saved appearance for older handles. The individual fields below affect only the named active handle.

### Bake Rig

1. Save a copy and set the scene frame range to cover the entire motion you want to keep. Select a BoneCraft handle or a driven bone in Pose Mode.
2. Open **Add Rig Handles → Bake Rig**. Selection includes the complete IK chain for each selected member. Choose **Entire Armature** for every managed FK and IK control.
3. Check Start and End. Keep **Keep Backup** on for a hidden copy of the rig with its original action. The backup shares the existing scene meshes and does not rebind them. Disable **Remove Controls** to leave the handles with their control links muted.
4. Confirm and scrub the result. BoneCraft keys location, rotation and scale on the original bones in a new action, checks the evaluated poses at each integer frame, and removes managed controls only after verification. Joint constraints stay in place. Motion outside this range and between sampled frames is not verified. Control removal affects the entire timeline.

Use one active action. NLA tracks, driven helpers, external dependencies or a pose mismatch can block the bake. If that happens, read the warning and keep the original rig.

<a id="ikfk-creator"></a>

## IK/FK Rigging

Open **BoneCraft → Rigging → IK/FK Rigging** in Pose Mode. The tabs follow your active bone. You can switch tabs manually until the active bone or rig changes. Select unused bones to build another rig. Overlapping chains are blocked. The Rig Builder tools for generated rigs remain separate.

### Create New

1. Choose one editable armature with its own data. Select two or more consecutive bones along a single parent path. Leave out branches, fixed joints, existing IK and animated bones. Turn off collection solo. You can select existing FK handles instead. For rings, use **Add Rig Handles** first. Otherwise the original bones serve as FK inputs.
2. To start with just the end bone, enable **From Active Bone**. **Number of Bones** includes the active bone. A count of four includes that bone and three parents. On the five-bone practice arm, starting at `Bone.004` with a count of three includes `Bone.002` through `Bone.004`. Check that the base stays out of the list.
3. Pick **Target Position**. **Tail** reaches the last tip. **Head** excludes the last bone and ends at the preceding tail, so you need at least three bones. A disconnected child can still be part of a parent path. In that case the preceding tail may differ from the child's head. **3D Cursor** and **Custom** place the initial target elsewhere. Custom coordinates use armature space.
4. Expand **Affected Bones** to check the exact list. **Highlight Affected Bones** toggles a gold line along the chain. The check mark means highlighting is on. Clicking empty space keeps the last valid chain visible. Choose another valid chain or change the count to update it. Click the toggle again to turn it off.
5. Check **Elbow Guide (Pole)**. The target sets where to reach. Moving a pole steers which way the chain bends. **Auto** adds a pole for two bones with no rotation locks. **Always** requests one even on a longer chain. Use **Off** for a fixed bend plane.
6. Keep **Respect Joint Limits** on to copy supported locks and local angular limits into the solver. Existing constraints on the originals remain active. Leave **Allow Stretching** off for rigid parts. **Advanced Settings** appears when a pole or stretching needs extra settings. Choose **Customize Handles** and **Customize Switch** as needed, then click **Create IK/FK Rig**. The setup starts in FK.

### Edit Existing

Select a rig member, or click **Edit Existing → Active IK/FK Rig** and choose a setup on this armature. The menu selects an available control. With multiple rigs, check the displayed bone range before posing or baking.

- **Rename Rig** saves a label in your project. Bone names and animation paths stay unchanged. Leave the label blank to display the bone range.
- **Select Rig** selects available controls, including FK handles or their original bones. **Highlight Rig** shares the toggle from Create New. It follows the chosen rig without changing the selection. The overlay is visible in Pose Mode on the active armature with viewport overlays enabled. Opening a file resets it.
- **Pose Controls** opens by default. **Find Controls** selects a specific handle without switching modes.
- **Edit IK Target** and **Edit Elbow Guide** let you change positions directly. With an IK/FK switch you can also customize the target and guide shapes, sizes and colors. The elbow section appears only if that rig has a pole.
- **Edit Switch Appearance** changes the switch style and viewport lettering. Turn on **Live Appearance** to apply pending changes and see further edits immediately. Leave it off for manual **Apply Appearance**. IK-only handles have no switch.
- **Edit Joint Behavior → Refresh Solver** updates the solver after you change joint locks or limits.
- **Bake Rig** here keys only the displayed rig, even if you selected other rigs too. Check the frame range and removal options. Use **Add Rig Handles → Bake Rig** for the general selection or entire armature. Baked keys can prevent creating a new setup on those bones. For repeated practice, save a clean copy first.
- **Remove Rig** explains what will remain before you remove the IK setup. At full IK, use **Keep Pose → FK** first if you want to retain the pose.

#### Pose the chain

| Goal | Action |
| --- | --- |
| Rotate joints | **FK · Rotate** recalls FK and selects the FK controls or bones. Pick one and press **R**. |
| Reach a stored target | **IK · Reach** recalls IK and selects the target. Press **G** to move it. |
| Start IK at the current FK tip | **Match Tip → IK** aligns the target and any pole, switches to IK and selects the target. A long chain may bend differently. Limits can prevent a full reach. |
| Keep an IK pose in FK | **Keep Pose → FK** copies the solved rotations to FK and switches back. |
| Select a control without switching | Expand **Find Controls**. Pick the switch, target, pole if present, or FK controls. |

The progress bar shows IK influence. Drag the viewport switch to blend. Matching is available at the endpoints. With **Snap at 50%**, half travel switches to full IK. Key the switch’s local X location and the control transforms as needed. Use **Bake Rig** to transfer animation to the originals.

#### Adjust or remove the setup

The solver blends local rotations from hidden copies before the original joint limits. After changing locks or limits, use **Edit Joint Behavior → Refresh Solver**. In FK, **Edit IK Target → Match Target to FK** aligns the target without changing modes. For a pole, open **Edit Elbow Guide**, click **Load Guide Settings** if shown, set its direction and distance and click **Recalculate Pole**. The angle buttons rotate the bend plane. **Reset Pole** sets the angle to zero.

Expand **Remove Rig** and click **Remove IK/FK** to remove this setup’s helpers, links and drivers. Removal returns to the stored FK pose. At full IK, use **Keep Pose → FK** first to retain the pose. Animation or other uses of helper bones can block removal. FK handles and joint constraints remain separate. To remove them, use **Add Rig Handles → Remove FK Controls** and **Add Joint Constraints** respectively.

### Viewport Switch

Open **Create New → Customize Switch** or **Edit Existing → Edit Switch Appearance**. On a switch made in an older version, click **Edit Switch Style** once to load its appearance.

1. Enable **Show Labels**. Type the exact words you want into **FK Label** and **IK Label**. Try `Manual` and `Reach`. Leave one field empty to hide just that end. The FK and IK buttons in the sidebar keep their original names.
2. Set **Label Size**. Leave **Font** empty for the built-in font or select a font already loaded in the file. Choose a font with the characters you need. The labels are wire outlines on the guide and stay out of renders.
3. Choose **Switch Shape** and **Size**. Choose **Custom Mesh** to pick a mesh with edges. BoneCraft fits a centered wire copy to the handle. The source object stays unchanged, including its visibility.
4. Use **Customize Handles** before creation or **Edit IK Target** and **Edit Elbow Guide** afterward. For FK bone shapes use **Add Rig Handles → Custom Shapes**. Use **Placement and Colors** to turn the guide vertical, adjust its length, offset or angle, and change colors.
5. Under **Edit Existing**, expand **Edit IK Target**, **Edit Elbow Guide** or **Edit Switch Appearance** to reveal **Live Appearance** below the style sections. It starts off. Click **Apply Appearance** to apply a batch of edits, or enable the toggle to apply the current draft and update the viewport as you edit. Turning it off keeps the last applied look and restores the manual button. Each rig saves its own choice in the project.
6. If you choose **Custom Mesh**, select a mesh with edges. An incomplete choice keeps the previous look while you finish selecting the mesh. Before creating a switch, use **Create IK/FK Rig** or **Add IK/FK Handles**. These use the creation settings independently.

**Snap at 50%** gives a hard switch. Otherwise, travel blends continuously. Renaming the endpoints changes only the viewport lettering. Switching to IK still makes the target control the chain.

## Orient Rig

In Pose Mode choose **Bone Management → Orient Rig → Analyze Axes** to show local axes and compare selected Z axes to the active bone. **Align to Active** adjusts roll using its Z direction. **Recalculate Roll** uses a reference axis. **Flip Direction** swaps heads and tails and disconnects affected joints on the preview. The default preview creates a separate rest skeleton beside the original. Check it before changing any unbound skeleton. Use the preview for animated, constrained or bound rigs.

## Chain Tools

Under **Advanced Rigging → Chain Tools**, select the original bones in Pose Mode.

- **Distribute Rotation** divides a total local angle evenly or biases it toward the root or tip. Use Live Driver on unanimated Euler bones to expose one angle on the armature. Select a driven handle to edit the value.
- **Generate Twist Bones** adds deform segments along local Y. They inherit the source swing and take progressively more twist. **Split Mesh Weights** is off by default. Enabling it moves weights from the original group to adjacent twist groups on meshes with a matching armature modifier. Save a copy before changing weights.
- **Stretch Chain** creates a switchable IK chain with stretch enabled. Switch to IK and move the target beyond normal reach. Max Reach is a multiple of the rest length. Stretch Weight controls solver flexibility. Preserve Volume adds local compensation. Leave stretch off for rigid links.

## Piston From Bones

Select the rod anchor first, then the cylinder anchor last. In **Mechanisms → Piston From Bones**, check both names and set overlap. The two new bones aim at the opposite anchor heads. Attach cylinder and rod meshes separately with **Mesh to Bone**. Keep **Stretch Rod** off for sliding rigid parts. To remove the pair, detach the meshes and select either generated bone, then click **Remove Piston**.

## What Mechanisms does

Mechanisms turns hard-surface parts into a working mechanical rig: hinges,
slides, telescopes, pistons, gears, followers and whole transformations played
by one slider. It builds ordinary Blender bones and constraints, so you can see
and change everything it makes, and the rig works in Blender without scripts.
Engines receive the `DEF-` bones. Export of baked mechanism motion to engines
comes later (see Limits of this version).

BoneCraft ships the tools, not a weapon. You bring the parts.

A complete worked example, with a screenshot for every step, is [Tutorial: Crescent Rose with Mechanisms](12-crescent-rose.md).

Words used in the panels and in this page:

| Word | Meaning |
|---|---|
| *Part* | A piece that moves as one solid block: an object, or a loose piece of one mesh. A part can ride on another part. |
| *Joint* | How a part may move: Hinge (turns), Slide (moves), Telescope (extends nested segments). |
| *Link* | What moves a part for you: Piston, Gear Link, Follow. |
| *Handle* | The bone you drag in the viewport. Each joint has one. Its value is also a slider in the panel. |
| *Sequence* | A transformation played by one slider, made of steps. |
| *Form* | A saved set of handle and Sequence values, such as "Stowed" or "Rifle". |

## Where it is

- **BoneCraft tab → Mechanisms** in the 3D Viewport. The BoneCraft tab is on
  the left Tool Shelf (press **T**) unless you moved it to the right sidebar
  (**N**) in Preferences. It sits between Skinning and Review. It shows when a mesh
  is active (to start a rig) or when an armature with mechanisms is active; otherwise
  it explains what to select.
- **Properties editor → Scene tab → Mechanisms**, right after Rig Builder. It is
  shown while Preferences → Tabs → Scene Properties → Show is on. With nothing
  usable selected it shows one line: "Select a mesh
  to start, or an armature with mechanisms." Switching the BoneCraft viewport tab
  off does not remove it. The Scene Properties switch hides the Scene copy only.
  The `mechanisms` tool switch (**Preferences → Add-ons → BoneCraft → Tools**)
  removes the tool from every location.
  Scene-tab sections start collapsed, so click **Mechanisms** to expand it.
- **Object menu → Mechanisms** gives shortcuts to add parts, joints and links,
  and to test motion.
- **Viewport toolbar → Build Mechanism** starts a guided joint or link from a
  click on a part, in Object Mode or Pose Mode. Add the parts first, then select
  the mechanism rig or one of its parts and choose the type in the tool header.

Inside Mechanisms there are four subsections: **1. Parts**, **2. Joints &
Links**, **3. Sequences** and **4. Controls**. They appear once the rig has
parts. Before that you see only **Add Parts from Selection**.

Every button is one undo step. If a build fails, everything it changed is put
back and the panel shows the reason.

## Parts

### Prepare an imported mesh

Open **BoneCraft → Mechanisms** with an unrigged mesh selected and click **Scan Loose Parts**.
The preview counts connected pieces and the resulting objects. It works in Object Mode and
single-object Mesh Edit Mode. The mesh must have no modifiers, shape keys, constraints or animation.

- **Select Part Geometry** highlights a row's geometry in Edit Mode. Select geometry from several
  islands and click **Group Selected Islands** to make one part with one origin.
  **Ungroup Part** returns those islands to individual rows.
- **Default Origin** uses each output's **Bounds Center** or the shared **3D Cursor**.
  **Part Origin** overrides that default for the selected row. Position the cursor to an exact point
  and click **Capture Cursor for Part**, or select geometry and use **Capture Selection Center**.
  You can edit the captured world position in the preview.
- **Separate Loose Parts** creates and selects the output objects in place and hides the original
  mesh from the active view layer and renders. One undo removes the new objects and restores the
  source. Switch to Object Mode for **Add Parts from Selection**. A grouped object is still one part
  when it is the only object added.

**Set Up Hinge** in **Joints & Links** lets you set the moving part, **Rides On**, pivot, axis
and travel together. Use the existing part pivot, the 3D cursor, or fit the center and axis to
a single circular mesh edge loop selected in Edit Mode. Reverse the axis if needed. The optional
sweep starts after creation, returns to the starting value and inserts no keys.

With the mechanism armature selected, **BoneCraft → Review → Check Mechanical Rig** lists
unassigned prepared objects, missing parent references, and unweighted loose vertices.
Select a flagged item to locate it in the viewport. Choose a joint to sweep or recall a saved form
from the same panel.

1. Select the part objects (or one mesh made of loose pieces) in Object Mode.
2. Click **Add Parts from Selection**.
   - Several objects: one part per object. Each object is parented to its part's
     bone and stays where it is.
   - One mesh with loose pieces: one part per piece. Each piece gets a vertex
     group for its bone and the mesh gets an Armature modifier.
   - The first time, BoneCraft makes the rig (an armature) for you.
3. Select a part in the list to edit it.

For each part:

- **Rides on:** choose the part this one moves with. A child part follows its
  parent part. "the rig" means it rides on the rig's root.
- **Size** sets the bone length, which sets the handle size.
- **Edit Pivot** puts a marker on the part. Drag it to where the part should
  turn or slide from, then click **Apply Pivot**. The part's bones move there
  and the object stays in place.
- **Apply Transforms** appears when an object part has unapplied rotation or
  scale. Click it. Unapplied transforms tilt the axes.
- The **X** button removes the part. It refuses while a joint, link or other
  part uses it, and names them.
- **Merge for VRChat** (two or more object parts) joins the object parts into
  one mesh with one vertex group per former object and an Armature modifier.
  Do this last. The joined parts become loose parts of that one mesh. It
  removes every vertex group named after a bone of this armature (other than
  the part's own `DEF-` bone), so merge only parts that are rigged to the
  mechanism rig alone.

You can rename a part's object: parts are tagged on their objects, so the part
finds its object again. A copy of the object (Shift+D) does not take over the
part. If a part's object is deleted, the part shows "Part '<name>' is missing"
with **Reassign** and **Delete**. Other mechanisms keep working.

- **Reassign** uses the mesh you have selected. It refuses a non-mesh, and it
  refuses an object that another object part already uses. Loose parts of one
  mesh may share that mesh.
- **Delete** removes the part (see Editing below for when it is refused).

## Joints and links, one example each

Add a joint with **Add Joint**, a link with **Add Link**. Each choice starts a
guided build. They work from the viewport tab and from the Properties editor's Scene
tab; from the Scene tab the guide uses the largest 3D Viewport on the screen.
Alternatively, activate Build Mechanism in the viewport toolbar, choose the joint
or link type in the tool header, and click its first part. That click starts the
same guide and supplies its first pick. Continue with the picks and axis choices
requested in the viewport; the Add Joint and Add Link menus remain available.

Short rules for every guided build:

- Click parts in the viewport. Clicked parts get an outline and a number.
- Where a step needs an axis, press **X**, **Y** or **Z**, or **A** to align to
  the selection. **Align to Selection** is for angled hinges. It needs the part's mesh
  to still be in Edit Mode with one edge or face selected when you press **A**,
  and the guide ignores **Tab**. So enter Edit Mode on the part's mesh and
  select one edge or face first. Stay in Edit Mode, start **Add Joint →
  Hinge**, click the part, press **A**. If nothing usable is selected the guide
  tells you and you can press another key.
- The last step previews the mechanism moving in a loop. **Enter** keeps it.
  **Esc** removes it.
- The header and status bar show a full sentence for each step. With Show
  Helpers off they show a short label.

Each row of the Joints & Links list has four icon buttons: **Test** (play
triangle), **Edit** (pencil, shows the settings), **Detach** (broken chain) and
**Delete** (X).

After the build, the selected item in the list shows only the settings its
type uses.

### Hinge

Blade Hinge, 0°…90°:

1. Add Parts from Selection with a Blade part.
2. **Add Joint → Hinge**. Click the Blade. Press **X**. Press **Enter**.
3. You get a half-circle handle, `CTRL-Blade`, and a *Blade Hinge* in the
   list. Set **Min** 0 and **Max** 90 (° for a Hinge).
4. Try it: drag the half-circle handle. It stops at 90°. **Set Min** and
   **Set Max** copy the handle's current pose into the limits.

A limit that is under a full turn must stay within −180°…180°. Limits such as
170°…190° are refused with a message. A range of a full turn or more (for
example −180°…180°) spins freely with no limit.

### Slide

Barrel Slide, 0…0.3:

1. **Add Joint → Slide**. Click the Barrel part. Press **Y**. Press **Enter**.
2. You get an arrow handle. Set **Min** 0 and **Max** 0.3 (scene units).
3. Try it: drag the arrow. The barrel slides and stops at 0.3.

### Telescope

Mast with three segments:

1. Make the base and three segment parts.
2. **Add Joint → Telescope**. Click the base. Click each segment from the base
   outwards. Press **Enter**. Press the axis key. Press **Enter** to keep it.
3. You get one arrow handle on the base. **Length** is the total travel;
   **Shares (empty = even)** splits it between the segments. To try custom
   shares, set **Length** to 1 first, then type `0.5, 0.25, 0.25`. The shares
   must add up to the Length, so the tip travels the full length. A typo (for
   example `0.5, abc`) is refused with the same plain message: the shares
   must be numbers, one per segment, that add up to the Length.
4. Try it: drag the one arrow. All three segments extend by their shares.
   **Set Max** sets Length from the handle's pose.

### Piston

Lift: cylinder on the frame, rod on the arm.

1. Give the arm a Hinge first, and set the arm to ride on the frame.
2. **Add Link → Piston**. Click the cylinder part (on the frame). Click the rod
   part (on the arm).
3. You get a Piston with no handle. Each part points at the other's attach
   point. **Stretch** (optional) stretches the rod, for springs and cables.
4. Try it: move the arm's handle. The piston follows. If nothing moves the
   Piston yet, the build works but has no preview and **Test** says so.

### Gear Link

Gear 20:40:

1. Both parts need a joint first. The driving part needs a Hinge. For Gear and
   Belt the driven part needs a Hinge; for Rack it needs a Slide.
2. **Add Link → Gear Link**. Click the driving part. Click the driven part.
3. In its settings set **Source Teeth** 20 and **Target Teeth** 40 (or type a
   **Ratio**). **Kind** is Gear, Belt or Rack. **Reverse** flips the direction.
4. Try it: turn the source. With **Kind** Gear the target turns −0.5× as far
   (+0.5× with Belt). A Gear reverses
   direction, a Belt keeps it, and a Rack turns rotation into a slide (distance
   per radian = **Ratio** × **Pinion Radius**).

How BoneCraft builds it depends on the source Hinge's range:

- Under a full turn: a Transform constraint. It follows everything that moves
  the source, Sequences included.
- A full turn or more: a driver that needs no Python. The target spins forever
  with the source. It follows handles and gears only. The Rig Validator warns
  when a Sequence or Follow would be lost.

### Follow

Blade 0–90° lifts Cover 0–40°:

1. Both parts need a Hinge or a Slide. A source Hinge needs limits under a
   full turn; a free-spinning source is refused.
2. **Add Link → Follow**. Click the leading part (Blade). Click the following
   part (Cover).
3. The ranges start as the full range of each joint. Set **Source Range**
   0…90 and **Target Range** 0…40. Past either end the target holds.
4. Try it: move the Blade handle. The Cover follows.
5. Tick **Curve** to reshape the mapping in the Graph Editor. BoneCraft never
   overwrites your curve (see Editing below).

### Sequence

Record steps to fold a weapon:

1. In **3. Sequences**, click **Add Sequence**. It makes a slider handle
   `CTRL-SEQ-<name>`.
2. Click **Move Slider to End**. The slider jumps to its end (1), and the button
   becomes Record Step followed by the next step number.
3. Pose the handles of the joints for the first step. Click Record Step 1.
   Each handle that moved becomes a step with its target value, and the
   handles go back to zero.
4. Repeat steps 2 and 3 for more steps. Each new step takes the next quarter of the
   slider by default.
5. Set **Target**, the ease (Linear, Ease In, Ease Out, Ease In Out, Snap),
   **Start** and **End** for each step. Outside its slice a step holds its end
   value. Several Sequences can stack.
6. Click **Test**: the slider plays 0 → 1 → 0.

Next to the step-recording button and **Test**, the selected Sequence has **Detach**
(broken chain) and **Delete** (X). A held Sequence (for example a step whose
curve you reshaped) shows its message and a **Restore** button. Restore
regenerates the steps from the record. Keep mine is not offered for a Sequence.

## Test

**Test** (the play button in the list, and in 3. Sequences) sweeps one
mechanism through its full range and back. It writes no keys and puts the pose
back when it ends. Press **Esc** to stop it early; the pose is restored then
too. For a Gear Link or Follow it sweeps the source. For a Piston it sweeps the
joint that moves it. Watch for parts that clash; BoneCraft does not detect
collisions.

## Forms

In **4. Controls**:

- Every joint and Sequence has one slider. It is the handle's own channel, so
  dragging the handle and using the slider are the same thing.
- **Save Form** records every handle and Sequence slider value under a name.
  Rename it in the list.
- **Go to Form** sets every control to the saved values.
- **Go and Key** does the same and also inserts keys on the current frame.
- The **X** next to the list removes a form.

## What BoneCraft builds

For each part:

| Bone | Job | Visible |
|---|---|---|
| `CTRL-<part>` | The handle. Its value is the panel slider. Only Hinge, Slide and Telescope make one. | Yes |
| `MCH-<part>` | Adds the handle and every link, then applies the limits. | Hidden |
| `DEF-<part>` | Copies `MCH-<part>`. The mesh is bound to it. Engines receive this bone. | Hidden |

The bones sit in the collections `Mechanism Controls`, `Mechanism MCH` and
`Mechanism DEF`. A part with no joint has only `MCH-` and `DEF-` bones. A
Telescope's handle is `CTRL-<telescope name>`. A Sequence's is
`CTRL-SEQ-<name>`. A Piston adds `MCH-<part>-aim` and `MCH-<part>-target` bones
for each of its two parts.

The constraints on `MCH-<part>` always come in the same order: Copy Transforms
from the handle, then each link's contribution, then the joint's Limit Rotation
or Limit Location. `DEF-<part>` has one Copy Transforms from `MCH-<part>`.

Everything BoneCraft builds is tagged with its record: constraint names start
with `BC·<id>·<role>`, and bones carry the properties `bc_mech_id` and
`bc_mech_role`. BoneCraft finds its bones by tag, not by name, so you can
rename any bone. A rebuild finds it again and makes no duplicate.

With Show Helpers on, each joint and link has a **How this works** note. It
lists the constraints by name, says what each does, and has a **Select**
button (an arrow icon) to inspect the bone.

Your own constraints, drivers and bones are never touched. A constraint you add
to an MCH bone stays below BoneCraft's after a rebuild.

## Editing and hand edits

- **Value edits** (limits, ratio, ranges, timing, ease, handle look) update the
  existing constraints in place. There is no rebuild.
- **Structural edits** (a Gear Link's **Kind**, a Follow's **Curve**, a
  Piston's **Stretch**) replace that mechanism's constraints and rebuild only
  that mechanism.
- **Changed by hand.** If you edit a BoneCraft constraint (for example a
  Limit), the mechanism's message ends with "(changed by hand)". BoneCraft never overwrites
  it silently. Choose:
  - **Keep mine** copies your values into the record. It refuses what it cannot
    read back, and says to use Restore or Detach.
  - **Restore** throws your edit away and rebuilds from the record.
- A held mechanism also holds every mechanism that uses its bones, until you
  settle it.
- A reshaped curve is the same. If you reshape a Follow's curve (**Curve**
  ticked) in the Graph Editor and then change a value that would replace it,
  such as its Target Range, the Follow's message ends with "(changed by hand)". **Keep mine**
  keeps your curve. **Restore** regenerates it.
- A held Sequence shows its message and **Restore** in **3. Sequences**, with
  **Detach** and **Delete** next to it. Keep mine is not offered for Sequences.
- **Detach** (broken-chain button) deletes the record and the tags but keeps the bones and
  constraints as your own hand-made rig. Detach and Delete both refuse a record
  that another record uses, and name the users.
- **Delete** (X button) removes the record and everything BoneCraft built for it.
- A link loop is refused before anything is built, and the loop is named, for
  example "Blade Hinge → Cover Follow → Blade Hinge would loop."

The Rig Validator and [Overview](05-rig-tools.md#overview) report link loops, missing parts, DEF
bones moved from outside their mechanism, drivers that need Python, and Gear
Links that lose a Sequence or Follow. The validator's naming check accepts
hyphens (`CTRL-`, `MCH-`, `DEF-`), and its drivers check warns only on
expressions that need Python, so a clean Mechanisms rig shows no validation
errors — only the one warning about the `root` bone described in Limits of this version.

## Show Helpers

**Show Helpers** is one preference for all of BoneCraft: **Preferences →
Add-ons → BoneCraft → Helpers**. Off hides the teaching text everywhere: the what / when
lines, the **How this works** notes and the full guided-step sentences (those
become short labels). The steps themselves, the lists, Test, warnings and
Blender's hover tooltips always stay.

The VRChat **Compact Mode** button is its shortcut: Compact Mode on means Show
Helpers off.

## Limits of this version

- Click Turn, Track and Linkage mechanisms come later.
- Engine export of baked mechanism motion comes later, after the desktop hand
  check. Until then the `DEF-` bones are the bones to export.
- BoneCraft does not detect collisions. Use Test and look.
- A free-spinning Gear Link follows handles and gears only.
- The rig's `root` bone is in no bone collection, so the Rig Validator's
  collections check warns about it. Overview groups it with any other unassigned bones.

Next: [VRChat Tools](08-vrchat.md)
