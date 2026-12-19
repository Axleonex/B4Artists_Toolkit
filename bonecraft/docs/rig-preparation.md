# BoneCraft 9.4 · Rig Preparation

In **Object Mode**, select the character armature. Open **BoneCraft → Setup Rigging → Retarget → Rig Preparation** on the left Tool Shelf (**T**) by default. If you moved the BoneCraft tab to the right, open the sidebar with **N**. The same actions are in **Object → Rig Preparation**. Use the panel to choose a motion rig and review bone assignments.

## Make an export copy

1. Click **Create Deform Copy**. A new collection contains a separate armature and copies of meshes bound by Armature modifiers. It appears in the same place as the character. The original stays selected.
2. For the character's own animation, open **Adjust Last Operation** immediately and check **Bake motion**. Clear **Copy meshes** if you only need a skeleton. Without baking, this produces a rest skeleton.
3. Click **Select Copy** to select the new armature and its meshes together. Use your normal exporter with selected objects enabled. Hide the original collection to inspect the result without overlap.

## Transfer motion between two rigs

1. Select the receiving character. Pick the other armature in **Motion rig**, then click **Match Bones**. The motion rig supplies its evaluated animation, including constraints. Assign the desired action to it first.
2. Review flagged rows at the top. Pick a row and search **Source bone** to correct it. A duplicate means two character bones share one source. An ambiguous name has multiple candidates. **Skip** leaves that bone following its parent. **Skip Missing** handles only empty assignments without candidates. Review hips, arms and legs before skipping. Save the scene to keep your edits for this pair.
3. Scrub to a useful pose. Check **Facing** and **Arm correction**. The latter is the largest rest-angle difference between matched upper arms. **Options → Facing correction** adjusts heading in degrees, including when no left/right pair can be inferred.
4. **Preview Pose** adds a separate stick skeleton at the current frame. Use Undo to remove it after inspection. Neither original rest pose changes. The transfer preserves motion relative to rest, so a resting T-pose can drive a resting A-pose.
5. **Bake Mapped Motion** creates an animated deform copy with a new action. Check the mapped and skipped counts, then use **Select Copy**. The original control rig keeps its animation. The existing Retarget clip workflow remains available to apply a clip to controls.

Both bake operations sample whole frames over the active action, falling back to the scene range. Mapped motion transfers rotations and scaled root travel from the first frame. Use the character's own bake for animated stretch or individual bone translations.

## Rigify and Auto-Rig Pro

Use a generated Rigify rig. If the metarig is selected, generate the rig first. BoneCraft understands split DEF spine and limb names. In Auto-Rig Pro rigs, control-style names can also be weighted. BoneCraft follows the Deform flag and rebuilds recognizable detached bend and twist chains. Custom naming can require corrections. Check unusually proportioned rigs, fingers and faces before export.

The output contains deform bones with their original names, without the control widgets or rig constraints. Keep the original for editing. Whole-frame keys store location, rotation and scale. Shear and curved B-Bone segments may look different. Extra modifiers, shape-key drivers or objects attached by other methods can still depend on the source scene. Verify these before moving a copy to a different file.
